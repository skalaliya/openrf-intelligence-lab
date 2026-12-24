"""EXP-010: closing the EXP-007 gaps.

EXP-007 left three questions open, each answered on one split of the main
test set:

1. **Does the spectrogram CNN really beat the SVM?** EXP-007 found +5.7 points
   with a 95 % interval of −0.6 to +12.9.
2. **Can the QPSK / 16-QAM confusion be fixed?** The spectrogram CNN mixes up
   those two classes, because a magnitude spectrogram discards phase. The
   cumulants ``c20``, ``c40`` and ``c42`` were built to separate them, so a
   *fusion* model feeds both to one classifier.
3. **Was the raw-I/Q ResNet held back by carrier offset?** It is retrained two
   ways: on windows with a coarse carrier-offset correction, and with random
   frequency-shift augmentation.

Data discipline is the same as EXP-008 and EXP-009:

- Five re-splits of the development recordings. The main test split is never
  used.
- Within each split, early stopping uses a held-out 15 % of the *training*
  recordings. Validation is therefore a clean comparison set for every model,
  the SVM included.
- Each seed's best checkpoint is saved and its sha256 recorded in
  ``results.json``.
- :func:`exp010_confirm` scores those exact checkpoints once on the
  confirmation corpus; it does not retrain.

Primary comparisons, fixed before any run (:data:`PRIMARY`):

P1
    spectrogram CNN − SVM (13 features): a paired recording-bootstrap
    interval on the confirmation corpus. Each window's correctness is
    averaged over the five seeds' models.
P2
    fusion recall on QPSK and on 16-QAM is at least 0.8, and the fusion
    model's mean recall over the other five classes is no more than 1 point
    below the spectrogram CNN's.
P3
    the better offset-invariant ResNet (CFO-corrected or frequency-shift
    augmented) is within 1 point of the SVM or above it, which re-tests
    EXP-007's hypothesis 1.

Requires the optional ``dl`` dependency group.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from torch import Tensor, nn

from openrf.ml.analysis import NO_POWER, development_set, development_splits
from openrf.ml.common import (
    CONFIRM_SUBDIR,
    EXPERIMENTS_DIR,
    ROOT,
    SEEDS,
    X,
    carried_confirmation,
    confirmation_guard,
    load_confirmation,
    load_features,
    md_table,
    multi_seed,
    paired_bootstrap,
    recording_bootstrap,
    write_results,
)
from openrf.ml.deep import (
    IQResNet,
    SpectrogramCNN,
    TrainConfig,
    load_windows,
    log_spectrogram,
    n_params,
    predict,
)
from openrf.ml.deep import train as train_model
from openrf.pipeline.features import FEATURE_COLUMNS

EXP_DIR_NAME = "EXP-010-closing-the-gaps"
CHECKPOINT_DIR = ROOT / "data" / "models" / "EXP-010"
# A re-scored validation accuracy may differ from the recorded one by at most one
# window in a thousand (GPU kernels are not bit-reproducible).
REPRODUCE_TOL = 1e-3
CUMULANTS: tuple[str, ...] = ("c20", "c40", "c42")
MAX_CFO = 0.15  # cycles/sample: the corpus draws offsets of up to ±150 kHz at 1 MHz
STOP_FRACTION = 0.15
FRACTIONS: tuple[float, ...] = (0.25, 0.5)
CURVE_ARMS = ("svm_13", "spectrogram_cnn", "fusion")
DEEP_ARMS = ("spectrogram_cnn", "fusion", "iq_resnet", "iq_resnet_cfo", "iq_resnet_shift")
SVM_ARMS: dict[str, tuple[str, ...]] = {"svm_13": NO_POWER, "svm_14": FEATURE_COLUMNS}
ARMS = (*SVM_ARMS, *DEEP_ARMS)
PAIR_CLASSES = ("QPSK", "QAM16")
MARGIN = 0.01
PRIMARY = {
    "P1": "spectrogram_cnn − svm_13, paired recording bootstrap on the confirmation corpus",
    "P2": "fusion recall ≥ 0.8 on QPSK and on QAM16, and mean recall on the other five "
    "classes ≥ the spectrogram CNN's − 1 point",
    "P3": "max(iq_resnet_cfo, iq_resnet_shift) accuracy ≥ svm_13 − 1 point",
}
ARM_NAMES = {
    "svm_13": "SVM, 13 features (EXP-008)",
    "svm_14": "SVM, 14 features (EXP-001)",
    "spectrogram_cnn": "Spectrogram CNN",
    "fusion": "Fusion: spectrogram CNN + c20/c40/c42",
    "iq_resnet": "Raw-I/Q ResNet",
    "iq_resnet_cfo": "Raw-I/Q ResNet, CFO-corrected input",
    "iq_resnet_shift": "Raw-I/Q ResNet, frequency-shift augmentation",
}


# ------------------------------------------------------------ signal prep


def coarse_cfo(x: np.ndarray) -> np.ndarray:
    """Coarse carrier offset of each window, in cycles/sample.

    The fourth power of a QPSK or 16-QAM signal has a spectral line at four
    times the carrier offset. Reading that line gives the offset only modulo
    1/4 cycle/sample: 4 × 0.15 = 0.6 cycles/sample is past Nyquist, so an
    offset of 0.14 aliases to −0.11. The ambiguity is resolved by taking the
    candidate (line/4 + m/4, m ∈ {−1, 0, 1}) closest to the power-weighted
    spectral centroid, which is an unbiased but noisy offset estimate for any
    spectrum that is symmetric about its carrier.

    For FSK, FM, AM and OOK there is no clean fourth-power line. For those
    classes the "correction" is just a label-free deterministic transform,
    applied identically to every window.
    """
    z = x[:, 0].astype(np.float64) + 1j * x[:, 1].astype(np.float64)
    n = z.shape[1]
    freqs = np.fft.fftfreq(n)
    line = freqs[np.argmax(np.abs(np.fft.fft(z**4, axis=1)), axis=1)] / 4
    power = np.abs(np.fft.fft(z, axis=1)) ** 2
    centroid = (power * freqs).sum(axis=1) / power.sum(axis=1)
    cands = line[:, None] + np.array([-0.25, 0.0, 0.25])[None, :]
    best = np.argmin(np.abs(cands - centroid[:, None]), axis=1)
    est: np.ndarray = cands[np.arange(len(z)), best]
    return est


def correct_cfo(x: np.ndarray, chunk: int = 512) -> np.ndarray:
    """Remove each window's :func:`coarse_cfo` estimate (in chunks, to bound memory)."""
    out = np.empty_like(x, dtype=np.float32)
    n = np.arange(x.shape[2])
    for i in range(0, len(x), chunk):
        xb = x[i : i + chunk]
        f = coarse_cfo(xb)
        z = (xb[:, 0] + 1j * xb[:, 1]) * np.exp(-2j * np.pi * f[:, None] * n[None, :])
        out[i : i + chunk, 0] = z.real
        out[i : i + chunk, 1] = z.imag
    return out


