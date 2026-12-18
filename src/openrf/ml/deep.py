"""EXP-007: deep learning on raw I/Q and spectrograms versus engineered features.

Two convolutional networks are trained on exactly the same recording-grouped
split as EXP-001, so the comparison with the feature-based SVM is like for
like:

``iq_resnet``
    A 1-D residual CNN that reads the raw complex baseband window as two
    channels (I and Q). It sees amplitude *and* phase, so in principle it can
    learn the constellation structure that the hand-built cumulants measure.

``spectrogram_cnn``
    A 2-D CNN over the log-magnitude short-time Fourier transform. It is the
    "treat the signal as an image" approach. A magnitude spectrogram discards
    phase, which is exactly what separates BPSK, QPSK and 16-QAM, so the
    hypothesis is that it does well on FSK/OOK/AM/FM and poorly on the PSK
    family.

Design choices worth defending in review:

* **No external dataset.** Public sets such as RadioML 2016/2018 are
  non-commercial (CC BY-NC-SA), have no recording identifier to group by, and
  would not share the impairment model of the rest of the lab. Training on the
  lab's own corpus keeps provenance, licensing and the grouped split intact.
* **Physically motivated augmentation only.** Each training window is rotated
  by a random carrier phase. The receiver cannot know absolute phase, so a
  classifier must be invariant to it; nothing else is invented.
* **Model selection on validation, test used once.** The checkpoint with the
  best validation accuracy is kept; test windows are scored at the end only.
* **Paired comparison.** The CNN and the SVM are scored on the same test
  windows, and the accuracy difference gets its own recording-level bootstrap
  interval, so "better" means the interval excludes zero.

Requires the optional ``dl`` dependency group: ``uv sync --group dl``.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
import torch.nn.functional as F
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from torch import Tensor, nn

from openrf.io import sigmf
from openrf.ml.common import (
    EXPERIMENTS_DIR,
    X,
    group_split,
    load_features,
    md_table,
    recording_bootstrap,
    write_results,
)
from openrf.pipeline import features

SEED = 0
SNR_BINS = [-5, 0, 5, 10, 15, 20, 25]
SPEC_NFFT = 64
SPEC_HOP = 32

# ------------------------------------------------------------------ data


def recording_windows(iq: np.ndarray, window: int = 4096, hop: int = 2048) -> np.ndarray:
    """Cut a recording into the same windows as :func:`features.extract`.

    The recording is cleaned once (non-finite samples, DC, unit power), exactly
    as the feature pipeline does, and each window is then scaled to unit RMS so
    the networks see shape, not absolute level. Returns ``(n, 2, window)``
    float32 with I in channel 0 and Q in channel 1.
    """
    x, _ = features.clean(iq)
    starts = range(0, x.size - window + 1, hop)
    out = np.empty((len(starts), 2, window), dtype=np.float32)
    for i, s in enumerate(starts):
        w = x[s : s + window]
        w = w / np.sqrt(max(float(np.mean(np.abs(w) ** 2)), 1e-12))
        out[i, 0] = w.real
        out[i, 1] = w.imag
    return out


def load_windows(
    data_dir: Path, df: pd.DataFrame, window: int = 4096, hop: int = 2048
) -> np.ndarray:
    """Raw I/Q windows aligned row for row with the feature table ``df``.

    Rows are matched on ``(recording_id, window_index)``, so any filtering or
    reordering of ``df`` is respected.
    """
    cache: dict[str, np.ndarray] = {}
    for rid in df["recording_id"].unique():
        rec = sigmf.load(data_dir / "raw" / f"{rid}.sigmf-meta")
        cache[rid] = recording_windows(rec.read(), window, hop)
    idx = df["window_index"].to_numpy(dtype=np.int64)
    return np.stack([cache[r][i] for r, i in zip(df["recording_id"], idx, strict=True)]).astype(
        np.float32
    )


def shift_frequency(x: Tensor, max_shift: float, gen: torch.Generator) -> Tensor:
    """Multiply each window by ``e^{j 2 pi f n}`` with ``f`` uniform in
    ``[-max_shift, max_shift]`` cycles/sample: a random carrier offset."""
    f = (torch.rand(x.shape[0], 1, generator=gen) * 2 - 1) * max_shift
    ph = 2 * torch.pi * f * torch.arange(x.shape[2], dtype=x.dtype)
    c, s = torch.cos(ph), torch.sin(ph)
    i, q = x[:, 0], x[:, 1]
    return torch.stack((i * c - q * s, i * s + q * c), dim=1)


def rotate_phase(x: Tensor, gen: torch.Generator) -> Tensor:
    """Multiply each complex window by a random unit phasor ``e^{j theta}``."""
    theta = torch.rand(x.shape[0], 1, generator=gen) * (2 * torch.pi)
    c, s = torch.cos(theta), torch.sin(theta)
    i, q = x[:, 0], x[:, 1]
    return torch.stack((i * c - q * s, i * s + q * c), dim=1)


def log_spectrogram(x: Tensor, nfft: int = SPEC_NFFT, hop: int = SPEC_HOP) -> Tensor:
    """``(n, 2, L)`` I/Q -> ``(n, 1, nfft, frames)`` log-magnitude STFT.

    Frequency is fftshifted so DC sits in the middle row, and each spectrogram
    is standardised on its own (zero mean, unit variance) so absolute level
    carries no information.
    """
    z = torch.complex(x[:, 0], x[:, 1])
    win = torch.hann_window(nfft, device=x.device)
    spec = torch.stft(z, nfft, hop, window=win, center=False, return_complex=True)
    mag = torch.fft.fftshift(spec.abs(), dim=1)
    s = torch.log10(mag**2 + 1e-10)
    mu = s.mean(dim=(1, 2), keepdim=True)
    sd = s.std(dim=(1, 2), keepdim=True) + 1e-6
    return ((s - mu) / sd).unsqueeze(1)


# ---------------------------------------------------------------- models


class _ResBlock1D(nn.Module):
    def __init__(self, c_in: int, c_out: int, stride: int) -> None:
        super().__init__()
        self.conv1 = nn.Conv1d(c_in, c_out, 7, stride, 3, bias=False)
        self.bn1 = nn.BatchNorm1d(c_out)
        self.conv2 = nn.Conv1d(c_out, c_out, 7, 1, 3, bias=False)
        self.bn2 = nn.BatchNorm1d(c_out)
        self.skip: nn.Module = (
            nn.Sequential(nn.Conv1d(c_in, c_out, 1, stride, bias=False), nn.BatchNorm1d(c_out))
            if stride != 1 or c_in != c_out
            else nn.Identity()
        )

    def forward(self, x: Tensor) -> Tensor:
        y = F.relu(self.bn1(self.conv1(x)))
        y = self.bn2(self.conv2(y))
        out: Tensor = F.relu(y + self.skip(x))
        return out


class IQResNet(nn.Module):
    """1-D ResNet over raw I/Q. Global pooling makes it insensitive to where
    in the window a feature occurs and lets it accept any window length."""

    def __init__(self, n_classes: int, width: int = 32) -> None:
        super().__init__()
        w = width
        self.stem = nn.Sequential(
            nn.Conv1d(2, w, 7, 2, 3, bias=False), nn.BatchNorm1d(w), nn.ReLU()
        )
        self.blocks = nn.Sequential(
            _ResBlock1D(w, w, 2),
            _ResBlock1D(w, 2 * w, 2),
            _ResBlock1D(2 * w, 2 * w, 2),
            _ResBlock1D(2 * w, 4 * w, 2),
            _ResBlock1D(4 * w, 4 * w, 2),
        )
        self.head = nn.Sequential(nn.Dropout(0.2), nn.Linear(8 * w, n_classes))

    def forward(self, x: Tensor) -> Tensor:
        h = self.blocks(self.stem(x))
        pooled = torch.cat((h.mean(dim=2), h.amax(dim=2)), dim=1)
        out: Tensor = self.head(pooled)
        return out


class SpectrogramCNN(nn.Module):
    """Small 2-D CNN over the log-magnitude spectrogram of the window."""

    def __init__(self, n_classes: int, width: int = 16) -> None:
        super().__init__()

        def block(c_in: int, c_out: int) -> nn.Sequential:
            return nn.Sequential(
                nn.Conv2d(c_in, c_out, 3, padding=1, bias=False),
                nn.BatchNorm2d(c_out),
                nn.ReLU(),
                nn.Conv2d(c_out, c_out, 3, padding=1, bias=False),
                nn.BatchNorm2d(c_out),
                nn.ReLU(),
                nn.MaxPool2d(2),
            )

        w = width
        self.features = nn.Sequential(block(1, w), block(w, 2 * w), block(2 * w, 4 * w))
        self.head = nn.Sequential(nn.Dropout(0.2), nn.Linear(8 * w, n_classes))

    def forward(self, x: Tensor) -> Tensor:
        h = self.features(log_spectrogram(x))
        pooled = torch.cat((h.mean(dim=(2, 3)), h.amax(dim=(2, 3))), dim=1)
        out: Tensor = self.head(pooled)
        return out


MODELS: dict[str, Callable[[int], nn.Module]] = {
    "iq_resnet": IQResNet,
    "spectrogram_cnn": SpectrogramCNN,
}


def n_params(model: nn.Module) -> int:
    return sum(p.numel() for p in model.parameters())


# -------------------------------------------------------------- training


@dataclass(slots=True)
class TrainConfig:
    epochs: int = 20
    batch_size: int = 64
    lr: float = 2e-3
    weight_decay: float = 1e-4
    patience: int = 6
    seed: int = SEED
    device: str = "cpu"
    # Frequency-shift augmentation: each training window is shifted by a random
    # offset in [-max, +max] cycles/sample. 0 disables it (EXP-007 behaviour).
    freq_shift_max: float = 0.0


@dataclass(slots=True)
class TrainResult:
    model: nn.Module
    history: list[dict[str, float]]
    best_epoch: int
    best_val_accuracy: float
    train_s: float


def _forward(model: nn.Module, xb: Tensor, ab: Tensor | None) -> Tensor:
    out: Tensor = model(xb) if ab is None else model(xb, ab)
    return out


@torch.no_grad()
def predict(
    model: nn.Module,
    x: np.ndarray,
    batch_size: int = 256,
    aux: np.ndarray | None = None,
    device: str = "cpu",
) -> np.ndarray:
    """Class indices for ``x`` of shape ``(n, 2, L)``; ``aux`` is an optional
    second input of shape ``(n, k)`` for models that take one."""
    model.eval()
    out = []
    for i in range(0, len(x), batch_size):
        xb = torch.from_numpy(x[i : i + batch_size]).to(device)
        ab = None if aux is None else torch.from_numpy(aux[i : i + batch_size]).to(device)
        out.append(_forward(model, xb, ab).argmax(dim=1).cpu().numpy())
    return np.concatenate(out) if out else np.empty(0, dtype=np.int64)


def train(
    model: nn.Module,
    x_tr: np.ndarray,
    y_tr: np.ndarray,
    x_val: np.ndarray,
    y_val: np.ndarray,
    cfg: TrainConfig,
    log: Callable[[str], None] | None = None,
    aux_tr: np.ndarray | None = None,
    aux_val: np.ndarray | None = None,
) -> TrainResult:
    """AdamW + one-cycle schedule, phase-rotation augmentation (plus frequency
    shifts if ``cfg.freq_shift_max``), early stopping on validation accuracy.
    Returns the best-on-validation checkpoint. ``aux_*`` is an optional second
    input (for example engineered features) passed to ``model(x, aux)``."""
    torch.manual_seed(cfg.seed)
    dev = cfg.device
    model.to(dev)
    at = None if aux_tr is None else torch.from_numpy(aux_tr)
    gen = torch.Generator().manual_seed(cfg.seed)
    xt, yt = torch.from_numpy(x_tr), torch.from_numpy(y_tr)
    opt = torch.optim.AdamW(model.parameters(), lr=cfg.lr, weight_decay=cfg.weight_decay)
    steps = cfg.epochs * ((len(xt) + cfg.batch_size - 1) // cfg.batch_size)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=cfg.lr, total_steps=max(steps, 1))
    best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
    best_acc, best_epoch, stale = -1.0, 0, 0
    history: list[dict[str, float]] = []
    t0 = time.perf_counter()
    for epoch in range(1, cfg.epochs + 1):
        model.train()
        perm = torch.randperm(len(xt), generator=gen)
        total, n = 0.0, 0
        for i in range(0, len(xt), cfg.batch_size):
            b = perm[i : i + cfg.batch_size]
            if len(b) < 2:  # BatchNorm needs more than one sample
                continue
            xb = rotate_phase(xt[b], gen)
            if cfg.freq_shift_max:
                xb = shift_frequency(xb, cfg.freq_shift_max, gen)
            ab = None if at is None else at[b].to(dev)
            loss = F.cross_entropy(
                _forward(model, xb.to(dev), ab), yt[b].to(dev), label_smoothing=0.05
            )
            opt.zero_grad(set_to_none=True)
            loss.backward()  # type: ignore[no-untyped-call]
            opt.step()
            sched.step()
            total += loss.item() * len(b)
            n += len(b)
        val_acc = float(np.mean(predict(model, x_val, aux=aux_val, device=dev) == y_val))
        history.append({"epoch": epoch, "train_loss": total / max(n, 1), "val_accuracy": val_acc})
        if log:
            log(f"epoch {epoch:2d}  loss {total / max(n, 1):.4f}  val acc {val_acc:.4f}")
        if val_acc > best_acc:
            best_state, best_acc, best_epoch, stale = (
                {k: v.detach().cpu().clone() for k, v in model.state_dict().items()},
                val_acc,
                epoch,
                0,
            )
        else:
            stale += 1
            if stale >= cfg.patience:
                break
    model.load_state_dict(best_state)
    return TrainResult(model, history, best_epoch, best_acc, time.perf_counter() - t0)


# ------------------------------------------------------------ evaluation


def _by_snr(test: pd.DataFrame, correct: np.ndarray) -> list[dict[str, Any]]:
    d = test.assign(correct=correct, snr_bin=pd.cut(test["snr_db"], SNR_BINS))
    rows = []
    for b, g in d.groupby("snr_bin", observed=True):
        iv: pd.Interval = b  # type: ignore[assignment]
        rows.append(
            {
                "snr_bin": str(iv),
                "lo": float(iv.left),
                "hi": float(iv.right),
                "accuracy": float(g["correct"].mean()),
                "windows": len(g),
            }
        )
    return rows


def _recording_vote(test: pd.DataFrame, pred: np.ndarray) -> float:
    vote = (
        test.assign(pred=pred)
        .groupby("recording_id")
        .agg(true=("modulation", "first"), pred=("pred", lambda p: p.value_counts().index[0]))
    )
    return float((vote["true"] == vote["pred"]).mean())


def exp007_deep_learning(
    data_dir: Path,
    out: Path = EXPERIMENTS_DIR,
    cfg: TrainConfig | None = None,
    models: tuple[str, ...] = ("iq_resnet", "spectrogram_cnn"),
    threads: int | None = None,
    log: Callable[[str], None] | None = print,
) -> dict[str, Any]:
    cfg = cfg or TrainConfig()
    if threads:
        torch.set_num_threads(threads)
    df = load_features(data_dir)
    s = group_split(df, SEED)  # identical split to EXP-001
    labels = sorted(df["modulation"].unique())
    to_idx = {lab: i for i, lab in enumerate(labels)}
    y = {k: d["modulation"].map(to_idx).to_numpy(np.int64) for k, d in vars_split(s).items()}

    t0 = time.perf_counter()
    xs = {k: load_windows(data_dir, d) for k, d in vars_split(s).items()}
    load_s = time.perf_counter() - t0

    # Reference: the EXP-001 SVM on the 14 engineered features, same split.
    t0 = time.perf_counter()
    svm = make_pipeline(StandardScaler(), SVC(C=10, gamma="scale"))
    svm.fit(X(s.train), s.train["modulation"])
    preds: dict[str, np.ndarray] = {"svm_features (EXP-001 reference)": svm.predict(X(s.test))}
    val_acc: dict[str, float] = {
        "svm_features (EXP-001 reference)": float(
            accuracy_score(s.val["modulation"], svm.predict(X(s.val)))
        )
    }
    svm_s = time.perf_counter() - t0
    extra: dict[str, dict[str, Any]] = {
        "svm_features (EXP-001 reference)": {
            "inputs": "14 engineered features",
            "parameters": None,
            "fit_s": svm_s,
        }
    }

    for name in models:
        if log:
            log(f"--- {name}")
        model = MODELS[name](len(labels))
        res = train(model, xs["train"], y["train"], xs["val"], y["val"], cfg, log)
        t0 = time.perf_counter()
        p = predict(res.model, xs["test"])
        infer_s = time.perf_counter() - t0
        preds[name] = np.asarray(labels, dtype=object)[p]
        val_acc[name] = res.best_val_accuracy
        extra[name] = {
            "inputs": "raw I/Q, 2 x 4096"
            if name == "iq_resnet"
            else "log-magnitude STFT, 64 x 127",
            "parameters": n_params(res.model),
            "fit_s": res.train_s,
            "best_epoch": res.best_epoch,
            "epochs_run": len(res.history),
            "inference_ms_per_window": 1000 * infer_s / max(len(p), 1),
            "history": res.history,
        }

    y_te = s.test["modulation"].to_numpy()
    ref = "svm_features (EXP-001 reference)"
    ref_correct = preds[ref] == y_te
    metrics: dict[str, dict[str, Any]] = {}
    for name, p in preds.items():
        correct = p == y_te
        m: dict[str, Any] = {
            "val_accuracy": val_acc[name],
            "test_accuracy": float(correct.mean()),
            "test_macro_f1": float(f1_score(y_te, p, average="macro")),
            "test_accuracy_ci95": recording_bootstrap(s.test, correct),
            "recording_level_accuracy": _recording_vote(s.test, p),
            "accuracy_by_snr": _by_snr(s.test, correct),
            "per_class_recall": {lab: float(correct[y_te == lab].mean()) for lab in labels},
            "confusion_matrix": confusion_matrix(y_te, p, labels=labels).tolist(),
            **extra[name],
        }
        if name != ref:
            diff = correct.astype(np.float64) - ref_correct.astype(np.float64)
            m["delta_vs_svm"] = float(diff.mean())
            m["delta_vs_svm_ci95"] = recording_bootstrap(s.test, diff)
        metrics[name] = m

    learned = [k for k in metrics if k != ref]
    best = max(learned, key=lambda k: metrics[k]["val_accuracy"])
    results: dict[str, Any] = {
        "id": "EXP-007",
        "title": "Deep learning on raw I/Q and spectrograms vs engineered features",
        "split": s.describe(),
        "labels": labels,
        "train_config": {
            "epochs": cfg.epochs,
            "batch_size": cfg.batch_size,
            "lr": cfg.lr,
            "weight_decay": cfg.weight_decay,
            "patience": cfg.patience,
            "augmentation": "random carrier phase rotation",
            "torch": torch.__version__,
            "threads": torch.get_num_threads(),
            "device": "cpu",
        },
        "window_load_s": load_s,
        "metrics": metrics,
        "selected_deep_model": best,
    }
    write_results(out / "EXP-007-deep-learning", results, _report(results, s.describe(), ref))
    return results


def vars_split(s: Any) -> dict[str, pd.DataFrame]:
    return {"train": s.train, "val": s.val, "test": s.test}


def _report(r: dict[str, Any], split: dict[str, Any], ref: str) -> str:
    m = r["metrics"]
    names = list(m)
    best = r["selected_deep_model"]
    b = m[best]
    lines = [
        "Same recording-grouped split as EXP-001: "
        + ", ".join(
            f"{k} {v['recordings']} recordings / {v['windows']} windows" for k, v in split.items()
        )
        + ".",
        md_table(
            [
                "model",
                "input",
                "parameters",
                "val acc",
                "test acc",
                "95% CI",
                "per recording",
                "macro-F1",
            ],
            [
                [
                    n,
                    m[n]["inputs"],
                    f"{m[n]['parameters']:,}" if m[n]["parameters"] else "–",
                    m[n]["val_accuracy"],
                    m[n]["test_accuracy"],
                    f"{m[n]['test_accuracy_ci95'][0]:.3f}–{m[n]['test_accuracy_ci95'][1]:.3f}",
                    m[n]["recording_level_accuracy"],
                    m[n]["test_macro_f1"],
                ]
                for n in names
            ],
        ),
        f"Selected deep model on validation: **{best}**. Paired difference against the SVM on "
        f"the same test windows: {b['delta_vs_svm']:+.3f} "
        f"(95% CI {b['delta_vs_svm_ci95'][0]:+.3f} to {b['delta_vs_svm_ci95'][1]:+.3f}, "
        "bootstrap over test recordings).",
        "Accuracy by SNR bin (test windows):\n\n"
        + md_table(
            ["SNR bin (dB)", *names],
            [
                [row["snr_bin"], *[m[n]["accuracy_by_snr"][i]["accuracy"] for n in names]]
                for i, row in enumerate(m[ref]["accuracy_by_snr"])
            ],
        ),
        "Recall per class (test windows):\n\n"
        + md_table(
            ["class", *names],
            [[lab, *[m[n]["per_class_recall"][lab] for n in names]] for lab in r["labels"]],
        ),
        "Cost on CPU ("
        + f"{r['train_config']['threads']} threads, PyTorch {r['train_config']['torch']}):\n\n"
        + md_table(
            ["model", "fit (s)", "best epoch / run", "inference (ms per window)"],
            [
                [
                    n,
                    round(m[n]["fit_s"], 1),
                    f"{m[n].get('best_epoch', '–')} / {m[n].get('epochs_run', '–')}",
                    round(m[n].get("inference_ms_per_window", float("nan")), 2)
                    if n != ref
                    else "–",
                ]
                for n in names
            ],
        ),
    ]
    return "\n\n".join(lines)
