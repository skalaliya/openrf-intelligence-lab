"""FastAPI service: REST for one-shot computations, WebSocket for streaming.

Why WebSocket (not SSE or polling): the analyser is bidirectional - the UI
changes parameters while frames stream back - and frames arrive at 10-25 Hz.
One socket carries both directions with no per-frame HTTP overhead.

Security posture: the server binds to localhost by default, exposes no
transmit path, accepts only bounded numeric parameters (validated and
clipped), and file playback is restricted to ``data/raw``.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import time
from pathlib import Path
from typing import Any, Literal

import numpy as np
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from openrf import __version__
from openrf.api.frames import build_frame, sim_config_from
from openrf.hal.base import SampleSource
from openrf.hal.registry import available_sources, open_source
from openrf.hal.sources import SigMFFileSource, SimulatedSource, render
from openrf.sim import drone_link as dl
from openrf.sim.signals import Modulation

ROOT = Path(__file__).resolve().parents[3]
# OPENRF_DATA / OPENRF_EXPERIMENTS point the server at another tree (the end-to-end
# tests serve a corpus and results built in a temporary directory).
DATA = Path(os.environ.get("OPENRF_DATA") or ROOT / "data")
RAW = DATA / "raw"
EXPERIMENTS = Path(os.environ.get("OPENRF_EXPERIMENTS") or ROOT / "experiments")
WEB_DIST = ROOT / "web" / "dist"

app = FastAPI(title="OpenRF Intelligence Lab API", version=__version__)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "version": __version__,
        "engine": "python",
        "transmit_capability": False,
    }


@app.get("/api/sources")
def sources() -> list[dict[str, Any]]:
    return [s.to_dict() for s in available_sources(RAW)]


class AnalyzeRequest(BaseModel):
    params: dict[str, float | int | str | bool] = Field(default_factory=dict)
    n_samples: int = Field(default=16_384, ge=1024, le=262_144)


@app.post("/api/analyze")
def analyze(req: AnalyzeRequest) -> dict[str, Any]:
    try:
        cfg = sim_config_from(dict(req.params))
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    rng = np.random.default_rng(cfg.seed)
    iq = render(cfg, req.n_samples, rng)
    return build_frame(iq, SimulatedSource(cfg).info, cfg)


class LinkRequest(BaseModel):
    distance_m: float = Field(500.0, gt=0, le=1e6)
    freq_mhz: float = Field(2440.0, ge=30, le=10_000)
    modulation: Literal["BPSK", "QPSK", "QAM16", "FSK2"] = "QPSK"
    path_loss_exponent: float = Field(2.0, ge=1.5, le=5.0)
    obstacle_loss_db: float = Field(0.0, ge=0, le=80)
    polarization_mismatch_deg: float = Field(0.0, ge=0, le=90)
    interference_dbm: float | None = Field(None, ge=-150, le=0)
    controller_tx_dbm: float = Field(20.0, ge=-30, le=30)
    drone_tx_dbm: float = Field(14.0, ge=-30, le=30)
    seed: int | None = None


@app.post("/api/link")
def link(req: LinkRequest) -> dict[str, Any]:
    s = dl.LinkScenario(
        freq_hz=req.freq_mhz * 1e6,
        distance_m=req.distance_m,
        path_loss_exponent=req.path_loss_exponent,
        obstacle_loss_db=req.obstacle_loss_db,
        polarization_mismatch_deg=req.polarization_mismatch_deg,
        interference_dbm=req.interference_dbm,
        modulation=Modulation(req.modulation),
        controller=dl.RadioConfig(tx_power_dbm=req.controller_tx_dbm),
        drone=dl.RadioConfig(tx_power_dbm=req.drone_tx_dbm),
    )
    rng = np.random.default_rng(req.seed)
    return {
        "provenance": "SIMULATED",
        "uplink": dl.simulate_frame(s, "uplink", rng).to_dict(),
        "downlink": dl.simulate_frame(s, "downlink", rng).to_dict(),
    }


@app.get("/api/experiments")
def experiments() -> dict[str, Any]:
    out = {}
    for p in sorted(EXPERIMENTS.glob("EXP-*/results.json")):
        out[p.parent.name] = json.loads(p.read_text())
    return out


@app.get("/api/dataset")
def dataset() -> dict[str, Any]:
    m = DATA / "processed" / "manifest.json"
    if not m.exists():
        raise HTTPException(404, "no processed dataset; run `openrf corpus && openrf pipeline`")
    manifest: dict[str, Any] = json.loads(m.read_text())
    manifest.pop("sha256", None)
    return manifest


@app.get("/api/quarantine")
def quarantine() -> dict[str, Any]:
    """Every recording validation did not PASS: FAIL (excluded) and WARN (kept, flagged)."""
    q = DATA / "processed" / "quarantine.json"
    if not q.exists():
        raise HTTPException(404, "no quarantine report; run `openrf pipeline`")
    report: dict[str, Any] = json.loads(q.read_text())
    return report


@app.websocket("/ws/stream")
async def stream(ws: WebSocket) -> None:
    """Protocol: client sends ``{"source": "sim"|"file:<id>", "params": {...}, "fps": 15}``
    at any time; server pushes one frame JSON per tick."""
    await ws.accept()
    cfg = sim_config_from({})
    source: SampleSource = SimulatedSource(cfg)
    source_id = "sim"
    fps = 15.0
    n = 16_384

    async def receive() -> None:
        nonlocal cfg, source, source_id, fps
        while True:
            msg = await ws.receive_json()
            if not isinstance(msg, dict):
                continue
            try:
                new_fps = float(msg.get("fps", fps))
            except (TypeError, ValueError):
                new_fps = float("nan")
            if not np.isfinite(new_fps):
                await ws.send_json({"error": "fps must be a finite number"})
                continue
            fps = float(np.clip(new_fps, 1, 30))
            new_id = str(msg.get("source", source_id))
            if new_id != source_id:
                if new_id == "sim":
                    source = SimulatedSource(cfg)
                elif new_id.startswith("file:"):
                    try:
                        src = open_source(new_id, RAW)
                    except (KeyError, ValueError, OSError):
                        await ws.send_json({"error": f"cannot open {new_id}"})
                        continue
                    source = src
                else:
                    await ws.send_json(
                        {"error": "only simulated and file sources are streamable here"}
                    )
                    continue
                source_id = new_id
            if isinstance(msg.get("params"), dict):
                try:
                    cfg = sim_config_from(msg["params"], cfg)
                except ValueError as e:
                    await ws.send_json({"error": str(e)})
                    continue
                if isinstance(source, SimulatedSource):
                    source.config = cfg

    recv = asyncio.create_task(receive())
    try:
        while not recv.done():
            t0 = time.perf_counter()
            iq = await asyncio.to_thread(source.read, n)
            sim_cfg = cfg if isinstance(source, SimulatedSource) else None
            frame = await asyncio.to_thread(build_frame, iq, source.info, sim_cfg)
            frame["compute_ms"] = round((time.perf_counter() - t0) * 1e3, 1)
            if isinstance(source, SigMFFileSource):
                frame["note"] = "replayed from SigMF file; provenance taken from file metadata"
            await ws.send_json(frame)
            await asyncio.sleep(max(0.0, 1 / fps - (time.perf_counter() - t0)))
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        recv.cancel()
        with contextlib.suppress(asyncio.CancelledError, WebSocketDisconnect):
            await recv


if WEB_DIST.exists():
    app.mount("/", StaticFiles(directory=WEB_DIST, html=True), name="web")
