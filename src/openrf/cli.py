"""``openrf`` command-line interface.

openrf corpus      --n 480            # simulate recordings into data/raw
openrf pipeline                        # validate -> clean -> features -> Parquet
openrf experiments [--only EXP-002]    # run research experiments
openrf experiments --only EXP-007      # deep learning (needs `uv sync --group dl`)
openrf experiments --only EXP-008      # feature analysis on validation; freezes a decision
openrf experiments --only EXP-008 --confirm   # score that decision once on the confirmation corpus
openrf experiments --only EXP-009      # clustering on validation (--confirm likewise, once)
openrf experiments --only EXP-010      # fusion + offset-invariant CNNs, 5 seeds (dl group; MPS)
openrf simulate    --mod QPSK --snr 12 --out data/raw/demo
openrf inspect     data/raw/rec_0001.sigmf-meta
openrf link        --distance 2000 --mod QPSK
openrf export-web                      # copy results for the static web build
openrf serve       --port 8000         # API + WebSocket stream
openrf bom                             # check docs/hardware/bom.csv and regenerate its totals
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"


def _cmd_corpus(a: argparse.Namespace) -> int:
    from openrf.pipeline.corpus import generate_corpus

    sc = generate_corpus(
        Path(a.data) / "raw", a.n, a.samples, a.seed, a.interference_rate, a.id_prefix
    )
    print(json.dumps({"recordings": len(sc), "out": str(Path(a.data) / "raw")}))
    return 0


def _cmd_confirm_corpus(a: argparse.Namespace) -> int:
    """Generate and process the confirmation corpus, once.

    It refuses to overwrite an existing one: regenerating it after looking at
    a confirmation score would quietly turn it into another development set.
    """
    from openrf.ml.common import CONFIRM_PREFIX, CONFIRM_SEED, CONFIRM_SUBDIR
    from openrf.pipeline.corpus import generate_corpus
    from openrf.pipeline.run import run_pipeline

    root = Path(a.data) / CONFIRM_SUBDIR
    if any((root / "raw").glob("*.sigmf-meta")) and not a.overwrite:
        print(f"confirmation corpus already exists in {root}; refusing to overwrite it")
        print("(pass --overwrite only if it has never been used to score a model)")
        return 1
    sc = generate_corpus(
        root / "raw", a.n, a.samples, CONFIRM_SEED, a.interference_rate, CONFIRM_PREFIX
    )
    m = run_pipeline(root, a.window, a.hop)
    print(json.dumps({"recordings": len(sc), "out": str(root), "validation": m["validation"]}))
    return 0


def _cmd_pipeline(a: argparse.Namespace) -> int:
    from openrf.pipeline.run import run_pipeline

    m = run_pipeline(Path(a.data), a.window, a.hop)
    print(json.dumps({k: v for k, v in m.items() if k != "sha256"}, indent=2))
    return 0


def _cmd_experiments(a: argparse.Namespace) -> int:
    from openrf.ml import experiments as E
    from openrf.ml.common import EXPERIMENTS_DIR

    data = Path(a.data)
    out = Path(a.out) if a.out else EXPERIMENTS_DIR
    if a.confirm and a.only not in ("EXP-008", "EXP-009", "EXP-010"):
        print("--confirm is only for EXP-008, EXP-009 and EXP-010")
        return 2
    if a.diagnostics and (a.only != "EXP-010" or a.confirm):
        print("--diagnostics is only for EXP-010, without --confirm")
        return 2
    if a.fast and (a.only or a.confirm):
        print("--fast runs EXP-001 to EXP-005 together; it takes no --only or --confirm")
        return 2
    if a.fast and out.resolve() == EXPERIMENTS_DIR.resolve():
        print("--fast needs --out outside experiments/, so its numbers never reach the reports")
        return 2
    if a.only == "EXP-010":
        try:
            from openrf.ml import deep, fusion
        except ImportError:
            print("EXP-010 needs PyTorch: run `uv sync --group dl` first")
            return 1
        try:
            if a.diagnostics:
                fusion.exp010_diagnostics(data, out, device=a.device)
            elif a.confirm:
                fusion.exp010_confirm(data, out, device=a.device)
            else:
                cfg = deep.TrainConfig(epochs=a.epochs, device=a.device)
                fusion.exp010_closing_the_gaps(data, out, cfg=cfg)
        except (FileNotFoundError, RuntimeError) as e:
            print(f"error: {e}")
            return 1
        print(f"results written to {out}/*/results.json")
        return 0
    if a.only in ("EXP-008", "EXP-009"):
        if a.only == "EXP-008":
            from openrf.ml.analysis import exp008_confirm as confirm
            from openrf.ml.analysis import exp008_feature_analysis as develop
        else:
            from openrf.ml.clustering import exp009_clustering as develop
            from openrf.ml.clustering import exp009_confirm as confirm
        try:
            (confirm if a.confirm else develop)(data, out)
        except (FileNotFoundError, RuntimeError) as e:
            print(f"error: {e}")
            return 1
    elif a.only == "EXP-007":
        try:
            from openrf.ml import deep
        except ImportError:
            print("EXP-007 needs PyTorch: run `uv sync --group dl` first")
            return 1
        deep.exp007_deep_learning(data, out, cfg=deep.TrainConfig(epochs=a.epochs))
    elif a.only == "EXP-005":
        E.exp005_link_validation(out)
    elif a.only:
        E.ALL[a.only](data, out)
    else:
        E.run_all(data, out, fast=a.fast)
    print(f"results written to {out}/*/results.json")
    return 0


def _cmd_simulate(a: argparse.Namespace) -> int:
    from openrf.hal.sources import SimConfig, SimulatedSource
    from openrf.io import sigmf
    from openrf.sim.signals import Modulation

    src = SimulatedSource(
        SimConfig(
            modulation=Modulation(a.mod),
            snr_db=a.snr,
            sample_rate=a.rate,
            seed=a.seed,
            signal_offset_hz=a.offset,
        )
    )
    iq = src.read(a.samples)
    rec = sigmf.write(
        Path(a.out),
        iq,
        a.rate,
        sigmf.WriteOptions(
            description=f"Simulated {a.mod} at {a.snr} dB SNR", center_frequency=2.44e9
        ),
    )
    print(json.dumps({"data": str(rec.path_data), "meta": str(rec.path_meta), "samples": iq.size}))
    return 0


def _cmd_inspect(a: argparse.Namespace) -> int:
    from openrf.dsp.measure import measure_all
    from openrf.io import sigmf

    rec = sigmf.load(Path(a.path))
    iq = rec.read(0, min(rec.n_samples, 262_144))
    g = rec.meta["global"]
    print(
        json.dumps(
            {
                "provenance": rec.provenance.value,
                "datatype": rec.datatype,
                "sample_rate": rec.sample_rate,
                "center_frequency": rec.center_frequency,
                "n_samples": rec.n_samples,
                "duration_s": rec.n_samples / rec.sample_rate,
                "description": g.get("core:description"),
                "measurements": measure_all(iq, rec.sample_rate).to_dict(),
            },
            indent=2,
        )
    )
    return 0


def _cmd_link(a: argparse.Namespace) -> int:
    from openrf.sim import drone_link as dl
    from openrf.sim.signals import Modulation

    s = dl.LinkScenario(
        distance_m=a.distance,
        modulation=Modulation(a.mod),
        freq_hz=a.freq * 1e6,
        obstacle_loss_db=a.obstacle,
    )
    rng = np.random.default_rng(a.seed)
    for d in ("uplink", "downlink"):
        r = dl.simulate_frame(s, d, rng)  # type: ignore[arg-type]
        print(
            json.dumps(
                {
                    "direction": d,
                    "sinr_db": round(r.esn0_db, 2),
                    "ebn0_db": round(r.ebn0_db, 2),
                    "margin_db": round(float(r.budget["link_margin_db"] or 0), 2),
                    "bit_errors": r.bit_errors,
                    "crc_ok": r.crc_ok,
                    "per_theory": r.per_theory,
                    "decoded": r.decoded,
                }
            )
        )
    return 0


def _cmd_export_web(a: argparse.Namespace) -> int:
    out = Path(a.out) if a.out else ROOT / "web" / "public" / "data"
    src = Path(a.experiments) if a.experiments else ROOT / "experiments"
    out.mkdir(parents=True, exist_ok=True)
    bundle = {}
    for p in sorted(src.glob("EXP-*/results.json")):
        bundle[p.parent.name] = json.loads(p.read_text())
    (out / "experiments.json").write_text(json.dumps(bundle, allow_nan=False))
    manifest = Path(a.data) / "processed" / "manifest.json"
    if manifest.exists():
        m = json.loads(manifest.read_text())
        m.pop("sha256", None)
        (out / "manifest.json").write_text(json.dumps(m, indent=2))
    quarantine = Path(a.data) / "processed" / "quarantine.json"
    if quarantine.exists():
        shutil.copy(quarantine, out / "quarantine.json")
    sample = Path(a.data) / "processed" / "features_sample.csv"
    if sample.exists():
        shutil.copy(sample, out / "features_sample.csv")
    print(json.dumps({"experiments": list(bundle), "out": str(out)}))
    return 0


def _cmd_serve(a: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run("openrf.api.app:app", host=a.host, port=a.port, reload=a.reload)
    return 0


def _cmd_bom(a: argparse.Namespace) -> int:
    from openrf.hardware import bom

    rows = bom.load()
    changed = bom.update_doc(rows=rows)
    t = bom.totals(rows)
    print(json.dumps({"rows": len(rows), "totals_aud": t, "doc_updated": changed}))
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="openrf", description="OpenRF Intelligence Lab")
    p.add_argument("--data", default=str(DATA), help="data directory (default: ./data)")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("corpus", help="simulate a labelled SigMF corpus")
    c.add_argument("--n", type=int, default=480)
    c.add_argument("--samples", type=int, default=65_536)
    c.add_argument("--seed", type=int, default=20261218)
    c.add_argument("--interference-rate", type=float, default=0.3)
    c.add_argument("--id-prefix", default="rec", help="recording-ID prefix (default: rec)")
    c.set_defaults(fn=_cmd_corpus)

    c = sub.add_parser(
        "confirm-corpus",
        help="generate and process the held-out confirmation corpus into <data>/confirm (once)",
    )
    c.add_argument("--n", type=int, default=480)
    c.add_argument("--samples", type=int, default=65_536)
    c.add_argument("--interference-rate", type=float, default=0.3)
    c.add_argument("--window", type=int, default=4096)
    c.add_argument("--hop", type=int, default=2048)
    c.add_argument("--overwrite", action="store_true")
    c.set_defaults(fn=_cmd_confirm_corpus)

    c = sub.add_parser("pipeline", help="validate, clean and extract features")
    c.add_argument("--window", type=int, default=4096)
    c.add_argument("--hop", type=int, default=2048)
    c.set_defaults(fn=_cmd_pipeline)

    c = sub.add_parser("experiments", help="run ML/validation experiments")
    c.add_argument(
        "--only",
        choices=[
            "EXP-001",
            "EXP-002",
            "EXP-003",
            "EXP-004",
            "EXP-005",
            "EXP-007",
            "EXP-008",
            "EXP-009",
            "EXP-010",
        ],
    )
    c.add_argument(
        "--confirm",
        action="store_true",
        help="EXP-008/009/010 only: score the frozen decision once on the confirmation corpus",
    )
    c.add_argument(
        "--diagnostics",
        action="store_true",
        help="EXP-010 only: confusion matrices and accuracy by SNR on validation, "
        "from the saved checkpoints (no training, no confirmation data)",
    )
    c.add_argument("--epochs", type=int, default=20, help="EXP-007/010 training epochs")
    c.add_argument(
        "--device",
        default="auto",
        choices=["auto", "cpu", "mps", "cuda"],
        help="EXP-010 only: torch device (auto picks Apple's MPS when available)",
    )
    c.add_argument("--out", help="results directory (default: ./experiments)")
    c.add_argument(
        "--fast",
        action="store_true",
        help="EXP-001 to EXP-005 with fewer seeds and bits, for end-to-end tests; needs --out",
    )
    c.set_defaults(fn=_cmd_experiments)

    c = sub.add_parser("simulate", help="write one simulated SigMF recording")
    c.add_argument("--mod", default="QPSK")
    c.add_argument("--snr", type=float, default=15.0)
    c.add_argument("--rate", type=float, default=2e6)
    c.add_argument("--offset", type=float, default=250e3)
    c.add_argument("--samples", type=int, default=262_144)
    c.add_argument("--seed", type=int, default=1)
    c.add_argument("--out", default=str(DATA / "raw" / "demo"))
    c.set_defaults(fn=_cmd_simulate)

    c = sub.add_parser("inspect", help="summarise a SigMF recording")
    c.add_argument("path")
    c.set_defaults(fn=_cmd_inspect)

    c = sub.add_parser("link", help="run one uplink + downlink frame through the link model")
    c.add_argument("--distance", type=float, default=1000.0)
    c.add_argument("--mod", default="QPSK", choices=["BPSK", "QPSK", "QAM16", "FSK2"])
    c.add_argument("--freq", type=float, default=2440.0, help="MHz")
    c.add_argument("--obstacle", type=float, default=0.0, help="extra loss, dB")
    c.add_argument("--seed", type=int, default=0)
    c.set_defaults(fn=_cmd_link)

    c = sub.add_parser("export-web", help="copy experiment results into web/public/data")
    c.add_argument("--experiments", help="results to bundle (default: ./experiments)")
    c.add_argument("--out", help="output directory (default: web/public/data)")
    c.set_defaults(fn=_cmd_export_web)

    c = sub.add_parser("serve", help="run the API server")
    c.add_argument("--host", default="127.0.0.1")
    c.add_argument("--port", type=int, default=8000)
    c.add_argument("--reload", action="store_true")
    c.set_defaults(fn=_cmd_serve)

    c = sub.add_parser("bom", help="check the hardware BOM and regenerate its totals block")
    c.set_defaults(fn=_cmd_bom)

    a = p.parse_args(argv)
    return int(a.fn(a))


if __name__ == "__main__":
    sys.exit(main())
