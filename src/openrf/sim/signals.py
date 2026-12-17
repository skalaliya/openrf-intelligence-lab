"""Complex-baseband signal generators.

All generators return unit average power complex baseband, i.e.
``mean(|x[n]|^2) == 1`` (to within finite-length statistics). Absolute levels
are applied later by the channel / ADC models, which keeps the meaning of each
stage clean:

    bits -> symbols -> pulse shaping -> (unit-power baseband) -> channel -> ADC

Linear modulations (BPSK/QPSK/16-QAM) use root-raised-cosine (RRC) pulse
shaping. Because the RRC taps are normalised to unit energy and the symbol
stream is zero-stuffed by ``sps``, the shaped waveform has power ``Es/sps``;
we multiply by ``sqrt(sps)`` to return unit power per sample. Consequently the
energy per symbol is ``Es = sps`` sample-energy units, which is what makes the
``Es/N0 = SNR * sps`` relation in :mod:`openrf.sim.channel` exact.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

import numpy as np

from openrf.types import BitArray, ComplexArray, FloatArray


class Modulation(StrEnum):
    TONE = "TONE"
    BPSK = "BPSK"
    QPSK = "QPSK"
    QAM16 = "QAM16"
    FSK2 = "FSK2"
    OOK = "OOK"
    AM = "AM"
    FM = "FM"
    NOISE = "NOISE"


LINEAR_MODULATIONS = frozenset({Modulation.BPSK, Modulation.QPSK, Modulation.QAM16})

BITS_PER_SYMBOL: dict[Modulation, int] = {
    Modulation.BPSK: 1,
    Modulation.QPSK: 2,
    Modulation.QAM16: 4,
    Modulation.FSK2: 1,
    Modulation.OOK: 1,
}


def _qam16_points() -> ComplexArray:
    # Gray-coded 16-QAM, normalised to unit average energy (E = 10 for +-1,+-3 grid).
    gray = np.array([-3.0, -1.0, 3.0, 1.0])  # index (2 bits, Gray) -> level
    pts = np.array([complex(gray[i >> 2], gray[i & 3]) for i in range(16)])
    return np.asarray(pts / np.sqrt(10.0), dtype=np.complex128)


CONSTELLATIONS: dict[Modulation, ComplexArray] = {
    Modulation.BPSK: np.array([1.0 + 0j, -1.0 + 0j]),
    # Gray-coded QPSK: bit pair (b0,b1) -> ((1-2b0) + j(1-2b1))/sqrt(2)
    Modulation.QPSK: np.array([1 + 1j, 1 - 1j, -1 + 1j, -1 - 1j]) / np.sqrt(2.0),
    Modulation.QAM16: _qam16_points(),
}


def rrc_taps(beta: float, sps: int, span: int) -> FloatArray:
    """Root-raised-cosine filter taps, normalised to unit energy.

    Args:
        beta: roll-off factor (0 < beta <= 1).
        sps: samples per symbol.
        span: filter length in symbols (total taps = span*sps + 1).
    """
    if not 0.0 < beta <= 1.0:
        raise ValueError("beta must be in (0, 1]")
    n = np.arange(-span * sps / 2, span * sps / 2 + 1) / sps  # time in symbols
    h = np.zeros_like(n, dtype=np.float64)
    for i, t in enumerate(n):
        if np.isclose(t, 0.0):
            h[i] = 1.0 + beta * (4.0 / np.pi - 1.0)
        elif np.isclose(abs(t), 1.0 / (4.0 * beta)):
            h[i] = (beta / np.sqrt(2.0)) * (
                (1 + 2 / np.pi) * np.sin(np.pi / (4 * beta))
                + (1 - 2 / np.pi) * np.cos(np.pi / (4 * beta))
            )
        else:
            num = np.sin(np.pi * t * (1 - beta)) + 4 * beta * t * np.cos(np.pi * t * (1 + beta))
            den = np.pi * t * (1 - (4 * beta * t) ** 2)
            h[i] = num / den
    return np.asarray(h / np.sqrt(np.sum(h**2)), dtype=np.float64)


def bits_to_symbols(bits: BitArray, modulation: Modulation) -> ComplexArray:
    """Map a bit stream onto constellation points (Gray coded)."""
    k = BITS_PER_SYMBOL[modulation]
    if bits.size % k:
        raise ValueError(f"bit count {bits.size} not a multiple of {k}")
    groups = bits.reshape(-1, k).astype(np.int64)
    idx = groups @ (1 << np.arange(k - 1, -1, -1))
    return CONSTELLATIONS[modulation][idx]


def pulse_shape(symbols: ComplexArray, sps: int, beta: float, span: int) -> ComplexArray:
    """Zero-stuff then RRC filter. Output length is ``len(symbols)*sps`` and the
    first symbol peak sits at index 0 (filter group delay removed)."""
    up = np.zeros(symbols.size * sps, dtype=np.complex128)
    up[::sps] = symbols
    taps = rrc_taps(beta, sps, span)
    shaped = np.convolve(up, taps)
    delay = (taps.size - 1) // 2
    return np.asarray(shaped[delay : delay + up.size] * np.sqrt(sps), dtype=np.complex128)


@dataclass(slots=True)
class SignalBundle:
    """A generated waveform plus the ground truth needed to evaluate it."""

    iq: ComplexArray
    sample_rate: float
    modulation: Modulation
    sps: int = 1
    bits: BitArray = field(default_factory=lambda: np.zeros(0, dtype=np.uint8))
    symbols: ComplexArray = field(default_factory=lambda: np.zeros(0, dtype=np.complex128))
    beta: float = 0.35
    span: int = 10

    @property
    def symbol_rate(self) -> float:
        return self.sample_rate / self.sps


def generate(
    modulation: Modulation | str,
    n_samples: int,
    sample_rate: float,
    *,
    sps: int = 8,
    beta: float = 0.35,
    span: int = 10,
    tone_hz: float = 0.0,
    rng: np.random.Generator | None = None,
    bits: BitArray | None = None,
) -> SignalBundle:
    """Generate ``n_samples`` of unit-power complex baseband.

    ``tone_hz`` sets the tone frequency for TONE and the message frequency
    scale for AM/FM. Carrier (frequency) offsets are a *channel* effect and are
    applied in :func:`openrf.sim.channel.apply_channel`, not here.
    """
    mod = Modulation(modulation)
    rng = rng if rng is not None else np.random.default_rng()
    n = np.arange(n_samples)
    fs = float(sample_rate)

    if mod is Modulation.TONE:
        iq = np.exp(2j * np.pi * tone_hz * n / fs)
        return SignalBundle(iq, fs, mod, sps=1)

    if mod is Modulation.NOISE:
        iq = (rng.standard_normal(n_samples) + 1j * rng.standard_normal(n_samples)) / np.sqrt(2)
        return SignalBundle(iq, fs, mod, sps=1)

    if mod in LINEAR_MODULATIONS:
        k = BITS_PER_SYMBOL[mod]
        n_sym = int(np.ceil(n_samples / sps))
        if bits is None:
            bits = rng.integers(0, 2, size=n_sym * k, dtype=np.uint8)
        syms = bits_to_symbols(bits, mod)
        iq = pulse_shape(syms, sps, beta, span)[:n_samples]
        return SignalBundle(iq, fs, mod, sps, bits, syms, beta, span)

    if mod is Modulation.FSK2:
        # Continuous-phase binary FSK, modulation index h = 1 -> tones at +-Rs/2.
        n_sym = int(np.ceil(n_samples / sps))
        if bits is None:
            bits = rng.integers(0, 2, size=n_sym, dtype=np.uint8)
        rs = fs / sps
        freq = np.repeat((2.0 * bits.astype(np.float64) - 1.0) * rs / 2.0, sps)[:n_samples]
        phase = 2 * np.pi * np.cumsum(freq) / fs
        iq = np.exp(1j * phase)
        return SignalBundle(iq, fs, mod, sps, bits.astype(np.uint8))

    if mod is Modulation.OOK:
        n_sym = int(np.ceil(n_samples / sps))
        if bits is None:
            bits = rng.integers(0, 2, size=n_sym, dtype=np.uint8)
        amp = np.repeat(bits.astype(np.float64), sps)[:n_samples]
        on_fraction = max(float(np.mean(amp)), 1e-12)
        iq = amp.astype(np.complex128) / np.sqrt(on_fraction)
        return SignalBundle(iq, fs, mod, sps, bits.astype(np.uint8))

    # Analogue modulations driven by a two-tone message (sounds less artificial
    # than a single tone, and gives a richer spectrum).
    fm1 = tone_hz if tone_hz > 0 else fs / 211.0
    fm2 = fm1 * 1.618
    msg = 0.6 * np.cos(2 * np.pi * fm1 * n / fs) + 0.4 * np.sin(2 * np.pi * fm2 * n / fs)

    if mod is Modulation.AM:
        m = 0.7  # modulation depth, |msg| <= 1 so no over-modulation
        env = 1.0 + m * msg
        iq = env.astype(np.complex128)
    elif mod is Modulation.FM:
        deviation = 5.0 * fm1  # Carson BW ~ 2(dev + fm2)
        phase = 2 * np.pi * deviation * np.cumsum(msg) / fs
        iq = np.exp(1j * phase)
    else:  # pragma: no cover - exhaustive enum
        raise ValueError(f"unsupported modulation {mod}")

    iq = iq / np.sqrt(np.mean(np.abs(iq) ** 2))
    return SignalBundle(np.asarray(iq, dtype=np.complex128), fs, mod, sps=1)
