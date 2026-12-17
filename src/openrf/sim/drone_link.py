"""Generic, bidirectional controller <-> drone radio-link simulation.

This is a *teaching reference model*, deliberately not any manufacturer's
protocol. Real systems differ widely (frequency hopping, LoRa/CSS, OFDM video
links, proprietary FEC, encryption). OpenRF does not implement, imitate or
decode any proprietary drone protocol and contains no transmit capability.

Uplink (controller -> drone): a command frame carrying 8 stick/switch
channels digitised by an 11-bit ADC (as hobby radio gimbals commonly are).
Downlink (drone -> controller): a telemetry frame (battery, altitude, link
quality echo).

Frame layout (both directions, all fields MSB-first):

    | preamble 16b (0xAAAA) | sync 16b | payload | CRC-16/CCITT-FALSE 16b |

The preamble doubles as pilot symbols for carrier-phase recovery, and the
CRC lets the receiver detect (not correct) corrupted frames, which is how
packet error rate is counted.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Literal

import numpy as np

from openrf.dsp import demod
from openrf.sim import channel, propagation
from openrf.sim.signals import BITS_PER_SYMBOL, Modulation, bits_to_symbols, generate
from openrf.types import BitArray

PREAMBLE = 0xAAAA
SYNC_UPLINK = 0x2DD4
SYNC_DOWNLINK = 0xD42D
N_CHANNELS = 8
CHANNEL_BITS = 11


def crc16_ccitt(data: bytes, init: int = 0xFFFF) -> int:
    """CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF, no reflection, no xorout).
    Check value for b"123456789" is 0x29B1."""
    crc = init
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else (crc << 1)
            crc &= 0xFFFF
    return crc


def int_to_bits(value: int, width: int) -> list[int]:
    return [(value >> (width - 1 - i)) & 1 for i in range(width)]


def bits_to_int(bits: BitArray | list[int]) -> int:
    v = 0
    for b in bits:
        v = (v << 1) | int(b)
    return v


def bits_to_bytes(bits: list[int]) -> bytes:
    pad = (-len(bits)) % 8
    b = bits + [0] * pad
    return bytes(bits_to_int(b[i : i + 8]) for i in range(0, len(b), 8))


def stick_to_code(value: float) -> int:
    """Map a normalised stick position [-1, 1] to an 11-bit ADC code [0, 2047]."""
    v = min(max(value, -1.0), 1.0)
    return int(np.rint((v + 1.0) / 2.0 * (2**CHANNEL_BITS - 1)))


def code_to_stick(code: int) -> float:
    return float(code / (2**CHANNEL_BITS - 1) * 2.0 - 1.0)


@dataclass(slots=True)
class CommandFrame:
    seq: int = 0
    channels: list[float] = field(default_factory=lambda: [0.0, 0.0, -1.0, 0.0, -1, -1, -1, -1])
    """roll, pitch, throttle, yaw, aux1..aux4 in [-1, 1]."""
    flags: int = 0

    def payload_bits(self) -> list[int]:
        bits = int_to_bits(self.seq & 0xFF, 8)
        for ch in self.channels[:N_CHANNELS]:
            bits += int_to_bits(stick_to_code(float(ch)), CHANNEL_BITS)
        bits += int_to_bits(self.flags & 0xFF, 8)
        return bits

    @staticmethod
    def from_payload(bits: list[int]) -> CommandFrame:
        seq = bits_to_int(bits[:8])
        chans = []
        for i in range(N_CHANNELS):
            s = 8 + i * CHANNEL_BITS
            chans.append(round(code_to_stick(bits_to_int(bits[s : s + CHANNEL_BITS])), 4))
        flags = bits_to_int(bits[8 + N_CHANNELS * CHANNEL_BITS :][:8])
        return CommandFrame(seq, chans, flags)


@dataclass(slots=True)
class TelemetryFrame:
    seq: int = 0
    battery_mv: int = 15800
    altitude_dm: int = 0  # decimetres, signed
    link_quality: int = 100  # percent, as measured by the drone's receiver
    rssi_dbm: int = -70

    def payload_bits(self) -> list[int]:
        return (
            int_to_bits(self.seq & 0xFF, 8)
            + int_to_bits(self.battery_mv & 0xFFFF, 16)
            + int_to_bits(self.altitude_dm & 0xFFFF, 16)
            + int_to_bits(self.link_quality & 0xFF, 8)
            + int_to_bits(self.rssi_dbm & 0xFF, 8)
        )

    @staticmethod
    def from_payload(bits: list[int]) -> TelemetryFrame:
        alt = bits_to_int(bits[24:40])
        rssi = bits_to_int(bits[48:56])
        return TelemetryFrame(
            seq=bits_to_int(bits[:8]),
            battery_mv=bits_to_int(bits[8:24]),
            altitude_dm=alt - 0x10000 if alt & 0x8000 else alt,
            link_quality=bits_to_int(bits[40:48]),
            rssi_dbm=rssi - 0x100 if rssi & 0x80 else rssi,
        )


def build_frame(payload: list[int], sync: int) -> list[int]:
    crc = crc16_ccitt(bits_to_bytes(payload))
    return int_to_bits(PREAMBLE, 16) + int_to_bits(sync, 16) + payload + int_to_bits(crc, 16)


def check_frame(bits: list[int], sync: int, payload_len: int) -> tuple[bool, bool, list[int]]:
    """Return (sync_ok, crc_ok, payload)."""
    sync_ok = bits_to_int(bits[16:32]) == sync
    payload = bits[32 : 32 + payload_len]
    crc_rx = bits_to_int(bits[32 + payload_len : 48 + payload_len])
    crc_ok = crc16_ccitt(bits_to_bytes(payload)) == crc_rx
    return sync_ok, crc_ok, payload


Direction = Literal["uplink", "downlink"]


@dataclass(slots=True)
class RadioConfig:
    """One end of the link. Defaults are generic 2.4 GHz ISM-band values."""

    tx_power_dbm: float = 20.0
    antenna_gain_dbi: float = 2.0
    noise_figure_db: float = 6.0


@dataclass(slots=True)
class LinkScenario:
    freq_hz: float = 2.44e9
    distance_m: float = 500.0
    path_loss_exponent: float = 2.0
    obstacle_loss_db: float = 0.0
    polarization_mismatch_deg: float = 0.0
    interference_dbm: float | None = None
    modulation: Modulation = Modulation.QPSK
    symbol_rate: float = 250e3
    sps: int = 8
    freq_offset_hz: float = 2_000.0
    controller: RadioConfig = field(default_factory=RadioConfig)
    drone: RadioConfig = field(default_factory=lambda: RadioConfig(tx_power_dbm=14.0))


def scenario_budget(s: LinkScenario, direction: Direction) -> propagation.LinkBudget:
    tx, rx = (s.controller, s.drone) if direction == "uplink" else (s.drone, s.controller)
    k = BITS_PER_SYMBOL.get(s.modulation, 1)
    # Noise bandwidth ~ symbol rate (matched filter). Required SNR for ~1e-3 BER.
    return propagation.link_budget(
        propagation.LinkParams(
            freq_hz=s.freq_hz,
            tx_power_dbm=tx.tx_power_dbm,
            tx_gain_dbi=tx.antenna_gain_dbi,
            rx_gain_dbi=rx.antenna_gain_dbi,
            distance_m=s.distance_m,
            path_loss_exponent=s.path_loss_exponent,
            obstacle_loss_db=s.obstacle_loss_db,
            polarization_mismatch_deg=s.polarization_mismatch_deg,
            bandwidth_hz=s.symbol_rate,
            noise_figure_db=rx.noise_figure_db,
            interference_dbm=s.interference_dbm,
            required_snr_db=10.0 + 10 * np.log10(k),
        )
    )


@dataclass(slots=True)
class LinkResult:
    direction: Direction
    budget: dict[str, float | None]
    esn0_db: float
    ebn0_db: float
    sample_snr_db: float
    ber_theory: float
    per_theory: float
    tx_bits: list[int]
    rx_bits: list[int]
    bit_errors: int
    sync_ok: bool
    crc_ok: bool
    decoded: dict[str, object] | None
    constellation: list[tuple[float, float]]
    cfo_estimate_hz: float | None
    tx_iq_preview: list[tuple[float, float]]
    rx_iq_preview: list[tuple[float, float]]

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def simulate_frame(
    s: LinkScenario,
    direction: Direction,
    rng: np.random.Generator,
    frame: CommandFrame | TelemetryFrame | None = None,
) -> LinkResult:
    """Run one frame through the full chain: bits -> waveform -> channel -> receiver."""
    if direction == "uplink":
        frame = frame if isinstance(frame, CommandFrame) else CommandFrame()
        sync = SYNC_UPLINK
    else:
        frame = frame if isinstance(frame, TelemetryFrame) else TelemetryFrame()
        sync = SYNC_DOWNLINK
    payload = frame.payload_bits()
    bits = build_frame(payload, sync)
    mod = s.modulation
    k = BITS_PER_SYMBOL.get(mod, 1)
    pad = (-len(bits)) % k
    tx_bits = np.array(bits + [0] * pad, dtype=np.uint8)

    budget = scenario_budget(s, direction)
    esn0_db = budget.sinr_db  # SINR in the symbol-rate bandwidth ~ Es/N0
    sample_snr_db = esn0_db - 10 * np.log10(s.sps)
    ebn0_db = esn0_db - 10 * np.log10(k)
    fs = s.symbol_rate * s.sps

    n_sym = tx_bits.size // k
    lead, guard = 8, 12  # idle symbols before/after so filters settle
    burst_bits = np.concatenate(
        [rng.integers(0, 2, lead * k, dtype=np.uint8), tx_bits, np.zeros(guard * k, dtype=np.uint8)]
    )
    sig = generate(mod, (lead + n_sym + guard) * s.sps, fs, sps=s.sps, bits=burst_bits)
    cfg = channel.ChannelConfig(
        snr_db=float(sample_snr_db),
        freq_offset_hz=s.freq_offset_hz,
        phase_offset_rad=float(rng.uniform(-np.pi, np.pi)),
    )
    rx = channel.apply_channel(sig.iq, fs, cfg, rng, signal_power=1.0)

    cfo_est: float | None = None
    if mod in (Modulation.BPSK, Modulation.QPSK, Modulation.QAM16):
        pilots = bits_to_symbols(tx_bits[:16], mod)  # the known preamble
        res = demod.demod_linear(rx, mod, s.sps, fs, pilot_symbols=pilots, pilot_offset=lead)
        rx_bits_arr = res.bits[lead * k : lead * k + tx_bits.size]
        const = res.symbols[lead : lead + n_sym]
        cfo_est = res.cfo_hz
    elif mod is Modulation.FSK2:
        rx_bits_arr = demod.demod_fsk2(rx, s.sps, fs)[lead : lead + tx_bits.size]
        const = rx[lead * s.sps :: s.sps][:n_sym]
    else:
        raise ValueError(f"link simulation supports BPSK/QPSK/QAM16/FSK2, not {mod}")

    rx_bits = [int(b) for b in rx_bits_arr[: len(bits)]]
    errors = int(np.sum(np.array(rx_bits) != np.array(bits)))
    sync_ok, crc_ok, rx_payload = check_frame(rx_bits, sync, len(payload))
    decoded: dict[str, object] | None = None
    if crc_ok:
        if direction == "uplink":
            decoded = asdict(CommandFrame.from_payload(rx_payload))
        else:
            decoded = asdict(TelemetryFrame.from_payload(rx_payload))

    ber = propagation.ber_theory(mod.value, ebn0_db)
    preview = slice(lead * s.sps, (lead + 16) * s.sps)
    return LinkResult(
        direction=direction,
        budget=budget.to_dict(),
        esn0_db=float(esn0_db),
        ebn0_db=float(ebn0_db),
        sample_snr_db=float(sample_snr_db),
        ber_theory=ber,
        per_theory=propagation.packet_error_rate(ber, len(bits)),
        tx_bits=bits,
        rx_bits=rx_bits,
        bit_errors=errors,
        sync_ok=sync_ok,
        crc_ok=crc_ok,
        decoded=decoded,
        constellation=[(float(z.real), float(z.imag)) for z in const],
        cfo_estimate_hz=cfo_est,
        tx_iq_preview=[(float(z.real), float(z.imag)) for z in sig.iq[preview]],
        rx_iq_preview=[(float(z.real), float(z.imag)) for z in rx[preview]],
    )


def monte_carlo_per(
    s: LinkScenario, direction: Direction, n_frames: int, rng: np.random.Generator
) -> float:
    lost = sum(not simulate_frame(s, direction, rng).crc_ok for _ in range(n_frames))
    return lost / n_frames
