"""Concrete sample sources."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np

from openrf.hal.base import SampleSource, SourceInfo, ValidationStatus
from openrf.io import sigmf
from openrf.provenance import Provenance
from openrf.sim import adc, channel
from openrf.sim.signals import Modulation, generate
from openrf.types import ComplexArray


@dataclass(slots=True)
class SimConfig:
    """Every knob the simulated receiver exposes to the lab UI."""

    modulation: Modulation = Modulation.QPSK
    sample_rate: float = 2.0e6
    center_frequency: float = 2.44e9
    sps: int = 8
    beta: float = 0.35
    signal_offset_hz: float = 250e3
    """Where the wanted signal sits relative to the tuned centre frequency."""
    tone_hz: float = 0.0
    snr_db: float = 20.0
    signal_level_dbfs: float = -12.0
    """Received signal power relative to ADC full-scale (sets headroom/clipping)."""
    freq_offset_hz: float = 0.0
    phase_offset_rad: float = 0.0
    adc_bits: int = 12
    interferer_on: bool = False
    interferer_kind: str = "cw"
    interferer_offset_hz: float = -400e3
    interferer_dbc: float = -10.0
    dc_offset: float = 0.0
    iq_gain_imbalance_db: float = 0.0
    iq_phase_imbalance_deg: float = 0.0
    seed: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)


class SimulatedSource(SampleSource):
    """Software receiver: signal -> channel -> ADC, continuous across reads.

    Phase continuity across blocks is not preserved for modulated signals (each
    block is an independent realisation); for the analyser this is invisible,
    and for recordings the pipeline generates whole files in one call.
    """

    def __init__(self, config: SimConfig | None = None) -> None:
        self.config = config or SimConfig()
        self._rng = np.random.default_rng(self.config.seed)

    @property
    def info(self) -> SourceInfo:
        c = self.config
        return SourceInfo(
            id="sim",
            kind="simulated",
            description="Software-simulated receiver (signal + channel + ADC model)",
            provenance=Provenance.SIMULATED,
            validation=ValidationStatus.SOFTWARE_TESTED,
            available=True,
            sample_rate=c.sample_rate,
            center_frequency=c.center_frequency,
        )

    def configure(self, **params: Any) -> None:
        valid = {k: v for k, v in params.items() if k in SimConfig.__dataclass_fields__}
        if "modulation" in valid:
            valid["modulation"] = Modulation(valid["modulation"])
        self.config = replace(self.config, **valid)
        if "seed" in valid:
            self._rng = np.random.default_rng(self.config.seed)

    def read(self, n: int) -> ComplexArray:
        return render(self.config, n, self._rng)


def render(c: SimConfig, n: int, rng: np.random.Generator) -> ComplexArray:
    sig = generate(
        c.modulation, n, c.sample_rate, sps=c.sps, beta=c.beta, tone_hz=c.tone_hz, rng=rng
    )
    interferers = []
    if c.interferer_on:
        interferers.append(
            channel.Interferer(
                kind=c.interferer_kind,  # type: ignore[arg-type]
                freq_hz=c.interferer_offset_hz,
                power_db=c.interferer_dbc,
                bandwidth_hz=c.sample_rate / 40,
            )
        )
    cfg = channel.ChannelConfig(
        snr_db=c.snr_db,
        freq_offset_hz=c.signal_offset_hz + c.freq_offset_hz,
        phase_offset_rad=c.phase_offset_rad,
        interferers=interferers,
        iq_gain_imbalance_db=c.iq_gain_imbalance_db,
        iq_phase_imbalance_deg=c.iq_phase_imbalance_deg,
    )
    x = channel.apply_channel(sig.iq, c.sample_rate, cfg, rng, signal_power=1.0)
    x = x * 10 ** (c.signal_level_dbfs / 20) + c.dc_offset
    return adc.quantize(x, c.adc_bits).iq


class SigMFFileSource(SampleSource):
    """Replays a SigMF recording in a loop. Provenance comes from the file's
    metadata, so replaying a simulated corpus is still labelled SIMULATED."""

    def __init__(self, path: Path) -> None:
        self.rec = sigmf.load(path)
        self._pos = 0
        self._n = self.rec.n_samples

    @property
    def info(self) -> SourceInfo:
        g = self.rec.meta["global"]
        return SourceInfo(
            id=f"file:{self.rec.path_meta.stem}",
            kind="sigmf-file",
            description=str(g.get("core:description", "SigMF recording")),
            provenance=self.rec.provenance,
            validation=ValidationStatus.SOFTWARE_TESTED,
            available=True,
            sample_rate=self.rec.sample_rate,
            center_frequency=self.rec.center_frequency,
            notes=f"{self._n} samples, replayed in a loop",
        )

    def read(self, n: int) -> ComplexArray:
        out = np.empty(n, dtype=np.complex128)
        filled = 0
        while filled < n:
            take = min(n - filled, self._n - self._pos)
            out[filled : filled + take] = self.rec.read(self._pos, take)
            filled += take
            self._pos = (self._pos + take) % self._n
        return out


class SoapySDRSource(SampleSource):
    """Receive-only adapter for any SoapySDR-supported device (RTL-SDR, Airspy,
    HackRF RX, LimeSDR RX, USRP via UHD module, ...).

    STATUS: UNVALIDATED. Written against the SoapySDR Python API but not yet
    exercised with physical hardware. It never opens a TX stream.
    """

    def __init__(
        self,
        args: str = "",
        sample_rate: float = 2.048e6,
        center_frequency: float = 100e6,
        gain_db: float | None = None,
    ) -> None:
        import SoapySDR  # deferred: optional system dependency

        self._soapy = SoapySDR
        self._dev = SoapySDR.Device(args)
        self._rate = sample_rate
        self._fc = center_frequency
        rx = SoapySDR.SOAPY_SDR_RX
        self._dev.setSampleRate(rx, 0, sample_rate)
        self._dev.setFrequency(rx, 0, center_frequency)
        if gain_db is None:
            self._dev.setGainMode(rx, 0, True)
        else:
            self._dev.setGain(rx, 0, gain_db)
        self._stream = self._dev.setupStream(rx, SoapySDR.SOAPY_SDR_CF32)
        self._dev.activateStream(self._stream)
        self._args = args

    @property
    def info(self) -> SourceInfo:
        return SourceInfo(
            id=f"soapy:{self._args or 'default'}",
            kind="soapysdr",
            description="SoapySDR receive-only adapter",
            provenance=Provenance.LIVE,
            validation=ValidationStatus.UNVALIDATED,
            available=True,
            sample_rate=self._rate,
            center_frequency=self._fc,
            notes="Adapter not yet bench-validated; treat readings with caution.",
        )

    def read(self, n: int) -> ComplexArray:
        buf = np.empty(n, dtype=np.complex64)
        got = 0
        while got < n:
            sr = self._dev.readStream(self._stream, [buf[got:]], n - got, timeoutUs=1_000_000)
            if sr.ret <= 0:
                raise OSError(f"SoapySDR readStream error {sr.ret}")
            got += sr.ret
        return buf.astype(np.complex128)

    def close(self) -> None:
        self._dev.deactivateStream(self._stream)
        self._dev.closeStream(self._stream)
