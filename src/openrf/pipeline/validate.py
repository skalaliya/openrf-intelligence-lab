"""Stage 5: validation. Schema checks on metadata, integrity checks on samples.

Validation never modifies data. It produces a report; the pipeline decides
what to do with FAIL (quarantine: excluded from every dataset) and WARN (kept,
but flagged in the dataset and listed in ``quarantine.json``).

Every check, its threshold and its exact issue text are documented in
``docs/data-quality.md``; ``tests/test_validation_faults.py`` injects each
fault and asserts the status and text, and a test keeps the document in step
with the constants below.
"""

from __future__ import annotations

import hashlib
import json
from enum import StrEnum
from pathlib import Path
from typing import Any

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from openrf.io import sigmf
from openrf.pipeline.features import DEGENERATE_POWER_RATIO
from openrf.provenance import Provenance

CLIP_LEVEL = 0.999
"""A component at or above this magnitude (full scale is 1.0) counts as clipped."""
CLIP_WARN_FRACTION = 0.001
"""WARN when more than this fraction of samples is clipped (0.1 %)."""
DC_WARN_DBC = -20.0
"""WARN when the DC component is stronger than this, relative to total power."""

BYTES_PER_SAMPLE = {"cf32_le": 8, "ci16_le": 4, "cu8": 2}


class Status(StrEnum):
    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"


_RANK = {Status.PASS: 0, Status.WARN: 1, Status.FAIL: 2}


def _worse(a: Status, b: Status) -> Status:
    return a if _RANK[a] >= _RANK[b] else b


class GlobalMeta(BaseModel):
    """The subset of SigMF ``global`` that the pipeline relies on."""

    model_config = ConfigDict(populate_by_name=True, extra="allow")

    datatype: str = Field(alias="core:datatype", pattern=r"^(cf32_le|ci16_le|cu8)$")
    sample_rate: float = Field(alias="core:sample_rate", gt=0)
    version: str = Field(alias="core:version")
    provenance: Provenance = Field(alias="openrf:provenance", default=Provenance.SIMULATED)


class ValidationReport(BaseModel):
    recording_id: str
    status: Status
    n_samples: int = 0
    sample_rate: float = 0.0
    provenance: Provenance = Provenance.SIMULATED
    non_finite: int = 0
    clip_fraction: float = 0.0
    dc_offset_dbc: float = -300.0
    issues: list[str] = Field(default_factory=list)


def _fail(rid: str, issue: str) -> ValidationReport:
    return ValidationReport(recording_id=rid, status=Status.FAIL, issues=[issue])


def _schema_issues(e: ValidationError) -> str:
    """One stable line per schema error: ``field: message``, no library URLs."""
    parts = []
    for err in e.errors():
        loc = ".".join(str(p) for p in err["loc"]) or "global"
        parts.append(f"{loc}: {err['msg']}")
    return "metadata: " + "; ".join(parts)


