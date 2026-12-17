"""DSP validated against signals with known closed-form properties."""

from __future__ import annotations

import numpy as np
import pytest

from openrf.dsp import filters, measure, spectral
from openrf.sim import channel
from openrf.sim.signals import Modulation, generate

FS = 1.0e6


def tone(f: float, n: int = 8192, amp: float = 1.0) -> np.ndarray:
    return amp * np.exp(2j * np.pi * f * np.arange(n) / FS)


def test_parseval_fft() -> None:
    rng = np.random.default_rng(0)
    x = rng.standard_normal(4096) + 1j * rng.standard_normal(4096)
    X = np.fft.fft(x)
    assert np.sum(np.abs(x) ** 2) == pytest.approx(np.sum(np.abs(X) ** 2) / x.size, rel=1e-12)


def test_welch_psd_integrates_to_power() -> None:
    rng = np.random.default_rng(1)
    x = (rng.standard_normal(200_000) + 1j * rng.standard_normal(200_000)) * np.sqrt(0.5 * 3.0)
    f, p = spectral.psd_linear(x, FS, nperseg=1024)
    assert np.sum(p) * (f[1] - f[0]) == pytest.approx(3.0, rel=0.03)


@pytest.mark.parametrize("window", ["rect", "hann", "blackmanharris", "flattop"])
def test_spectrum_tone_amplitude_is_window_independent(window: str) -> None:
    f0 = 125e3  # exactly on a bin for n=8192 at 1 MS/s? 125e3*8192/1e6 = 1024 -> yes
    s = spectral.spectrum_dbfs(tone(f0, amp=0.5), FS, window=window)
    k = int(np.argmax(s.values_db))
    assert s.freqs_hz[k] == pytest.approx(f0)
    assert s.values_db[k] == pytest.approx(20 * np.log10(0.5), abs=0.01)


@pytest.mark.parametrize("f0", [-333_333.3, -12_345.6, 0.0, 1_234.5, 98_765.4, 401_000.7])
def test_frequency_estimate_sub_bin_accuracy(f0: float) -> None:
    n = 4096
    est = measure.estimate_frequency(tone(f0, n), FS)
    bin_hz = FS / n
    assert abs(est - f0) < bin_hz / 50


def test_frequency_estimate_in_noise() -> None:
    rng = np.random.default_rng(2)
    x, _ = channel.awgn(tone(77_777.0, 4096), 10.0, rng)
    assert abs(measure.estimate_frequency(x, FS) - 77_777.0) < FS / 4096 / 5


def test_power_and_papr() -> None:
    x = tone(10e3, amp=0.1)
    assert measure.power_dbfs(x) == pytest.approx(-20.0, abs=1e-9)
    assert measure.papr_db(x) == pytest.approx(0.0, abs=1e-9)
    # A real cosine has a PAPR of 3.01 dB.
    c = np.cos(2 * np.pi * 10e3 * np.arange(8000) / FS).astype(np.complex128)
    assert measure.papr_db(c) == pytest.approx(3.0103, abs=0.01)


@pytest.mark.parametrize("snr", [0.0, 10.0, 20.0])
def test_awgn_achieves_configured_snr(snr: float) -> None:
    rng = np.random.default_rng(3)
    x = tone(50e3, 200_000)
    y, noise_p = channel.awgn(x, snr, rng)
    measured = 10 * np.log10(1.0 / np.mean(np.abs(y - x) ** 2))
    assert measured == pytest.approx(snr, abs=0.05)
    assert noise_p == pytest.approx(10 ** (-snr / 10))


@pytest.mark.parametrize("snr", [5.0, 10.0, 20.0])
def test_psd_snr_estimator_recovers_configured_snr(snr: float) -> None:
    rng = np.random.default_rng(4)
    sig = generate(Modulation.QPSK, 65_536, FS, sps=8, rng=rng)
    y = channel.apply_channel(sig.iq, FS, channel.ChannelConfig(snr_db=snr, freq_offset_hz=150e3), rng,
                              signal_power=1.0)
    est = measure.estimate_snr_psd(y, FS)
    assert est.snr_db == pytest.approx(snr, abs=1.0)


@pytest.mark.parametrize("snr", [5.0, 15.0])
def test_m2m4_estimator_on_constant_modulus(snr: float) -> None:
    rng = np.random.default_rng(5)
    sig = generate(Modulation.FSK2, 100_000, FS, sps=8, rng=rng)
    y, _ = channel.awgn(sig.iq, snr, rng)
    assert measure.estimate_snr_m2m4(y) == pytest.approx(snr, abs=0.5)


def test_occupied_bandwidth_of_rrc_qpsk() -> None:
    rng = np.random.default_rng(6)
    sps, beta = 8, 0.35
    sig = generate(Modulation.QPSK, 2**17, FS, sps=sps, beta=beta, rng=rng)
    bw, _, _ = measure.occupied_bandwidth(sig.iq, FS)
    # Nominal RRC bandwidth is Rs (1 + beta); 99% power lies just inside it.
    nominal = FS / sps * (1 + beta)
    assert 0.85 * nominal < bw < 1.02 * nominal


def test_lowpass_filter_attenuates_out_of_band_tone() -> None:
    taps = filters.design_lowpass(100e3, FS, numtaps=129)
    x = tone(20e3) + tone(300e3)
    y = filters.apply_fir(x, taps)
    s = spectral.spectrum_dbfs(y[200:-200], FS)
    k_in = np.argmin(np.abs(s.freqs_hz - 20e3))
    k_out = np.argmin(np.abs(s.freqs_hz - 300e3))
    assert s.values_db[k_in] > -0.5
    assert s.values_db[k_out] < -50


def test_resample_preserves_tone_frequency() -> None:
    x = tone(30e3, 16_384)
    y = filters.resample(x, 1, 4)  # 1 MS/s -> 250 kS/s
    assert measure.estimate_frequency(y, FS / 4) == pytest.approx(30e3, abs=5.0)


def test_normalize_and_dc_removal() -> None:
    x = tone(1e3) * 3 + (0.5 + 0.2j)
    y = filters.normalize(filters.remove_dc(x))
    assert abs(np.mean(y)) < 1e-3
    assert np.mean(np.abs(y) ** 2) == pytest.approx(1.0)


def test_spectrogram_shape_and_tone_track() -> None:
    sg = spectral.spectrogram(tone(200e3, 16_384), FS, nfft=256)
    assert sg.power_db.shape == (sg.times_s.size, sg.freqs_hz.size)
    peak_f = sg.freqs_hz[np.argmax(sg.power_db, axis=1)]
    assert np.all(np.abs(peak_f - 200e3) <= FS / 256)
