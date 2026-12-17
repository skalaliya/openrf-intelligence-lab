"""Sample-source interface.

Everything downstream of the HAL (DSP, pipeline, API, UI) consumes complex
baseband blocks through this one interface, so adding a new receiver means
writing one adapter, not touching the application.

Each source declares two independent facts:

* ``provenance``: what the samples *are* (SIMULATED / RECORDED / LIVE).
* ``validation``: how much I have verified the adapter itself. An adapter for
  hardware I have not tested on a bench is marked ``UNVALIDATED`` and the UI
  shows that, regardless of whether it imports cleanly.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any

from openrf.provenance import Provenance
from openrf.types import ComplexArray


class ValidationStatus(StrEnum):
    SOFTWARE_TESTED = "SOFTWARE_TESTED"
    """Covered by automated tests (no physical hardware involved)."""
    UNVALIDATED = "UNVALIDATED"
    """Code exists but has not been exercised against real hardware."""
    BENCH_VALIDATED = "BENCH_VALIDATED"
    """Verified against real hardware with recorded evidence in docs/hardware."""


@dataclass(slots=True)
class SourceInfo:
    id: str
    kind: str
    description: str
    provenance: Provenance
    validation: ValidationStatus
    available: bool
    sample_rate: float
    center_frequency: float | None = None
    notes: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class SampleSource(ABC):
    """A receive-only stream of complex baseband samples."""

    @property
    @abstractmethod
    def info(self) -> SourceInfo: ...

    @abstractmethod
    def read(self, n: int) -> ComplexArray:
        """Return exactly ``n`` complex samples (blocking)."""

    def configure(self, **params: Any) -> None:  # noqa: B027 - optional hook
        """Update tunable parameters (centre frequency, gain, simulation knobs)."""

    def close(self) -> None:  # noqa: B027 - optional hook
        """Release hardware or file handles."""

    def __enter__(self) -> SampleSource:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
