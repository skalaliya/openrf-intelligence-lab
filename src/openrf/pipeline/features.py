"""Stages 6-8: cleaning and per-window feature extraction.

Features are chosen because each one has a physical interpretation; the ML
report can then explain *why* a model works, not only that it does.

Amplitude statistics
    ``amp_std``      std of |x| / mean |x|: ~0 for constant-envelope (PSK/FSK/FM)
    ``amp_kurtosis`` kurtosis of |x|: separates on/off keying and AM
    ``papr_db``      peak-to-average power ratio

Higher-order statistics (normalised by C21 = E|x|^2)
    ``c42``  |C42|/C21^2 (phase- and frequency-offset invariant). Noise-free
             theory: BPSK 2, QPSK 1, 16-QAM 0.68, constant envelope 1.
    ``c20``, ``c40``  *CFO-invariant* power-law line strengths:
             max_k |FFT(x^2)[k]| / N / C21 and max_k |FFT(x^4)[k]| / N / C21^2.
             Squaring removes BPSK modulation and the 4th power removes QPSK,
             leaving a spectral line at 2*CFO / 4*CFO. Taking the line's peak
             magnitude instead of the mean of x^2, x^4 makes the feature
             independent of carrier offset.

             Lesson recorded in EXP-001: my first version used plain sample
             moments mean(x^2), mean(x^4). With carrier offsets up to
             +-150 kHz those average to ~0 for every modulation, which quietly
             destroyed the most informative features.

Spectral
    ``spectral_flatness`` geometric/arithmetic mean of the PSD (1 = white)
    ``occupied_bw_frac`` 99% occupied bandwidth / fs
    ``peak_to_median_db`` strongest PSD bin over median (narrowband energy)
    ``spectral_peaks`` number of distinct PSD peaks above median + 15 dB

Instantaneous frequency
    ``inst_freq_std`` std of the derivative of the unwrapped phase (normalised)

SNR estimators
    ``snr_psd_db`` and ``snr_m2m4_db`` (see :mod:`openrf.dsp.measure`).
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from openrf.dsp import filters, measure, spectral
from openrf.types import ComplexArray

FEATURE_COLUMNS: tuple[str, ...] = (
    "power_db",
    "papr_db",
    "amp_std",
    "amp_kurtosis",
    "c20",
    "c40",
    "c42",
    "spectral_flatness",
    "occupied_bw_frac",
    "peak_to_median_db",
    "spectral_peaks",
    "inst_freq_std",
    "snr_psd_db",
    "snr_m2m4_db",
)


DEGENERATE_POWER_RATIO = float(np.finfo(np.float32).eps) ** 2
"""Below this AC-to-total power ratio (about -138 dB) the signal varies by less than
one float32 step around its DC level, so what is left after DC removal is rounding."""


def clean(iq: ComplexArray) -> tuple[ComplexArray, dict[str, Any]]:
    """Replace non-finite samples, remove DC, normalise to unit power.

    Returns the cleaned signal and a dict describing what was changed (data
    lineage: every modification is recorded, none is silent).

    A signal with no power left once DC is removed (empty, silent, constant,
    or varying by less than float32 can resolve) has nothing to normalise: it
    is returned as all zeros and flagged ``degenerate`` instead of having its
    rounding error scaled up to unit power. See ``docs/data-quality.md``.
    """
    bad = ~(np.isfinite(iq.real) & np.isfinite(iq.imag))
    x = np.asarray(iq, dtype=np.complex128).copy()
    x[bad] = 0
    if x.size == 0:
        return x, {
            "replaced_non_finite": 0,
            "removed_dc_re": 0.0,
            "removed_dc_im": 0.0,
            "input_power_db": -300.0,
            "degenerate": True,
        }
    dc = complex(np.mean(x))
    total = float(np.mean(np.abs(x) ** 2))
    x = filters.remove_dc(x)
    p = float(np.mean(np.abs(x) ** 2))
    degenerate = p <= total * DEGENERATE_POWER_RATIO
    x = np.zeros_like(x) if degenerate else filters.normalize(x)
    return x, {
        "replaced_non_finite": int(bad.sum()),
        "removed_dc_re": dc.real,
        "removed_dc_im": dc.imag,
        "input_power_db": 10 * np.log10(max(p, 1e-30)),
        "degenerate": degenerate,
    }


def window_features(x: ComplexArray, fs: float, raw_power_db: float = 0.0) -> dict[str, float]:
    a = np.abs(x)
    mean_a = float(np.mean(a)) or 1e-12
    c21 = float(np.mean(a**2)) or 1e-12
    n = x.size
    line2 = float(np.max(np.abs(np.fft.fft(x**2)))) / n
    line4 = float(np.max(np.abs(np.fft.fft(x**4)))) / n
    m20 = np.mean(x**2)
    c42 = np.mean(a**4) - abs(m20) ** 2 - 2 * c21**2

    f, p = spectral.psd_linear(x, fs, nperseg=256)
    p = np.maximum(p, 1e-30)
    flat = float(np.exp(np.mean(np.log(p))) / np.mean(p))
    med = float(np.median(p))
    pk = float(np.max(p))
    above = p > med * 10**1.5
    peaks = int(np.count_nonzero(np.diff(above.astype(np.int8)) == 1) + (1 if above[0] else 0))
    c = np.cumsum(p)
    c /= c[-1]
    obw = float(np.interp(0.995, c, f) - np.interp(0.005, c, f)) / fs

    inst_f = np.diff(np.unwrap(np.angle(x))) / np.pi  # in units of fs/2

    return {
        "power_db": raw_power_db,
        "papr_db": measure.papr_db(x),
        "amp_std": float(np.std(a) / mean_a),
        "amp_kurtosis": float(stats.kurtosis(a, fisher=False)),
        "c20": line2 / c21,
        "c40": line4 / c21**2,
        "c42": float(abs(c42) / c21**2),
        "spectral_flatness": flat,
        "occupied_bw_frac": obw,
        "peak_to_median_db": float(10 * np.log10(pk / med)),
        "spectral_peaks": float(peaks),
        "inst_freq_std": float(np.std(inst_f)),
        "snr_psd_db": float(
            np.nan_to_num(measure.estimate_snr_psd(x, fs, nperseg=256).snr_db, nan=0.0)
        ),
        "snr_m2m4_db": measure.estimate_snr_m2m4(x),
    }


def shift_gain(features: pd.DataFrame, gain_db: float) -> pd.DataFrame:
    """Feature windows as a receiver ``gain_db`` louder would have produced them.

    :func:`extract` computes every feature except ``power_db`` from the
    unit-power-normalised signal, so a digital gain change of G dB adds G to
    ``power_db`` and leaves the other 13 columns unchanged
    (``tests/test_analysis.py`` checks this against re-extracted I/Q). An
    *analog* gain change would also move the ADC quantisation floor; that is
    not modelled here. Returns a copy.
    """
    out = features.copy()
    out["power_db"] = out["power_db"] + gain_db
    return out


def n_windows(n_samples: int, window: int = 4096, hop: int = 2048) -> int:
    """How many windows ``extract`` visits in a recording of ``n_samples``."""
    return len(range(0, n_samples - window + 1, hop))


def _has_signal(w: ComplexArray) -> bool:
    """False for a window with no power besides its own DC (the rule ``clean`` applies)."""
    total = float(np.mean(np.abs(w) ** 2))
    ac = float(np.mean(np.abs(w - np.mean(w)) ** 2))
    return ac > total * DEGENERATE_POWER_RATIO


def extract(
    iq: ComplexArray, fs: float, window: int = 4096, hop: int = 2048
) -> list[dict[str, float]]:
    """Slide a window over the recording. ``hop < window`` means windows
    *overlap* - deliberately, to make the leakage experiment honest."""
    rows = []
    x, _ = clean(iq)
    for i, start in enumerate(range(0, x.size - window + 1, hop)):
        w = x[start : start + window]
        if not _has_signal(w):
            continue  # dead air: nothing to measure; run_pipeline counts it as dropped
        raw = iq[start : start + window]
        ok = np.isfinite(raw.real) & np.isfinite(raw.imag)
        raw_mean = float(np.mean(np.abs(raw[ok]) ** 2)) if ok.any() else 0.0
        raw_p = 10 * np.log10(max(raw_mean, 1e-30))
        feats = window_features(w, fs, raw_p)
        feats["window_index"] = float(i)
        feats["start_sample"] = float(start)
        rows.append(feats)
    return rows
