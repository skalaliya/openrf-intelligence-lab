"""Shared evaluation utilities.

The single most important rule here: **split by recording, never by window**.
Windows cut from the same recording share its emitter, SNR, carrier offset,
interferer and receiver impairments, and with 50% overlap they share half of
their samples. A window-level random split puts near-duplicates on both sides
and measures memorisation, not generalisation. EXP-002 quantifies the effect.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupShuffleSplit

from openrf.pipeline.features import FEATURE_COLUMNS

ROOT = Path(__file__).resolve().parents[3]
EXPERIMENTS_DIR = ROOT / "experiments"

# The confirmation corpus: same generator as the main corpus, a seed that was
# never used for model development, and its own recording-ID prefix. It is
# scored once per experiment, after every decision has been frozen on the
# validation split (see "Test-use ledger" in experiments/REGISTER.md).
CONFIRM_SEED = 2026
CONFIRM_PREFIX = "conf"
CONFIRM_SUBDIR = "confirm"
SEEDS = (0, 1, 2, 3, 4)


@dataclass(slots=True)
class Split:
    train: pd.DataFrame
    val: pd.DataFrame
    test: pd.DataFrame

    def describe(self) -> dict[str, Any]:
        return {
            name: {"windows": len(df), "recordings": int(df["recording_id"].nunique())}
            for name, df in (("train", self.train), ("val", self.val), ("test", self.test))
        }


def group_split(df: pd.DataFrame, seed: int = 0, test: float = 0.2, val: float = 0.2) -> Split:
    """60/20/20 train/val/test split with whole recordings kept together."""
    groups = df["recording_id"].to_numpy()
    gss = GroupShuffleSplit(n_splits=1, test_size=test, random_state=seed)
    trval_idx, test_idx = next(gss.split(df, groups=groups))
    trval = df.iloc[trval_idx]
    gss2 = GroupShuffleSplit(n_splits=1, test_size=val / (1 - test), random_state=seed + 1)
    tr_idx, val_idx = next(gss2.split(trval, groups=trval["recording_id"].to_numpy()))
    s = Split(trval.iloc[tr_idx], trval.iloc[val_idx], df.iloc[test_idx])
    assert not set(s.train.recording_id) & set(s.test.recording_id)
    assert not set(s.val.recording_id) & set(s.test.recording_id)
    return s


def random_window_split(
    df: pd.DataFrame, seed: int = 0, test: float = 0.2
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The *wrong* way, kept only to measure leakage in EXP-002."""
    rng = np.random.default_rng(seed)
    mask = rng.random(len(df)) < test
    return df[~mask], df[mask]


def X(df: pd.DataFrame, cols: tuple[str, ...] = FEATURE_COLUMNS) -> np.ndarray:
    return df[list(cols)].to_numpy(dtype=np.float64)


def load_features(data_dir: Path) -> pd.DataFrame:
    return pd.read_parquet(data_dir / "processed" / "features.parquet")


def assert_disjoint(*frames: pd.DataFrame) -> None:
    """Raise if any recording appears in more than one of ``frames``."""
    seen: dict[str, int] = {}
    for i, df in enumerate(frames):
        for rid in df["recording_id"].unique():
            if rid in seen and seen[rid] != i:
                raise ValueError(f"recording {rid} appears in sets {seen[rid]} and {i}")
            seen[str(rid)] = i


def assert_no_shared_samples(main: pd.DataFrame, other: pd.DataFrame) -> None:
    """Raise if any recording in ``other`` has the same samples (sha256 of the
    data file) as one in ``main``, whatever it is called."""
    shared = set(main["sha256"]) & set(other["sha256"])
    if shared:
        names = other.loc[other["sha256"].isin(shared), "recording_id"].tolist()
        raise ValueError(
            f"{len(shared)} recording(s) share samples with the main corpus, e.g. {names[:3]}; "
            "the confirmation corpus must be generated with its own seed (`make confirm`)"
        )


def load_confirmation(data_dir: Path) -> pd.DataFrame:
    """Feature windows of the confirmation corpus in ``data_dir/confirm``.

    Checked against the main corpus by content, not by name: confirmation IDs
    (``conf_*``) can never collide with main IDs (``rec_*``), so the guard
    compares the sha256 of every recording's samples. A match means the two
    corpora were not drawn independently and a confirmation score would leak.
    """
    processed = data_dir / CONFIRM_SUBDIR / "processed"
    if not (processed / "features.parquet").exists():
        raise FileNotFoundError(f"no confirmation corpus at {processed}; run `make confirm` first")
    conf = pd.read_parquet(processed / "features.parquet")
    main = data_dir / "processed"
    if (main / "recordings.parquet").exists():
        assert_no_shared_samples(
            pd.read_parquet(main / "recordings.parquet", columns=["recording_id", "sha256"]),
            pd.read_parquet(processed / "recordings.parquet", columns=["recording_id", "sha256"]),
        )
        assert_disjoint(pd.read_parquet(main / "features.parquet", columns=["recording_id"]), conf)
    return conf


def carried_confirmation(
    path: Path, decision: Mapping[str, Any], keys: Iterable[str]
) -> dict[str, Any] | None:
    """The confirmation record to keep when an experiment's development step is re-run.

    Re-running development must not wipe the record that the confirmation
    corpus was used, or the confirm step would score it a second time. If the
    frozen decision (the fields named by ``keys``) has changed since that score,
    refuse: the corpus has already been seen.
    """
    if not path.exists():
        return None
    old: dict[str, Any] = json.loads(path.read_text())
    conf: dict[str, Any] | None = old.get("confirmation")
    if not conf:
        return None
    keys = tuple(keys)
    before = tuple(old["decision"][k] for k in keys)
    if before != tuple(decision[k] for k in keys):
        raise RuntimeError(
            f"the confirmation corpus was scored on {conf['date']} for "
            f"{old['decision'].get('config', before)!r}; this run would freeze "
            f"{decision.get('config', '')!r}. "
            "A changed decision cannot be confirmed on the same corpus"
        )
    return conf


