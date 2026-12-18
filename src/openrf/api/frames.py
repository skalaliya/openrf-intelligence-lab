"""Turn a block of samples into one analyser frame (shared by REST and WebSocket)."""

from __future__ import annotations

from typing import Any

import numpy as np

from openrf.dsp import demod, measure, spectral
from openrf.hal.base import SourceInfo
from openrf.hal.sources import SimConfig
from openrf.sim import channel
from openrf.sim.signals import LINEAR_MODULATIONS, Modulation
from openrf.types import ComplexArray

NFFT = 1024


def _decimate_for_display(db: np.ndarray, n: int) -> list[float]:
    if db.size <= n:
        return [round(float(v), 2) for v in db]
    # max-hold decimation keeps narrow peaks visible (like a real analyser's
    # peak detector) instead of averaging them away
    return [round(float(v), 2) for v in db[: db.size // n * n].reshape(n, -1).max(axis=1)]


def constellation(iq: ComplexArray, cfg: SimConfig) -> list[list[float]]:
    """What a receiver tuned to the configured channel would see.

    The *known* channel offset is removed (we tuned to it); any extra
    frequency offset is not, so the constellation visibly rotates, which is
    exactly the problem carrier recovery solves.
    """
    x = channel.frequency_shift(iq, -cfg.signal_offset_hz, cfg.sample_rate)
    if cfg.modulation in LINEAR_MODULATIONS:
        y = demod.matched_filter(x, cfg.sps, cfg.beta, 10)
        pts = y[cfg.sps * 12 :: cfg.sps][:512]
    else:
        pts = x[:: max(1, x.size // 512)][:512]
    scale = float(np.sqrt(np.mean(np.abs(pts) ** 2))) or 1.0
    return [[round(float(z.real / scale), 4), round(float(z.imag / scale), 4)] for z in pts]


def build_frame(
    iq: ComplexArray, info: SourceInfo, cfg: SimConfig | None, points: int = 512
) -> dict[str, Any]:
    fs = info.sample_rate
    spec = spectral.spectrum_dbfs(iq[-NFFT * 8 :], fs, nfft=min(NFFT * 8, iq.size))
    p = spectral.psd(iq, fs, nperseg=NFFT)
    m = measure.measure_all(iq, fs).to_dict()
    n_time = min(400, iq.size)
    frame: dict[str, Any] = {
        "provenance": info.provenance.value,
        "validation": info.validation.value,
        "source_id": info.id,
        "sample_rate": fs,
        "center_frequency": info.center_frequency,
        "spectrum": {
            "f_start": float(spec.freqs_hz[0]),
            "f_stop": float(spec.freqs_hz[-1]),
            "db": _decimate_for_display(spec.values_db, points),
            "rbw_hz": spec.rbw_hz,
            "units": "dBFS (tone-calibrated)",
        },
        "psd": {"db_per_hz": _decimate_for_display(p.values_db, points)},
        "time": {
            "i": [round(float(v), 4) for v in iq[:n_time].real],
            "q": [round(float(v), 4) for v in iq[:n_time].imag],
            "dt": 1 / fs,
        },
        "measurements": m,
    }
    if cfg is not None:
        frame["constellation"] = constellation(iq, cfg)
        frame["ground_truth"] = {
            "snr_db": cfg.snr_db,
            "modulation": cfg.modulation.value,
            "signal_offset_hz": cfg.signal_offset_hz + cfg.freq_offset_hz,
        }
    else:
        frame["constellation"] = [
            [round(float(z.real), 4), round(float(z.imag), 4)]
            for z in iq[:: max(1, iq.size // 512)][:512]
        ]
    return frame


def _coerce_param(key: str, value: Any, default: Any) -> Any:
    """Convert one client-supplied parameter to its field's type.

    Raises ``ValueError`` with a readable message for anything that cannot be used, so the
    API can answer 422 (REST) or send an error frame (WebSocket) instead of crashing.
    """
    try:
        if key == "modulation":
            return Modulation(str(value).upper())
        if key == "seed":
            return None if value is None else int(value)
        if isinstance(default, bool):
            if not isinstance(value, bool):
                raise TypeError
            return value
        if isinstance(default, int):
            out_i = int(value)
            if isinstance(value, float) and not np.isfinite(value):
                raise ValueError
            return out_i
        if isinstance(default, float):
            out_f = float(value)
            if not np.isfinite(out_f):
                raise ValueError
            return out_f
        if isinstance(default, str):
            return str(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"invalid value for {key!r}: {value!r}") from None
    return value


def sim_config_from(params: dict[str, Any], base: SimConfig | None = None) -> SimConfig:
    from dataclasses import replace

    base = base or SimConfig()
    valid: dict[str, Any] = {}
    for k, v in params.items():
        if k not in SimConfig.__dataclass_fields__ or k == "extra":
            continue
        valid[k] = _coerce_param(k, v, getattr(base, k))
    cfg = replace(base, **valid)
    # Guard rails: keep the demo responsive and physically sensible.
    cfg.adc_bits = int(np.clip(cfg.adc_bits, 1, 16))
    cfg.sps = int(np.clip(cfg.sps, 2, 64))
    cfg.sample_rate = float(np.clip(cfg.sample_rate, 1e3, 20e6))
    cfg.snr_db = float(np.clip(cfg.snr_db, -30, 80))
    return cfg
