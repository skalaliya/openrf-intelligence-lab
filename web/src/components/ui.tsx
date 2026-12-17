import type { ReactNode } from "react";
import type { EngineKind, ProvenanceKind } from "../lib/backend";

export function ProvenanceBadge({ kind, detail }: { kind: ProvenanceKind; detail?: string }) {
  const text = { SIMULATED: "SIMULATED DATA", RECORDED: "RECORDED DATA", LIVE: "LIVE SDR HARDWARE" }[kind];
  return (
    <span className={`prov prov-${kind.toLowerCase()}`} title={detail ?? "Data provenance"}>
      <span className="prov-dot" />
      {text}
    </span>
  );
}

export function EngineBadge({ engine }: { engine: EngineKind }) {
  const t =
    engine === "python"
      ? "Python engine · FastAPI WebSocket"
      : engine === "browser"
        ? "In-browser engine (TypeScript port)"
        : "Detecting engine…";
  return <span className={`engine engine-${engine}`}>{t}</span>;
}

export function Panel({ title, right, children, className = "", subtitle }: {
  title: string; right?: ReactNode; children: ReactNode; className?: string; subtitle?: string;
}) {
  return (
    <section className={`panel ${className}`}>
      <header className="panel-h">
        <div>
          <h3>{title}</h3>
          {subtitle && <p className="sub">{subtitle}</p>}
        </div>
        {right}
      </header>
      <div className="panel-b">{children}</div>
    </section>
  );
}

export function Slider({ label, value, min, max, step = 1, unit = "", onChange, format, hint }: {
  label: string; value: number; min: number; max: number; step?: number; unit?: string;
  onChange: (v: number) => void; format?: (v: number) => string; hint?: string;
}) {
  return (
    <label className="ctl" title={hint}>
      <span className="ctl-l">
        {label}
        <b>{format ? format(value) : `${value}${unit}`}</b>
      </span>
      <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} />
    </label>
  );
}

export function Select<T extends string>({ label, value, options, onChange }: {
  label: string; value: T; options: readonly T[] | { value: T; label: string }[]; onChange: (v: T) => void;
}) {
  const opts = (options as (T | { value: T; label: string })[]).map((o) => (typeof o === "string" ? { value: o, label: o } : o));
  return (
    <label className="ctl">
      <span className="ctl-l">{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value as T)}>
        {opts.map((o) => (
          <option key={o.value} value={o.value}>{o.label}</option>
        ))}
      </select>
    </label>
  );
}

export function Toggle({ label, value, onChange }: { label: string; value: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="toggle">
      <input type="checkbox" checked={value} onChange={(e) => onChange(e.target.checked)} />
      <span className="tg" />
      {label}
    </label>
  );
}

export function Stat({ label, value, unit, tone, sub }: { label: string; value: string; unit?: string; tone?: "good" | "warn" | "bad"; sub?: string }) {
  return (
    <div className={`stat ${tone ?? ""}`}>
      <span className="stat-l">{label}</span>
      <span className="stat-v">
        {value}
        {unit && <small>{unit}</small>}
      </span>
      {sub && <span className="stat-s">{sub}</span>}
    </div>
  );
}

export function StatusPill({ status }: { status: string }) {
  const s = status.toLowerCase().replace(/[^a-z]+/g, "-");
  return <span className={`pill pill-${s}`}>{status.replace(/_/g, " ")}</span>;
}

export const fmt = (v: number | null | undefined, d = 1) => (v === null || v === undefined || !Number.isFinite(v) ? "—" : v.toFixed(d));