# ----------------------------------------------------------------- model


class FusionCNN(nn.Module):
    """The EXP-007 spectrogram CNN with engineered features joined before the
    classifier head. Spectrogram pooling gives 8·width values; a small MLP
    lifts the standardised cumulants to 16, and the head sees both."""

    def __init__(self, n_classes: int, n_aux: int = len(CUMULANTS), width: int = 16) -> None:
        super().__init__()
        self.cnn = SpectrogramCNN(n_classes, width)
        self.aux = nn.Sequential(nn.Linear(n_aux, 16), nn.ReLU())
        self.head = nn.Sequential(nn.Dropout(0.2), nn.Linear(8 * width + 16, n_classes))

    def forward(self, x: Tensor, aux: Tensor) -> Tensor:
        h = self.cnn.features(log_spectrogram(x))
        pooled = torch.cat((h.mean(dim=(2, 3)), h.amax(dim=(2, 3))), dim=1)
        out: Tensor = self.head(torch.cat((pooled, self.aux(aux)), dim=1))
        return out


def build(arm: str, n_classes: int) -> nn.Module:
    if arm == "fusion":
        return FusionCNN(n_classes)
    if arm == "spectrogram_cnn":
        return SpectrogramCNN(n_classes)
    return IQResNet(n_classes)


