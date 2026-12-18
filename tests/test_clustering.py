"""EXP-009 clustering: the scores behave on data whose answer is known, k is
chosen without labels, and the confirmation corpus is scored once."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from openrf.ml import clustering, common
from openrf.pipeline.corpus import generate_corpus


def _two_blobs(n: int = 200, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    z = np.vstack([rng.normal(-4, 1, (n, 2)), rng.normal(4, 1, (n, 2))])
    return z, np.repeat([0, 1], n)


def test_perfect_clusters_score_one_and_beat_the_random_baseline() -> None:
    _, truth = _two_blobs()
    s = clustering.score(1 - truth, truth, np.random.default_rng(0))  # names do not matter
    assert s["ari"] == pytest.approx(1.0)
    assert s["nmi"] == pytest.approx(1.0)
    assert s["purity"] == pytest.approx(1.0)
    assert abs(s["ari_random"]) < 0.02
    assert s["nmi_lift"] > 0.95
    assert s["purity_random"] == pytest.approx(0.5, abs=0.05)


def test_random_clusters_score_like_the_baseline() -> None:
    rng = np.random.default_rng(1)
    truth = rng.integers(0, 3, 3000)
    s = clustering.score(rng.integers(0, 5, 3000), truth, rng)
    assert abs(s["ari"]) < 0.01
    assert abs(s["nmi_lift"]) < 0.01


def test_purity_counts_each_clusters_majority() -> None:
    pred = np.array([0, 0, 0, 1, 1, 1])
    truth = np.array([5, 5, 6, 6, 6, 6])
    assert clustering.purity(pred, truth) == pytest.approx(5 / 6)


def test_k_is_chosen_without_labels_and_finds_two_blobs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clustering, "K_RANGE", tuple(range(2, 8)))
    z, _ = _two_blobs()
    sel = clustering.select_k(z, seed=0)
    assert sel["k_kmeans"] == 2
    assert sel["k_gmm"] == 2
    assert set(sel["models"]) == set(clustering.METHODS)


def test_frozen_k_is_the_most_common_choice_ties_to_smaller() -> None:
    rows = [{"k:kmeans": k} for k in (5, 9, 9, 5, 12)]
    assert clustering.frozen_k(rows, "kmeans") == 5
    rows = [{"k:kmeans": k} for k in (9, 9, 9, 5, 12)]
    assert clustering.frozen_k(rows, "kmeans") == 9


def test_verdict_needs_snr_to_win_on_both_measures() -> None:
    def summ(snr_ari: float, mod_ari: float, snr_lift: float, mod_lift: float) -> dict:
        vals = {
            "kmeans:snr_bin:ari": snr_ari,
            "kmeans:modulation:ari": mod_ari,
            "kmeans:snr_bin:nmi_lift": snr_lift,
            "kmeans:modulation:nmi_lift": mod_lift,
        }
        return {k: {"mean": v} for k, v in vals.items()}

    assert clustering.verdict(summ(0.4, 0.1, 0.5, 0.3), "kmeans")["supported"]
    v = clustering.verdict(summ(0.4, 0.1, 0.2, 0.3), "kmeans")
    assert v["snr_beats_modulation_ari"] and not v["supported"]


def test_targets_encode_three_labellings() -> None:
    df = pd.DataFrame(
        {
            "modulation": ["QPSK", "BPSK", "QPSK"],
            "snr_db": [-3.0, 12.0, 24.0],
            "interference": [False, True, False],
        }
    )
    t = clustering.targets(df)
    assert t["modulation"].tolist() == [1, 0, 1]
    assert t["snr_bin"].tolist() == [0, 3, 5]
    assert t["interference"].tolist() == [0, 1, 0]


def test_figure_is_valid_svg_with_four_panels() -> None:
    rng = np.random.default_rng(0)
    n = 50
    fig = {
        "x": rng.normal(size=n).tolist(),
        "y": rng.normal(size=n).tolist(),
        "modulation": rng.choice(["BPSK", "QPSK"], n).tolist(),
        "snr_bin": rng.choice(["(0, 5]", "(5, 10]"], n).tolist(),
        "interference": rng.choice(["clean", "interferer"], n).tolist(),
        "kmeans": rng.choice(["cluster 0", "cluster 1"], n).tolist(),
    }
    root = ET.fromstring(clustering.render_svg(fig))
    ns = "{http://www.w3.org/2000/svg}"
    assert len(root.findall(f"{ns}g")) == 4
    assert len(root.findall(f".//{ns}circle")) == 4 * n + 4 * 2


def test_exp009_end_to_end_on_a_tiny_corpus(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from openrf.pipeline.run import run_pipeline

    monkeypatch.setattr(clustering, "K_RANGE", tuple(range(2, 8)))
    generate_corpus(tmp_path / "raw", n_recordings=30, n_samples=16_384, seed=21)
    run_pipeline(tmp_path)
    out = tmp_path / "experiments"
    r = clustering.exp009_clustering(tmp_path, out=out, seeds=(0, 1))
    assert set(r["scores"]) == set(clustering.METHODS)
    assert r["confirmation"] is None
    assert (out / clustering.EXP_DIR_NAME / "figure.svg").exists()
    for s in r["scores"]["kmeans"].values():
        assert -1.0 <= s["ari"]["mean"] <= 1.0

    conf = tmp_path / common.CONFIRM_SUBDIR
    generate_corpus(conf / "raw", n_recordings=6, n_samples=16_384, seed=22, id_prefix="conf")
    run_pipeline(conf)
    c = clustering.exp009_confirm(tmp_path, out=out)["confirmation"]
    assert c["corpus"]["recordings"] == 6
    with pytest.raises(RuntimeError, match="already scored"):
        clustering.exp009_confirm(tmp_path, out=out)
    again = clustering.exp009_clustering(tmp_path, out=out, seeds=(0, 1))
    assert again["confirmation"] == json.loads(json.dumps(c))
