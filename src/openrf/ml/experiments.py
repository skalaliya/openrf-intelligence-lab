"""The OpenRF experiment suite (EXP-001 .. EXP-005).

Every experiment:
  * uses recording-grouped train/val/test splits (except where EXP-002
    deliberately measures the wrong way),
  * reports a simple baseline next to every learned model,
  * writes ``experiments/<id>/results.json`` and the generated results block of
    that experiment's README.

Run all with ``openrf experiments`` (after ``openrf corpus`` and ``openrf pipeline``).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import (
    HistGradientBoostingClassifier,
    HistGradientBoostingRegressor,
    IsolationForest,
    RandomForestClassifier,
    RandomForestRegressor,
)
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    roc_auc_score,
)
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier

from openrf.ml.common import (
    EXPERIMENTS_DIR,
    X,
    group_split,
    load_features,
    md_table,
    random_window_split,
    recording_bootstrap,
    write_results,
)
from openrf.sim import drone_link, propagation
from openrf.sim.signals import BITS_PER_SYMBOL, Modulation

SEED = 0
SNR_BINS = [-5, 0, 5, 10, 15, 20, 25]


def _snr_bin_accuracy(df: pd.DataFrame, pred: np.ndarray) -> list[dict[str, Any]]:
    out = []
    d = df.assign(pred=pred, correct=lambda t: t["pred"] == t["modulation"])
    d["snr_bin"] = pd.cut(d["snr_db"], SNR_BINS)
    for b, g in d.groupby("snr_bin", observed=True):
        iv: pd.Interval = b  # type: ignore[assignment]
        out.append(
            {
                "snr_bin": str(iv),
                "lo": float(iv.left),
                "hi": float(iv.right),
                "accuracy": float(g["correct"].mean()),
                "windows": len(g),
            }
        )
    return out


def _serial[M](model: M) -> M:
    """Predict on one thread. Fitting a forest in parallel is deterministic (each tree has
    its own seed), but parallel prediction sums the trees in completion order, which moves
    the last bit of a float from run to run. One thread makes results byte-reproducible."""
    if isinstance(model, RandomForestClassifier | RandomForestRegressor):
        model.set_params(n_jobs=1)
    return model


def bootstrap_ci(test: pd.DataFrame, n_boot: int = 2000, seed: int = SEED) -> tuple[float, float]:
    """95% CI of window accuracy, resampling whole *recordings* (the unit of
    independence), not windows, so the interval is not over-confident."""
    return recording_bootstrap(test, test["correct"].to_numpy(), n_boot, seed)


# ---------------------------------------------------------------- EXP-001


def exp001_modulation_classification(data_dir: Path, out: Path = EXPERIMENTS_DIR) -> dict[str, Any]:
    df = load_features(data_dir)
    s = group_split(df, SEED)
    y_tr, y_val, y_te = s.train["modulation"], s.val["modulation"], s.test["modulation"]

    models: dict[str, Any] = {
        "majority_class (baseline)": DummyClassifier(strategy="most_frequent"),
        "hos_tree_depth4 (expert baseline)": None,  # trained on 5 features below
        "random_forest": RandomForestClassifier(
            300, min_samples_leaf=2, random_state=SEED, n_jobs=-1
        ),
        "hist_gradient_boosting": HistGradientBoostingClassifier(random_state=SEED),
        "svm_rbf": make_pipeline(StandardScaler(), SVC(C=10, gamma="scale")),
        "mlp": make_pipeline(
            StandardScaler(), MLPClassifier((64, 32), max_iter=600, random_state=SEED)
        ),
    }
    # The classical feature-based classifier: a shallow tree over the
    # higher-order-statistics and envelope features a textbook would use.
    expert_cols = ("c20", "c40", "c42", "amp_std", "inst_freq_std")
    rows, metrics, preds = [], {}, {}
    for name, model in models.items():
        t0 = time.perf_counter()
        if model is None:
            model = DecisionTreeClassifier(max_depth=4, random_state=SEED)
            model.fit(X(s.train, expert_cols), y_tr)
            p_val, p_te = (
                model.predict(X(s.val, expert_cols)),
                model.predict(X(s.test, expert_cols)),
            )
        else:
            model.fit(X(s.train), y_tr)
            _serial(model)
            p_val, p_te = model.predict(X(s.val)), model.predict(X(s.test))
        m = {
            "val_accuracy": accuracy_score(y_val, p_val),
            "test_accuracy": accuracy_score(y_te, p_te),
            "test_macro_f1": f1_score(y_te, p_te, average="macro"),
            "fit_predict_s": time.perf_counter() - t0,
        }
        metrics[name], preds[name] = m, p_te
        rows.append([name, m["val_accuracy"], m["test_accuracy"], m["test_macro_f1"]])

    # Model selection on *validation* accuracy among learned models; test touched once.
    learned = [k for k in metrics if "baseline" not in k]
    best = max(learned, key=lambda k: metrics[k]["val_accuracy"])
    labels = sorted(df["modulation"].unique())
    cm = confusion_matrix(y_te, preds[best], labels=labels)
    # Recording-level decision by majority vote across its windows
    vote = (
        s.test.assign(pred=preds[best])
        .groupby("recording_id")
        .agg(true=("modulation", "first"), pred=("pred", lambda p: p.value_counts().index[0]))
    )
    rec_acc = float((vote["true"] == vote["pred"]).mean())
    ci = bootstrap_ci(s.test.assign(correct=(preds[best] == y_te.to_numpy())))
    by_snr = {
        "best": _snr_bin_accuracy(s.test, preds[best]),
        "expert": _snr_bin_accuracy(s.test, preds["hos_tree_depth4 (expert baseline)"]),
    }
    importances: dict[str, float] = {}
    rf = models["random_forest"]
    if hasattr(rf, "feature_importances_"):
        from openrf.pipeline.features import FEATURE_COLUMNS

        importances = dict(
            sorted(
                zip(FEATURE_COLUMNS, map(float, rf.feature_importances_), strict=True),
                key=lambda kv: -kv[1],
            )
        )

    results: dict[str, Any] = {
        "id": "EXP-001",
        "title": "Modulation classification from interpretable I/Q features",
        "split": s.describe(),
        "metrics": metrics,
        "selected_model": best,
        "recording_level_accuracy": rec_acc,
        "test_accuracy_ci95_recording_bootstrap": ci,
        "labels": labels,
        "confusion_matrix": cm.tolist(),
        "accuracy_by_snr": by_snr,
        "rf_feature_importance": importances,
    }
    md = "\n\n".join(
        [
            "Split by recording: "
            + ", ".join(
                f"{k} {v['recordings']} recordings / {v['windows']} windows"
                for k, v in s.describe().items()
            )
            + ".",
            md_table(["model", "val acc", "test acc", "test macro-F1"], rows),
            f"Selected on validation: **{best}**. Window-level test accuracy "
            f"{metrics[best]['test_accuracy']:.3f} (95% CI {ci[0]:.3f}–{ci[1]:.3f}, "
            "bootstrap over test recordings); recording-level (majority vote over windows) "
            f"{rec_acc:.3f}.",
            "Accuracy by SNR bin (test windows):\n\n"
            + md_table(
                ["SNR bin (dB)", f"{best}", "expert baseline"],
                [
                    [a["snr_bin"], a["accuracy"], b["accuracy"]]
                    for a, b in zip(by_snr["best"], by_snr["expert"], strict=True)
                ],
            ),
            "Confusion matrix (rows = true, cols = predicted):\n\n"
            + md_table(
                ["true \\ pred", *labels],
                [[lab, *map(int, r)] for lab, r in zip(labels, cm, strict=True)],
            ),
            "Top random-forest feature importances: "
            + ", ".join(f"`{k}` {v:.3f}" for k, v in list(importances.items())[:6]),
        ]
    )
    write_results(out / "EXP-001-modulation-classification", results, md)
    return results


# ---------------------------------------------------------------- EXP-002


def exp002_leakage(data_dir: Path, out: Path = EXPERIMENTS_DIR, n_seeds: int = 5) -> dict[str, Any]:
    df = load_features(data_dir)
    rows, raw = [], []
    for seed in range(n_seeds):
        # classification
        tr, te = random_window_split(df, seed)
        clf = _serial(
            RandomForestClassifier(200, random_state=seed, n_jobs=-1).fit(X(tr), tr["modulation"])
        )
        acc_rand = accuracy_score(te["modulation"], clf.predict(X(te)))
        s = group_split(df, seed)
        tr_g = pd.concat([s.train, s.val])
        clf = _serial(
            RandomForestClassifier(200, random_state=seed, n_jobs=-1).fit(
                X(tr_g), tr_g["modulation"]
            )
        )
        acc_grp = accuracy_score(s.test["modulation"], clf.predict(X(s.test)))
        # regression on recording-constant SNR
        reg = _serial(
            RandomForestRegressor(200, random_state=seed, n_jobs=-1).fit(X(tr), tr["snr_db"])
        )
        mae_rand = mean_absolute_error(te["snr_db"], reg.predict(X(te)))
        reg = _serial(
            RandomForestRegressor(200, random_state=seed, n_jobs=-1).fit(X(tr_g), tr_g["snr_db"])
        )
        mae_grp = mean_absolute_error(s.test["snr_db"], reg.predict(X(s.test)))
        shared = (
            len(set(tr["recording_id"]) & set(te["recording_id"])) / te["recording_id"].nunique()
        )
        raw.append(
            {
                "seed": seed,
                "acc_random": acc_rand,
                "acc_grouped": acc_grp,
                "mae_random": mae_rand,
                "mae_grouped": mae_grp,
                "test_recordings_also_in_train_random": shared,
            }
        )
    r = pd.DataFrame(raw)
    summary = {
        c: {"mean": float(r[c].mean()), "std": float(r[c].std(ddof=1))}
        for c in r.columns
        if c != "seed"
    }
    rows = [
        [
            "modulation accuracy",
            f"{summary['acc_random']['mean']:.3f} ± {summary['acc_random']['std']:.3f}",
            f"{summary['acc_grouped']['mean']:.3f} ± {summary['acc_grouped']['std']:.3f}",
        ],
        [
            "SNR MAE (dB)",
            f"{summary['mae_random']['mean']:.2f} ± {summary['mae_random']['std']:.2f}",
            f"{summary['mae_grouped']['mean']:.2f} ± {summary['mae_grouped']['std']:.2f}",
        ],
    ]
    results: dict[str, Any] = {
        "id": "EXP-002",
        "title": "Data leakage from overlapping windows",
        "n_seeds": n_seeds,
        "per_seed": raw,
        "summary": summary,
    }
    md = "\n\n".join(
        [
            f"Random forest, {n_seeds} seeds (mean ± sample std). Windows overlap by 50%.",
            md_table(["task", "random window split (leaky)", "recording-grouped split"], rows),
            "With the random split, "
            f"{summary['test_recordings_also_in_train_random']['mean']:.0%} of test "
            "recordings also contribute windows to training.",
        ]
    )
    write_results(out / "EXP-002-window-leakage", results, md)
    return results


# ---------------------------------------------------------------- EXP-003


def exp003_snr_estimation(data_dir: Path, out: Path = EXPERIMENTS_DIR) -> dict[str, Any]:
    df = load_features(data_dir)
    s = group_split(df, SEED)
    tr = pd.concat([s.train, s.val])
    y = s.test["snr_db"].to_numpy()

    preds: dict[str, np.ndarray] = {
        "mean_snr (baseline)": DummyRegressor().fit(X(tr), tr["snr_db"]).predict(X(s.test)),
        "m2m4_moment_estimator (classical)": s.test["snr_m2m4_db"].to_numpy(),
        "psd_split_estimator (classical)": s.test["snr_psd_db"].to_numpy(),
    }
    # The PSD estimator is defined at the measurement bandwidth; a linear
    # calibration on training data is the fair classical comparison.
    a, b = np.polyfit(tr["snr_psd_db"], tr["snr_db"], 1)
    preds["psd_split_calibrated (classical)"] = a * s.test["snr_psd_db"].to_numpy() + b
    hgb = HistGradientBoostingRegressor(random_state=SEED).fit(X(tr), tr["snr_db"])
    preds["hist_gradient_boosting"] = hgb.predict(X(s.test))

    overall = {k: float(mean_absolute_error(y, p)) for k, p in preds.items()}
    by_mod: dict[str, dict[str, float]] = {}
    for mod, g in s.test.groupby("modulation"):
        idx = s.test.index.get_indexer(g.index)
        by_mod[str(mod)] = {k: float(mean_absolute_error(y[idx], p[idx])) for k, p in preds.items()}
    in_range = (y > 0) & (y < 20)
    overall_mid = {
        k: float(mean_absolute_error(y[in_range], p[in_range])) for k, p in preds.items()
    }

    names = list(preds)
    results: dict[str, Any] = {
        "id": "EXP-003",
        "title": "SNR estimation: classical estimators vs learned regression",
        "split": s.describe(),
        "mae_db": overall,
        "mae_db_0_to_20": overall_mid,
        "mae_db_by_modulation": by_mod,
        "scatter": {
            "true": y[::7].tolist(),
            "hgb": preds["hist_gradient_boosting"][::7].tolist(),
            "m2m4": preds["m2m4_moment_estimator (classical)"][::7].tolist(),
        },
    }
    md = "\n\n".join(
        [
            "Mean absolute error in dB on held-out recordings (lower is better).",
            md_table(
                ["estimator", "MAE all", "MAE 0–20 dB"],
                [[k, overall[k], overall_mid[k]] for k in names],
            ),
            "MAE by modulation:\n\n"
            + md_table(
                ["modulation", *[n.split(" ")[0] for n in names]],
                [[m, *[v[n] for n in names]] for m, v in sorted(by_mod.items())],
            ),
        ]
    )
    write_results(out / "EXP-003-snr-estimation", results, md)
    return results


# ---------------------------------------------------------------- EXP-004


def exp004_interference_detection(data_dir: Path, out: Path = EXPERIMENTS_DIR) -> dict[str, Any]:
    df = load_features(data_dir)
    s = group_split(df, SEED)
    y_val = s.val["interference"].astype(int).to_numpy()
    y_te = s.test["interference"].astype(int).to_numpy()

    scores: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    # Baseline 1: narrowband-energy heuristic, no training at all
    scores["peak_to_median_db (heuristic)"] = (
        s.val["peak_to_median_db"].to_numpy(),
        s.test["peak_to_median_db"].to_numpy(),
    )
    scores["spectral_peaks count (heuristic)"] = (
        s.val["spectral_peaks"].to_numpy(),
        s.test["spectral_peaks"].to_numpy(),
    )
    # Unsupervised: model fitted on clean training windows only
    clean_tr = s.train[~s.train["interference"]]
    iso = make_pipeline(StandardScaler(), IsolationForest(n_estimators=300, random_state=SEED))
    iso.fit(X(clean_tr))
    scores["isolation_forest (unsupervised, clean-only)"] = (
        -iso.score_samples(X(s.val)),
        -iso.score_samples(X(s.test)),
    )
    # Supervised reference (requires labels; upper bound, not the main claim)
    sup = HistGradientBoostingClassifier(random_state=SEED).fit(X(s.train), s.train["interference"])
    scores["gradient_boosting (supervised reference)"] = (
        sup.predict_proba(X(s.val))[:, 1],
        sup.predict_proba(X(s.test))[:, 1],
    )

    res: dict[str, dict[str, float]] = {}
    for name, (sv, st) in scores.items():
        # threshold chosen on validation to maximise F1, then frozen for test
        cand = np.quantile(sv, np.linspace(0.01, 0.99, 99))
        f1s = [f1_score(y_val, sv >= c) for c in cand]
        thr = float(cand[int(np.argmax(f1s))])
        pred = st >= thr
        tp = int(np.sum(pred & (y_te == 1)))
        res[name] = {
            "test_roc_auc": float(roc_auc_score(y_te, st)),
            "test_f1": float(f1_score(y_te, pred)),
            "test_precision": tp / max(int(pred.sum()), 1),
            "test_recall": tp / max(int(y_te.sum()), 1),
            "threshold": thr,
        }
    by_kind = {}
    for kind, g in s.test.groupby("interferer_kind"):
        if kind == "none":
            continue
        idx = s.test.index.get_indexer(g.index)
        iso_scores = scores["isolation_forest (unsupervised, clean-only)"][1]
        by_kind[str(kind)] = float(
            np.mean(
                iso_scores[idx] >= res["isolation_forest (unsupervised, clean-only)"]["threshold"]
            )
        )
    results: dict[str, Any] = {
        "id": "EXP-004",
        "title": "Interference-like pattern detection without decoding",
        "split": s.describe(),
        "positive_rate_test": float(y_te.mean()),
        "metrics": res,
        "isolation_forest_recall_by_interferer_kind": by_kind,
    }
    md = "\n\n".join(
        [
            f"Test positive rate (windows with an injected interferer): {y_te.mean():.2f}. "
            "Thresholds are tuned on validation (max F1) and frozen for test.",
            md_table(
                ["detector", "ROC-AUC", "F1", "precision", "recall"],
                [
                    [k, v["test_roc_auc"], v["test_f1"], v["test_precision"], v["test_recall"]]
                    for k, v in res.items()
                ],
            ),
            "Isolation-forest recall by interferer type: "
            + ", ".join(f"{k}: {v:.2f}" for k, v in by_kind.items()),
        ]
    )
    write_results(out / "EXP-004-interference-detection", results, md)
    return results


# ---------------------------------------------------------------- EXP-005


def exp005_link_validation(out: Path = EXPERIMENTS_DIR, n_bits: int = 200_000) -> dict[str, Any]:
    """Monte-Carlo BER of the simulator's own modems vs closed-form theory, and
    PER of the generic command frame vs distance vs the analytic prediction."""
    from openrf.dsp import demod
    from openrf.sim import channel
    from openrf.sim.signals import generate

    rng = np.random.default_rng(SEED)
    fs, sps = 1.0e6, 8
    curves: dict[str, list[dict[str, float]]] = {}
    for mod in (Modulation.BPSK, Modulation.QPSK, Modulation.QAM16, Modulation.FSK2):
        k = BITS_PER_SYMBOL[mod]
        pts = []
        for ebn0 in np.arange(0, 13, 2.0):
            sig = generate(mod, (n_bits // k) * sps, fs, sps=sps, rng=rng)
            snr = ebn0 + 10 * np.log10(k) - 10 * np.log10(sps)
            y, _ = channel.awgn(sig.iq, snr, rng, signal_power=1.0)
            if mod is Modulation.FSK2:
                bits = demod.demod_fsk2(y, sps, fs)
                ref = sig.bits[: bits.size]
            else:
                r = demod.demod_linear(
                    y, mod, sps, fs, estimate_cfo=False, pilot_symbols=sig.symbols[:256]
                )
                m = min(r.bits.size, sig.bits.size) - 16 * k
                bits, ref = r.bits[:m], sig.bits[:m]
            errors = int(np.sum(bits != ref))
            pts.append(
                {
                    "ebn0_db": float(ebn0),
                    "ber_sim": errors / bits.size,
                    "ber_theory": propagation.ber_theory(mod.value, float(ebn0)),
                    "errors": errors,
                    "bits": int(bits.size),
                }
            )
        curves[mod.value] = pts

    per_pts = []
    s = drone_link.LinkScenario(modulation=Modulation.QPSK, freq_offset_hz=1_000.0)
    for d in np.geomspace(2_000, 30_000, 12):
        s.distance_m = float(d)
        n_frames = 150
        lost = 0
        theory = 0.0
        for _ in range(n_frames):
            fr = drone_link.simulate_frame(s, "uplink", rng)
            lost += not fr.crc_ok
            theory = fr.per_theory
        per_pts.append(
            {
                "distance_m": float(d),
                "ebn0_db": fr.ebn0_db,
                "per_sim": lost / n_frames,
                "per_theory": theory,
                "frames": n_frames,
            }
        )

    def worst_ratio(pts: list[dict[str, float]]) -> float:
        rel = [
            abs(p["ber_sim"] - p["ber_theory"]) / p["ber_theory"] for p in pts if p["errors"] >= 50
        ]
        return float(max(rel)) if rel else float("nan")

    results: dict[str, Any] = {
        "id": "EXP-005",
        "title": "Simulator validation: BER and PER against theory",
        "ber_curves": curves,
        "per_vs_distance": per_pts,
        "max_relative_ber_error_where_errors_ge_50": {k: worst_ratio(v) for k, v in curves.items()},
    }
    md = "\n\n".join(
        [
            "Max relative BER deviation from theory (points with ≥ 50 bit errors): "
            + ", ".join(
                f"{k} {v:.1%}"
                for k, v in results["max_relative_ber_error_where_errors_ge_50"].items()
            ),
            md_table(
                ["Eb/N0 (dB)", *[f"{m} sim / theory" for m in curves]],
                [
                    [
                        p["ebn0_db"],
                        *[
                            f"{curves[m][i]['ber_sim']:.2e} / {curves[m][i]['ber_theory']:.2e}"
                            for m in curves
                        ],
                    ]
                    for i, p in enumerate(curves["BPSK"])
                ],
            ),
            "Generic uplink frame (152 bits, QPSK, 1 kHz CFO, no FEC), PER vs distance:\n\n"
            + md_table(
                ["distance (m)", "Eb/N0 (dB)", "PER sim", "PER theory"],
                [
                    [round(p["distance_m"]), p["ebn0_db"], p["per_sim"], p["per_theory"]]
                    for p in per_pts
                ],
            ),
        ]
    )
    write_results(out / "EXP-005-link-validation", results, md)
    return results


ALL: dict[str, Callable[..., dict[str, Any]]] = {
    "EXP-001": exp001_modulation_classification,
    "EXP-002": exp002_leakage,
    "EXP-003": exp003_snr_estimation,
    "EXP-004": exp004_interference_detection,
}


def run_all(
    data_dir: Path, out: Path = EXPERIMENTS_DIR, fast: bool = False
) -> dict[str, dict[str, Any]]:
    """EXP-001 to EXP-005. ``fast`` shrinks the seed and bit counts for the end-to-end
    test; the CLI only allows it with an output directory outside ``experiments/``."""
    res = {k: f(data_dir, out) for k, f in ALL.items() if not (fast and k == "EXP-002")}
    if fast:
        res["EXP-002"] = exp002_leakage(data_dir, out, n_seeds=2)
    res["EXP-005"] = exp005_link_validation(out, n_bits=20_000 if fast else 200_000)
    return res
