"""Synthetic corpus generation: stage 1-3 of the pipeline (simulate -> samples -> raw store).

Each recording is one SigMF file pair in ``data/raw``. The generator draws a
scenario per recording (modulation, SNR, carrier offset, optional
interference, receiver impairments) from a seeded RNG and writes the full
scenario into the SigMF metadata under ``openrf:scenario``. Labels used by the
ML experiments therefore come from metadata, never from file names.

Design choice: scenario parameters are constant *within* a recording and vary
*between* recordings. That mirrors real captures (one emitter, one setting)
and is exactly the structure that makes window-level random splits leak.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np

from openrf.io import sigmf
from openrf.sim import adc, channel
from openrf.sim.signals import Modulation, generate

CLASSES: tuple[Modulation, ...] = (
    Modulation.BPSK,
    Modulation.QPSK,
    Modulation.QAM16,
    Modulation.FSK2,
    Modulation.OOK,
    Modulation.AM,
    Modulation.FM,
)


@dataclass(slots=True)
class Scenario:
    recording_id: str
    modulation: str
    snr_db: float
    sample_rate: float
    sps: int
    signal_offset_hz: float
    phase_offset_rad: float
    interference: bool
    interferer_kind: str
    interferer_offset_hz: float
    interferer_dbc: float
    adc_bits: int
    level_dbfs: float
    iq_gain_imbalance_db: float
    dc_offset: float
    seed: int


def draw_scenario(
    i: int, rng: np.random.Generator, interference_rate: float, id_prefix: str = "rec"
) -> Scenario:
    fs = 1.0e6
    has_itf = bool(rng.random() < interference_rate)
    return Scenario(
        recording_id=f"{id_prefix}_{i:04d}",
        modulation=str(CLASSES[int(rng.integers(len(CLASSES)))].value),
        snr_db=float(np.round(rng.uniform(-4.0, 24.0), 2)),
        sample_rate=fs,
        sps=int(rng.choice([4, 8, 16])),
        signal_offset_hz=float(np.round(rng.uniform(-150e3, 150e3), 1)),
        phase_offset_rad=float(rng.uniform(-np.pi, np.pi)),
        interference=has_itf,
        interferer_kind=str(rng.choice(["cw", "narrowband", "burst"])) if has_itf else "none",
        interferer_offset_hz=float(np.round(rng.uniform(250e3, 450e3) * rng.choice([-1, 1]), 1))
        if has_itf
        else 0.0,
        interferer_dbc=float(np.round(rng.uniform(-12.0, 6.0), 2)) if has_itf else 0.0,
        adc_bits=int(rng.choice([8, 10, 12])),
        level_dbfs=float(np.round(rng.uniform(-24.0, -10.0), 2)),
        iq_gain_imbalance_db=float(np.round(rng.uniform(0.0, 0.5), 3)),
        dc_offset=float(np.round(rng.uniform(0.0, 0.01), 4)),
        seed=int(rng.integers(0, 2**31 - 1)),
    )


def render_scenario(sc: Scenario, n_samples: int) -> np.ndarray:
    rng = np.random.default_rng(sc.seed)
    sig = generate(sc.modulation, n_samples, sc.sample_rate, sps=sc.sps, rng=rng)
    itfs = []
    if sc.interference:
        itfs.append(
            channel.Interferer(
                kind=sc.interferer_kind,  # type: ignore[arg-type]
                freq_hz=sc.interferer_offset_hz,
                power_db=sc.interferer_dbc,
                bandwidth_hz=sc.sample_rate / 40,
            )
        )
    cfg = channel.ChannelConfig(
        snr_db=sc.snr_db,
        freq_offset_hz=sc.signal_offset_hz,
        phase_offset_rad=sc.phase_offset_rad,
        interferers=itfs,
        iq_gain_imbalance_db=sc.iq_gain_imbalance_db,
    )
    x = channel.apply_channel(sig.iq, sc.sample_rate, cfg, rng, signal_power=1.0)
    x = x * 10 ** (sc.level_dbfs / 20) + sc.dc_offset
    return adc.quantize(x, sc.adc_bits).iq


def generate_corpus(
    out_dir: Path,
    n_recordings: int = 480,
    n_samples: int = 65_536,
    seed: int = 20261218,
    interference_rate: float = 0.3,
    id_prefix: str = "rec",
) -> list[Scenario]:
    """Write ``n_recordings`` SigMF recordings into ``out_dir``.

    ``id_prefix`` names the recordings (``rec_0000``...). A second corpus uses
    another prefix so its IDs never collide with the first. The prefix does not
    change the samples: independence between corpora comes from the seed, and
    ``openrf.ml.common.load_confirmation`` checks it by data checksum.
    """
    rng = np.random.default_rng(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = datetime(2026, 1, 1, tzinfo=UTC)  # fixed timestamps keep the corpus reproducible
    scenarios = []
    for i in range(n_recordings):
        sc = draw_scenario(i, rng, interference_rate, id_prefix)
        iq = render_scenario(sc, n_samples)
        annotations = [
            sigmf.Annotation(
                0,
                n_samples,
                label=sc.modulation,
                comment="wanted signal (simulated)",
                freq_lower_edge=sc.signal_offset_hz - sc.sample_rate / sc.sps,
                freq_upper_edge=sc.signal_offset_hz + sc.sample_rate / sc.sps,
            )
        ]
        if sc.interference:
            annotations.append(
                sigmf.Annotation(
                    0,
                    n_samples,
                    label=f"interference:{sc.interferer_kind}",
                    comment="injected interferer (simulated)",
                )
            )
        sigmf.write(
            out_dir / sc.recording_id,
            iq,
            sc.sample_rate,
            sigmf.WriteOptions(
                description=f"Simulated {sc.modulation} at {sc.snr_db:.1f} dB SNR",
                center_frequency=2.44e9,
                annotations=annotations,
                datetime_utc=t0 + timedelta(minutes=i),
                extra_global={"openrf:scenario": asdict(sc)},
            ),
        )
        scenarios.append(sc)
    return scenarios
