"""Signal measurements.

Each estimator states what it assumes; an estimator used outside its
assumptions gives a confident wrong answer, which is the most dangerous kind.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from openrf.dsp.spectral import psd_linear
from openrf.types import ComplexArray


def mean_power(iq: ComplexArray) -> float:
    return float(np.mean(np.abs(iq) ** 2))


def power_dbfs(iq: ComplexArray) -> float:
    """Mean power relative to a full-scale complex tone (|x| = 1 -> 0 dBFS)."""
    return float(10 * np.log10(max(mean_power(iq), 1e-30)))


def papr_db(iq: ComplexArray) -> float:
    """Peak-to-average power ratio. 0 dB for constant-envelope signals."""
    p = mean_power(iq)
    return float(10 * np.log10(np.max(np.abs(iq) ** 2) / p)) if p > 0 else 0.0


def dc_offset(iq: ComplexArray) -> complex:
    return complex(np.mean(iq))


def amplitude_phase(iq: ComplexArray) -> tuple[np.ndarray, np.ndarray]:
    """Instantaneous amplitude |x[n]| and unwrapped phase angle(x[n])."""
    return np.abs(iq), np.unwrap(np.angle(iq))


def estimate_frequency(iq: ComplexArray, fs: float) -> float:
    """Dominant-tone frequency via FFT peak + Candan's bias-corrected interpolator.

    Assumes one dominant complex tone. Accuracy is a small fraction of a bin
    (fs/N) at moderate SNR, far better than the raw peak bin.
    """
    n = iq.size
    X = np.fft.fft(iq)
    k = int(np.argmax(np.abs(X)))
    xm1, x0, xp1 = X[(k - 1) % n], X[k], X[(k + 1) % n]
    denom = 2 * x0 - xm1 - xp1
    delta = float(np.real((xm1 - xp1) / denom)) if abs(denom) > 0 else 0.0
    delta *= np.tan(np.pi / n) / (np.pi / n)  # Candan (2013) bias correction
    f = (k + delta) * fs / n
    if f >= fs / 2:
        f -= fs
    return float(f)


def occupied_bandwidth(
    iq: ComplexArray, fs: float, fraction: float = 0.99, nperseg: int = 1024
) -> tuple[float, float, float]:
    """Bandwidth containing ``fraction`` of total power (ITU-R SM.328 style).

    Returns ``(bandwidth_hz, f_low, f_high)``. Note that wideband noise counts
    as power too: at low SNR the result tends toward ``fraction * fs``.
    """
    f, p = psd_linear(iq, fs, nperseg)
    c = np.cumsum(p)
    c /= c[-1]
    tail = (1 - fraction) / 2
    lo = float(np.interp(tail, c, f))
    hi = float(np.interp(1 - tail, c, f))
    return hi - lo, lo, hi


@dataclass(slots=True)
class SnrEstimate:
    snr_db: float
    signal_power: float
    noise_power: float
    band_low_hz: float
    band_high_hz: float


def estimate_snr_psd(
    iq: ComplexArray,
    fs: float,
    band: tuple[float, float] | None = None,
    nperseg: int = 1024,
    threshold_db: float = 6.0,
) -> SnrEstimate:
    """In-band / out-of-band SNR estimator.

    Assumes white noise across the band and a signal that occupies a minority
    of the sampled bandwidth. If ``band`` is not given it is detected as the
    contiguous region around the PSD peak that exceeds the median PSD by
    ``threshold_db`` (median is a robust noise-floor estimate when < 50% of
    bins hold signal). Noise density is then the mean PSD *outside* the band,
    which is unbiased, and signal power = total - noise.
    """
    f, p = psd_linear(iq, fs, nperseg)
    df = f[1] - f[0]
    if band is None:
        kernel = np.ones(5) / 5
        ps = np.convolve(p, kernel, mode="same")
        thr = np.median(p) * 10 ** (threshold_db / 10)
        k = int(np.argmax(ps))
        lo_i = k
        while lo_i > 0 and ps[lo_i - 1] > thr:
            lo_i -= 1
        hi_i = k
        while hi_i < p.size - 1 and ps[hi_i + 1] > thr:
            hi_i += 1
        band = (float(f[lo_i]), float(f[hi_i]))
    in_band = (f >= band[0]) & (f <= band[1])
    out = ~in_band
    if out.sum() < 8:
        # Signal fills the band: the PSD method cannot see the noise floor.
        return SnrEstimate(float("nan"), float("nan"), float("nan"), band[0], band[1])
    n0 = float(np.mean(p[out]))
    total = float(np.sum(p) * df)
    noise_total = n0 * fs
    sig = max(total - noise_total, 1e-30)
    return SnrEstimate(
        float(10 * np.log10(sig / max(noise_total, 1e-30))), sig, noise_total, band[0], band[1]
    )


def estimate_snr_m2m4(iq: ComplexArray) -> float:
    """Blind moment-based (M2M4) SNR estimator for constant-modulus signals.

    SNR = sqrt(2 M2^2 - M4) / (M2 - sqrt(2 M2^2 - M4)) for complex signals.
    Exact in expectation for PSK/FSK in AWGN; biased for amplitude-modulated
    signals (QAM, AM, OOK) because their kurtosis differs from 1. It is the
    classical baseline we compare learned SNR estimators against.
    """
    a2 = np.abs(iq) ** 2
    m2 = float(np.mean(a2))
    m4 = float(np.mean(a2**2))
    s = 2 * m2**2 - m4
    if s <= 0:
        return -20.0
    s_hat = np.sqrt(s)
    n_hat = m2 - s_hat
    if n_hat <= 0:
        return 60.0
    return float(10 * np.log10(s_hat / n_hat))


def evm_percent(rx_symbols: ComplexArray, ref_symbols: ComplexArray) -> float:
    """RMS error-vector magnitude relative to RMS reference power, in percent."""
    err = rx_symbols - ref_symbols
    return float(100 * np.sqrt(np.mean(np.abs(err) ** 2) / np.mean(np.abs(ref_symbols) ** 2)))


@dataclass(slots=True)
class Measurements:
    power_dbfs: float
    papr_db: float
    dc_offset_dbfs: float
    peak_freq_hz: float
    occupied_bw_hz: float
    snr_db: float
    snr_m2m4_db: float

    def to_dict(self) -> dict[str, float]:
        return {k: (None if not np.isfinite(v) else round(v, 4)) for k, v in asdict(self).items()}  # type: ignore[misc]


def measure_all(iq: ComplexArray, fs: float) -> Measurements:
    dc = abs(dc_offset(iq))
    bw, _, _ = occupied_bandwidth(iq, fs)
    return Measurements(
        power_dbfs=power_dbfs(iq),
        papr_db=papr_db(iq),
        dc_offset_dbfs=float(20 * np.log10(max(dc, 1e-15))),
        peak_freq_hz=estimate_frequency(iq, fs),
        occupied_bw_hz=bw,
        snr_db=estimate_snr_psd(iq, fs).snr_db,
        snr_m2m4_db=estimate_snr_m2m4(iq),
    )