def arm_config(arm: str, cfg: TrainConfig) -> TrainConfig:
    return replace(cfg, freq_shift_max=MAX_CFO) if arm == "iq_resnet_shift" else cfg


# ----------------------------------------------------------------- data


@dataclass(slots=True)
class Inputs:
    """Everything a model needs for a set of windows, aligned row for row."""

    frame: pd.DataFrame
    iq: np.ndarray
    iq_cfo: np.ndarray
    y: np.ndarray

    def take(self, mask: np.ndarray) -> Inputs:
        return Inputs(self.frame[mask], self.iq[mask], self.iq_cfo[mask], self.y[mask])

    def x(self, arm: str) -> np.ndarray:
        return self.iq_cfo if arm == "iq_resnet_cfo" else self.iq


def inputs(frame: pd.DataFrame, iq: np.ndarray, labels: list[str]) -> Inputs:
    to_idx = {lab: i for i, lab in enumerate(labels)}
    y = frame["modulation"].map(to_idx).to_numpy(np.int64)
    return Inputs(frame.reset_index(drop=True), iq, correct_cfo(iq), y)


def _ids_mask(frame: pd.DataFrame, ids: set[str]) -> np.ndarray:
    mask: np.ndarray = frame["recording_id"].isin(ids).to_numpy()
    return mask


def stop_split(train: Inputs, seed: int) -> tuple[Inputs, Inputs]:
    """Hold out 15 % of the training recordings for early stopping."""
    gss = GroupShuffleSplit(n_splits=1, test_size=STOP_FRACTION, random_state=100 + seed)
    fit_idx, _ = next(gss.split(train.frame, groups=train.frame["recording_id"]))
    fit = np.zeros(len(train.frame), dtype=bool)
    fit[fit_idx] = True
    return train.take(fit), train.take(~fit)


def nested_subset(train: Inputs, fraction: float, seed: int) -> Inputs:
    """The first ``fraction`` of a seeded ordering of training recordings, so
    the 25 % subset is contained in the 50 % subset."""
    ids = np.array(sorted(train.frame["recording_id"].unique()))
    order = np.random.default_rng(1000 + seed).permutation(ids)
    keep = set(order[: max(2, round(fraction * len(ids)))])
    return train.take(_ids_mask(train.frame, keep))


# ------------------------------------------------------------- training


def _svm() -> Pipeline:
    return make_pipeline(StandardScaler(), SVC(C=10, gamma="scale"))


def _aux(frame: pd.DataFrame, scaler: StandardScaler) -> np.ndarray:
    out: np.ndarray = scaler.transform(X(frame, CUMULANTS)).astype(np.float32)
    return out


def fit_arm(
    arm: str, train: Inputs, seed: int, cfg: TrainConfig, n_classes: int
) -> tuple[Any, StandardScaler | None, dict[str, Any]]:
    """Train one arm. Returns the model, the cumulant scaler (fusion only) and
    training metadata."""
    if arm in SVM_ARMS:
        t0 = time.perf_counter()
        svm = _svm().fit(X(train.frame, SVM_ARMS[arm]), train.y)
        return svm, None, {"fit_s": time.perf_counter() - t0}
    fit, stop = stop_split(train, seed)
    scaler = StandardScaler().fit(X(fit.frame, CUMULANTS)) if arm == "fusion" else None
    torch.manual_seed(seed)
    model = build(arm, n_classes)
    res = train_model(
        model,
        fit.x(arm),
        fit.y,
        stop.x(arm),
        stop.y,
        replace(arm_config(arm, cfg), seed=seed),
        aux_tr=None if scaler is None else _aux(fit.frame, scaler),
        aux_val=None if scaler is None else _aux(stop.frame, scaler),
    )
    meta = {
        "fit_s": res.train_s,
        "best_epoch": res.best_epoch,
        "epochs_run": len(res.history),
        "stop_accuracy": res.best_val_accuracy,
        "parameters": n_params(res.model),
    }
    return res.model, scaler, meta


