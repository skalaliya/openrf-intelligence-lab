"""Digital filtering, resampling and normalisation."""

from __future__ import annotations

from typing import Literal

import numpy as np
from scipy import signal as sps

from openrf.types import ComplexArray, FloatArray


def design_lowpass(
    cutoff_hz: float, fs: float, numtaps: int = 101, window: str = "hamming"
) -> FloatArray:
    """Linear-phase FIR low-pass via the window method.

    ``cutoff_hz`` is the -6 dB point. Use an odd ``numtaps`` so the group delay
    ``(numtaps - 1) / 2`` is an integer number of samples.
    """
    if not 0 < cutoff_hz < fs / 2:
        raise ValueError("cutoff must be between 0 and fs/2")
    return np.asarray(sps.firwin(numtaps, cutoff_hz, fs=fs, window=window), dtype=np.float64)


def design_bandpass(f_lo: float, f_hi: float, fs: float, numtaps: int = 129) -> ComplexArray:
    """Complex band-pass FIR for asymmetric complex-baseband bands (e.g. channelising
    a signal sitting at +200 kHz). Built by frequency-shifting a real low-pass."""
    centre = (f_lo + f_hi) / 2
    lp = design_lowpass((f_hi - f_lo) / 2, fs, numtaps)
    n = np.arange(numtaps) - (numtaps - 1) / 2
    return np.asarray(lp * np.exp(2j * np.pi * centre * n / fs), dtype=np.complex128)


def apply_fir(iq: ComplexArray, taps: FloatArray | ComplexArray) -> ComplexArray:
    """Filter and compensate the FIR group delay so output aligns with input."""
    y = np.convolve(iq, taps)
    d = (taps.size - 1) // 2
    return np.asarray(y[d : d + iq.size], dtype=np.complex128)


def frequency_response_db(
    taps: FloatArray, fs: float, n: int = 1024
) -> tuple[FloatArray, FloatArray]:
    w, h = sps.freqz(taps, worN=n, fs=fs)
    return np.asarray(w, dtype=np.float64), 20 * np.log10(np.maximum(np.abs(h), 1e-15))


def resample(iq: ComplexArray, up: int, down: int) -> ComplexArray:
    """Rational resampling with an anti-aliasing polyphase filter."""
    return np.asarray(sps.resample_poly(iq, up, down), dtype=np.complex128)


def decimate(iq: ComplexArray, factor: int) -> ComplexArray:
    return resample(iq, 1, factor)


def remove_dc(iq: ComplexArray) -> ComplexArray:
    return np.asarray(iq - np.mean(iq), dtype=np.complex128)


def normalize(iq: ComplexArray, mode: Literal["power", "peak"] = "power") -> ComplexArray:
    """Scale to unit mean power or unit peak magnitude. Silence is returned unchanged."""
    if mode == "power":
        p = float(np.mean(np.abs(iq) ** 2))
        return iq / np.sqrt(p) if p > 0 else iq
    pk = float(np.max(np.abs(iq))) if iq.size else 0.0
    return iq / pk if pk > 0 else iq
