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
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupShuffleSplit

from openrf.pipeline.features import FEATURE_COLUMNS

ROOT = Path(__file__).resolve().parents[3]
EXPERIMENTS_DIR = ROOT / "experiments"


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


def write_results(exp_dir: Path, results: dict[str, Any], results_md: str) -> None:
    """Write results.json and replace the RESULTS block in the report README.

    The narrative (question, hypothesis, method, limitations) is written by
    hand; only the block between the markers is generated, so every number in
    a report comes from an actual run.
    """
    exp_dir.mkdir(parents=True, exist_ok=True)
    (exp_dir / "results.json").write_text(json.dumps(results, indent=2, default=_default))
    readme = exp_dir / "README.md"
    if readme.exists():
        text = readme.read_text()
        block = f"<!-- RESULTS:START -->\n{results_md.strip()}\n<!-- RESULTS:END -->"
        text = re.sub(
            r"<!-- RESULTS:START -->.*?<!-- RESULTS:END -->", lambda _: block, text, flags=re.DOTALL
        )
        readme.write_text(text)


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