def predict_arm(
    arm: str, model: Any, scaler: StandardScaler | None, data: Inputs, device: str
) -> np.ndarray:
    if arm in SVM_ARMS:
        out: np.ndarray = model.predict(X(data.frame, SVM_ARMS[arm]))
        return out
    aux = None if scaler is None else _aux(data.frame, scaler)
    return predict(model, data.x(arm), aux=aux, device=device)


def _state_bytes(model: nn.Module, scaler: StandardScaler | None) -> bytes:
    buf = io.BytesIO()
    payload: dict[str, Any] = {"state_dict": {k: v.cpu() for k, v in model.state_dict().items()}}
    if scaler is not None:
        payload["aux_mean"] = torch.from_numpy(scaler.mean_.copy())
        payload["aux_scale"] = torch.from_numpy(scaler.scale_.copy())
    torch.save(payload, buf)
    return buf.getvalue()


def save_checkpoint(path: Path, model: nn.Module, scaler: StandardScaler | None) -> str:
    data = _state_bytes(model, scaler)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def load_checkpoint(
    path: Path, sha256: str, arm: str, n_classes: int
) -> tuple[nn.Module, StandardScaler | None]:
    data = path.read_bytes()
    got = hashlib.sha256(data).hexdigest()
    if got != sha256:
        raise RuntimeError(f"{path} does not match the checkpoint frozen in results.json")
    payload = torch.load(io.BytesIO(data), weights_only=True)
    model = build(arm, n_classes)
    model.load_state_dict(payload["state_dict"])
    scaler = None
    if "aux_mean" in payload:
        scaler = StandardScaler()
        scaler.mean_ = payload["aux_mean"].numpy()
        scaler.scale_ = payload["aux_scale"].numpy()
        scaler.var_ = scaler.scale_**2
        scaler.n_features_in_ = len(scaler.mean_)
    return model, scaler


def _recalls(y: np.ndarray, pred: np.ndarray, labels: list[str]) -> dict[str, float]:
    """Recall per class; NaN for a class with no windows in ``y``."""
    return {
        lab: float(np.mean(pred[y == i] == i)) if (y == i).any() else float("nan")
        for i, lab in enumerate(labels)
    }


def _other_recall(rec: dict[str, float]) -> float:
    return float(np.nanmean([v for k, v in rec.items() if k not in PAIR_CLASSES]))


def resolve_device(device: str) -> str:
    if device == "auto":
        return "mps" if torch.backends.mps.is_available() else "cpu"
    return device


