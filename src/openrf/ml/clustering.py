"""EXP-009: without labels, does the feature space organise itself by
modulation, or by something else?

Two steps, like EXP-008.

:func:`exp009_clustering` (development only)
    Five train/validation re-splits of the development recordings; the seed-0
    test recordings are never used. On each split, standardise the EXP-008
    feature set (13 features, no ``power_db``), then fit k-means and a
    Gaussian mixture for k = 2…14 on the training windows **without labels**.
    k is chosen without labels too: silhouette for k-means, BIC for the
    mixture. Validation windows are then assigned to clusters and compared
    with three labellings the model never saw: modulation, SNR bin and the
    interference flag.

:func:`exp009_confirm` (once)
    Refits both methods with the frozen k on all development windows and
    scores the confirmation corpus the same way.

Scoring. Purity rewards labellings with few classes (interference has 2,
modulation 7), so the hypothesis is judged on chance-corrected measures:

- the adjusted Rand index (ARI), which is about 0 for random clusters;
- normalised mutual information (NMI) minus the NMI of the same clusters
  shuffled at random.

Both are reported next to that random-assignment baseline. Purity is
descriptive only.

Clustering is not used as a classifier here. Labels are used only to describe
what the clusters found, never to fit or choose anything.
"""

from __future__ import annotations

import datetime as dt
import re
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import adjusted_rand_score, normalized_mutual_info_score, silhouette_score
from sklearn.mixture import GaussianMixture
from sklearn.preprocessing import StandardScaler

from openrf.ml.analysis import NO_POWER, development_set, development_splits
from openrf.ml.common import (
    EXPERIMENTS_DIR,
    SEEDS,
    X,
    carried_confirmation,
    confirmation_guard,
    load_confirmation,
    load_features,
    md_table,
    multi_seed,
    write_results,
)

EXP_DIR_NAME = "EXP-009-unsupervised-structure"
FEATURES: tuple[str, ...] = NO_POWER  # the EXP-008 decision
K_RANGE: tuple[int, ...] = tuple(range(2, 15))
SNR_BINS = (-5, 0, 5, 10, 15, 20, 25)
TARGETS = ("modulation", "snr_bin", "interference")
METHODS = ("kmeans", "gmm", "kmeans_k7")
SILHOUETTE_SAMPLE = 3000
N_RANDOM = 20
FIGURE_POINTS = 900
PALETTE = (
    "#22d3ee",
    "#a78bfa",
    "#f472b6",
    "#34d399",
    "#fbbf24",
    "#f87171",
    "#60a5fa",
    "#c084fc",
    "#4ade80",
    "#fb923c",
    "#e879f9",
    "#2dd4bf",
    "#facc15",
    "#94a3b8",
)


def targets(df: pd.DataFrame) -> dict[str, np.ndarray]:
    """The three labellings clusters are compared against, as integer codes."""
    snr = pd.cut(df["snr_db"], list(SNR_BINS)).cat.codes.to_numpy()
    return {
        "modulation": pd.Categorical(df["modulation"]).codes.astype(np.int64),
        "snr_bin": snr.astype(np.int64),
        "interference": df["interference"].astype(bool).to_numpy().astype(np.int64),
    }


def purity(pred: np.ndarray, truth: np.ndarray) -> float:
    """Fraction of windows in their cluster's most common class."""
    table = pd.crosstab(pred, truth).to_numpy()
    return float(table.max(axis=1).sum() / table.sum())


def score(pred: np.ndarray, truth: np.ndarray, rng: np.random.Generator) -> dict[str, float]:
    """ARI, NMI and purity of ``pred`` against ``truth``, each next to the mean
    over ``N_RANDOM`` random assignments with the same cluster sizes."""
    shuffled = [rng.permutation(pred) for _ in range(N_RANDOM)]
    nmi = float(normalized_mutual_info_score(truth, pred))
    nmi_rand = float(np.mean([normalized_mutual_info_score(truth, p) for p in shuffled]))
    return {
        "ari": float(adjusted_rand_score(truth, pred)),
        "ari_random": float(np.mean([adjusted_rand_score(truth, p) for p in shuffled])),
        "nmi": nmi,
        "nmi_random": nmi_rand,
        "nmi_lift": nmi - nmi_rand,
        "purity": purity(pred, truth),
        "purity_random": float(np.mean([purity(p, truth) for p in shuffled])),
    }


