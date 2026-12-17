// Engine selection: use the Python backend when it is reachable (local dev /
// `openrf serve`), otherwise fall back to the in-browser TypeScript engine so the
// static GitHub Pages build is fully interactive.
import { useEffect, useRef, useState } from "react";
import { Rng } from "../engine/math";
import { constellation, measure, render, spectrumDbfs, type Measurements, type SimParams } from "../engine/sim";

export type EngineKind = "python" | "browser" | "detecting";
export type ProvenanceKind = "SIMULATED" | "RECORDED" | "LIVE";

export interface Frame {
  provenance: ProvenanceKind;
  validation: string;
  source_id: string;
  sample_rate: number;
  spectrum: { f_start: number; f_stop: number; db: number[]; rbw_hz?: number };
  time: { i: number[]; q: number[]; dt: number };
  constellation: [number, number][];
  measurements: Measurements;
  ground_truth?: { snr_db: number; modulation: string; signal_offset_hz: number };
  compute_ms?: number;
  note?: string;
  engine: EngineKind;
}

const BASE = import.meta.env.BASE_URL;

export async function detectBackend(): Promise<boolean> {
  // A build served under a sub-path (GitHub Pages) is static: there is no API to probe.
  if (BASE !== "/") return false;
  try {
    const ctl = new AbortController();
    const t = setTimeout(() => ctl.abort(), 900);
    const r = await fetch("/api/health", { signal: ctl.signal });
    clearTimeout(t);
    if (!r.ok) return false;
    const j = await r.json();
    return j?.engine === "python";
  } catch {
    return false;
  }
}

export function useEngine(): EngineKind {
  const [kind, setKind] = useState<EngineKind>("detecting");
  useEffect(() => {
    detectBackend().then((ok) => setKind(ok ? "python" : "browser"));
  }, []);
  return kind;
}

export async function loadJson<T>(name: string, apiPath?: string, engine?: EngineKind): Promise<T | null> {
  try {
    if (engine === "python" && apiPath) {
      const r = await fetch(apiPath);
      if (r.ok) return (await r.json()) as T;
    }
    const r = await fetch(`${BASE}data/${name}`);
    return r.ok ? ((await r.json()) as T) : null;
  } catch {
    return null;
  }
}

function browserFrame(p: SimParams, rng: Rng): Frame {
  const n = 16384;
  const x = render(p, n, rng);
  const spec = spectrumDbfs(x, 8192, n - 8192);
  const pts = 512;
  const step = spec.length / pts;
  const db: number[] = [];
  for (let i = 0; i < pts; i++) {
    let m = -300;
    for (let j = 0; j < step; j++) m = Math.max(m, spec[i * step + j]);
    db.push(m);
  }
  return {
    provenance: "SIMULATED",
    validation: "SOFTWARE_TESTED",
    source_id: "browser-sim",
    sample_rate: p.sample_rate,
    spectrum: { f_start: -p.sample_rate / 2, f_stop: p.sample_rate / 2, db },
    time: { i: Array.from(x.re.subarray(0, 400)), q: Array.from(x.im.subarray(0, 400)), dt: 1 / p.sample_rate },
    constellation: constellation(x, p),
    measurements: measure(x, p.sample_rate),
    ground_truth: { snr_db: p.snr_db, modulation: p.modulation, signal_offset_hz: p.signal_offset_hz + p.freq_offset_hz },
    engine: "browser",
  };
}

/** Stream analyser frames from whichever engine is active. */
export function useAnalyzerStream(params: SimParams, engine: EngineKind, running: boolean, fps = 12): Frame | null {
  const [frame, setFrame] = useState<Frame | null>(null);
  const paramsRef = useRef(params);
  const wsRef = useRef<WebSocket | null>(null);
  paramsRef.current = params;

  // python engine: WebSocket
  useEffect(() => {
    if (engine !== "python" || !running) return;
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/ws/stream`);
    wsRef.current = ws;
    ws.onopen = () => ws.send(JSON.stringify({ source: "sim", params: paramsRef.current, fps }));
    ws.onmessage = (ev) => {
      const f = JSON.parse(ev.data);
      if (!f.error) setFrame({ ...f, engine: "python" });
    };
    return () => {
      ws.close();
      wsRef.current = null;
    };
  }, [engine, running, fps]);

  useEffect(() => {
    const ws = wsRef.current;
    if (engine === "python" && ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ params }));
  }, [params, engine]);

  // browser engine: timer loop
  useEffect(() => {
    if (engine !== "browser" || !running) return;
    const rng = new Rng(Date.now() & 0xffff);
    let alive = true;
    const tick = () => {
      if (!alive) return;
      const t0 = performance.now();
      const f = browserFrame(paramsRef.current, rng);
      f.compute_ms = Math.round((performance.now() - t0) * 10) / 10;
      setFrame(f);
      setTimeout(tick, Math.max(0, 1000 / fps - (performance.now() - t0)));
    };
    tick();
    return () => {
      alive = false;
    };
  }, [engine, running, fps]);

  return frame;
}
