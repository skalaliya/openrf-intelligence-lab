"""Stage 5: validation. Schema checks on metadata, integrity checks on samples.

Validation never modifies data. It produces a report; the pipeline decides
what to do with FAIL (quarantine) and WARN (keep, but flag in the dataset).
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Any

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from openrf.io import sigmf
from openrf.provenance import Provenance


class Status(StrEnum):
    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"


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


def validate_recording(meta_path: Path, clip_threshold: float = 0.999) -> ValidationReport:
    rid = meta_path.name.removesuffix(".sigmf-meta")
    issues: list[str] = []
    try:
        rec = sigmf.load(meta_path)
        g = GlobalMeta.model_validate(rec.meta["global"])
    except (OSError, ValueError, KeyError, ValidationError) as e:
        return ValidationReport(recording_id=rid, status=Status.FAIL, issues=[f"metadata: {e}"])

    item = 8 if g.datatype == "cf32_le" else (4 if g.datatype == "ci16_le" else 2)
    if not rec.path_data.exists():
        return ValidationReport(recording_id=rid, status=Status.FAIL, issues=["data file missing"])
    size = rec.path_data.stat().st_size
    if size == 0 or size % item:
        return ValidationReport(
            recording_id=rid,
            status=Status.FAIL,
            issues=[f"data size {size} not a multiple of {item}"],
        )
    iq = rec.read()
    finite = np.isfinite(iq.real) & np.isfinite(iq.imag)
    non_finite = int(iq.size - np.count_nonzero(finite))
    x = iq[finite]
    clip = float(np.mean((np.abs(x.real) >= clip_threshold) | (np.abs(x.imag) >= clip_threshold)))
    p = float(np.mean(np.abs(x) ** 2)) if x.size else 0.0
    dc = abs(complex(np.mean(x))) if x.size else 0.0
    dc_dbc = float(10 * np.log10(max(dc**2, 1e-30) / max(p, 1e-30)))

    status = Status.PASS
    if non_finite:
        issues.append(f"{non_finite} non-finite samples")
        status = Status.WARN
    if clip > 0.001:
        issues.append(f"clipping on {clip:.2%} of samples (ADC over-range)")
        status = Status.WARN
    if dc_dbc > -20:
        issues.append(f"strong DC component ({dc_dbc:.1f} dBc)")
        status = Status.WARN
    if p == 0:
        issues.append("all-zero recording")
        status = Status.FAIL
    if "openrf:provenance" not in rec.meta["global"]:
        issues.append("no provenance label; treated as SIMULATED")
        status = Status.WARN if status is Status.PASS else status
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