def select_k(z: np.ndarray, seed: int) -> dict[str, Any]:
    """Fit k-means and a full-covariance Gaussian mixture for every k, without labels."""
    sil, bic, km, gm = {}, {}, {}, {}
    for k in K_RANGE:
        km[k] = KMeans(k, n_init=10, random_state=seed).fit(z)
        sil[k] = float(
            silhouette_score(z, km[k].labels_, sample_size=SILHOUETTE_SAMPLE, random_state=seed)
        )
        gm[k] = GaussianMixture(k, covariance_type="full", random_state=seed).fit(z)
        bic[k] = float(gm[k].bic(z))
    k_km = max(sil, key=lambda k: sil[k])
    k_gm = min(bic, key=lambda k: bic[k])
    return {
        "silhouette": sil,
        "bic": bic,
        "k_kmeans": k_km,
        "k_gmm": k_gm,
        "models": {"kmeans": km[k_km], "gmm": gm[k_gm], "kmeans_k7": km[7]},
    }


def seed_metrics(train: pd.DataFrame, val: pd.DataFrame, seed: int) -> dict[str, float]:
    scaler = StandardScaler().fit(X(train, FEATURES))
    sel = select_k(scaler.transform(X(train, FEATURES)), seed)
    zv = scaler.transform(X(val, FEATURES))
    tg = targets(val)
    rng = np.random.default_rng(seed)
    m: dict[str, float] = {"k:kmeans": sel["k_kmeans"], "k:gmm": sel["k_gmm"]}
    m.update({f"silhouette:{k}": v for k, v in sel["silhouette"].items()})
    m.update({f"bic:{k}": v for k, v in sel["bic"].items()})
    for method, model in sel["models"].items():
        pred = model.predict(zv)
        for t in TARGETS:
            for metric, v in score(pred, tg[t], rng).items():
                m[f"{method}:{t}:{metric}"] = v
    return m


def frozen_k(per_seed: list[dict[str, float]], method: str) -> int:
    """The k chosen most often across seeds (ties go to the smaller k)."""
    counts = Counter(int(r[f"k:{method}"]) for r in per_seed)
    return min(counts, key=lambda k: (-counts[k], k))


def verdict(summary: dict[str, dict[str, float]], method: str) -> dict[str, Any]:
    """Hypothesis: clusters follow SNR more than modulation, on both measures."""

    def mean(t: str, metric: str) -> float:
        return summary[f"{method}:{t}:{metric}"]["mean"]

    ari = mean("snr_bin", "ari") > mean("modulation", "ari")
    nmi = mean("snr_bin", "nmi_lift") > mean("modulation", "nmi_lift")
    return {
        "snr_beats_modulation_ari": ari,
        "snr_beats_modulation_nmi_lift": nmi,
        "supported": ari and nmi,
    }


def _figure_points(train: pd.DataFrame, val: pd.DataFrame, k: int) -> dict[str, Any]:
    """2-D PCA of a subsample of seed-0 validation windows, with every colouring."""
    scaler = StandardScaler().fit(X(train, FEATURES))
    zt = scaler.transform(X(train, FEATURES))
    pca = PCA(2, random_state=0).fit(zt)
    km = KMeans(k, n_init=10, random_state=0).fit(zt)
    idx = np.random.default_rng(0).choice(
        len(val), size=min(FIGURE_POINTS, len(val)), replace=False
    )
    sub = val.iloc[np.sort(idx)]
    zs = scaler.transform(X(sub, FEATURES))
    xy = pca.transform(zs)
    snr = pd.cut(sub["snr_db"], list(SNR_BINS)).astype(str).to_numpy()
    return {
        "explained_variance": pca.explained_variance_ratio_.tolist(),
        "x": np.round(xy[:, 0], 3).tolist(),
        "y": np.round(xy[:, 1], 3).tolist(),
        "modulation": sub["modulation"].astype(str).tolist(),
        "snr_bin": snr.tolist(),
        "interference": ["interferer" if v else "clean" for v in sub["interference"]],
        "kmeans": [f"cluster {c}" for c in km.predict(zs)],
    }


