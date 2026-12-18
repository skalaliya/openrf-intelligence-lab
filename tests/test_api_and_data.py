from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from openrf.api.app import app
from openrf.hal.registry import available_sources, open_source
from openrf.hal.sources import SigMFFileSource, SimConfig, SimulatedSource
from openrf.io import sigmf
from openrf.ml.common import group_split
from openrf.pipeline import validate
from openrf.pipeline.corpus import generate_corpus
from openrf.pipeline.features import FEATURE_COLUMNS
from openrf.pipeline.run import run_pipeline
from openrf.provenance import Provenance

client = TestClient(app)


def test_sigmf_round_trip(tmp_path: Path) -> None:
    rng = np.random.default_rng(0)
    iq = (rng.standard_normal(1000) + 1j * rng.standard_normal(1000)).astype(np.complex128)
    rec = sigmf.write(tmp_path / "x", iq, 1e6, sigmf.WriteOptions(center_frequency=915e6))
    meta = json.loads(rec.path_meta.read_text())
    g = meta["global"]
    for key in ("core:datatype", "core:sample_rate", "core:version"):
        assert key in g
    assert g["core:datatype"] == "cf32_le"
    assert rec.path_data.stat().st_size == 1000 * 8
    back = sigmf.load(tmp_path / "x.sigmf-meta")
    assert back.provenance is Provenance.SIMULATED
    assert np.allclose(back.read(), iq.astype(np.complex64))
    assert np.allclose(back.read(100, 10), iq[100:110].astype(np.complex64))


def test_provenance_fails_closed() -> None:
    assert Provenance.parse(None) is Provenance.SIMULATED
    assert Provenance.parse("garbage") is Provenance.SIMULATED
    assert Provenance.parse("live") is Provenance.LIVE


def test_validation_flags_corrupt_files(tmp_path: Path) -> None:
    rng = np.random.default_rng(0)
    iq = (rng.standard_normal(100) + 1j * rng.standard_normal(100)) * 0.1
    rec = sigmf.write(tmp_path / "ok", iq, 1e6)
    assert validate.validate_recording(rec.path_meta).status is not validate.Status.FAIL
    with rec.path_data.open("ab") as f:
        f.write(b"\x00\x01\x02")  # truncated sample
    assert validate.validate_recording(rec.path_meta).status is validate.Status.FAIL
    clip = sigmf.write(tmp_path / "clip", np.where(np.arange(100) % 2, 1.0, -1.0) + 0j, 1e6)
    r = validate.validate_recording(clip.path_meta)
    assert r.status is validate.Status.WARN and any("clipping" in i for i in r.issues)


@pytest.fixture(scope="module")
def tiny_dataset(tmp_path_factory: pytest.TempPathFactory) -> Path:
    d = tmp_path_factory.mktemp("data")
    generate_corpus(d / "raw", n_recordings=21, n_samples=16_384, seed=1)
    run_pipeline(d, window=4096, hop=2048)
    return d


def test_pipeline_outputs(tiny_dataset: Path) -> None:
    m = json.loads((tiny_dataset / "processed" / "manifest.json").read_text())
    assert m["n_recordings"] == 21 and m["validation"]["FAIL"] == 0
    df = pd.read_parquet(tiny_dataset / "processed" / "features.parquet")
    assert set(FEATURE_COLUMNS) <= set(df.columns)
    assert df[list(FEATURE_COLUMNS)].notna().all().all()
    assert (df["provenance"] == "SIMULATED").all()
    assert len(df) == 21 * 7  # (16384 - 4096) / 2048 + 1 windows each
    assert len(m["sha256"]) == 21


def test_group_split_has_no_recording_overlap(tiny_dataset: Path) -> None:
    df = pd.read_parquet(tiny_dataset / "processed" / "features.parquet")
    s = group_split(df, seed=3)
    ids = [set(x.recording_id) for x in (s.train, s.val, s.test)]
    assert not (ids[0] & ids[1]) and not (ids[0] & ids[2]) and not (ids[1] & ids[2])
    assert sum(map(len, ids)) == df.recording_id.nunique()


def test_hal_sources(tiny_dataset: Path) -> None:
    infos = available_sources(tiny_dataset / "raw")
    kinds = {i.kind for i in infos}
    assert {"simulated", "sigmf-file", "soapysdr"} <= kinds
    soapy = next(i for i in infos if i.kind == "soapysdr")
    assert soapy.validation.value == "UNVALIDATED"
    src = open_source("file:rec_0000", tiny_dataset / "raw")
    assert isinstance(src, SigMFFileSource)
    assert src.info.provenance is Provenance.SIMULATED  # replayed sim stays SIMULATED
    assert src.read(40_000).size == 40_000  # loops past end of file
    with pytest.raises(ValueError):
        open_source("file:../../etc/passwd", tiny_dataset / "raw")


def test_simulated_source_respects_adc_bits() -> None:
    src = SimulatedSource(SimConfig(adc_bits=4, seed=0, signal_level_dbfs=-3))
    x = src.read(4096)
    assert len(np.unique(np.round(x.real, 6))) <= 16


def test_api_health_and_analyze() -> None:
    assert client.get("/api/health").json()["transmit_capability"] is False
    r = client.post(
        "/api/analyze", json={"params": {"modulation": "BPSK", "snr_db": 15, "seed": 1}}
    )
    assert r.status_code == 200
    f = r.json()
    assert f["provenance"] == "SIMULATED"
    assert len(f["spectrum"]["db"]) == 512
    assert f["measurements"]["snr_db"] == pytest.approx(15, abs=1.5)


def test_api_link() -> None:
    r = client.post("/api/link", json={"distance_m": 300, "modulation": "QPSK", "seed": 0})
    body = r.json()
    assert body["uplink"]["crc_ok"] and body["downlink"]["crc_ok"]
    assert client.post("/api/link", json={"distance_m": -5}).status_code == 422


def test_websocket_stream_updates_params() -> None:
    with client.websocket_connect("/ws/stream") as ws:
        ws.send_json({"params": {"modulation": "FSK2", "snr_db": 30}, "fps": 30})
        frames = [ws.receive_json() for _ in range(3)]
    assert all(f["provenance"] == "SIMULATED" for f in frames)
    assert frames[-1]["ground_truth"]["modulation"] == "FSK2"


@pytest.mark.parametrize(
    "params",
    [{"modulation": "XYZ"}, {"sps": "abc"}, {"snr_db": "nan"}, {"snr_db": "inf"}],
)
def test_api_analyze_rejects_bad_params(params: dict[str, str]) -> None:
    r = client.post("/api/analyze", json={"params": params, "n_samples": 2048})
    assert r.status_code == 422
    assert "invalid value" in r.json()["detail"]


def test_websocket_survives_bad_messages() -> None:
    with client.websocket_connect("/ws/stream") as ws:
        ws.send_json({"params": {"modulation": "XYZ"}})
        ws.send_json({"fps": "nan"})
        ws.send_json({"params": {"modulation": "BPSK"}, "fps": 30})
        msgs = [ws.receive_json() for _ in range(8)]
    errors = [m["error"] for m in msgs if "error" in m]
    assert any("modulation" in e for e in errors)
    assert any("fps" in e for e in errors)
    frames = [m for m in msgs if "error" not in m]
    assert frames and frames[-1]["ground_truth"]["modulation"] == "BPSK"
