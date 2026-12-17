"""Discover and open sample sources by id."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from openrf.hal.base import SampleSource, SourceInfo, ValidationStatus
from openrf.hal.sources import SigMFFileSource, SimulatedSource
from openrf.provenance import Provenance


def soapy_installed() -> bool:
    return importlib.util.find_spec("SoapySDR") is not None


def available_sources(recordings_dir: Path | None = None) -> list[SourceInfo]:
    infos = [SimulatedSource().info]
    if recordings_dir and recordings_dir.exists():
        for meta in sorted(recordings_dir.glob("*.sigmf-meta"))[:50]:
            try:
                infos.append(SigMFFileSource(meta).info)
            except (OSError, KeyError, ValueError):
                continue
    infos.append(
        SourceInfo(
            id="soapy:default",
            kind="soapysdr",
            description="Physical SDR via SoapySDR (RTL-SDR, Airspy, HackRF RX, ...)",
            provenance=Provenance.LIVE,
            validation=ValidationStatus.UNVALIDATED,
            available=soapy_installed(),
            sample_rate=2.048e6,
            notes=(
                "SoapySDR Python bindings detected; adapter not bench-validated."
                if soapy_installed()
                else "SoapySDR not installed; no hardware path active. Simulation is the default."
            ),
        )
    )
    return infos


def open_source(source_id: str, recordings_dir: Path | None = None) -> SampleSource:
    if source_id == "sim":
        return SimulatedSource()
    if source_id.startswith("file:"):
        if recordings_dir is None:
            raise ValueError("recordings_dir required for file sources")
        name = source_id.split(":", 1)[1]
        path = (recordings_dir / name).with_suffix(".sigmf-meta")
        if path.resolve().parent != recordings_dir.resolve():
            raise ValueError("invalid recording id")
        return SigMFFileSource(path)
    if source_id.startswith("soapy:"):
        from openrf.hal.sources import SoapySDRSource

        args = source_id.split(":", 1)[1]
        return SoapySDRSource("" if args == "default" else args)
    raise KeyError(f"unknown source {source_id!r}")
