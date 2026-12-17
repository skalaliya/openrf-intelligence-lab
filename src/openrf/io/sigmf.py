"""Minimal, dependency-free SigMF reader/writer.

SigMF (Signal Metadata Format) stores a recording as two files:

* ``<name>.sigmf-data``: raw interleaved samples, no header. We write
  ``cf32_le``: little-endian float32 I, float32 Q, I, Q, ... (8 bytes/sample).
* ``<name>.sigmf-meta``: JSON with ``global``, ``captures`` and
  ``annotations`` objects.

Why binary and not CSV? One second of 2 MS/s complex float32 is 16 MB in
binary; as decimal text it would be roughly 3x larger, lossy unless printed
with 9 significant digits, and an order of magnitude slower to parse. Binary
can also be memory-mapped, so a 10 GB capture can be sliced without loading it.
CSV/Parquet are the right formats one stage later, for *features*.

OpenRF adds an ``openrf`` extension namespace carrying provenance (see
:mod:`openrf.provenance`) and the full simulation configuration, so every
recording can be regenerated bit-for-bit from its metadata.

I implemented this module instead of depending on the ``sigmf`` package to
keep the core install light and to make the format itself readable in the
source; the test-suite checks the required core fields.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from openrf import __version__
from openrf.provenance import Provenance
from openrf.types import ComplexArray

SIGMF_VERSION = "1.0.0"
DATATYPES: dict[str, np.dtype[Any]] = {
    "cf32_le": np.dtype("<c8"),
    "ci16_le": np.dtype("<i2"),  # interleaved int16 I/Q
    "cu8": np.dtype("u1"),  # RTL-SDR native: interleaved uint8, offset 127.5
}


@dataclass(slots=True)
class Annotation:
    sample_start: int
    sample_count: int
    label: str
    comment: str = ""
    freq_lower_edge: float | None = None
    freq_upper_edge: float | None = None

    def to_meta(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "core:sample_start": self.sample_start,
            "core:sample_count": self.sample_count,
            "core:label": self.label,
        }
        if self.comment:
            d["core:comment"] = self.comment
        if self.freq_lower_edge is not None:
            d["core:freq_lower_edge"] = self.freq_lower_edge
        if self.freq_upper_edge is not None:
            d["core:freq_upper_edge"] = self.freq_upper_edge
        return d


@dataclass(slots=True)
class Recording:
    path_data: Path
    path_meta: Path
    meta: dict[str, Any]

    @property
    def sample_rate(self) -> float:
        return float(self.meta["global"]["core:sample_rate"])

    @property
    def datatype(self) -> str:
        return str(self.meta["global"]["core:datatype"])

    @property
    def provenance(self) -> Provenance:
        return Provenance.parse(self.meta["global"].get("openrf:provenance"))

    @property
    def center_frequency(self) -> float | None:
        caps = self.meta.get("captures", [])
        f = caps[0].get("core:frequency") if caps else None
        return None if f is None else float(f)

    @property
    def n_samples(self) -> int:
        item = DATATYPES[self.datatype].itemsize * (1 if self.datatype == "cf32_le" else 2)
        return self.path_data.stat().st_size // item

    def read(self, start: int = 0, count: int | None = None) -> ComplexArray:
        """Memory-map and return samples as complex128."""
        return read_samples(self.path_data, self.datatype, start, count)


def read_samples(
    path: Path, datatype: str, start: int = 0, count: int | None = None
) -> ComplexArray:
    if datatype not in DATATYPES:
        raise ValueError(f"unsupported datatype {datatype!r}")
    raw = np.memmap(path, dtype=DATATYPES[datatype], mode="r")
    if datatype == "cf32_le":
        end = raw.size if count is None else start + count
        return np.asarray(raw[start:end], dtype=np.complex128)
    end2 = raw.size if count is None else 2 * (start + count)
    pairs = np.asarray(raw[2 * start : end2], dtype=np.float64).reshape(-1, 2)
    pairs = (pairs - 127.5) / 127.5 if datatype == "cu8" else pairs / 32768.0
    return np.asarray(pairs[:, 0] + 1j * pairs[:, 1], dtype=np.complex128)


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


@dataclass(slots=True)
class WriteOptions:
    description: str = ""
    author: str = "OpenRF Intelligence Lab"
    center_frequency: float | None = None
    hw: str = "openrf.sim (software simulation; no RF hardware)"
    license: str = "CC-BY-4.0"
    provenance: Provenance = Provenance.SIMULATED
    extra_global: dict[str, Any] = field(default_factory=dict)
    annotations: list[Annotation] = field(default_factory=list)
    datetime_utc: datetime | None = None


def write(
    base: Path, iq: ComplexArray, sample_rate: float, opts: WriteOptions | None = None
) -> Recording:
    """Write ``base.sigmf-data`` (cf32_le) and ``base.sigmf-meta``."""
    opts = opts or WriteOptions()
    base.parent.mkdir(parents=True, exist_ok=True)
    data_path = base.with_suffix(".sigmf-data")
    meta_path = base.with_suffix(".sigmf-meta")
    np.asarray(iq, dtype="<c8").tofile(data_path)
    when = (opts.datetime_utc or datetime.now(UTC)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    capture: dict[str, Any] = {"core:sample_start": 0, "core:datetime": when}
    if opts.center_frequency is not None:
        capture["core:frequency"] = opts.center_frequency
    glob: dict[str, Any] = {
        "core:datatype": "cf32_le",
        "core:sample_rate": float(sample_rate),
        "core:version": SIGMF_VERSION,
        "core:description": opts.description,
        "core:author": opts.author,
        "core:recorder": f"openrf {__version__}",
        "core:hw": opts.hw,
        "core:license": opts.license,
        "core:sha512": hashlib.sha512(data_path.read_bytes()).hexdigest(),
        "core:extensions": [{"name": "openrf", "version": "0.1.0", "optional": True}],
        "openrf:provenance": opts.provenance.value,
        **opts.extra_global,
    }
    meta = {
        "global": glob,
        "captures": [capture],
        "annotations": [
            a.to_meta() for a in sorted(opts.annotations, key=lambda a: a.sample_start)
        ],
    }
    meta_path.write_text(json.dumps(meta, indent=2, default=_json_default))
    return Recording(data_path, meta_path, meta)


def load(base_or_meta: Path) -> Recording:
    p = Path(base_or_meta)
    base = p.with_suffix("") if p.suffix in (".sigmf-meta", ".sigmf-data") else p
    meta_path = base.with_suffix(".sigmf-meta")
    data_path = base.with_suffix(".sigmf-data")
    meta = json.loads(meta_path.read_text())
    return Recording(data_path, meta_path, meta)


def _json_default(o: object) -> object:
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, complex):
        return [o.real, o.imag]
    if hasattr(o, "value"):
        return o.value
    raise TypeError(f"not JSON serialisable: {type(o)}")