def _crosstab(train: pd.DataFrame, val: pd.DataFrame, k: int, by: str) -> dict[str, Any]:
    scaler = StandardScaler().fit(X(train, FEATURES))
    km = KMeans(k, n_init=10, random_state=0).fit(scaler.transform(X(train, FEATURES)))
    pred = km.predict(scaler.transform(X(val, FEATURES)))
    # Categorical labels keep the SNR bins in numeric order, not string order.
    raw = pd.cut(val["snr_db"], list(SNR_BINS)) if by == "snr_bin" else val[by]
    labels = pd.Categorical(raw)
    t = pd.crosstab(pd.Series(pred, name="cluster"), pd.Series(labels, name=by), dropna=False)
    return {
        "clusters": [int(c) for c in t.index],
        "labels": [str(c) for c in t.columns],
        "counts": t.to_numpy().tolist(),
    }


def exp009_clustering(
    data_dir: Path, out: Path = EXPERIMENTS_DIR, seeds: tuple[int, ...] = SEEDS
) -> dict[str, Any]:
    df = load_features(data_dir)
    splits = development_splits(df, seeds)
    by_seed = dict(zip(seeds, splits, strict=True))
    ms = multi_seed(lambda s: seed_metrics(*by_seed[s], seed=s), seeds)
    summary: dict[str, dict[str, float]] = ms["summary"]
    ks = {m: frozen_k(ms["per_seed"], m) for m in ("kmeans", "gmm")}
    decision = {
        "features": list(FEATURES),
        "k_kmeans": ks["kmeans"],
        "k_gmm": ks["gmm"],
        "config": f"k-means k = {ks['kmeans']}, GMM k = {ks['gmm']} on 13 features",
        "rule": "k chosen without labels on training windows (k-means: silhouette, GMM: BIC); "
        "the k chosen most often across seeds is frozen",
    }
    train0, val0 = splits[0]
    dev = development_set(df)
    results: dict[str, Any] = {
        "id": "EXP-009",
        "title": "Unsupervised structure: what do clusters find?",
        "split": {
            "development": {"windows": len(dev), "recordings": int(dev["recording_id"].nunique())},
            "test": "seed-0 test recordings set aside; not used by this experiment",
        },
        "seeds": list(seeds),
        "features": list(FEATURES),
        "k_range": list(K_RANGE),
        "chosen_k_per_seed": {
            m: [int(r[f"k:{m}"]) for r in ms["per_seed"]] for m in ("kmeans", "gmm")
        },
        "silhouette": [{"k": k, **summary[f"silhouette:{k}"]} for k in K_RANGE],
        "bic": [{"k": k, **summary[f"bic:{k}"]} for k in K_RANGE],
        "scores": {
            method: {
                t: {
                    metric: summary[f"{method}:{t}:{metric}"]
                    for metric in (
                        "ari",
                        "ari_random",
                        "nmi",
                        "nmi_random",
                        "nmi_lift",
                        "purity",
                        "purity_random",
                    )
                }
                for t in TARGETS
            }
            for method in METHODS
        },
        "verdict": {method: verdict(summary, method) for method in METHODS},
        "crosstab_kmeans_seed0": {
            by: _crosstab(train0, val0, ks["kmeans"], by) for by in ("modulation", "snr_bin")
        },
        "figure": _figure_points(train0, val0, ks["kmeans"]),
        "decision": decision,
        "multi_seed": ms,
        "confirmation": carried_confirmation(
            out / EXP_DIR_NAME / "results.json", decision, ("features", "k_kmeans", "k_gmm")
        ),
    }
    exp_dir = out / EXP_DIR_NAME
    write_results(exp_dir, results, render_markdown(results))
    (exp_dir / "figure.svg").write_text(render_svg(results["figure"]))
    return results