def exp010_closing_the_gaps(
    data_dir: Path,
    out: Path = EXPERIMENTS_DIR,
    cfg: TrainConfig | None = None,
    seeds: tuple[int, ...] = SEEDS,
    fractions: tuple[float, ...] = FRACTIONS,
    checkpoint_dir: Path = CHECKPOINT_DIR,
    log: Callable[[str], None] | None = print,
) -> dict[str, Any]:
    cfg = cfg or TrainConfig()
    device = resolve_device(cfg.device)
    cfg = replace(cfg, device=device)
    df = load_features(data_dir)
    labels = sorted(df["modulation"].unique())
    dev = development_set(df).reset_index(drop=True)
    t0 = time.perf_counter()
    all_dev = inputs(dev, load_windows(data_dir, dev), labels)
    load_s = time.perf_counter() - t0
    splits = development_splits(df, seeds)
    checkpoints: dict[str, dict[str, str]] = {}
    meta: dict[str, dict[str, Any]] = {}

    def run_seed(seed: int) -> dict[str, float]:
        train_f, val_f = splits[seeds.index(seed)]
        tr = all_dev.take(_ids_mask(all_dev.frame, set(train_f["recording_id"])))
        va = all_dev.take(_ids_mask(all_dev.frame, set(val_f["recording_id"])))
        m: dict[str, float] = {}
        correct: dict[str, np.ndarray] = {}
        for arm in ARMS:
            if log:
                log(f"seed {seed} · {arm}")
            model, scaler, info = fit_arm(arm, tr, seed, cfg, len(labels))
            pred = predict_arm(arm, model, scaler, va, device)
            correct[arm] = pred == va.y
            m[f"acc:{arm}"] = float(correct[arm].mean())
            for lab, r in _recalls(va.y, pred, labels).items():
                m[f"recall:{arm}:{lab}"] = r
            m[f"fit_s:{arm}"] = info["fit_s"]
            meta.setdefault(arm, {})[str(seed)] = info
            if arm in DEEP_ARMS:
                path = checkpoint_dir / f"seed{seed}" / f"{arm}.pt"
                sha = save_checkpoint(path, model, scaler)
                checkpoints.setdefault(arm, {})[str(seed)] = sha
        m["delta:spectrogram_cnn-svm_13"] = m["acc:spectrogram_cnn"] - m["acc:svm_13"]
        m["delta:fusion-spectrogram_cnn"] = m["acc:fusion"] - m["acc:spectrogram_cnn"]
        for frac in fractions:
            sub = nested_subset(tr, frac, seed)
            for arm in CURVE_ARMS:
                if log:
                    log(f"seed {seed} · {arm} · {frac:.0%} of training recordings")
                model, scaler, _ = fit_arm(arm, sub, seed, cfg, len(labels))
                pred = predict_arm(arm, model, scaler, va, device)
                m[f"curve:{arm}:{frac}"] = float(np.mean(pred == va.y))
        for arm in CURVE_ARMS:
            m[f"curve:{arm}:1.0"] = m[f"acc:{arm}"]
        return m

    ms = multi_seed(run_seed, seeds)
    summary: dict[str, dict[str, float]] = ms["summary"]
    results: dict[str, Any] = {
        "id": "EXP-010",
        "title": "Closing the EXP-007 gaps: fusion, offset invariance, seeds and learning curve",
        "split": {
            "development": {"windows": len(dev), "recordings": int(dev["recording_id"].nunique())},
            "test": "seed-0 test recordings set aside; not used by this experiment",
            "early_stopping": f"{STOP_FRACTION:.0%} of each seed's training recordings",
        },
        "seeds": list(seeds),
        "labels": labels,
        "train_config": {**asdict(cfg), "torch": torch.__version__},
        "window_load_s": load_s,
        "arms": {arm: ARM_NAMES[arm] for arm in ARMS},
        "accuracy": {arm: summary[f"acc:{arm}"] for arm in ARMS},
        "recall": {arm: {lab: summary[f"recall:{arm}:{lab}"] for lab in labels} for arm in ARMS},
        "delta_val": {
            k: {
                **summary[f"delta:{k}"],
                "seeds_positive": sum(r[f"delta:{k}"] > 0 for r in ms["per_seed"]),
            }
            for k in ("spectrogram_cnn-svm_13", "fusion-spectrogram_cnn")
        },
        "learning_curve": {
            arm: [{"fraction": f, **summary[f"curve:{arm}:{f}"]} for f in (*fractions, 1.0)]
            for arm in CURVE_ARMS
        },
        "training": meta,
        "primary": PRIMARY,
        "verdict_val": _verdicts(
            {arm: summary[f"acc:{arm}"]["mean"] for arm in ARMS},
            {arm: {lab: summary[f"recall:{arm}:{lab}"]["mean"] for lab in labels} for arm in ARMS},
        ),
        "decision": {"checkpoints": checkpoints, "config": "five seeds × five deep arms, frozen"},
        "multi_seed": ms,
        "confirmation": carried_confirmation(
            out / EXP_DIR_NAME / "results.json", {"checkpoints": checkpoints}, ("checkpoints",)
        ),
    }
    write_results(out / EXP_DIR_NAME, results, render_markdown(results))
    return results


def _verdicts(acc: dict[str, float], rec: dict[str, dict[str, float]]) -> dict[str, Any]:
    f, s = rec["fusion"], rec["spectrogram_cnn"]
    p2 = all(f[c] >= 0.8 for c in PAIR_CLASSES) and _other_recall(f) >= _other_recall(s) - MARGIN
    best_iq = max(acc["iq_resnet_cfo"], acc["iq_resnet_shift"])
    return {
        "P1_delta": acc["spectrogram_cnn"] - acc["svm_13"],
        "P2": bool(p2),
        "P2_fusion_recall": {c: f[c] for c in PAIR_CLASSES},
        "P2_other_recall": {"fusion": _other_recall(f), "spectrogram_cnn": _other_recall(s)},
        "P3": bool(best_iq >= acc["svm_13"] - MARGIN),
        "P3_best_iq": best_iq,
    }


