"""Frequency-domain analysis: FFT spectrum, Welch PSD, spectrogram.

Scaling conventions (documented because spectrum plots are meaningless
without them):

* :func:`spectrum_dbfs` is *amplitude-correct for tones*: a complex tone
  ``A exp(j 2 pi f n / fs)`` reads ``20 log10(A)`` dBFS at its bin regardless of
  window or FFT length (the window's coherent gain is divided out). Use it for
  "how strong is that carrier?".
* :func:`psd` is *density-correct for noise*: integrating it over frequency
  returns the mean signal power (Parseval). Use it for SNR, noise floors and
  occupied bandwidth.

All outputs are two-sided and ``fftshift``-ed (DC in the centre) because the
input is complex baseband.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import signal as sps

from openrf.types import ComplexArray, FloatArray

WINDOWS = ("rect", "hann", "hamming", "blackman", "blackmanharris", "flattop")


def get_window(name: str, n: int) -> FloatArray:
    if name == "rect":
        return np.ones(n)
    if name not in WINDOWS:
        raise ValueError(f"unknown window {name!r}; choose from {WINDOWS}")
    return np.asarray(sps.get_window(name, n, fftbins=True), dtype=np.float64)


def enbw_bins(window: FloatArray) -> float:
    """Equivalent noise bandwidth of a window, in FFT bins."""
    return float(window.size * np.sum(window**2) / np.sum(window) ** 2)


@dataclass(slots=True)
class Spectrum:
    freqs_hz: FloatArray
    values_db: FloatArray
    rbw_hz: float
    """Resolution bandwidth (= ENBW of the window) in Hz."""


def spectrum_dbfs(
    iq: ComplexArray, fs: float, nfft: int | None = None, window: str = "blackmanharris"
) -> Spectrum:
    n = iq.size if nfft is None else min(nfft, iq.size)
    x = iq[:n]
    w = get_window(window, n)
    X = np.fft.fftshift(np.fft.fft(x * w)) / np.sum(w)
    mag_db = 20 * np.log10(np.maximum(np.abs(X), 1e-15))
    f = np.fft.fftshift(np.fft.fftfreq(n, d=1 / fs))
    return Spectrum(f, mag_db, enbw_bins(w) * fs / n)


def psd(
    iq: ComplexArray, fs: float, nperseg: int = 1024, window: str = "hann", overlap: float = 0.5
) -> Spectrum:
    """Welch power spectral density in dB/Hz (two-sided, fftshift-ed)."""
    nperseg = min(nperseg, iq.size)
    f, p = sps.welch(
        iq,
        fs=fs,
        window=window,
        nperseg=nperseg,
        noverlap=int(nperseg * overlap),
        return_onesided=False,
        scaling="density",
        detrend=False,
    )
    f = np.fft.fftshift(f)
    p = np.fft.fftshift(p)
    w = get_window(window, nperseg)
    return Spectrum(f, 10 * np.log10(np.maximum(p, 1e-30)), enbw_bins(w) * fs / nperseg)


def psd_linear(
    iq: ComplexArray, fs: float, nperseg: int = 1024, window: str = "hann"
) -> tuple[FloatArray, FloatArray]:
    """Welch PSD in linear power/Hz; convenient for integration."""
    s = psd(iq, fs, nperseg, window)
    return s.freqs_hz, 10 ** (s.values_db / 10)


@dataclass(slots=True)
class Spectrogram:
    freqs_hz: FloatArray
    times_s: FloatArray
    power_db: FloatArray
    """Shape (n_times, n_freqs): one row per time slice, as a waterfall draws it."""


def spectrogram(
    iq: ComplexArray, fs: float, nfft: int = 256, overlap: float = 0.5, window: str = "hann"
) -> Spectrogram:
    f, t, s = sps.spectrogram(
        iq,
        fs=fs,
        window=window,
        nperseg=nfft,
        noverlap=int(nfft * overlap),
        return_onesided=False,
        scaling="density",
        mode="psd",
        detrend=False,
    )
    f = np.fft.fftshift(f)
    s = np.fft.fftshift(s, axes=0)
    return Spectrogram(f, t, (10 * np.log10(np.maximum(s, 1e-30))).T)
