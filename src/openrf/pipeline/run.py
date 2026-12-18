"""Pipeline orchestration.

Directory contract (the "medallion" layout, kept deliberately boring):

    data/raw/        immutable SigMF recordings (.sigmf-data + .sigmf-meta)
    data/interim/    validation reports, cleaning lineage (JSON per recording)
    data/processed/  analytical tables (Parquet) + manifest.json + quarantine.json

Raw data is never modified; everything downstream can be deleted and rebuilt
with ``openrf pipeline``. The manifest records counts, durations, SHA-256 of
every raw file and the code version so a dataset can be traced to its inputs.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from openrf import __version__
from openrf.io import sigmf
from openrf.logs import get_logger, kv
from openrf.pipeline import features, validate
from openrf.pipeline.validate import Status


def run_pipeline(data_dir: Path, window: int = 4096, hop: int = 2048) -> dict[str, Any]:
    raw = data_dir / "raw"
    interim = data_dir / "interim"
    processed = data_dir / "processed"
    interim.mkdir(parents=True, exist_ok=True)
    processed.mkdir(parents=True, exist_ok=True)
    log = get_logger("openrf.pipeline", data_dir / "pipeline.log")

    t_start = time.perf_counter()
    metas = sorted(raw.glob("*.sigmf-meta"))
    log.info("ingest_start", extra=kv(stage="ingest", n_files=len(metas), raw_dir=str(raw)))

    reports = []
    recording_rows: list[dict[str, Any]] = []
    feature_rows: list[dict[str, Any]] = []
    checksums: dict[str, str] = {}
    timings: dict[str, float] = {"validate": 0.0, "features": 0.0}
    dropped: dict[str, int] = {}

    for meta_path in metas:
        t0 = time.perf_counter()
        rep = validate.validate_recording(meta_path)
        timings["validate"] += time.perf_counter() - t0
        reports.append(rep)
        (interim / f"{rep.recording_id}.validation.json").write_text(rep.model_dump_json(indent=2))
        level = "warning" if rep.status is Status.WARN else "info"
        if rep.status is Status.FAIL:
            level = "error"
        getattr(log, level)(
            "validated",
            extra=kv(
                stage="validate",
                recording=rep.recording_id,
                status=rep.status.value,
                issues=rep.issues,
                clip_fraction=round(rep.clip_fraction, 6),
            ),
        )
        if rep.status is Status.FAIL:
            continue

        rec = sigmf.load(meta_path)
        checksums[rep.recording_id] = sigmf.sha256_file(rec.path_data)
        sc: dict[str, Any] = rec.meta["global"].get("openrf:scenario", {})
        iq = rec.read()
        t0 = time.perf_counter()
        _, lineage = features.clean(iq)
        (interim / f"{rep.recording_id}.cleaning.json").write_text(json.dumps(lineage, indent=2))
        rows = features.extract(iq, rec.sample_rate, window, hop)
        # Windows that cannot be measured (dead air, or a feature that is not finite)
        # are dropped, never imputed, and counted in the manifest.
        rows = [r for r in rows if all(np.isfinite(r[c]) for c in features.FEATURE_COLUMNS)]
        n_drop = features.n_windows(iq.size, window, hop) - len(rows)
        if n_drop:
            dropped[rep.recording_id] = n_drop
            log.warning(
                "windows_dropped",
                extra=kv(stage="features", recording=rep.recording_id, n=n_drop),
            )
        timings["features"] += time.perf_counter() - t0
        label_cols = {
            "recording_id": rep.recording_id,
            "provenance": rep.provenance.value,
            "modulation": sc.get("modulation"),
            "snr_db": sc.get("snr_db"),
            "interference": bool(sc.get("interference", False)),
            "interferer_kind": sc.get("interferer_kind", "none"),
        }
        for r in rows:
            feature_rows.append({**label_cols, **r})
        recording_rows.append(
            {
                **label_cols,
                "validation": rep.status.value,
                "n_samples": rep.n_samples,
                "sample_rate": rep.sample_rate,
                "clip_fraction": rep.clip_fraction,
                "dc_offset_dbc": rep.dc_offset_dbc,
                "n_windows": len(rows),
                "sha256": checksums[rep.recording_id],
                **{f"scenario_{k}": v for k, v in sc.items() if k not in label_cols},
            }
        )
        log.info(
            "features_extracted",
            extra=kv(stage="features", recording=rep.recording_id, windows=len(rows)),
        )

    feats_df = pd.DataFrame(feature_rows)
    recs_df = pd.DataFrame(recording_rows)
    feats_df.to_parquet(processed / "features.parquet", index=False)
    recs_df.to_parquet(processed / "recordings.parquet", index=False)
    feats_df.head(500).to_csv(processed / "features_sample.csv", index=False)

    manifest = {
        "openrf_version": __version__,
        "window": window,
        "hop": hop,
        "overlap": 1 - hop / window,
        "validation": validate.summarize(reports),
        "n_recordings": len(recs_df),
        "n_windows": len(feats_df),
        "dropped_windows": dropped,
        "feature_columns": list(features.FEATURE_COLUMNS),
        "label_columns": ["modulation", "snr_db", "interference"],
        "provenance": sorted(set(recs_df["provenance"])) if len(recs_df) else [],
        "class_counts": recs_df["modulation"].value_counts().to_dict() if len(recs_df) else {},
        "raw_bytes": int(sum(p.stat().st_size for p in raw.glob("*.sigmf-data"))),
        "parquet_bytes": int((processed / "features.parquet").stat().st_size),
        "timings_s": {k: round(v, 3) for k, v in timings.items()},
        "total_s": round(time.perf_counter() - t_start, 3),
        "sha256": checksums,
    }
    (processed / "manifest.json").write_text(json.dumps(manifest, indent=2))
    (processed / "quarantine.json").write_text(json.dumps(validate.quarantine(reports), indent=2))
    log.info(
        "pipeline_done",
        extra=kv(
            stage="done", **{k: manifest[k] for k in ("n_recordings", "n_windows", "total_s")}
        ),
    )
    return manifest
