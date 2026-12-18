"""EXP-008: which features carry the modulation signal, and is ``power_db`` a
nuisance that a real receiver will break?

The experiment runs in two steps, and they are kept apart on purpose.

:func:`exp008_feature_analysis` (development only)
    The seed-0 test recordings are set aside and never used. Each of five
    seeds re-splits the remaining recordings into train and validation. On
    validation the step runs:

    - drop-one-feature accuracy;
    - permutation importance;
    - a PCA sweep;
    - a gain-shift stress test.

    It ends by freezing one configuration with the decision rules below and
    writing it to ``results.json``.

:func:`exp008_confirm` (once)
    Trains the frozen configuration and the 14-feature reference on the
    development recordings, then scores both on the confirmation corpus,
    together with the same gain-shift test. It refuses to run a second time.

Decision rules, fixed before the run:

R1
    Drop ``power_db`` unless keeping it is worth more than
    ``KEEP_POWER_MARGIN`` (1 point) of mean validation accuracy. Its value
    moves with receiver gain, so it has to earn its place.
R2
    Use PCA only if some k below the full dimension beats the R1 feature set
    without PCA on mean validation accuracy. If so, take the smallest such k
    that is also within ``PCA_TOLERANCE`` (0.5 point) of the best k.

Only the ``power_db`` decision is confirmatory. The drop-one results for the
other 13 features and the permutation importances are descriptive, and no
feature is dropped because it happened to rank last.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.inspection import permutation_importance
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

from openrf.ml.common import (
    EXPERIMENTS_DIR,
    SEEDS,
    X,
    assert_disjoint,
    group_split,
    load_confirmation,
    load_features,
    md_table,
    multi_seed,
    paired_bootstrap,
    recording_bootstrap,
    write_results,
)
from openrf.pipeline.features import FEATURE_COLUMNS, shift_gain

EXP_DIR_NAME = "EXP-008-feature-analysis"
POWER = "power_db"
NO_POWER: tuple[str, ...] = tuple(c for c in FEATURE_COLUMNS if c != POWER)
FEATURE_SETS: dict[str, tuple[str, ...]] = {"all": FEATURE_COLUMNS, "no_power": NO_POWER}
GAIN_SHIFTS_DB: tuple[float, ...] = (-20.0, -10.0, -3.0, 0.0, 3.0, 10.0, 20.0)
KEEP_POWER_MARGIN = 0.01
PCA_TOLERANCE = 0.005
PERMUTATION_REPEATS = 10


@dataclass(frozen=True, slots=True)
class Config:
    """A feature set, optionally projected by PCA, fed to the EXP-001 SVM."""

    features: tuple[str, ...]
    pca_k: int | None = None

    def model(self) -> Pipeline:
        steps: list[Any] = [StandardScaler()]
        if self.pca_k is not None:
            steps.append(PCA(self.pca_k, random_state=0))
        steps.append(SVC(C=10, gamma="scale"))
        return make_pipeline(*steps)

    def describe(self) -> str:
        if self.features == FEATURE_COLUMNS:
            name = "all 14 features"
        elif self.features == NO_POWER:
            name = "13 features, no power_db"
        else:
            name = f"{len(self.features)} features"
        return name + (f" → PCA {self.pca_k}" if self.pca_k is not None else "")


REFERENCE = Config(FEATURE_COLUMNS)


def development_splits(
    df: pd.DataFrame, seeds: tuple[int, ...] = SEEDS
) -> list[tuple[pd.DataFrame, pd.DataFrame]]:
    """Train/validation splits that never touch the seed-0 test recordings.

    The test carve of ``group_split(df, 0)`` is set aside once; each seed
    re-splits only the remaining development recordings (75/25, so 60/20 of the
    whole). Seed 0 reproduces ``group_split(df, 0)`` exactly. Calling
    ``group_split(df, seed)`` for other seeds would instead move test
    recordings into training.
    """
    test = group_split(df, 0).test
    dev = df[~df["recording_id"].isin(set(test["recording_id"]))]
    out = []
    for seed in seeds:
        gss = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=seed + 1)
        tr, va = next(gss.split(dev, groups=dev["recording_id"].to_numpy()))
        train, val = dev.iloc[tr], dev.iloc[va]
        assert_disjoint(train, val, test)
        out.append((train, val))
    return out


def development_set(df: pd.DataFrame) -> pd.DataFrame:
    """Every main-corpus window outside the seed-0 test recordings."""
    test_ids = set(group_split(df, 0).test["recording_id"])
    return df[~df["recording_id"].isin(test_ids)]


def _accuracy(model: Pipeline, cfg: Config, frame: pd.DataFrame) -> float:
    return float(np.mean(model.predict(X(frame, cfg.features)) == frame["modulation"].to_numpy()))


def _fit(cfg: Config, train: pd.DataFrame) -> Pipeline:
    return cfg.model().fit(X(train, cfg.features), train["modulation"])


def _gain_key(name: str, g: float) -> str:
    return f"gain:{name}:{g:+g}"


def seed_metrics(train: pd.DataFrame, val: pd.DataFrame, seed: int) -> dict[str, float]:
    """Every validation number for one development split."""
    m: dict[str, float] = {}
    models: dict[str, Pipeline] = {}
    for name, cols in FEATURE_SETS.items():
        cfg = Config(cols)
        models[name] = _fit(cfg, train)
        m[f"set:{name}"] = _accuracy(models[name], cfg, val)
        for g in GAIN_SHIFTS_DB:
            m[_gain_key(name, g)] = _accuracy(models[name], cfg, shift_gain(val, g))
        for k in range(2, len(cols) + 1):
            pca = Config(cols, k)
            m[f"pca:{name}:{k}"] = _accuracy(_fit(pca, train), pca, val)

    for c in FEATURE_COLUMNS:
        cfg = Config(tuple(x for x in FEATURE_COLUMNS if x != c))
        m[f"drop:{c}"] = _accuracy(_fit(cfg, train), cfg, val)

    pi = permutation_importance(
        models["all"],
        X(val),
        val["modulation"],
        n_repeats=PERMUTATION_REPEATS,
        random_state=seed,
        scoring="accuracy",
        n_jobs=-1,
    )
    for c, v in zip(FEATURE_COLUMNS, pi.importances_mean, strict=True):
        m[f"perm:{c}"] = float(v)
    return m


def decide(summary: dict[str, dict[str, float]]) -> dict[str, Any]:
    """Apply rules R1 and R2 to the multi-seed validation summary."""

    def mean(k: str) -> float:
        return summary[k]["mean"]

    power_worth = mean("set:all") - mean("set:no_power")
    keep_power = power_worth > KEEP_POWER_MARGIN
    name = "all" if keep_power else "no_power"
    cols = FEATURE_SETS[name]
    base = mean(f"set:{name}")
    sweep = {k: mean(f"pca:{name}:{k}") for k in range(2, len(cols))}
    best = max(sweep.values())
    candidates = [k for k, v in sweep.items() if v > base and v >= best - PCA_TOLERANCE]
    pca_k = min(candidates) if candidates else None
    frozen = Config(cols, pca_k)
    return {
        "keep_power_db": keep_power,
        "power_db_worth_val": power_worth,
        "feature_set": name,
        "features": list(cols),
        "pca_k": pca_k,
        "best_pca_k_val": max(sweep, key=lambda k: sweep[k]),
        "best_pca_val": best,
        "val_accuracy_without_pca": base,
        "val_accuracy": mean(f"pca:{name}:{pca_k}") if pca_k else base,
        "config": frozen.describe(),
        "rules": {
            "R1": "drop power_db unless it adds more than "
            f"{KEEP_POWER_MARGIN:.0%} mean val accuracy",
            "R2": "PCA only if some k below full dimension beats no-PCA on mean val accuracy; "
            f"then the smallest such k within {PCA_TOLERANCE:.1%} of the best",
        },
    }


def _summary_rows(summary: dict[str, dict[str, float]], prefix: str) -> list[dict[str, Any]]:
    return [
        {"key": k[len(prefix) :], "mean": v["mean"], "std": v["std"]}
        for k, v in summary.items()
        if k.startswith(prefix)
    ]


def exp008_feature_analysis(
    data_dir: Path, out: Path = EXPERIMENTS_DIR, seeds: tuple[int, ...] = SEEDS
) -> dict[str, Any]:
    df = load_features(data_dir)
    splits = development_splits(df, seeds)
    by_seed = dict(zip(seeds, splits, strict=True))
    ms = multi_seed(lambda s: seed_metrics(*by_seed[s], seed=s), seeds)
    summary: dict[str, dict[str, float]] = ms["summary"]
    decision = decide(summary)

    train0 = splits[0][0]
    explained = {}
    for name, cols in FEATURE_SETS.items():
        pca = PCA().fit(StandardScaler().fit_transform(X(train0, cols)))
        explained[name] = np.cumsum(pca.explained_variance_ratio_).tolist()
    pc = PCA(2).fit(StandardScaler().fit_transform(X(train0)))
    loadings = {
        f"PC{i + 1}": dict(
            sorted(
                zip(FEATURE_COLUMNS, map(float, pc.components_[i]), strict=True),
                key=lambda kv: -abs(kv[1]),
            )
        )
        for i in range(2)
    }

    dev = development_set(df)
    base = summary["set:all"]["mean"]
    results: dict[str, Any] = {
        "id": "EXP-008",
        "title": "Feature analysis: ablation, importance, PCA and a gain-shift stress test",
        "split": {
            "development": {
                "windows": len(dev),
                "recordings": int(dev["recording_id"].nunique()),
            },
            "per_seed_train_val": [
                {
                    "seed": s,
                    "train_recordings": int(tr["recording_id"].nunique()),
                    "val_recordings": int(va["recording_id"].nunique()),
                }
                for s, (tr, va) in by_seed.items()
            ],
            "test": "seed-0 test recordings set aside; not used by this experiment",
        },
        "seeds": list(seeds),
        "power_db_range_train": [float(train0[POWER].min()), float(train0[POWER].max())],
        "power_db_corr_snr_train": float(np.corrcoef(train0[POWER], train0["snr_db"])[0, 1]),
        "feature_sets": {k: summary[f"set:{k}"] for k in FEATURE_SETS},
        "drop_one": sorted(
            (
                {
                    "feature": c,
                    "mean": summary[f"drop:{c}"]["mean"],
                    "std": summary[f"drop:{c}"]["std"],
                    "delta_vs_all": summary[f"drop:{c}"]["mean"] - base,
                    "permutation_importance": summary[f"perm:{c}"]["mean"],
                    "permutation_importance_std": summary[f"perm:{c}"]["std"],
                }
                for c in FEATURE_COLUMNS
            ),
            key=lambda r: -r["permutation_importance"],
        ),
        "pca": {
            name: [
                {"k": int(r["key"]), "mean": r["mean"], "std": r["std"]}
                for r in _summary_rows(summary, f"pca:{name}:")
            ]
            for name in FEATURE_SETS
        },
        "pca_explained_variance_cumulative": explained,
        "pca_loadings_all": loadings,
        "gain_shift": {
            "shifts_db": list(GAIN_SHIFTS_DB),
            **{
                name: [{"shift_db": g, **summary[_gain_key(name, g)]} for g in GAIN_SHIFTS_DB]
                for name in FEATURE_SETS
            },
        },
        "decision": decision,
        "multi_seed": ms,
        "confirmation": _carried_confirmation(out / EXP_DIR_NAME / "results.json", decision),
    }
    write_results(out / EXP_DIR_NAME, results, render_markdown(results))
    return results


def _carried_confirmation(path: Path, decision: dict[str, Any]) -> dict[str, Any] | None:
    """Keep an earlier confirmation score when the development step is re-run.

    Re-running development must not wipe the record that the confirmation
    corpus was used, or ``--confirm`` would score it a second time. If the
    frozen decision has changed since that score, refuse: the corpus has
    already been seen.
    """
    if not path.exists():
        return None
    old: dict[str, Any] = json.loads(path.read_text())
    conf: dict[str, Any] | None = old.get("confirmation")
    if not conf:
        return None
    before = (old["decision"]["features"], old["decision"]["pca_k"])
    if before != (decision["features"], decision["pca_k"]):
        raise RuntimeError(
            f"the confirmation corpus was scored on {conf['date']} for "
            f"{old['decision']['config']!r}; this run would freeze {decision['config']!r}. "
            "A changed decision cannot be confirmed on the same corpus"
        )
    return conf


def exp008_confirm(data_dir: Path, out: Path = EXPERIMENTS_DIR) -> dict[str, Any]:
    """Score the frozen configuration once on the confirmation corpus."""
    path = out / EXP_DIR_NAME / "results.json"
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found: run `openrf experiments --only EXP-008` first to freeze a decision"
        )
    results: dict[str, Any] = json.loads(path.read_text())
    if results.get("confirmation"):
        raise RuntimeError(
            "EXP-008 was already scored on the confirmation corpus on "
            f"{results['confirmation']['date']}; it is scored once"
        )
    d = results["decision"]
    frozen = Config(tuple(d["features"]), d["pca_k"])
    conf = load_confirmation(data_dir)
    dev = development_set(load_features(data_dir))
    y = conf["modulation"].to_numpy()

    scored: dict[str, Any] = {}
    correct: dict[str, np.ndarray] = {}
    for label, cfg in (("frozen", frozen), ("reference", REFERENCE)):
        model = _fit(cfg, dev)
        correct[label] = model.predict(X(conf, cfg.features)) == y
        scored[label] = {
            "config": cfg.describe(),
            "accuracy": float(correct[label].mean()),
            "ci95_recording_bootstrap": recording_bootstrap(conf, correct[label]),
            "gain_shift": [
                {"shift_db": g, "accuracy": _accuracy(model, cfg, shift_gain(conf, g))}
                for g in GAIN_SHIFTS_DB
            ],
        }
    results["confirmation"] = {
        "date": dt.date.today().isoformat(),
        "corpus": {
            "windows": len(conf),
            "recordings": int(conf["recording_id"].nunique()),
        },
        "trained_on": {
            "windows": len(dev),
            "recordings": int(dev["recording_id"].nunique()),
        },
        **scored,
        "frozen_minus_reference": paired_bootstrap(conf, correct["frozen"], correct["reference"]),
    }
    write_results(out / EXP_DIR_NAME, results, render_markdown(results))
    return results


# ------------------------------------------------------------------ report


def _pm(mean: float, std: float) -> str:
    return f"{mean:.3f} ± {std:.3f}"


def render_markdown(r: dict[str, Any]) -> str:
    d = r["decision"]
    sp = r["split"]
    lo, hi = r["power_db_range_train"]
    parts = [
        f"Development set: {sp['development']['recordings']} recordings / "
        f"{sp['development']['windows']} windows, re-split into train and validation "
        f"with {len(r['seeds'])} seeds (seeds {', '.join(map(str, r['seeds']))}). The main "
        "test split is not used. Every number below is mean ± standard deviation of "
        "validation accuracy across those seeds.",
        md_table(
            ["feature set", "val accuracy"],
            [
                ["all 14 features", _pm(**_ms(r["feature_sets"]["all"]))],
                ["13 features, no power_db", _pm(**_ms(r["feature_sets"]["no_power"]))],
            ],
        ),
        f"**Decision (frozen before confirmation):** {d['config']}. Keeping `power_db` is worth "
        f"{d['power_db_worth_val'] * 100:+.2f} points on validation, against a "
        f"{KEEP_POWER_MARGIN * 100:.0f}-point bar (rule R1), so it is "
        f"**{'kept' if d['keep_power_db'] else 'dropped'}**. The best PCA projection "
        f"(k = {d['best_pca_k_val']}, {d['best_pca_val']:.3f}) "
        + (
            f"beats no PCA, so PCA with k = {d['pca_k']} is used (rule R2)."
            if d["pca_k"]
            else f"does not beat no PCA ({d['val_accuracy_without_pca']:.3f}), so PCA is not "
            "used (rule R2)."
        ),
        "### Gain-shift stress test (validation)\n\n"
        f"Received power in training spans {lo:.1f} to {hi:.1f} dB "
        f"(correlation with SNR {r['power_db_corr_snr_train']:+.2f}). Each row adds a receiver "
        "gain change to the validation windows. Only `power_db` moves; the other 13 features are "
        "computed after unit-power normalisation, so the 13-feature model is unchanged by "
        "construction.\n\n"
        + md_table(
            ["gain shift (dB)", "all 14 features", "no power_db"],
            [
                [f"{a['shift_db']:+g}", _pm(a["mean"], a["std"]), _pm(b["mean"], b["std"])]
                for a, b in zip(r["gain_shift"]["all"], r["gain_shift"]["no_power"], strict=True)
            ],
        ),
        "### Drop-one and permutation importance (validation, descriptive)\n\n"
        "Sorted by permutation importance in the 14-feature model. Δ is the change in mean "
        "validation accuracy when the feature is removed and the model retrained.\n\n"
        + md_table(
            ["feature", "permutation importance", "val acc without it", "Δ vs all 14"],
            [
                [
                    f"`{x['feature']}`",
                    _pm(x["permutation_importance"], x["permutation_importance_std"]),
                    _pm(x["mean"], x["std"]),
                    f"{x['delta_vs_all'] * 100:+.2f} pts",
                ]
                for x in r["drop_one"]
            ],
        ),
        "### PCA sweep (validation)\n\n"
        "Standardise → PCA(k) → the same SVM. At full dimension PCA is a rotation, to which the "
        "RBF kernel is invariant, so the last row of each column equals the no-PCA model.\n\n"
        + _pca_table(r),
    ]
    c = r.get("confirmation")
    if c:
        delta = c["frozen_minus_reference"]
        parts.append(
            f"### Confirmation corpus (scored once, {c['date']})\n\n"
            f"Both models trained on the {c['trained_on']['recordings']} development recordings, "
            f"scored on {c['corpus']['recordings']} confirmation recordings / "
            f"{c['corpus']['windows']} windows never used before.\n\n"
            + md_table(
                ["model", "accuracy", "95% CI (recording bootstrap)"],
                [
                    [
                        c[k]["config"],
                        c[k]["accuracy"],
                        f"{c[k]['ci95_recording_bootstrap'][0]:.3f}–"
                        f"{c[k]['ci95_recording_bootstrap'][1]:.3f}",
                    ]
                    for k in ("frozen", "reference")
                ],
            )
            + f"\n\nFrozen − reference: {delta['delta'] * 100:+.2f} points (95% CI "
            f"{delta['ci95'][0] * 100:+.2f} to {delta['ci95'][1] * 100:+.2f}), "
            f"{'significant' if delta['significant'] else 'not significant'}.\n\n"
            "Gain shift on the confirmation corpus:\n\n"
            + md_table(
                ["gain shift (dB)", c["frozen"]["config"], c["reference"]["config"]],
                [
                    [f"{a['shift_db']:+g}", a["accuracy"], b["accuracy"]]
                    for a, b in zip(
                        c["frozen"]["gain_shift"], c["reference"]["gain_shift"], strict=True
                    )
                ],
            )
        )
    else:
        parts.append(
            "### Confirmation corpus\n\nNot scored yet. Run "
            "`uv run openrf experiments --only EXP-008 --confirm` once the decision above is "
            "committed."
        )
    return "\n\n".join(parts)


def _ms(s: dict[str, float]) -> dict[str, float]:
    return {"mean": s["mean"], "std": s["std"]}


def _pca_table(r: dict[str, Any]) -> str:
    ev = r["pca_explained_variance_cumulative"]
    no_power = {x["k"]: x for x in r["pca"]["no_power"]}
    rows = []
    for x in r["pca"]["all"]:
        k = x["k"]
        npw = no_power.get(k)
        rows.append(
            [
                k,
                f"{ev['all'][k - 1]:.1%}",
                _pm(x["mean"], x["std"]),
                _pm(npw["mean"], npw["std"]) if npw else "—",
            ]
        )
    return md_table(
        ["k", "variance explained (14 features)", "all 14 → PCA k", "no power_db → PCA k"], rows
    )
