"""Evaluation infrastructure (roadmap phase 1): the confirmation corpus,
recording-level bootstraps, paired comparisons, multi-seed summaries and the
test-use ledger."""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from openrf import cli
from openrf.io import sigmf
from openrf.ml import common
from openrf.pipeline.corpus import generate_corpus

ROOT = Path(__file__).resolve().parents[1]


def _windows(n_rec: int = 30, per_rec: int = 12, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    sizes = rng.integers(per_rec // 2, per_rec * 2, size=n_rec)
    return pd.DataFrame({"recording_id": np.repeat([f"rec_{i:04d}" for i in range(n_rec)], sizes)})


def _reference_bootstrap(
    df: pd.DataFrame, values: np.ndarray, n_boot: int = 2000, seed: int = 0
) -> tuple[float, float]:
    # The algorithm EXP-001 and EXP-007 used before it moved into common.py.
    per = df.assign(c=values).groupby("recording_id")["c"].agg(["sum", "count"]).to_numpy()
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(per), size=(n_boot, len(per)))
    acc = per[idx, 0].sum(axis=1) / per[idx, 1].sum(axis=1)
    return float(np.quantile(acc, 0.025)), float(np.quantile(acc, 0.975))


# ------------------------------------------------------------ bootstraps


def test_recording_bootstrap_reproduces_published_intervals() -> None:
    df = _windows()
    correct = (np.random.default_rng(1).random(len(df)) < 0.8).astype(np.int64)
    assert common.recording_bootstrap(df, correct) == _reference_bootstrap(df, correct)


def test_recording_bootstrap_rejects_misaligned_values() -> None:
    with pytest.raises(ValueError, match="values for"):
        common.recording_bootstrap(_windows(), np.ones(3))


def test_recording_bootstrap_is_wider_than_a_window_bootstrap() -> None:
    # Correctness is decided per recording (all right or all wrong), so windows
    # are not independent: resampling windows would understate the spread.
    df = _windows(n_rec=40)
    good = {f"rec_{i:04d}" for i in range(0, 40, 3)}
    correct = df["recording_id"].isin(good).to_numpy(dtype=np.float64)
    lo, hi = common.recording_bootstrap(df, correct)
    rng = np.random.default_rng(0)
    naive = [correct[rng.integers(0, len(correct), len(correct))].mean() for _ in range(2000)]
    assert hi - lo > 2 * (np.quantile(naive, 0.975) - np.quantile(naive, 0.025))


def test_paired_bootstrap_identical_models_is_not_significant() -> None:
    df = _windows()
    c = (np.random.default_rng(2).random(len(df)) < 0.7).astype(np.int64)
    r = common.paired_bootstrap(df, c, c)
    assert r["delta"] == 0.0
    assert r["ci95"] == (0.0, 0.0)
    assert r["significant"] is False


def test_paired_bootstrap_detects_a_clear_difference() -> None:
    df = _windows()
    rng = np.random.default_rng(3)
    a = (rng.random(len(df)) < 0.95).astype(np.int64)
    b = (rng.random(len(df)) < 0.55).astype(np.int64)
    r = common.paired_bootstrap(df, a, b)
    assert r["delta"] == pytest.approx(a.mean() - b.mean())
    assert r["ci95"][0] > 0
    assert r["significant"] is True


# ------------------------------------------------------------ multi-seed


def test_multi_seed_summarises_every_metric() -> None:
    out = common.multi_seed(lambda s: {"acc": 0.8 + 0.01 * s, "f1": 0.5}, seeds=(0, 1, 2, 3, 4))
    assert out["seeds"] == [0, 1, 2, 3, 4]
    assert out["summary"]["acc"]["mean"] == pytest.approx(0.82)
    assert out["summary"]["acc"]["std"] == pytest.approx(
        np.std([0.8, 0.81, 0.82, 0.83, 0.84], ddof=1)
    )
    assert out["summary"]["f1"] == {"mean": 0.5, "std": 0.0, "min": 0.5, "max": 0.5}
    assert out == common.multi_seed(lambda s: {"acc": 0.8 + 0.01 * s, "f1": 0.5})


def test_multi_seed_needs_a_seed() -> None:
    with pytest.raises(ValueError, match="no seeds"):
        common.multi_seed(lambda s: {"acc": 1.0}, seeds=())


# ------------------------------------------------------------ corpora


def test_assert_disjoint() -> None:
    a = pd.DataFrame({"recording_id": ["rec_0000", "rec_0000", "rec_0001"]})
    common.assert_disjoint(a, pd.DataFrame({"recording_id": ["conf_0000"]}))
    with pytest.raises(ValueError, match="rec_0001"):
        common.assert_disjoint(a, pd.DataFrame({"recording_id": ["rec_0001"]}))


def test_id_prefix_names_recordings_without_changing_the_signal(tmp_path: Path) -> None:
    a = generate_corpus(tmp_path / "a", n_recordings=3, n_samples=4096, seed=5)
    b = generate_corpus(tmp_path / "b", n_recordings=3, n_samples=4096, seed=5, id_prefix="conf")
    assert [s.recording_id for s in b] == ["conf_0000", "conf_0001", "conf_0002"]
    for sa, sb in zip(a, b, strict=True):
        assert sa.modulation == sb.modulation and sa.snr_db == sb.snr_db
        xa = sigmf.load(tmp_path / "a" / f"{sa.recording_id}.sigmf-meta").read()
        xb = sigmf.load(tmp_path / "b" / f"{sb.recording_id}.sigmf-meta").read()
        np.testing.assert_array_equal(xa, xb)


def test_confirmation_corpus_is_disjoint_and_write_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    generate_corpus(tmp_path / "raw", n_recordings=4, n_samples=16_384, seed=1)
    assert cli.main(["--data", str(tmp_path), "pipeline"]) == 0
    with pytest.raises(FileNotFoundError, match="make confirm"):
        common.load_confirmation(tmp_path)

    args = ["--data", str(tmp_path), "confirm-corpus", "--n", "4", "--samples", "16384"]
    assert cli.main(args) == 0
    conf = common.load_confirmation(tmp_path)
    assert conf["recording_id"].str.startswith("conf_").all()
    assert conf["recording_id"].nunique() == 4

    capsys.readouterr()
    assert cli.main(args) == 1
    assert "refusing to overwrite" in capsys.readouterr().out


def test_confirmation_with_the_main_seed_is_rejected_whatever_its_name(tmp_path: Path) -> None:
    # Same seed, different prefix: new names, identical samples. A name-based
    # check would pass this; the checksum check must not.
    from openrf.pipeline.run import run_pipeline

    generate_corpus(tmp_path / "raw", n_recordings=3, n_samples=16_384, seed=7)
    run_pipeline(tmp_path)
    conf = tmp_path / common.CONFIRM_SUBDIR
    generate_corpus(conf / "raw", n_recordings=3, n_samples=16_384, seed=7, id_prefix="conf")
    run_pipeline(conf)
    with pytest.raises(ValueError, match="share samples"):
        common.load_confirmation(tmp_path)


# ------------------------------------------------------------ ledger


def test_every_experiment_is_in_the_test_use_ledger() -> None:
    register = (ROOT / "experiments" / "REGISTER.md").read_text()
    ledger = register.split("## Test-use ledger", 1)[1].split("\n## ", 1)[0]
    in_ledger = set(re.findall(r"EXP-\d{3}", ledger))
    with_results = {p.parent.name[:7] for p in (ROOT / "experiments").glob("EXP-*/results.json")}
    assert with_results <= in_ledger, f"missing from ledger: {sorted(with_results - in_ledger)}"