def exp010_confirm(
    data_dir: Path,
    out: Path = EXPERIMENTS_DIR,
    checkpoint_dir: Path = CHECKPOINT_DIR,
    device: str = "auto",
) -> dict[str, Any]:
    """Score the saved checkpoints once on the confirmation corpus."""
    results = confirmation_guard(out / EXP_DIR_NAME / "results.json")
    device = resolve_device(device)
    labels: list[str] = results["labels"]
    seeds: list[int] = results["seeds"]
    conf = load_confirmation(data_dir).reset_index(drop=True)
    data = inputs(conf, load_windows(data_dir / CONFIRM_SUBDIR, conf), labels)
    df = load_features(data_dir)
    splits = development_splits(df, tuple(seeds))
    dev = development_set(df).reset_index(drop=True)

    correct: dict[str, np.ndarray] = {arm: np.zeros(len(conf)) for arm in ARMS}
    preds: dict[str, list[np.ndarray]] = {arm: [] for arm in ARMS}
    for i, seed in enumerate(seeds):
        train_f = splits[i][0]
        tr_frame = dev[dev["recording_id"].isin(set(train_f["recording_id"]))]
        y_tr = tr_frame["modulation"].map({lab: j for j, lab in enumerate(labels)}).to_numpy()
        for arm in ARMS:
            if arm in SVM_ARMS:
                # SVM training is deterministic on CPU: refit on the same windows.
                model: Any = _svm().fit(X(tr_frame, SVM_ARMS[arm]), y_tr)
                scaler = None
            else:
                sha = results["decision"]["checkpoints"][arm][str(seed)]
                model, scaler = load_checkpoint(
                    checkpoint_dir / f"seed{seed}" / f"{arm}.pt", sha, arm, len(labels)
                )
                model.to(device)
            p = predict_arm(arm, model, scaler, data, device)
            preds[arm].append(p)
            correct[arm] += (p == data.y) / len(seeds)

    scored: dict[str, Any] = {}
    for arm in ARMS:
        rec = {
            lab: float(np.mean([_recalls(data.y, p, labels)[lab] for p in preds[arm]]))
            for lab in labels
        }
        scored[arm] = {
            "accuracy": float(correct[arm].mean()),
            "ci95_recording_bootstrap": recording_bootstrap(conf, correct[arm]),
            "accuracy_per_seed": [float(np.mean(p == data.y)) for p in preds[arm]],
            "recall": rec,
        }
    acc = {arm: scored[arm]["accuracy"] for arm in ARMS}
    rec_all = {arm: scored[arm]["recall"] for arm in ARMS}
    results["confirmation"] = {
        "date": dt.date.today().isoformat(),
        "device": device,
        "corpus": {"windows": len(conf), "recordings": int(conf["recording_id"].nunique())},
        "statistic": "per-window correctness averaged over the five seeds' models",
        "arms": scored,
        "P1": paired_bootstrap(conf, correct["spectrogram_cnn"], correct["svm_13"]),
        "fusion_vs_spectrogram": paired_bootstrap(
            conf, correct["fusion"], correct["spectrogram_cnn"]
        ),
        "verdict": _verdicts(acc, rec_all),
    }
    write_results(out / EXP_DIR_NAME, results, render_markdown(results))
    return results


