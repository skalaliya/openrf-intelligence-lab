from __future__ import annotations

import numpy as np
import pytest

from openrf.sim import drone_link as dl
from openrf.sim.signals import Modulation


def test_crc16_check_value() -> None:
    assert dl.crc16_ccitt(b"123456789") == 0x29B1


def test_stick_quantisation_round_trip() -> None:
    for v in (-1.0, -0.5, 0.0, 0.33, 1.0):
        assert abs(dl.code_to_stick(dl.stick_to_code(v)) - v) <= 1 / 2047


def test_command_frame_round_trip() -> None:
    f = dl.CommandFrame(seq=42, channels=[0.1, -0.2, 0.9, 0.0, 1, -1, 0.5, -0.5], flags=3)
    g = dl.CommandFrame.from_payload(f.payload_bits())
    assert g.seq == 42 and g.flags == 3
    assert np.allclose(g.channels, f.channels, atol=1 / 1000)


def test_telemetry_signed_fields_round_trip() -> None:
    t = dl.TelemetryFrame(seq=7, battery_mv=15123, altitude_dm=-35, link_quality=87, rssi_dbm=-91)
    assert dl.TelemetryFrame.from_payload(t.payload_bits()) == t


def test_crc_detects_single_bit_error() -> None:
    bits = dl.build_frame(dl.CommandFrame().payload_bits(), dl.SYNC_UPLINK)
    n = len(dl.CommandFrame().payload_bits())
    assert dl.check_frame(bits, dl.SYNC_UPLINK, n)[1]
    bits[40] ^= 1
    assert not dl.check_frame(bits, dl.SYNC_UPLINK, n)[1]


@pytest.mark.parametrize(
    "mod", [Modulation.BPSK, Modulation.QPSK, Modulation.FSK2, Modulation.QAM16]
)
@pytest.mark.parametrize("direction", ["uplink", "downlink"])
def test_short_range_link_decodes(mod: Modulation, direction: dl.Direction) -> None:
    s = dl.LinkScenario(distance_m=100, modulation=mod, freq_offset_hz=500.0)
    r = dl.simulate_frame(s, direction, np.random.default_rng(0))
    assert r.crc_ok and r.sync_ok and r.bit_errors == 0
    assert r.decoded is not None


def test_link_fails_far_beyond_range() -> None:
    s = dl.LinkScenario(distance_m=200_000, modulation=Modulation.QPSK)
    r = dl.simulate_frame(s, "uplink", np.random.default_rng(1))
    assert not r.crc_ok
    assert r.budget["link_margin_db"] is not None and r.budget["link_margin_db"] < 0


def test_downlink_weaker_than_uplink_with_default_powers() -> None:
    s = dl.LinkScenario()
    up = dl.scenario_budget(s, "uplink")
    down = dl.scenario_budget(s, "downlink")
    assert up.sinr_db - down.sinr_db == pytest.approx(6.0)  # 20 dBm vs 14 dBm TX


def test_monte_carlo_per_agrees_with_theory_near_threshold() -> None:
    """At a distance where theory predicts a mid-range PER, simulation agrees."""
    rng = np.random.default_rng(3)
    s = dl.LinkScenario(modulation=Modulation.BPSK, freq_offset_hz=0.0)
    # choose distance where Eb/N0 ~ 7 dB
    for d in np.geomspace(1000, 100_000, 400):
        s.distance_m = float(d)
        if dl.scenario_budget(s, "uplink").sinr_db < 7.0:
            break
    per_theory = dl.simulate_frame(s, "uplink", rng).per_theory
    per_sim = dl.monte_carlo_per(s, "uplink", 300, rng)
    sigma = np.sqrt(per_theory * (1 - per_theory) / 300)
    assert abs(per_sim - per_theory) < 4 * sigma + 0.02
