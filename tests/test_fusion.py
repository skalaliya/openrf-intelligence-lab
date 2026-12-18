"""EXP-010: the carrier-offset estimator resolves its aliasing, checkpoints are
verified before they are scored, learning-curve subsets are nested, and the
confirmation corpus is scored once from the saved checkpoints."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

torch = pytest.importorskip("torch")

from openrf.ml import common, fusion  # noqa: E402
from openrf.ml.deep import TrainConfig  # noqa: E402
from openrf.pipeline.corpus import generate_corpus  # noqa: E402
from openrf.sim.signals import generate  # noqa: E402

pytestmark = pytest.mark.dl


def _qpsk_windows(offsets: list[float], n: int = 4096) -> np.ndarray:
    rng = np.random.default_rng(0)
    out = []
    for f in offsets:
        z = generate("QPSK", n, 1.0, sps=8, rng=rng).iq
        z = z * np.exp(2j * np.pi * f * np.arange(n) + 1j * rng.uniform(0, 2 * np.pi))
        z = z + 0.05 * (rng.standard_normal(n) + 1j * rng.standard_normal(n))
        z = z / np.sqrt(np.mean(np.abs(z) ** 2))
        out.append(np.stack((z.real, z.imag)))
    return np.asarray(out, dtype=np.float32)


@pytest.mark.parametrize("f", [0.0, 0.03, -0.09, 0.14, -0.14])
def test_coarse_cfo_recovers_qpsk_offsets_including_aliased_ones(f: float) -> None:
    # 4 x 0.14 = 0.56 cycles/sample is past Nyquist: the fourth-power line alone
    # would report -0.11. The spectral centroid must pick the right alias.
    est = fusion.coarse_cfo(_qpsk_windows([f]))[0]
    assert est == pytest.approx(f, abs=2 / (4 * 4096))


def test_cfo_correction_moves_the_qpsk_line_to_dc() -> None:
    corrected = fusion.correct_cfo(_qpsk_windows([0.12, -0.07, 0.02]))
    assert np.abs(fusion.coarse_cfo(corrected)).max() < 2 / (4 * 4096)
    assert corrected.dtype == np.float32


def test_fusion_model_takes_cumulants_alongside_iq() -> None:
    m = fusion.FusionCNN(7)
    out = m(torch.randn(4, 2, 4096), torch.randn(4, 3))
    assert out.shape == (4, 7)


def test_checkpoints_are_verified_before_use(tmp_path: Path) -> None:
    from sklearn.preprocessing import StandardScaler

    model = fusion.FusionCNN(7)
    scaler = StandardScaler().fit(np.random.default_rng(0).normal(size=(20, 3)))
    path = tmp_path / "fusion.pt"
    sha = fusion.save_checkpoint(path, model, scaler)
    loaded, sc = fusion.load_checkpoint(path, sha, "fusion", 7)
    assert sc is not None
    np.testing.assert_allclose(sc.mean_, scaler.mean_)
    for k, v in model.state_dict().items():
        assert torch.equal(v, loaded.state_dict()[k])
    path.write_bytes(path.read_bytes() + b"x")
    with pytest.raises(RuntimeError, match="does not match"):
        fusion.load_checkpoint(path, sha, "fusion", 7)


def _inputs(n_rec: int = 40, per: int = 3) -> fusion.Inputs:
    frame = pd.DataFrame(
        {
            "recording_id": np.repeat([f"rec_{i:04d}" for i in range(n_rec)], per),
            "modulation": "QPSK",
        }
    )
    x = np.zeros((len(frame), 2, 8), dtype=np.float32)
    return fusion.Inputs(frame, x, x, np.zeros(len(frame), dtype=np.int64))


def test_learning_curve_subsets_are_nested_and_stop_split_is_grouped() -> None:
    tr = _inputs()
    quarter = set(fusion.nested_subset(tr, 0.25, 3).frame["recording_id"])
    half = set(fusion.nested_subset(tr, 0.5, 3).frame["recording_id"])
    assert quarter < half
    assert (len(quarter), len(half)) == (10, 20)
    fit, stop = fusion.stop_split(tr, 0)
    assert not set(fit.frame["recording_id"]) & set(stop.frame["recording_id"])
    assert len(fit.frame) + len(stop.frame) == len(tr.frame)


def test_exp010_end_to_end_on_a_tiny_corpus(tmp_path: Path) -> None:
    from openrf.pipeline.run import run_pipeline

    generate_corpus(tmp_path / "raw", n_recordings=30, n_samples=16_384, seed=31)
    run_pipeline(tmp_path)
    out, ckpt = tmp_path / "experiments", tmp_path / "models"
    cfg = TrainConfig(epochs=1, batch_size=32, device="cpu")
    r = fusion.exp010_closing_the_gaps(
        tmp_path, out=out, cfg=cfg, seeds=(0,), fractions=(0.5,), checkpoint_dir=ckpt, log=None
    )
    assert set(r["accuracy"]) == set(fusion.ARMS)
    assert set(r["decision"]["checkpoints"]) == set(fusion.DEEP_ARMS)
    assert [p["fraction"] for p in r["learning_curve"]["fusion"]] == [0.5, 1.0]
    assert r["confirmation"] is None

    conf = tmp_path / common.CONFIRM_SUBDIR
    generate_corpus(conf / "raw", n_recordings=6, n_samples=16_384, seed=32, id_prefix="conf")
    run_pipeline(conf)
    c = fusion.exp010_confirm(tmp_path, out=out, checkpoint_dir=ckpt, device="cpu")["confirmation"]
    assert c["corpus"]["recordings"] == 6
    lo, hi = c["P1"]["ci95"]
    assert lo <= c["P1"]["delta"] <= hi
    with pytest.raises(RuntimeError, match="already scored"):
        fusion.exp010_confirm(tmp_path, out=out, checkpoint_dir=ckpt, device="cpu")
    saved = json.loads((out / fusion.EXP_DIR_NAME / "results.json").read_text())
    assert saved["confirmation"]["date"] == c["date"]

    # Diagnostics re-score the frozen models on validation and only add a key.
    d = fusion.exp010_diagnostics(tmp_path, out=out, checkpoint_dir=ckpt, device="cpu")
    v = d["validation_diagnostics"]
    assert v["reproduced_within"] == 0.0
    for arm in fusion.ARMS:
        assert sum(map(sum, v["confusion_matrix"][arm])) == v["windows"]
        assert sum(b["windows"] for b in v["accuracy_by_snr"][arm]) == v["windows"]
    assert {k: d[k] for k in saved} == saved
    # A recorded accuracy the models cannot reproduce stops it before writing.
    path = out / fusion.EXP_DIR_NAME / "results.json"
    bad = json.loads(path.read_text())
    bad["multi_seed"]["per_seed"][0]["acc:fusion"] += 0.05
    path.write_text(json.dumps(bad))
    with pytest.raises(RuntimeError, match="nothing written"):
        fusion.exp010_diagnostics(tmp_path, out=out, checkpoint_dir=ckpt, device="cpu")
    assert json.loads(path.read_text()) == bad