def exp009_confirm(data_dir: Path, out: Path = EXPERIMENTS_DIR) -> dict[str, Any]:
    """Score the frozen k once on the confirmation corpus."""
    results = confirmation_guard(out / EXP_DIR_NAME / "results.json")
    d = results["decision"]
    cols = tuple(d["features"])
    conf = load_confirmation(data_dir)
    dev = development_set(load_features(data_dir))
    scaler = StandardScaler().fit(X(dev, cols))
    zd, zc = scaler.transform(X(dev, cols)), scaler.transform(X(conf, cols))
    models = {
        "kmeans": KMeans(d["k_kmeans"], n_init=10, random_state=0).fit(zd),
        "gmm": GaussianMixture(d["k_gmm"], covariance_type="full", random_state=0).fit(zd),
        "kmeans_k7": KMeans(7, n_init=10, random_state=0).fit(zd),
    }
    tg = targets(conf)
    rng = np.random.default_rng(0)
    scores = {
        method: {t: score(model.predict(zc), tg[t], rng) for t in TARGETS}
        for method, model in models.items()
    }

    def holds(method: str) -> bool:
        s = scores[method]
        return bool(
            s["snr_bin"]["ari"] > s["modulation"]["ari"]
            and s["snr_bin"]["nmi_lift"] > s["modulation"]["nmi_lift"]
        )

    results["confirmation"] = {
        "date": dt.date.today().isoformat(),
        "corpus": {"windows": len(conf), "recordings": int(conf["recording_id"].nunique())},
        "trained_on": {"windows": len(dev), "recordings": int(dev["recording_id"].nunique())},
        "scores": scores,
        "supported": {m: holds(m) for m in METHODS},
    }
    write_results(out / EXP_DIR_NAME, results, render_markdown(results))
    return results


# ------------------------------------------------------------------ report

_TARGET_NAMES = {"modulation": "modulation", "snr_bin": "SNR bin", "interference": "interference"}
_METHOD_NAMES = {
    "kmeans": "k-means (k by silhouette)",
    "gmm": "Gaussian mixture (k by BIC)",
    "kmeans_k7": "k-means, k = 7 (reference)",
}


def _score_table(scores: dict[str, dict[str, Any]], with_std: bool) -> str:
    def cell(s: Any, key: str) -> str:
        if with_std:
            return f"{s[key]['mean']:.3f} ± {s[key]['std']:.3f}"
        return f"{s[key]:.3f}"

    def plain(s: Any, key: str) -> str:
        return f"{s[key]['mean']:.3f}" if with_std else f"{s[key]:.3f}"

    rows = []
    for method in METHODS:
        for t in TARGETS:
            s = scores[method][t]
            rows.append(
                [
                    _METHOD_NAMES[method] if t == "modulation" else "",
                    _TARGET_NAMES[t],
                    cell(s, "ari"),
                    plain(s, "ari_random"),
                    cell(s, "nmi"),
                    plain(s, "nmi_random"),
                    f"{plain(s, 'purity')} / {plain(s, 'purity_random')}",
                ]
            )
    return md_table(
        ["method", "against", "ARI", "ARI random", "NMI", "NMI random", "purity / random"], rows
    )


def render_markdown(r: dict[str, Any]) -> str:
    d = r["decision"]
    ck = r["chosen_k_per_seed"]
    parts = [
        f"Development set: {r['split']['development']['recordings']} recordings / "
        f"{r['split']['development']['windows']} windows, re-split into train and validation with "
        f"{len(r['seeds'])} seeds. The main test split is not used. Features: the 13 chosen in "
        "EXP-008 (no `power_db`), standardised on training windows. Clusters are fitted on "
        "training windows without labels; validation windows are assigned to them.",
        f"**k, chosen without labels:** k-means by silhouette picked "
        f"{', '.join(map(str, ck['kmeans']))} across seeds; the Gaussian mixture by BIC picked "
        f"{', '.join(map(str, ck['gmm']))}. **Frozen:** {d['config']}.",
        "### Clusters against three labellings (validation, mean ± sd over seeds)\n\n"
        'ARI is about 0 for random clusters. "Random" columns shuffle the same cluster '
        "assignments 20 times. Purity is descriptive; it favours labellings with few classes.\n\n"
        + _score_table(r["scores"], with_std=True),
        "**Hypothesis (clusters follow SNR more than modulation, on ARI and on NMI above "
        "random):** "
        + "; ".join(
            f"{_METHOD_NAMES[m]}: **{'supported' if v['supported'] else 'not supported'}**"
            for m, v in r["verdict"].items()
        )
        + ".",
        "### Choosing k without labels (training windows, mean over seeds)\n\n"
        + md_table(
            ["k", "k-means silhouette", "GMM BIC"],
            [
                [s["k"], f"{s['mean']:.3f}", f"{b['mean']:.0f}"]
                for s, b in zip(r["silhouette"], r["bic"], strict=True)
            ],
        ),
        "### What the k-means clusters contain (seed 0, validation windows)\n\n"
        + _crosstab_md(r["crosstab_kmeans_seed0"]["modulation"], "modulation")
        + "\n\n"
        + _crosstab_md(r["crosstab_kmeans_seed0"]["snr_bin"], "SNR bin (dB)"),
        "![2-D PCA projection of validation windows, coloured four ways](figure.svg)\n\n"
        f"Figure: 2-D PCA of {len(r['figure']['x'])} seed-0 validation windows "
        f"({sum(r['figure']['explained_variance']):.0%} of the variance), coloured by "
        "modulation, SNR bin, interference and k-means cluster.",
    ]
    c = r.get("confirmation")
    if c:
        parts.append(
            f"### Confirmation corpus (scored once, {c['date']})\n\n"
            f"Clusters refitted with the frozen k on the {c['trained_on']['recordings']} "
            f"development recordings; {c['corpus']['recordings']} confirmation recordings / "
            f"{c['corpus']['windows']} windows assigned to them.\n\n"
            + _score_table(c["scores"], with_std=False)
            + "\n\nHypothesis on the confirmation corpus: "
            + "; ".join(
                f"{_METHOD_NAMES[m]}: **{'holds' if v else 'does not hold'}**"
                for m, v in c["supported"].items()
            )
            + "."
        )
    else:
        parts.append(
            "### Confirmation corpus\n\nNot scored yet. Run "
            "`uv run openrf experiments --only EXP-009 --confirm` once the decision above is "
            "committed."
        )
    return "\n\n".join(parts)