def exp010_diagnostics(
    data_dir: Path,
    out: Path = EXPERIMENTS_DIR,
    checkpoint_dir: Path = CHECKPOINT_DIR,
    device: str = "auto",
) -> dict[str, Any]:
    """Confusion matrices and accuracy by SNR on validation, from the frozen models.

    Additive: it reloads the hash-verified checkpoints (and refits the
    deterministic SVMs) on each seed's development split, predicts that seed's
    validation recordings, and stores the pooled diagnostics under
    ``validation_diagnostics``. It never reads the confirmation corpus. Each
    seed's re-scored accuracy must reproduce the accuracy recorded when the
    model was trained, or nothing is written."""
    from sklearn.metrics import confusion_matrix

    from openrf.ml.deep import _by_snr

    path = out / EXP_DIR_NAME / "results.json"
    results: dict[str, Any] = json.loads(path.read_text())
    device = resolve_device(device)
    labels: list[str] = results["labels"]
    seeds: list[int] = results["seeds"]
    stored = results["multi_seed"]["per_seed"]
    df = load_features(data_dir)
    dev = development_set(df).reset_index(drop=True)
    all_dev = inputs(dev, load_windows(data_dir, dev), labels)
    splits = development_splits(df, tuple(seeds))

    preds: dict[str, list[np.ndarray]] = {arm: [] for arm in ARMS}
    ys: list[np.ndarray] = []
    frames: list[pd.DataFrame] = []
    worst = 0.0
    for i, seed in enumerate(seeds):
        train_f, val_f = splits[i]
        tr = all_dev.take(_ids_mask(all_dev.frame, set(train_f["recording_id"])))
        va = all_dev.take(_ids_mask(all_dev.frame, set(val_f["recording_id"])))
        ys.append(va.y)
        frames.append(va.frame)
        for arm in ARMS:
            if arm in SVM_ARMS:
                model: Any = _svm().fit(X(tr.frame, SVM_ARMS[arm]), tr.y)
                scaler = None
            else:
                sha = results["decision"]["checkpoints"][arm][str(seed)]
                model, scaler = load_checkpoint(
                    checkpoint_dir / f"seed{seed}" / f"{arm}.pt", sha, arm, len(labels)
                )
                model.to(device)
            p = predict_arm(arm, model, scaler, va, device)
            preds[arm].append(p)
            gap = abs(float(np.mean(p == va.y)) - stored[i][f"acc:{arm}"])
            worst = max(worst, gap)
            if gap > REPRODUCE_TOL:
                raise RuntimeError(
                    f"seed {seed} {arm}: re-scored accuracy differs from the recorded one by "
                    f"{gap:.4f}; the split or the checkpoint does not match, nothing written"
                )
    y = np.concatenate(ys)
    frame = pd.concat(frames, ignore_index=True)
    results["validation_diagnostics"] = {
        "split": "validation recordings of the five development re-splits, pooled",
        "device": device,
        "windows": len(y),
        "reproduced_within": worst,
        "confusion_matrix": {
            arm: confusion_matrix(
                y, np.concatenate(preds[arm]), labels=list(range(len(labels)))
            ).tolist()
            for arm in ARMS
        },
        "accuracy_by_snr": {arm: _by_snr(frame, np.concatenate(preds[arm]) == y) for arm in ARMS},
    }
    write_results(out / EXP_DIR_NAME, results, render_markdown(results))
    return results


# ------------------------------------------------------------------ report


def _n(v: float | None, spec: str) -> str:
    """Format a value that may be undefined: a recall for a class absent from a split is
    stored as null (results.json is strict JSON) and shown as a dash."""
    return "—" if v is None else format(v, spec)


def _pm(s: dict[str, float]) -> str:
    return f"{s['mean']:.3f} ± {s['std']:.3f}"


