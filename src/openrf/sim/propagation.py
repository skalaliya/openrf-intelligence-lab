"""Propagation, antenna and link-budget models.

These are first-order engineering models, chosen because each term can be
explained and checked by hand:

* Free-space path loss (Friis):  FSPL = 20 log10(4 pi d f / c)
* Log-distance model for cluttered environments with exponent ``n``
  (n = 2 reproduces free space beyond d0).
* Polarisation mismatch between linear antennas: loss = -10 log10(cos^2 theta),
  bounded by a finite cross-polar isolation (real antennas are never perfect).
* Thermal noise floor:  N = k T B -> -174 dBm/Hz + 10 log10(B) + NF at 290 K.

The link budget does *not* model fading statistics, Fresnel-zone clearance,
ground reflection or body/airframe shadowing explicitly; those are folded into
``obstacle_loss_db`` and ``misc_loss_db`` and documented as a limitation.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
from scipy.special import erfc

C = 299_792_458.0
BOLTZMANN = 1.380649e-23
T0 = 290.0


def wavelength_m(freq_hz: float) -> float:
    return C / freq_hz


def fspl_db(distance_m: float, freq_hz: float) -> float:
    """Free-space path loss in dB (valid in the far field, d >> wavelength)."""
    d = max(distance_m, 1e-3)
    return float(20 * np.log10(4 * np.pi * d * freq_hz / C))


def log_distance_pl_db(
    distance_m: float, freq_hz: float, exponent: float = 2.0, d0: float = 1.0
) -> float:
    """Path loss with free-space reference at ``d0`` and exponent ``n`` beyond it."""
    d = max(distance_m, d0)
    return float(fspl_db(d0, freq_hz) + 10 * exponent * np.log10(d / d0))


def polarization_loss_db(mismatch_deg: float, cross_pol_isolation_db: float = 25.0) -> float:
    """Loss due to the angle between two linear polarisations."""
    c2 = np.cos(np.deg2rad(mismatch_deg)) ** 2
    floor = 10 ** (-cross_pol_isolation_db / 10)
    return float(-10 * np.log10(max(c2, floor)))


def thermal_noise_dbm(
    bandwidth_hz: float, noise_figure_db: float = 0.0, temp_k: float = T0
) -> float:
    """Receiver noise floor referred to the input, in dBm."""
    n_watts = BOLTZMANN * temp_k * bandwidth_hz
    return float(10 * np.log10(n_watts * 1e3) + noise_figure_db)


def qfunc(x: float | np.ndarray) -> float | np.ndarray:
    return 0.5 * erfc(np.asarray(x) / np.sqrt(2.0))  # type: ignore[no-any-return]


def ber_theory(modulation: str, ebn0_db: float) -> float:
    """Theoretical AWGN bit-error rate.

    BPSK / Gray-QPSK: Q(sqrt(2 Eb/N0))
    16-QAM (Gray, nearest-neighbour approx): (3/4) Q(sqrt(4/5 Eb/N0))
    Non-coherent orthogonal 2-FSK: 0.5 exp(-Eb/(2 N0))
    OOK (non-coherent, approx, average Eb): 0.5 exp(-Eb/(2 N0))
    """
    g = 10 ** (ebn0_db / 10)
    m = modulation.upper()
    if m in ("BPSK", "QPSK"):
        return float(qfunc(np.sqrt(2 * g)))
    if m == "QAM16":
        return float(0.75 * qfunc(np.sqrt(0.8 * g)))
    if m in ("FSK2", "OOK"):
        return float(0.5 * np.exp(-g / 2))
    raise ValueError(f"no BER model for {modulation}")


def packet_error_rate(ber: float, n_bits: int) -> float:
    """PER assuming independent bit errors and no FEC (any error -> packet lost)."""
    return float(1 - (1 - ber) ** n_bits)


@dataclass(slots=True)
class LinkParams:
    freq_hz: float = 2.44e9
    tx_power_dbm: float = 20.0
    tx_gain_dbi: float = 2.0
    rx_gain_dbi: float = 2.0
    distance_m: float = 500.0
    path_loss_exponent: float = 2.0
    obstacle_loss_db: float = 0.0
    polarization_mismatch_deg: float = 0.0
    misc_loss_db: float = 2.0  # cables, connectors, body/airframe
    bandwidth_hz: float = 1.0e6
    noise_figure_db: float = 6.0
    interference_dbm: float | None = None
    required_snr_db: float = 10.0


@dataclass(slots=True)
class LinkBudget:
    eirp_dbm: float
    path_loss_db: float
    fspl_db: float
    polarization_loss_db: float
    obstacle_loss_db: float
    misc_loss_db: float
    rx_power_dbm: float
    noise_floor_dbm: float
    interference_dbm: float | None
    sinr_db: float
    link_margin_db: float
    wavelength_m: float

    def to_dict(self) -> dict[str, float | None]:
        return asdict(self)


def link_budget(p: LinkParams) -> LinkBudget:
    pl = log_distance_pl_db(p.distance_m, p.freq_hz, p.path_loss_exponent)
    pol = polarization_loss_db(p.polarization_mismatch_deg)
    eirp = p.tx_power_dbm + p.tx_gain_dbi
    prx = eirp - pl - pol - p.obstacle_loss_db - p.misc_loss_db + p.rx_gain_dbi
    n = thermal_noise_dbm(p.bandwidth_hz, p.noise_figure_db)
    n_lin = 10 ** (n / 10)
    if p.interference_dbm is not None:
        n_lin += 10 ** (p.interference_dbm / 10)
    sinr = prx - 10 * np.log10(n_lin)
    return LinkBudget(
        eirp_dbm=eirp,
        path_loss_db=pl,
        fspl_db=fspl_db(p.distance_m, p.freq_hz),
        polarization_loss_db=pol,
        obstacle_loss_db=p.obstacle_loss_db,
        misc_loss_db=p.misc_loss_db,
        rx_power_dbm=float(prx),
        noise_floor_dbm=n,
        interference_dbm=p.interference_dbm,
        sinr_db=float(sinr),
        link_margin_db=float(sinr - p.required_snr_db),
        wavelength_m=wavelength_m(p.freq_hz),
    )


def max_range_m(p: LinkParams, max_m: float = 1e6) -> float:
    """Distance at which the link margin reaches 0 dB (bisection on log-distance)."""
    lo, hi = 1.0, max_m
    q = LinkParams(**{**asdict(p)})
    for _ in range(80):
        mid = np.sqrt(lo * hi)
        q.distance_m = float(mid)
        if link_budget(q).link_margin_db > 0:
            lo = mid
        else:
            hi = mid
    return float(lo)
