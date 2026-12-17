"""Simulation models validated against theory."""

from __future__ import annotations

import numpy as np
import pytest

from openrf.dsp import demod
from openrf.sim import adc, channel, propagation
from openrf.sim.signals import BITS_PER_SYMBOL, Modulation, generate, rrc_taps

FS = 1.0e6


def assert_ber_consistent(ber: float, theory: float, n_bits: int, z: float = 4.0) -> None:
    """Bit errors are ~Binomial(n, p): accept if within z standard deviations."""
    expected = theory * n_bits
    sigma = np.sqrt(n_bits * theory * (1 - theory))
    assert abs(ber * n_bits - expected) < z * sigma + 1, (ber, theory, n_bits)


@pytest.mark.parametrize("mod", list(Modulation))
def test_generators_return_unit_power(mod: Modulation) -> None:
    sig = generate(mod, 65_536, FS, rng=np.random.default_rng(0), tone_hz=1e3)
    assert np.mean(np.abs(sig.iq) ** 2) == pytest.approx(1.0, rel=0.05)
    assert sig.iq.size == 65_536


def test_rrc_cascade_is_nyquist() -> None:
    sps = 8
    h = rrc_taps(0.35, sps, 12)
    rc = np.convolve(h, h)
    c = rc.size // 2
    assert rc[c] == pytest.approx(1.0, rel=1e-6)
    # zero ISI at other symbol instants (finite span -> small residual)
    isi = rc[c + sps :: sps][:5]
    assert np.max(np.abs(isi)) < 5e-3


@pytest.mark.parametrize("bits", [6, 8, 10, 12, 14])
def test_quantisation_sqnr_matches_6_02n_plus_1_76(bits: int) -> None:
    n = 2**16
    # Real full-scale sine at a frequency incommensurate with fs.
    x = np.sin(2 * np.pi * 0.0123456 * np.arange(n)) * (1 - 2**-bits)
    q = adc.quantize(x.astype(np.complex128), bits)
    err = q.iq.real - x
    sqnr = 10 * np.log10(np.mean(x**2) / np.mean(err**2))
    assert sqnr == pytest.approx(adc.ideal_sqnr_db(bits), abs=0.5)


def test_adc_clipping_reported() -> None:
    q = adc.quantize(np.array([2.0 + 0j, 0.1 + 0j]), 8)
    assert q.clip_fraction == pytest.approx(0.25)


@pytest.mark.parametrize(
    ("f_in", "fs", "alias"),
    [(30e6, 100e6, 30e6), (70e6, 100e6, 30e6), (130e6, 100e6, 30e6), (150e6, 100e6, 50e6)],
)
def test_alias_folding(f_in: float, fs: float, alias: float) -> None:
    assert adc.alias_frequency(f_in, fs) == pytest.approx(alias)


def test_alias_observed_in_sampled_signal() -> None:
    fs, f_in = 1000.0, 700.0  # 700 Hz sampled at 1 kHz must appear at 300 Hz
    x = np.cos(2 * np.pi * f_in * np.arange(4000) / fs)
    X = np.abs(np.fft.rfft(x))
    f = np.fft.rfftfreq(4000, 1 / fs)
    assert f[np.argmax(X)] == pytest.approx(300.0, abs=0.5)


def test_fspl_known_values() -> None:
    # 2.4 GHz at 1 km: 100.05 dB (textbook value)
    assert propagation.fspl_db(1000, 2.4e9) == pytest.approx(100.05, abs=0.02)
    # doubling distance adds 6.02 dB
    d = propagation.fspl_db(2000, 2.4e9) - propagation.fspl_db(1000, 2.4e9)
    assert d == pytest.approx(6.0206, abs=1e-3)


def test_thermal_noise_floor() -> None:
    assert propagation.thermal_noise_dbm(1.0) == pytest.approx(-173.98, abs=0.01)
    assert propagation.thermal_noise_dbm(1e6, 6) == pytest.approx(-107.98, abs=0.01)


