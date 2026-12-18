"""Fault injection for the data contract (docs/data-quality.md).

Each test writes a SigMF pair into a temporary directory, breaks it in one
specific way, validates it and asserts the exact status and issue text. Raw
corpus files are never touched.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from openrf.io import sigmf
from openrf.pipeline import validate
from openrf.pipeline.validate import Status, validate_recording

ROOT = Path(__file__).resolve().parents[1]
N = 4096


def _noise(seed: int = 0, scale: float = 0.1) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return (rng.normal(size=N) + 1j * rng.normal(size=N)) * scale


def _write(tmp_path: Path, iq: np.ndarray | None = None, **ann: int) -> sigmf.Recording:
    opts = sigmf.WriteOptions()
    if ann:
        opts.annotations = [sigmf.Annotation(ann["start"], ann["count"], "QPSK")]
    return sigmf.write(tmp_path / "rec", _noise() if iq is None else iq, 1e6, opts)


def _edit_global(rec: sigmf.Recording, fn: Callable[[dict[str, Any]], None]) -> None:
    meta = json.loads(rec.path_meta.read_text())
    fn(meta["global"])
    rec.path_meta.write_text(json.dumps(meta))


def _check(rec: sigmf.Recording, status: Status, issues: list[str]) -> validate.ValidationReport:
    rep = validate_recording(rec.path_meta)
    assert rep.status is status
    assert rep.issues == issues
    return rep


# --- clean recordings -------------------------------------------------------


def test_clean_recording_passes(tmp_path: Path) -> None:
    rep = _check(_write(tmp_path, start=0, count=N), Status.PASS, [])
    assert rep.n_samples == N and rep.non_finite == 0 and rep.clip_fraction == 0.0
    assert rep.dc_offset_dbc < validate.DC_WARN_DBC


# --- metadata faults (FAIL) -------------------------------------------------


def test_meta_file_missing(tmp_path: Path) -> None:
    rec = _write(tmp_path)
    rec.path_meta.unlink()
    _check(rec, Status.FAIL, ["metadata: unreadable (No such file or directory)"])


def test_meta_not_json(tmp_path: Path) -> None:
    rec = _write(tmp_path)
    rec.path_meta.write_text("{not json")
    _check(
        rec,
        Status.FAIL,
        ["metadata: not valid JSON (Expecting property name enclosed in double quotes, line 1)"],
    )


def test_meta_not_utf8(tmp_path: Path) -> None:
    rec = _write(tmp_path)
    rec.path_meta.write_bytes(b"\xff\xfe\x00{")
    _check(rec, Status.FAIL, ["metadata: not valid UTF-8 text"])


@pytest.mark.parametrize("text", ["[1, 2]", '{"captures": []}', '{"global": [1]}'])
def test_meta_without_global_object(tmp_path: Path, text: str) -> None:
    rec = _write(tmp_path)
    rec.path_meta.write_text(text)
    _check(rec, Status.FAIL, ["metadata: no 'global' object"])


def test_wrong_datatype(tmp_path: Path) -> None:
    rec = _write(tmp_path)
    _edit_global(rec, lambda g: g.update({"core:datatype": "cf64_le"}))
    _check(
        rec,
        Status.FAIL,
        ["metadata: core:datatype: String should match pattern '^(cf32_le|ci16_le|cu8)$'"],
    )


def test_missing_sample_rate(tmp_path: Path) -> None:
    rec = _write(tmp_path)
    _edit_global(rec, lambda g: g.pop("core:sample_rate"))
    _check(rec, Status.FAIL, ["metadata: core:sample_rate: Field required"])


def test_non_positive_sample_rate(tmp_path: Path) -> None:
    rec = _write(tmp_path)
    _edit_global(rec, lambda g: g.update({"core:sample_rate": 0}))
    _check(rec, Status.FAIL, ["metadata: core:sample_rate: Input should be greater than 0"])


def test_several_schema_errors_are_all_reported(tmp_path: Path) -> None:
    rec = _write(tmp_path)

    def both(g: dict[str, Any]) -> None:
        g.pop("core:sample_rate")
        g.pop("core:version")

    _edit_global(rec, both)
    _check(
        rec,
        Status.FAIL,
        ["metadata: core:sample_rate: Field required; core:version: Field required"],
    )


def test_unknown_provenance_label_fails(tmp_path: Path) -> None:
    rec = _write(tmp_path)
    _edit_global(rec, lambda g: g.update({"openrf:provenance": "MEASURED"}))
    rep = validate_recording(rec.path_meta)
    assert rep.status is Status.FAIL
    assert rep.issues[0].startswith("metadata: openrf:provenance: Input should be ")


def test_malformed_annotations(tmp_path: Path) -> None:
    rec = _write(tmp_path)
    meta = json.loads(rec.path_meta.read_text())
    meta["annotations"] = [{"core:sample_start": "zero", "core:sample_count": 10}]
    rec.path_meta.write_text(json.dumps(meta))
    _check(rec, Status.FAIL, ["metadata: malformed annotations"])


# --- data-file faults (FAIL) ------------------------------------------------


def test_data_file_missing(tmp_path: Path) -> None:
    rec = _write(tmp_path)
    rec.path_data.unlink()
    _check(rec, Status.FAIL, ["data file missing"])


def test_empty_data_file(tmp_path: Path) -> None:
    rec = _write(tmp_path)
    rec.path_data.write_bytes(b"")
    _check(rec, Status.FAIL, ["empty data file"])


@pytest.mark.parametrize(("datatype", "item"), [("cf32_le", 8), ("ci16_le", 4), ("cu8", 2)])
def test_size_not_a_multiple_of_the_sample_size(tmp_path: Path, datatype: str, item: int) -> None:
    rec = _write(tmp_path)
    _edit_global(rec, lambda g: (g.update({"core:datatype": datatype}), g.pop("core:sha512")))
    size = N * 8 - 1
    rec.path_data.write_bytes(rec.path_data.read_bytes()[:size])
    _check(rec, Status.FAIL, [f"data size {size} not a multiple of {item} ({datatype})"])


def test_truncated_on_a_sample_boundary_fails_the_checksum(tmp_path: Path) -> None:
    rec = _write(tmp_path)
    rec.path_data.write_bytes(rec.path_data.read_bytes()[: N * 4])
    _check(rec, Status.FAIL, ["data does not match core:sha512 (truncated or modified)"])


def test_modified_data_fails_the_checksum(tmp_path: Path) -> None:
    rec = _write(tmp_path)
    b = bytearray(rec.path_data.read_bytes())
    b[100] ^= 0x01
    rec.path_data.write_bytes(bytes(b))
    _check(rec, Status.FAIL, ["data does not match core:sha512 (truncated or modified)"])


def test_truncated_without_checksum_is_caught_by_annotations(tmp_path: Path) -> None:
    rec = _write(tmp_path, start=0, count=N)
    _edit_global(rec, lambda g: g.pop("core:sha512"))
    rec.path_data.write_bytes(rec.path_data.read_bytes()[: N * 4])
    _check(rec, Status.FAIL, [f"annotations end at sample {N} but data holds {N // 2} (truncated)"])


# --- sample faults ----------------------------------------------------------


def test_all_zeros(tmp_path: Path) -> None:
    rep = _check(_write(tmp_path, np.zeros(N, complex)), Status.FAIL, ["all-zero recording"])
    assert rep.dc_offset_dbc == -300.0 and rep.clip_fraction == 0.0


@pytest.mark.parametrize("value", [0.3 + 0.1j, 1.0 + 0.0j, -0.5j])
def test_constant_samples(tmp_path: Path, value: complex) -> None:
    rep = _check(
        _write(tmp_path, np.full(N, value)),
        Status.FAIL,
        ["no signal besides DC (constant samples)"],
    )
    assert rep.clip_fraction == 0.0 and rep.dc_offset_dbc == -300.0


def test_some_non_finite_samples(tmp_path: Path) -> None:
    iq = _noise()
    iq[:7] = np.nan
    iq[7:10] = np.inf
    rep = _check(_write(tmp_path, iq), Status.WARN, ["10 non-finite samples"])
    assert rep.non_finite == 10


def test_no_finite_samples(tmp_path: Path) -> None:
    rep = _check(
        _write(tmp_path, np.full(N, np.nan, complex)),
        Status.FAIL,
        [f"{N} non-finite samples", "no finite samples"],
    )
    assert rep.clip_fraction == 0.0 and rep.dc_offset_dbc == -300.0


def test_one_percent_clipping(tmp_path: Path) -> None:
    iq = _noise()
    k = N // 100  # 40 samples = 0.98 %
    iq[:k] = 1.0 + 0.0j
    rep = _check(
        _write(tmp_path, iq), Status.WARN, ["clipping on 0.98% of samples (ADC over-range)"]
    )
    assert rep.clip_fraction == pytest.approx(k / N)


def test_clipping_at_the_threshold_is_not_flagged(tmp_path: Path) -> None:
    iq = _noise()
    iq[: int(N * validate.CLIP_WARN_FRACTION)] = 1.0  # 4 samples = 0.098 %, under 0.1 %
    _check(_write(tmp_path, iq), Status.PASS, [])


def test_strong_dc(tmp_path: Path) -> None:
    rep = _check(_write(tmp_path, _noise() + 0.1), Status.WARN, ["strong DC component (-4.9 dBc)"])
    assert rep.dc_offset_dbc > validate.DC_WARN_DBC


def test_several_warnings_accumulate(tmp_path: Path) -> None:
    iq = _noise() + 0.1
    iq[0] = np.nan
    rec = _write(tmp_path, iq)
    _edit_global(rec, lambda g: g.pop("openrf:provenance"))
    rep = validate_recording(rec.path_meta)
    assert rep.status is Status.WARN
    assert rep.issues[0] == "1 non-finite samples"
    assert rep.issues[1].startswith("strong DC component (")
    assert rep.issues[2] == "no provenance label; treated as SIMULATED"


def test_missing_provenance(tmp_path: Path) -> None:
    rec = _write(tmp_path)
    _edit_global(rec, lambda g: g.pop("openrf:provenance"))
    rep = _check(rec, Status.WARN, ["no provenance label; treated as SIMULATED"])
    assert rep.provenance.value == "SIMULATED"


def test_missing_provenance_does_not_soften_a_fail(tmp_path: Path) -> None:
    rec = _write(tmp_path, np.zeros(N, complex))
    _edit_global(rec, lambda g: g.pop("openrf:provenance"))
    _check(rec, Status.FAIL, ["all-zero recording", "no provenance label; treated as SIMULATED"])


@pytest.mark.parametrize(("datatype", "dtype"), [("ci16_le", "<i2"), ("cu8", "u1")])
def test_integer_datatypes_are_read_and_validated(
    tmp_path: Path, datatype: str, dtype: str
) -> None:
    rec = _write(tmp_path)
    x = _noise()
    inter = np.empty(2 * N)
    inter[0::2], inter[1::2] = x.real, x.imag
    raw = (
        (inter * 32767).astype(dtype)
        if datatype == "ci16_le"
        else (inter * 127.5 + 127.5).astype(dtype)
    )
    raw.tofile(rec.path_data)
    _edit_global(rec, lambda g: (g.update({"core:datatype": datatype}), g.pop("core:sha512")))
    rep = _check(rec, Status.PASS, [])
    assert rep.n_samples == N


def test_known_limit_datatype_mislabel_is_not_detected(tmp_path: Path) -> None:
    """cf32 bytes labelled ci16_le have a valid size and no checksum to contradict them.
    The bytes alone cannot reveal the mistake; docs/data-quality.md lists this limit."""
    rec = _write(tmp_path)
    _edit_global(rec, lambda g: (g.update({"core:datatype": "ci16_le"}), g.pop("core:sha512")))
    assert validate_recording(rec.path_meta).status is not Status.FAIL


# --- quarantine report ------------------------------------------------------


def test_quarantine_lists_fail_then_warn_with_issues(tmp_path: Path) -> None:
    good = validate.ValidationReport(recording_id="a", status=Status.PASS)
    warn = validate.ValidationReport(recording_id="b", status=Status.WARN, issues=["w"])
    fail = validate.ValidationReport(recording_id="c", status=Status.FAIL, issues=["f"])
    q = validate.quarantine([good, warn, fail])
    assert (q["n"], q["PASS"], q["WARN"], q["FAIL"]) == (3, 1, 1, 1)
    assert [r["recording_id"] for r in q["recordings"]] == ["c", "b"]
    assert q["recordings"][0] == {"recording_id": "c", "status": "FAIL", "issues": ["f"]}
    assert q["policy"]["FAIL"].startswith("excluded")


# --- the document matches the code -----------------------------------------


def _doc() -> str:
    return (ROOT / "docs" / "data-quality.md").read_text()


def test_doc_states_every_threshold() -> None:
    doc = _doc()
    assert f"{validate.CLIP_LEVEL}" in doc
    assert f"{validate.CLIP_WARN_FRACTION:.1%}" in doc
    assert f"{validate.DC_WARN_DBC:.0f} dBc" in doc


def test_doc_lists_every_issue_text() -> None:
    """Every issue string the validator can emit appears in the document."""
    src = (ROOT / "src" / "openrf" / "pipeline" / "validate.py").read_text()
    literals = set(re.findall(r'_fail\(rid, f?"([^"]+)"', src))
    literals |= set(re.findall(r'issues\.append\(f?"([^"]+)"', src))
    assert len(literals) >= 17, "issue texts not found; did a call wrap across lines?"
    literals.add("metadata: ")  # schema errors: "metadata: <field>: <message>"
    doc = _doc()
    for text in literals:
        stem = max(re.split(r"\{[^}]*\}", text), key=len).strip()
        assert stem in doc, f"docs/data-quality.md does not mention issue text {text!r}"


# --- the pipeline honours the contract --------------------------------------


def test_pipeline_quarantines_and_never_modifies_raw(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import pandas as pd
    from fastapi.testclient import TestClient

    from openrf.api import app as api
    from openrf.pipeline.corpus import generate_corpus
    from openrf.pipeline.run import run_pipeline

    raw = tmp_path / "raw"
    generate_corpus(raw, n_recordings=4, n_samples=8192, seed=5)
    bad = raw / "rec_0001.sigmf-data"
    bad.write_bytes(bad.read_bytes()[: 8192 * 4])  # truncated on a sample boundary
    before = {p.name: p.read_bytes() for p in raw.iterdir()}

    m = run_pipeline(tmp_path, window=4096, hop=2048)

    assert {p.name: p.read_bytes() for p in raw.iterdir()} == before
    q = json.loads((tmp_path / "processed" / "quarantine.json").read_text())
    assert (q["n"], q["FAIL"]) == (4, 1) and q["PASS"] + q["WARN"] == 3
    assert q["recordings"][0] == {
        "recording_id": "rec_0001",
        "status": "FAIL",
        "issues": ["data does not match core:sha512 (truncated or modified)"],
    }
    assert {k: q[k] for k in ("n", "PASS", "WARN", "FAIL")} == m["validation"]
    recs = pd.read_parquet(tmp_path / "processed" / "recordings.parquet")
    assert "rec_0001" not in set(recs["recording_id"]) and "rec_0001" not in m["sha256"]
    report = json.loads((tmp_path / "interim" / "rec_0001.validation.json").read_text())
    assert report["status"] == "FAIL"
    assert not (tmp_path / "interim" / "rec_0001.cleaning.json").exists()

    monkeypatch.setattr(api, "DATA", tmp_path)
    client = TestClient(api.app)
    assert client.get("/api/quarantine").json() == q
    monkeypatch.setattr(api, "DATA", tmp_path / "nowhere")
    assert client.get("/api/quarantine").status_code == 404


def test_kept_warn_recordings_give_finite_features(tmp_path: Path) -> None:
    """WARN recordings are kept, so their features must be usable: non-finite samples must
    not leak into any column, and a window that cannot be measured is dropped and counted."""
    import pandas as pd

    from openrf.pipeline.features import FEATURE_COLUMNS
    from openrf.pipeline.run import run_pipeline

    n = 16_384
    rng = np.random.default_rng(1)
    nan = (rng.normal(size=n) + 1j * rng.normal(size=n)) * 0.1
    nan[100:105] = np.nan
    nan[9000] = np.inf
    gap = (rng.normal(size=n) + 1j * rng.normal(size=n)) * 0.1
    gap[4096:8192] = 0  # one window of dead air: no amplitude statistics to measure
    sigmf.write(tmp_path / "raw" / "nan", nan, 1e6)
    sigmf.write(tmp_path / "raw" / "gap", gap, 1e6)

    m = run_pipeline(tmp_path, window=4096, hop=2048)

    q = json.loads((tmp_path / "processed" / "quarantine.json").read_text())
    assert [r["recording_id"] for r in q["recordings"]] == ["nan"]
    assert q["recordings"][0]["issues"] == ["6 non-finite samples"]
    f = pd.read_parquet(tmp_path / "processed" / "features.parquet")
    assert np.isfinite(f[list(FEATURE_COLUMNS)].to_numpy()).all()
    assert m["dropped_windows"] == {"gap": 1}
    assert (f["recording_id"] == "nan").sum() == 7 and (f["recording_id"] == "gap").sum() == 6
    recs = pd.read_parquet(tmp_path / "processed" / "recordings.parquet").set_index("recording_id")
    assert recs.loc["nan", "validation"] == "WARN" and recs.loc["gap", "n_windows"] == 6