def render_markdown(r: dict[str, Any]) -> str:
    labels = r["labels"]
    v = r["verdict_val"]
    tc = r["train_config"]
    parts = [
        f"Development set: {r['split']['development']['recordings']} recordings / "
        f"{r['split']['development']['windows']} windows, re-split into train and validation "
        f"with {len(r['seeds'])} seeds. Early stopping uses {r['split']['early_stopping']}; "
        "validation is used only to compare models. The main test split is not used. Deep "
        f"models trained on `{tc['device']}` (PyTorch {tc['torch']}), up to {tc['epochs']} "
        f"epochs, patience {tc['patience']}.",
        "### Accuracy and per-class recall (validation, mean ± sd over seeds)\n\n"
        + md_table(
            ["model", "accuracy", *labels],
            [
                [
                    ARM_NAMES[a],
                    _pm(r["accuracy"][a]),
                    *[_n(r["recall"][a][lab]["mean"], ".2f") for lab in labels],
                ]
                for a in r["arms"]
            ],
        ),
        "### Paired differences (validation)\n\n"
        + md_table(
            ["comparison", "mean ± sd over seeds", "seeds where positive"],
            [
                [
                    k.replace("-", " − ").replace("_", " "),
                    f"{d['mean'] * 100:+.2f} ± {d['std'] * 100:.2f} pts",
                    f"{d['seeds_positive']} / {len(r['seeds'])}",
                ]
                for k, d in r["delta_val"].items()
            ],
        ),
        "### Learning curve (validation accuracy, mean ± sd)\n\n"
        + md_table(
            ["training recordings", *[ARM_NAMES[a] for a in r["learning_curve"]]],
            [
                [
                    f"{pt['fraction']:.0%}",
                    *[_pm(r["learning_curve"][a][i]) for a in r["learning_curve"]],
                ]
                for i, pt in enumerate(next(iter(r["learning_curve"].values())))
            ],
        ),
        "### Primary comparisons on validation\n\n"
        f"- **P1** spectrogram CNN − SVM (13 features): {v['P1_delta'] * 100:+.2f} points "
        "(tested formally on the confirmation corpus).\n"
        f"- **P2** fusion QPSK / 16-QAM recall {_n(v['P2_fusion_recall']['QPSK'], '.2f')} / "
        f"{_n(v['P2_fusion_recall']['QAM16'], '.2f')}; other classes "
        f"{_n(v['P2_other_recall']['fusion'], '.3f')} vs "
        f"{_n(v['P2_other_recall']['spectrogram_cnn'], '.3f')} "
        f"for the spectrogram CNN: **{'met' if v['P2'] else 'not met'}**.\n"
        f"- **P3** best offset-invariant ResNet {v['P3_best_iq']:.3f} vs SVM "
        f"{r['accuracy']['svm_13']['mean']:.3f}: **{'met' if v['P3'] else 'not met'}**.",
    ]
    c = r.get("confirmation")
    if c:
        cv = c["verdict"]
        p1 = c["P1"]
        fs = c["fusion_vs_spectrogram"]
        parts.append(
            f"### Confirmation corpus (scored once, {c['date']}, saved checkpoints)\n\n"
            f"{c['corpus']['recordings']} recordings / {c['corpus']['windows']} windows never used "
            "to train or select these models. Each model's five seeds' checkpoints were scored; "
            "accuracy is per-window correctness averaged over seeds, with a recording-level "
            "bootstrap interval.\n\n"
            + md_table(
                ["model", "accuracy", "95% CI", "QPSK", "QAM16"],
                [
                    [
                        ARM_NAMES[a],
                        f"{s['accuracy']:.3f}",
                        f"{s['ci95_recording_bootstrap'][0]:.3f}–"
                        f"{s['ci95_recording_bootstrap'][1]:.3f}",
                        _n(s["recall"]["QPSK"], ".2f"),
                        _n(s["recall"]["QAM16"], ".2f"),
                    ]
                    for a, s in c["arms"].items()
                ],
            )
            + "\n\n"
            f"- **P1** spectrogram CNN − SVM: {p1['delta'] * 100:+.2f} points (95% CI "
            f"{p1['ci95'][0] * 100:+.2f} to {p1['ci95'][1] * 100:+.2f}), "
            f"**{'significant' if p1['significant'] else 'not significant'}**.\n"
            f"- **P2** fusion QPSK / 16-QAM recall {_n(cv['P2_fusion_recall']['QPSK'], '.2f')} / "
            f"{_n(cv['P2_fusion_recall']['QAM16'], '.2f')}: "
            f"**{'met' if cv['P2'] else 'not met'}**. "
            f"Fusion − spectrogram CNN {fs['delta'] * 100:+.2f} points (95% CI "
            f"{fs['ci95'][0] * 100:+.2f} to {fs['ci95'][1] * 100:+.2f}).\n"
            f"- **P3** best offset-invariant ResNet {cv['P3_best_iq']:.3f}: "
            f"**{'met' if cv['P3'] else 'not met'}**."
        )
    else:
        parts.append(
            "### Confirmation corpus\n\nNot scored yet. Run "
            "`uv run openrf experiments --only EXP-010 --confirm` once the checkpoints above "
            "are committed."
        )
    return "\n\n".join(parts)
