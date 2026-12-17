"""Analogue-to-digital converter model.

An ADC samples a continuous voltage at discrete instants (sampling) and maps
each sample to one of ``2**bits`` integer codes (quantisation). In a complex
(I/Q) receiver there are two matched ADCs, one per branch.

Model: uniform mid-tread quantiser with full-scale range ``[-FS, +FS)``.
Values beyond full-scale clip, exactly like a real converter's over-range.

The well-known ideal SQNR for a full-scale *real* sine wave is
``6.02 * bits + 1.76 dB``; :func:`ideal_sqnr_db` returns it and the test-suite
checks the model against it.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from openrf.types import ComplexArray, FloatArray, IntArray


@dataclass(slots=True)
class QuantizeResult:
    iq: ComplexArray
    """Reconstructed (de-quantised) values in volts relative to full-scale."""
    codes_i: IntArray
    codes_q: IntArray
    clip_fraction: float
    lsb: float


def _quantize_real(x: FloatArray, bits: int, full_scale: float) -> tuple[FloatArray, IntArray, int]:
    levels = 2**bits
    lsb = 2.0 * full_scale / levels
    code = np.round(x / lsb).astype(np.int64)
    lo, hi = -(levels // 2), levels // 2 - 1
    clipped = int(np.count_nonzero((code < lo) | (code > hi)))
    code = np.clip(code, lo, hi)
    return code * lsb, code, clipped


def quantize(iq: ComplexArray, bits: int, full_scale: float = 1.0) -> QuantizeResult:
    """Quantise I and Q independently with a ``bits``-bit converter."""
    if not 1 <= bits <= 24:
        raise ValueError("bits must be in [1, 24]")
    i, ci, clip_i = _quantize_real(iq.real.astype(np.float64), bits, full_scale)
    q, cq, clip_q = _quantize_real(iq.imag.astype(np.float64), bits, full_scale)
    clip_fraction = (clip_i + clip_q) / max(2 * iq.size, 1)
    lsb = 2.0 * full_scale / 2**bits
    return QuantizeResult(np.asarray(i + 1j * q, dtype=np.complex128), ci, cq, clip_fraction, lsb)


def ideal_sqnr_db(bits: int) -> float:
    """Ideal SQNR of a full-scale sine wave: 6.02 N + 1.76 dB."""
    return 6.02 * bits + 1.76


def dynamic_range_db(bits: int) -> float:
    """Ratio of full-scale to one LSB in dB (20 log10(2**bits) ~= 6.02 N)."""
    return float(20 * np.log10(2**bits))


def processing_gain_db(fs: float, bandwidth_hz: float) -> float:
    """SNR improvement from filtering quantisation noise (assumed white over fs/2
    for a real ADC) down to the signal bandwidth: 10 log10(fs / (2 B))."""
    return float(10 * np.log10(fs / (2 * bandwidth_hz)))


def alias_frequency(f_in: float, fs: float) -> float:
    """Apparent frequency (in [0, fs/2]) of a real tone at ``f_in`` sampled at ``fs``.

    This is the folding rule behind aliasing: frequencies above Nyquist fold
    back into the first Nyquist zone.
    """
    f = f_in % fs
    return float(fs - f if f > fs / 2 else f)


def nyquist_zone(f_in: float, fs: float) -> int:
    """1-based Nyquist zone of ``f_in`` (zone 1 is 0..fs/2). Used for direct /
    band-pass (under-)sampling receiver planning."""
    return int(np.floor(f_in / (fs / 2))) + 1