def test_polarization_loss() -> None:
    assert propagation.polarization_loss_db(0) == pytest.approx(0.0, abs=1e-9)
    assert propagation.polarization_loss_db(45) == pytest.approx(3.0103, abs=1e-3)
    assert propagation.polarization_loss_db(90) == pytest.approx(25.0)  # isolation floor


def test_link_budget_is_consistent() -> None:
    p = propagation.LinkParams(
        distance_m=1000,
        freq_hz=2.4e9,
        tx_power_dbm=20,
        tx_gain_dbi=2,
        rx_gain_dbi=2,
        misc_loss_db=0,
        bandwidth_hz=1e6,
        noise_figure_db=6,
    )
    b = propagation.link_budget(p)
    assert b.rx_power_dbm == pytest.approx(20 + 2 + 2 - 100.05, abs=0.02)
    assert b.sinr_db == pytest.approx(b.rx_power_dbm - (-107.98), abs=0.02)
    r = propagation.max_range_m(p)
    p.distance_m = r
    assert propagation.link_budget(p).link_margin_db == pytest.approx(0.0, abs=0.01)


def test_iq_imbalance_image_rejection() -> None:
    x = np.exp(2j * np.pi * 100e3 * np.arange(8192) / FS)
    y = channel.iq_imbalance(x, 0.5, 3.0)
    X = np.abs(np.fft.fft(y)) ** 2
    k = round(100e3 * 8192 / FS)
    irr = 10 * np.log10(X[k] / X[-k])
    assert irr == pytest.approx(channel.image_rejection_ratio_db(0.5, 3.0), abs=0.1)


@pytest.mark.parametrize(
    ("mod", "ebn0"),
    [
        (Modulation.BPSK, 4.0),
        (Modulation.QPSK, 4.0),
        (Modulation.BPSK, 7.0),
        (Modulation.QPSK, 6.0),
    ],
)
def test_psk_ber_matches_theory(mod: Modulation, ebn0: float) -> None:
    rng = np.random.default_rng(7)
    sps, k = 8, BITS_PER_SYMBOL[mod]
    n_sym = 60_000
    sig = generate(mod, n_sym * sps, FS, sps=sps, rng=rng)
    snr = ebn0 + 10 * np.log10(k) - 10 * np.log10(sps)  # Eb/N0 -> per-sample SNR
    y, _ = channel.awgn(sig.iq, snr, rng, signal_power=1.0)
    res = demod.demod_linear(y, mod, sps, FS, estimate_cfo=False, pilot_symbols=sig.symbols[:64])
    m = min(res.bits.size, sig.bits.size) - 20 * k
    ber = np.mean(res.bits[:m] != sig.bits[:m])
    theory = propagation.ber_theory(mod.value, ebn0)
    assert_ber_consistent(ber, theory, m)


def test_fsk_ber_matches_noncoherent_theory() -> None:
    rng = np.random.default_rng(8)
    sps, ebn0 = 8, 9.0
    sig = generate(Modulation.FSK2, 80_000 * sps, FS, sps=sps, rng=rng)
    y, _ = channel.awgn(sig.iq, ebn0 - 10 * np.log10(sps), rng, signal_power=1.0)
    bits = demod.demod_fsk2(y, sps, FS)
    ber = np.mean(bits != sig.bits[: bits.size])
    assert_ber_consistent(ber, propagation.ber_theory("FSK2", ebn0), bits.size)


def test_cfo_estimation_power_law() -> None:
    rng = np.random.default_rng(9)
    sps, cfo = 8, 1_500.0
    sig = generate(Modulation.QPSK, 4096 * sps, FS, sps=sps, rng=rng)
    y = channel.apply_channel(
        sig.iq,
        FS,
        channel.ChannelConfig(snr_db=10, freq_offset_hz=cfo, phase_offset_rad=0.7),
        rng,
        signal_power=1.0,
    )
    res = demod.demod_linear(y, Modulation.QPSK, sps, FS, pilot_symbols=sig.symbols[:32])
    assert res.cfo_hz == pytest.approx(cfo, abs=20)
    assert np.mean(res.bits[:8000] != sig.bits[:8000]) < 1e-3