def _crosstab_md(ct: dict[str, Any], name: str) -> str:
    return md_table(
        [f"cluster \\ {name}", *ct["labels"]],
        [[c, *row] for c, row in zip(ct["clusters"], ct["counts"], strict=True)],
    )


def _natural(label: str) -> tuple[str, float]:
    """Sort "(5, 10]" after "(0, 5]" and "cluster 10" after "cluster 9"."""
    m = re.search(r"-?\d+(\.\d+)?", label)
    return (label[: m.start()], float(m.group())) if m else (label, 0.0)


def render_svg(fig: dict[str, Any]) -> str:
    """Four scatter panels of the same 2-D projection, one colouring each."""
    panels = (
        ("modulation", "Modulation"),
        ("snr_bin", "SNR bin (dB)"),
        ("interference", "Interference"),
        ("kmeans", "k-means cluster"),
    )
    w, h, pad = 360, 300, 28
    xs, ys = np.asarray(fig["x"]), np.asarray(fig["y"])
    x0, x1 = float(np.quantile(xs, 0.005)), float(np.quantile(xs, 0.995))
    y0, y1 = float(np.quantile(ys, 0.005)), float(np.quantile(ys, 0.995))

    def px(v: float) -> float:
        return pad + (min(max(v, x0), x1) - x0) / (x1 - x0 or 1) * (w - 2 * pad)

    def py(v: float) -> float:
        return h - pad - (min(max(v, y0), y1) - y0) / (y1 - y0 or 1) * (h - 2 * pad - 40)

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {2 * w} {2 * h}" '
        f'width="{2 * w}" height="{2 * h}" font-family="sans-serif" font-size="11">',
        f'<rect width="{2 * w}" height="{2 * h}" fill="#0f172a"/>',
    ]
    for i, (key, title) in enumerate(panels):
        ox, oy = (i % 2) * w, (i // 2) * h
        cats = sorted(set(fig[key]), key=_natural)
        colour = {c: PALETTE[j % len(PALETTE)] for j, c in enumerate(cats)}
        out.append(f'<g transform="translate({ox},{oy})">')
        out.append(f'<text x="{pad}" y="18" fill="#e2e8f0" font-size="13">{title}</text>')
        for x, y, c in zip(xs, ys, fig[key], strict=True):
            out.append(
                f'<circle cx="{px(x):.1f}" cy="{py(y):.1f}" r="2" fill="{colour[c]}" '
                'fill-opacity="0.7"/>'
            )
        for j, c in enumerate(cats[:8]):
            lx, ly = pad + (j % 4) * 80, 32 + (j // 4) * 13
            out.append(f'<circle cx="{lx}" cy="{ly - 3}" r="3.5" fill="{colour[c]}"/>')
            out.append(f'<text x="{lx + 7}" y="{ly}" fill="#cbd5e1">{c}</text>')
        out.append("</g>")
    out.append("</svg>")
    return "\n".join(out)
