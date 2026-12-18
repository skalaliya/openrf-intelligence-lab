"""End-to-end: corpus -> pipeline -> experiments -> export-web, through the real CLI.

Every stage runs in its own process (``python -m openrf.cli``) against a temporary
directory, exactly as a user would run it, and nothing in the repository is written:
the test hashes ``experiments/`` and ``web/public/data`` before and after.

Determinism: the whole chain runs twice, in two directories and two sets of processes.
Every output must be byte-identical apart from an explicit list of timing fields.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from jsonschema import Draft202012Validator, ValidationError

from openrf.io import sigmf
from openrf.pipeline.features import FEATURE_COLUMNS

pytestmark = pytest.mark.e2e

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "schemas" / "experiments.schema.json").read_text())
TIMING_KEYS = {"fit_predict_s", "window_load_s", "timings_s", "total_s"}
"""Wall-clock fields: the only values allowed to differ between two identical runs."""
FAST_EXPERIMENTS = {
    "EXP-001-modulation-classification",
    "EXP-002-window-leakage",
    "EXP-003-snr-estimation",
    "EXP-004-interference-detection",
    "EXP-005-link-validation",
}


def openrf(*args: str) -> str:
    r = subprocess.run(
        [sys.executable, "-m", "openrf.cli", *args],
        capture_output=True,
        text=True,
        cwd=ROOT,
        timeout=600,
    )
    assert r.returncode == 0, f"openrf {' '.join(args)} failed:\n{r.stdout}\n{r.stderr}"
    return r.stdout


def strict_json(path: Path) -> Any:
    """Parse as a browser would: NaN and Infinity are not JSON."""

    def refuse(token: str) -> None:
        raise ValueError(f"{path.name} contains {token}, which JSON.parse rejects")

    return json.loads(path.read_text(), parse_constant=refuse)


def run_chain(root: Path) -> Path:
    data, exp, web = root / "data", root / "experiments", root / "web"
    openrf("--data", str(data), "corpus", "--n", "40", "--samples", "16384", "--seed", "7")
    openrf("--data", str(data), "pipeline")
    openrf("--data", str(data), "experiments", "--fast", "--out", str(exp))
    openrf("--data", str(data), "export-web", "--experiments", str(exp), "--out", str(web))
    return root


def tree_hash(*dirs: Path) -> str:
    h = hashlib.sha256()
    for d in dirs:
        for p in sorted(d.rglob("*")):
            if p.is_file():
                h.update(str(p.relative_to(ROOT)).encode())
                h.update(p.read_bytes())
    return h.hexdigest()


def strip_timing(o: Any) -> Any:
    if isinstance(o, dict):
        return {k: strip_timing(v) for k, v in o.items() if k not in TIMING_KEYS}
    if isinstance(o, list):
        return [strip_timing(v) for v in o]
    return o


@pytest.fixture(scope="module")
def chains(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    guarded = (ROOT / "experiments", ROOT / "web" / "public" / "data")
    before = tree_hash(*guarded)
    a = run_chain(tmp_path_factory.mktemp("chain_a"))
    b = run_chain(tmp_path_factory.mktemp("chain_b"))
    assert tree_hash(*guarded) == before, "the end-to-end chain wrote into the repository"
    return a, b


# --- one chain: every stage produced what the next one needs -----------------


def test_manifest_checksums_match_the_raw_files(chains: tuple[Path, Path]) -> None:
    data = chains[0] / "data"
    m = strict_json(data / "processed" / "manifest.json")
    assert m["n_recordings"] == 40 and m["validation"]["FAIL"] == 0
    assert len(m["sha256"]) == 40
    for rid, digest in m["sha256"].items():
        assert sigmf.sha256_file(data / "raw" / f"{rid}.sigmf-data") == digest


def test_feature_table_is_complete_and_finite(chains: tuple[Path, Path]) -> None:
    f = pd.read_parquet(chains[0] / "data" / "processed" / "features.parquet")
    assert len(f) == 40 * 7 and f["recording_id"].nunique() == 40
    assert np.isfinite(f[list(FEATURE_COLUMNS)].to_numpy()).all()
    assert set(f["provenance"]) == {"SIMULATED"}


def test_every_results_file_is_strict_json_and_matches_the_schema(
    chains: tuple[Path, Path],
) -> None:
    exp = chains[0] / "experiments"
    found = {p.parent.name: strict_json(p) for p in exp.glob("EXP-*/results.json")}
    assert set(found) == FAST_EXPERIMENTS
    Draft202012Validator(SCHEMA).validate(found)


def test_exported_bundle_matches_the_schema(chains: tuple[Path, Path]) -> None:
    web = chains[0] / "web"
    bundle = strict_json(web / "experiments.json")
    assert set(bundle) == FAST_EXPERIMENTS
    Draft202012Validator(SCHEMA).validate(bundle)
    manifest = strict_json(web / "manifest.json")
    assert "sha256" not in manifest and manifest["n_windows"] == 40 * 7
    q = strict_json(web / "quarantine.json")
    assert q["n"] == 40 and q["PASS"] + q["WARN"] == 40
    assert (web / "features_sample.csv").read_text().startswith("recording_id,")


# --- two chains: same seed, same bytes ---------------------------------------


def test_corpus_and_features_are_byte_identical(chains: tuple[Path, Path]) -> None:
    a, b = (c / "data" for c in chains)
    for rel in ("processed/features.parquet", "processed/recordings.parquet"):
        assert (a / rel).read_bytes() == (b / rel).read_bytes(), rel
    raw_a = {p.name: p.read_bytes() for p in (a / "raw").iterdir()}
    raw_b = {p.name: p.read_bytes() for p in (b / "raw").iterdir()}
    assert raw_a == raw_b


def test_results_are_identical_apart_from_timing(chains: tuple[Path, Path]) -> None:
    a, b = chains
    files = sorted(p.relative_to(a) for p in (a / "experiments").glob("EXP-*/results.json"))
    files += [Path("data/processed/manifest.json"), Path("web/experiments.json")]
    for rel in files:
        ra, rb = strict_json(a / rel), strict_json(b / rel)
        assert strip_timing(ra) == strip_timing(rb), f"{rel} differs between identical runs"
    # Byte-identical once timing is gone: no paths, dates or ordering leak into results.
    for rel in files[:-2]:
        ta = json.dumps(strip_timing(strict_json(a / rel)), sort_keys=False)
        tb = json.dumps(strip_timing(strict_json(b / rel)), sort_keys=False)
        assert ta == tb and str(a) not in ta


# --- the schema is a real contract -------------------------------------------


def test_committed_bundle_matches_the_schema() -> None:
    bundle = strict_json(ROOT / "web" / "public" / "data" / "experiments.json")
    Draft202012Validator(SCHEMA).validate(bundle)


@pytest.mark.parametrize(
    ("exp", "key"),
    [
        ("EXP-001-modulation-classification", "metrics"),
        ("EXP-005-link-validation", "ber_curves"),
        ("EXP-010-closing-the-gaps", "confirmation"),
    ],
)
def test_schema_rejects_a_bundle_missing_a_field_the_page_reads(exp: str, key: str) -> None:
    bundle = strict_json(ROOT / "web" / "public" / "data" / "experiments.json")
    del bundle[exp][key]
    with pytest.raises(ValidationError):
        Draft202012Validator(SCHEMA).validate(bundle)


def test_schema_rejects_a_mismatched_id() -> None:
    bundle = strict_json(ROOT / "web" / "public" / "data" / "experiments.json")
    bundle["EXP-002-window-leakage"]["id"] = "EXP-003"
    with pytest.raises(ValidationError):
        Draft202012Validator(SCHEMA).validate(bundle)


# --- guards on the CLI -------------------------------------------------------


def test_fast_refuses_to_write_into_the_committed_reports() -> None:
    r = subprocess.run(
        [sys.executable, "-m", "openrf.cli", "experiments", "--fast"],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert r.returncode == 2 and "--fast needs --out" in r.stdout


def test_undefined_metrics_are_written_as_null(tmp_path: Path) -> None:
    from openrf.ml.common import write_results

    write_results(tmp_path, {"auc": float("nan"), "xs": [np.float64("inf"), 1.0]}, "")
    assert strict_json(tmp_path / "results.json") == {"auc": None, "xs": [None, 1.0]}