def _sha512(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha512()
    with path.open("rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def validate_recording(meta_path: Path, clip_threshold: float = CLIP_LEVEL) -> ValidationReport:
    rid = meta_path.name.removesuffix(".sigmf-meta")

    # 1. Metadata: readable JSON object with a well-formed ``global``.
    try:
        rec = sigmf.load(meta_path)
    except json.JSONDecodeError as e:
        return _fail(rid, f"metadata: not valid JSON ({e.msg}, line {e.lineno})")
    except UnicodeDecodeError:
        return _fail(rid, "metadata: not valid UTF-8 text")
    except OSError as e:
        return _fail(rid, f"metadata: unreadable ({e.strerror or type(e).__name__})")
    if not isinstance(rec.meta, dict) or not isinstance(rec.meta.get("global"), dict):
        return _fail(rid, "metadata: no 'global' object")
    glob: dict[str, Any] = rec.meta["global"]
    try:
        g = GlobalMeta.model_validate(glob)
    except ValidationError as e:
        return _fail(rid, _schema_issues(e))

    # 2. Data file: present, non-empty, whole samples, matches its checksum.
    if not rec.path_data.exists():
        return _fail(rid, "data file missing")
    item = BYTES_PER_SAMPLE[g.datatype]
    size = rec.path_data.stat().st_size
    if size == 0:
        return _fail(rid, "empty data file")
    if size % item:
        return _fail(rid, f"data size {size} not a multiple of {item} ({g.datatype})")
    expected = glob.get("core:sha512")
    if isinstance(expected, str) and _sha512(rec.path_data) != expected.lower():
        return _fail(rid, "data does not match core:sha512 (truncated or modified)")
    n = size // item
    try:
        ends = [
            int(a.get("core:sample_start", 0)) + int(a.get("core:sample_count", 0))
            for a in rec.meta.get("annotations") or []
            if isinstance(a, dict)
        ]
    except (TypeError, ValueError):
        return _fail(rid, "metadata: malformed annotations")
    if ends and max(ends) > n:
        return _fail(rid, f"annotations end at sample {max(ends)} but data holds {n} (truncated)")

    # 3. Samples: finite, not silent, not clipped, no strong DC.
    iq = rec.read()
    finite = np.isfinite(iq.real) & np.isfinite(iq.imag)
    non_finite = int(iq.size - np.count_nonzero(finite))
    x = iq[finite]
    issues: list[str] = []
    status = Status.PASS
    if non_finite:
        issues.append(f"{non_finite} non-finite samples")
        status = Status.WARN
    clip = 0.0
    dc_dbc = -300.0
    p = float(np.mean(np.abs(x) ** 2)) if x.size else 0.0
    if x.size == 0:
        issues.append("no finite samples")
        status = Status.FAIL
    elif p == 0:
        issues.append("all-zero recording")
        status = Status.FAIL
    elif float(np.mean(np.abs(x - np.mean(x)) ** 2)) <= p * DEGENERATE_POWER_RATIO:
        issues.append("no signal besides DC (constant samples)")
        status = Status.FAIL
    else:
        clip = float(
            np.mean((np.abs(x.real) >= clip_threshold) | (np.abs(x.imag) >= clip_threshold))
        )
        dc = abs(complex(np.mean(x)))
        dc_dbc = float(10 * np.log10(max(dc**2, 1e-30) / p))
        if clip > CLIP_WARN_FRACTION:
            issues.append(f"clipping on {clip:.2%} of samples (ADC over-range)")
            status = _worse(status, Status.WARN)
        if dc_dbc > DC_WARN_DBC:
            issues.append(f"strong DC component ({dc_dbc:.1f} dBc)")
            status = _worse(status, Status.WARN)

    # 4. Provenance: a missing label is allowed but flagged (fails closed to SIMULATED).
    if "openrf:provenance" not in glob:
        issues.append("no provenance label; treated as SIMULATED")
        status = _worse(status, Status.WARN)
    return ValidationReport(
        recording_id=rid,
        status=status,
        n_samples=iq.size,
        sample_rate=g.sample_rate,
        provenance=g.provenance,
        non_finite=non_finite,
        clip_fraction=clip,
        dc_offset_dbc=dc_dbc,
        issues=issues,
    )


def summarize(reports: list[ValidationReport]) -> dict[str, Any]:
    counts = {s.value: sum(r.status is s for r in reports) for s in Status}
    return {"n": len(reports), **counts}


def quarantine(reports: list[ValidationReport]) -> dict[str, Any]:
    """Every recording that did not PASS, worst first, with its issues.

    FAIL recordings are excluded from every dataset; WARN recordings are kept
    and carry their status in ``recordings.parquet``.
    """
    flagged = sorted(
        (r for r in reports if r.status is not Status.PASS),
        key=lambda r: (-_RANK[r.status], r.recording_id),
    )
    return {
        **summarize(reports),
        "policy": {"FAIL": "excluded from every dataset", "WARN": "kept, flagged"},
        "recordings": [
            {"recording_id": r.recording_id, "status": r.status.value, "issues": r.issues}
            for r in flagged
        ],
    }