def confirmation_guard(path: Path) -> dict[str, Any]:
    """Load a development results.json for the confirm step, refusing a second score."""
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found: run the experiment's development step first to freeze a decision"
        )
    results: dict[str, Any] = json.loads(path.read_text())
    if results.get("confirmation"):
        raise RuntimeError(
            f"{results.get('id', 'this experiment')} was already scored on the confirmation "
            f"corpus on {results['confirmation']['date']}; it is scored once"
        )
    return results


def recording_bootstrap(
    df: pd.DataFrame, values: np.ndarray, n_boot: int = 2000, seed: int = 0
) -> tuple[float, float]:
    """95 % interval of the window-weighted mean of ``values``, resampling whole
    recordings (the unit of independence), so the interval is not over-confident.

    ``values`` is one number per row of ``df``: 1/0 for correct, or a paired
    difference such as ``correct_a - correct_b``.
    """
    if len(values) != len(df):
        raise ValueError(f"{len(values)} values for {len(df)} windows")
    per = (
        df.assign(_v=np.asarray(values, dtype=np.float64))
        .groupby("recording_id")["_v"]
        .agg(["sum", "count"])
        .to_numpy()
    )
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(per), size=(n_boot, len(per)))
    stat = per[idx, 0].sum(axis=1) / per[idx, 1].sum(axis=1)
    return float(np.quantile(stat, 0.025)), float(np.quantile(stat, 0.975))


def paired_bootstrap(
    df: pd.DataFrame,
    correct_a: np.ndarray,
    correct_b: np.ndarray,
    n_boot: int = 2000,
    seed: int = 0,
) -> dict[str, Any]:
    """Accuracy difference A − B on the same windows, with a recording-level
    95 % interval. ``significant`` means the interval excludes zero."""
    a = np.asarray(correct_a, dtype=np.float64)
    b = np.asarray(correct_b, dtype=np.float64)
    diff = a - b
    lo, hi = recording_bootstrap(df, diff, n_boot, seed)
    return {
        "acc_a": float(a.mean()),
        "acc_b": float(b.mean()),
        "delta": float(diff.mean()),
        "ci95": (lo, hi),
        "significant": bool(lo > 0 or hi < 0),
    }


def multi_seed(
    fn: Callable[[int], Mapping[str, float]], seeds: Iterable[int] = SEEDS
) -> dict[str, Any]:
    """Run ``fn(seed)`` for each seed and summarise every metric it returns.

    Reports mean, sample standard deviation and min/max, plus the per-seed
    rows, so a single lucky seed cannot carry a claim.
    """
    rows = [{"seed": s, **{k: float(v) for k, v in fn(s).items()}} for s in seeds]
    if not rows:
        raise ValueError("no seeds")
    keys = [k for k in rows[0] if k != "seed"]
    summary = {}
    for k in keys:
        v = np.array([r[k] for r in rows])
        summary[k] = {
            "mean": float(v.mean()),
            "std": float(v.std(ddof=1)) if len(v) > 1 else 0.0,
            "min": float(v.min()),
            "max": float(v.max()),
        }
    return {"seeds": [r["seed"] for r in rows], "per_seed": rows, "summary": summary}


def write_results(exp_dir: Path, results: dict[str, Any], results_md: str) -> None:
    """Write results.json and replace the RESULTS block in the report README.

    The narrative (question, hypothesis, method, limitations) is written by
    hand; only the block between the markers is generated, so every number in
    a report comes from an actual run.
    """
    exp_dir.mkdir(parents=True, exist_ok=True)
    text = json.dumps(_finite(results), indent=2, default=_default, allow_nan=False)
    (exp_dir / "results.json").write_text(text)
    readme = exp_dir / "README.md"
    if readme.exists():
        text = readme.read_text()
        block = f"<!-- RESULTS:START -->\n{results_md.strip()}\n<!-- RESULTS:END -->"
        text = re.sub(
            r"<!-- RESULTS:START -->.*?<!-- RESULTS:END -->", lambda _: block, text, flags=re.DOTALL
        )
        readme.write_text(text)


def _finite(o: Any) -> Any:
    """Replace NaN and infinities with None (JSON null), recursively.

    ``json.dumps`` writes NaN as a bare ``NaN`` token, which is not JSON: a browser's
    ``JSON.parse`` rejects the whole file. An undefined metric (ROC AUC on a split with
    one class, say) is recorded as null instead.
    """
    if isinstance(o, dict):
        return {k: _finite(v) for k, v in o.items()}
    if isinstance(o, list | tuple):
        return [_finite(v) for v in o]
    if isinstance(o, np.ndarray):
        return _finite(o.tolist())
    if isinstance(o, float | np.floating) and not np.isfinite(o):
        return None
    return o


def _default(o: object) -> object:
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    raise TypeError(type(o))


def md_table(headers: list[str], rows: list[list[Any]]) -> str:
    def fmt(v: Any) -> str:
        if isinstance(v, float):
            return f"{v:.3f}"
        return str(v)

    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(fmt(v) for v in r) + " |" for r in rows]
    return "\n".join(out)
