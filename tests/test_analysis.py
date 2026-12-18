"""EXP-008 feature analysis: the gain-shift helper is exact, development splits
never touch the test recordings, the decision rules do what they say, and the
confirmation step runs once."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from openrf import cli
from openrf.ml import analysis, common
from openrf.pipeline import features
from openrf.pipeline.corpus import generate_corpus
from openrf.sim.signals import generate


@pytest.mark.parametrize("gain_db", [-20.0, -3.0, 10.0])
def test_a_receiver_gain_change_moves_only_power_db(gain_db: float) -> None:
    rng = np.random.default_rng(3)
    sig = generate("QPSK", 16_384, 1e6, rng=rng).iq
    iq = 0.05 * sig + 0.01 * (rng.standard_normal(sig.size) + 1j * rng.standard_normal(sig.size))
    base = pd.DataFrame(features.extract(iq, 1e6))
    louder = pd.DataFrame(features.extract(iq * 10 ** (gain_db / 20), 1e6))
    pd.testing.assert_frame_equal(louder, features.shift_gain(base, gain_db), atol=1e-9, rtol=1e-9)
    assert (louder["power_db"] - base["power_db"]).round(9).eq(gain_db).all()


def test_shift_gain_returns_a_copy() -> None:
    df = pd.DataFrame({"power_db": [-12.0], "c42": [1.0]})
    out = features.shift_gain(df, 10.0)
    assert df["power_db"].iloc[0] == -12.0
    assert out["power_db"].iloc[0] == -2.0


def _frame(n_rec: int = 60, per_rec: int = 5) -> pd.DataFrame:
    return pd.DataFrame(
        {"recording_id": np.repeat([f"rec_{i:04d}" for i in range(n_rec)], per_rec)}
    )


def test_development_splits_never_use_the_test_recordings() -> None:
    df = _frame()
    s0 = common.group_split(df, 0)
    test_ids = set(s0.test["recording_id"])
    splits = analysis.development_splits(df, (0, 1, 2, 3, 4))
    for train, val in splits:
        assert not test_ids & set(train["recording_id"])
        assert not test_ids & set(val["recording_id"])
        assert not set(train["recording_id"]) & set(val["recording_id"])
    # Seed 0 is the EXP-001 split; other seeds really do reshuffle.
    assert set(splits[0][0]["recording_id"]) == set(s0.train["recording_id"])
    assert set(splits[0][1]["recording_id"]) == set(s0.val["recording_id"])
    assert set(splits[1][1]["recording_id"]) != set(splits[0][1]["recording_id"])
    dev = analysis.development_set(df)
    assert set(dev["recording_id"]) == set(s0.train["recording_id"]) | set(s0.val["recording_id"])


def _summary(
    all_: float, no_power: float, pca: dict[str, dict[int, float]]
) -> dict[str, dict[str, float]]:
    s = {"set:all": all_, "set:no_power": no_power}
    for name, sweep in pca.items():
        s.update({f"pca:{name}:{k}": v for k, v in sweep.items()})
    return {k: {"mean": v, "std": 0.0} for k, v in s.items()}


def _flat(n: int, v: float) -> dict[int, float]:
    return {k: v for k in range(2, n + 1)}


def test_rule_r1_drops_power_db_unless_it_earns_a_point() -> None:
    pca = {"all": _flat(14, 0.5), "no_power": _flat(13, 0.5)}
    d = analysis.decide(_summary(0.885, 0.880, pca))
    assert not d["keep_power_db"]
    assert "power_db" not in d["features"]
    d = analysis.decide(_summary(0.895, 0.880, pca))
    assert d["keep_power_db"]
    assert d["features"] == list(features.FEATURE_COLUMNS)


def test_rule_r2_uses_pca_only_when_it_beats_no_pca() -> None:
    sweep = _flat(13, 0.80)
    d = analysis.decide(_summary(0.85, 0.85, {"all": _flat(14, 0.8), "no_power": sweep}))
    assert d["pca_k"] is None
    # k = 9 is best, k = 7 is within half a point of it and still beats no PCA.
    sweep = {**sweep, 7: 0.858, 8: 0.856, 9: 0.861}
    d = analysis.decide(_summary(0.85, 0.85, {"all": _flat(14, 0.8), "no_power": sweep}))
    assert (d["pca_k"], d["best_pca_k_val"]) == (7, 9)
    assert d["config"] == "13 features, no power_db → PCA 7"


def test_confirmation_needs_a_frozen_decision_and_runs_once(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="freeze a decision"):
        analysis.exp008_confirm(tmp_path, out=tmp_path)
    exp = tmp_path / analysis.EXP_DIR_NAME
    exp.mkdir()
    (exp / "results.json").write_text(json.dumps({"confirmation": {"date": "2026-12-18"}}))
    with pytest.raises(RuntimeError, match="already scored"):
        analysis.exp008_confirm(tmp_path, out=tmp_path)


def test_exp008_end_to_end_on_a_tiny_corpus(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from openrf.pipeline.run import run_pipeline

    generate_corpus(tmp_path / "raw", n_recordings=30, n_samples=16_384, seed=11)
    run_pipeline(tmp_path)
    out = tmp_path / "experiments"
    r = analysis.exp008_feature_analysis(tmp_path, out=out, seeds=(0, 1))

    assert r["decision"]["config"].startswith(("all 14", "13 features"))
    no_power = [g["mean"] for g in r["gain_shift"]["no_power"]]
    assert len(set(no_power)) == 1, "a model without power_db must ignore receiver gain"
    assert [x["k"] for x in r["pca"]["all"]] == list(range(2, 15))
    assert r["confirmation"] is None
    assert {x["feature"] for x in r["drop_one"]} == set(features.FEATURE_COLUMNS)

    capsys.readouterr()
    assert cli.main(["--data", str(tmp_path), "experiments", "--only", "EXP-001", "--confirm"]) == 2

    conf = tmp_path / common.CONFIRM_SUBDIR
    generate_corpus(conf / "raw", n_recordings=8, n_samples=16_384, seed=12, id_prefix="conf")
    run_pipeline(conf)
    r = analysis.exp008_confirm(tmp_path, out=out)
    c = r["confirmation"]
    assert c["corpus"]["recordings"] == 8
    assert 0.0 <= c["frozen"]["accuracy"] <= 1.0
    lo, hi = c["frozen_minus_reference"]["ci95"]
    assert lo <= c["frozen_minus_reference"]["delta"] <= hi
    with pytest.raises(RuntimeError, match="already scored"):
        analysis.exp008_confirm(tmp_path, out=out)

    # Re-running development keeps the confirmation record, so --confirm still refuses.
    again = analysis.exp008_feature_analysis(tmp_path, out=out, seeds=(0, 1))
    assert again["confirmation"] == json.loads(json.dumps(c))
    with pytest.raises(RuntimeError, match="already scored"):
        analysis.exp008_confirm(tmp_path, out=out)


def test_a_changed_decision_cannot_reuse_the_confirmation_corpus(tmp_path: Path) -> None:
    path = tmp_path / "results.json"
    old = {
        "decision": {"features": ["c20"], "pca_k": None, "config": "1 features"},
        "confirmation": {"date": "2026-12-18"},
    }
    path.write_text(json.dumps(old))
    keys = ("features", "pca_k")
    assert common.carried_confirmation(path, old["decision"], keys) == old["confirmation"]
    changed = {**old["decision"], "pca_k": 3, "config": "1 features → PCA 3"}
    with pytest.raises(RuntimeError, match="cannot be confirmed"):
        common.carried_confirmation(path, changed, keys)
    path.write_text(json.dumps({**old, "confirmation": None}))
    assert common.carried_confirmation(path, changed, keys) is None
