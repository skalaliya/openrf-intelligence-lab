"""Generate reference values from the Python implementation for the
TypeScript engine's parity tests (web/src/engine/__tests__/parity.test.ts).

Run: uv run python scripts/gen_parity_fixtures.py
"""

from __future__ import annotations

import json
from pathlib import Path

from openrf.sim import adc, drone_link, propagation

OUT = Path(__file__).resolve().parents[1] / "web" / "src" / "engine" / "__tests__" / "parity.json"

cases = []
for d, f, n in [(100, 433e6, 2.0), (1000, 2.4e9, 2.0), (5000, 915e6, 2.7), (250, 5.8e9, 3.3)]:
    p = propagation.LinkParams(
        freq_hz=f,
        distance_m=d,
        path_loss_exponent=n,
        obstacle_loss_db=6,
        polarization_mismatch_deg=30,
        bandwidth_hz=250e3,
        interference_dbm=-100,
    )
    b = propagation.link_budget(p)
    cases.append(
        {
            "params": {**p.__dict__}
            if hasattr(p, "__dict__")
            else {k: getattr(p, k) for k in p.__dataclass_fields__},
            "budget": b.to_dict(),
            "max_range_m": propagation.max_range_m(p),
        }
    )

fixtures = {
    "link_budget": cases,
    "fspl": [
        {"d": d, "f": f, "db": propagation.fspl_db(d, f)}
        for d, f in [(1, 1e9), (1000, 2.4e9), (3e4, 915e6)]
    ],
    "thermal": [
        {"bw": bw, "nf": nf, "dbm": propagation.thermal_noise_dbm(bw, nf)}
        for bw, nf in [(1, 0), (1e6, 6), (2.5e5, 3)]
    ],
    "ber": [
        {"mod": m, "ebn0": e, "ber": propagation.ber_theory(m, e)}
        for m in ("BPSK", "QPSK", "QAM16", "FSK2")
        for e in (0.0, 4.0, 8.0, 12.0)
    ],
    "crc": {"input": list(b"123456789"), "value": drone_link.crc16_ccitt(b"123456789")},
    "frame": {
        "payload": drone_link.CommandFrame(
            seq=5, channels=[0.1, -0.2, 0.9, 0, 1, -1, 0.5, -0.5]
        ).payload_bits(),
        "bits": drone_link.build_frame(
            drone_link.CommandFrame(
                seq=5, channels=[0.1, -0.2, 0.9, 0, 1, -1, 0.5, -0.5]
            ).payload_bits(),
            drone_link.SYNC_UPLINK,
        ),
    },
    "alias": [
        {"f": f, "fs": fs, "alias": adc.alias_frequency(f, fs)}
        for f, fs in [(700, 1000), (130e6, 100e6), (2.5e6, 2e6)]
    ],
}
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(fixtures, indent=1))
print(f"wrote {OUT}")
