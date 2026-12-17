"""Receivers for the simulator's own generic waveforms.

These demodulators exist to *validate the simulation* (BER vs theory) and to
show each receiver stage in the lab UI: matched filtering, carrier-offset
estimation, phase recovery, symbol decisions. They only understand the
waveforms produced by :mod:`openrf.sim.signals`; they are not decoders for any
third-party or proprietary protocol.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from openrf.dsp.filters import apply_fir
from openrf.sim.signals import BITS_PER_SYMBOL, CONSTELLATIONS, Modulation, rrc_taps
from openrf.types import BitArray, ComplexArray


def matched_filter(iq: ComplexArray, sps: int, beta: float, span: int) -> ComplexArray:
    """RRC matched filter; with the RRC transmit filter the cascade is raised-
    cosine, giving zero inter-symbol interference at the symbol instants."""
    taps = rrc_taps(beta, sps, span)
    return np.asarray(apply_fir(iq, taps) / np.sqrt(sps), dtype=np.complex128)


def estimate_cfo_power_law(symbols: ComplexArray, order: int, symbol_rate: float) -> float:
    """Blind carrier-frequency-offset estimate for M-PSK.

    Raising M-PSK symbols to the M-th power strips the modulation, leaving a
    tone at M * CFO. The FFT peak of that tone (with parabolic refinement)
    gives CFO. Unambiguous range: |CFO| < Rs / (2 M).
    """
    z = symbols**order
    nfft = 1 << int(np.ceil(np.log2(max(z.size, 16) * 8)))
    Z = np.abs(np.fft.fft(z, nfft))
    k = int(np.argmax(Z))
    a, b, c = Z[(k - 1) % nfft], Z[k], Z[(k + 1) % nfft]
    den = a - 2 * b + c
    delta = 0.5 * (a - c) / den if den != 0 else 0.0
    f = (k + delta) / nfft
    if f >= 0.5:
        f -= 1.0
    return float(f * symbol_rate / order)


def decide(symbols: ComplexArray, modulation: Modulation) -> tuple[ComplexArray, BitArray]:
    """Minimum-distance decisions -> (ideal points, bits)."""
    const = CONSTELLATIONS[modulation]
    idx = np.argmin(np.abs(symbols[:, None] - const[None, :]), axis=1)
    k = BITS_PER_SYMBOL[modulation]
    bits = ((idx[:, None] >> np.arange(k - 1, -1, -1)) & 1).astype(np.uint8).ravel()
    return const[idx], bits


@dataclass(slots=True)
class LinearDemodResult:
    symbols: ComplexArray
    """Symbol-spaced samples after matched filter, CFO and phase correction."""
    bits: BitArray
    cfo_hz: float
    phase_rad: float


def demod_linear(
    iq: ComplexArray,
    modulation: Modulation,
    sps: int,
    fs: float,
    *,
    beta: float = 0.35,
    span: int = 10,
    pilot_symbols: ComplexArray | None = None,
    pilot_offset: int = 0,
    estimate_cfo: bool = True,
) -> LinearDemodResult:
    """Coherent demodulation with known symbol timing.

    Timing recovery is assumed solved (symbol instants at ``k * sps``); the
    lab focuses on the carrier: CFO by the M-th power law then a data-aided
    phase estimate from ``pilot_symbols`` (or decision-directed if absent).
    """
    y = matched_filter(iq, sps, beta, span)
    sym = y[::sps]
    cfo = 0.0
    if estimate_cfo:
        # 16-QAM's 4th moment is also non-zero, so the 4th-power law applies
        # (with more self-noise than for QPSK).
        order = 2 if modulation is Modulation.BPSK else 4
        cfo = estimate_cfo_power_law(sym, order, fs / sps)
        n = np.arange(sym.size)
        sym = sym * np.exp(-2j * np.pi * cfo * n / (fs / sps))
    if pilot_symbols is not None and pilot_symbols.size:
        # Data-aided one-tap equaliser: least-squares complex gain from pilots
        # corrects carrier phase *and* amplitude (an AGC), which QAM needs.
        m = pilot_symbols.size
        seg = sym[pilot_offset : pilot_offset + m]
        g = np.sum(seg * np.conj(pilot_symbols)) / np.sum(np.abs(pilot_symbols) ** 2)
        phase = float(np.angle(g))
        sym = sym / g if abs(g) > 0 else sym
    else:
        ref, _ = decide(sym, modulation)
        phase = float(np.angle(np.sum(sym * np.conj(ref))))
        sym = sym * np.exp(-1j * phase)
        if modulation is Modulation.QAM16:
            sym = sym / np.sqrt(np.mean(np.abs(sym) ** 2))
    _, bits = decide(sym, modulation)
    return LinearDemodResult(np.asarray(sym, dtype=np.complex128), bits, cfo, phase)


def demod_fsk2(iq: ComplexArray, sps: int, fs: float) -> BitArray:
    """Non-coherent orthogonal 2-FSK: correlate each symbol against both tones
    (+-Rs/2) and pick the larger energy. Robust to unknown carrier phase."""
    rs = fs / sps
    n_sym = iq.size // sps
    seg = iq[: n_sym * sps].reshape(n_sym, sps)
    t = np.arange(sps) / fs
    z1 = np.abs(seg @ np.exp(-1j * 2 * np.pi * (+rs / 2) * t))
    z0 = np.abs(seg @ np.exp(-1j * 2 * np.pi * (-rs / 2) * t))
    return (z1 > z0).astype(np.uint8)
