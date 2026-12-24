import { createContext, useContext, useRef, type CSSProperties, type ReactNode } from "react";
import type { EngineKind, ProvenanceKind } from "../lib/backend";
import { useOverflow } from "../lib/hooks";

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

export function PageHeader({ eyebrow, title, children, right }: { eyebrow: string; title: string; children: ReactNode; right?: ReactNode }) {
  return (
    <header className="page-h">
      <div>
        <span className="eyebrow">{eyebrow}</span>
        <h1>{title}</h1>
        <p>{children}</p>
      </div>
      {right && <div className="page-r">{right}</div>}
    </header>
  );
}

const PanelTitle = createContext("");

/** What a table or code block needs to be scrolled from the keyboard, but only while it does scroll. */
function useScrollable(what: string) {
  const ref = useRef<HTMLDivElement>(null);
  const title = useContext(PanelTitle);
  const over = useOverflow(ref);
  return { ref, ...(over && { tabIndex: 0, role: "region", "aria-label": title ? `${title}, ${what}` : what }) };
}

export function Panel({ title, right, children, className = "", subtitle, id }: {
  title: string; right?: ReactNode; children: ReactNode; className?: string; subtitle?: string; id?: string;
}) {
  return (
    <section className={`panel ${className}`} id={id}>
      <header className="panel-h">
        <div>
          <h2 tabIndex={id ? -1 : undefined}>{title}</h2>
          {subtitle && <p className="sub">{subtitle}</p>}
        </div>
        {right}
      </header>
      <div className="panel-b"><PanelTitle value={title}>{children}</PanelTitle></div>
    </section>
  );
}

/** `cards` turns each row into a small block on phones: the last cell goes under the others.
 *  "lead" puts the first cell on its own line too, and labels the cells that carry `data-label`. */
export function Table({ children, minWidth, cards }: { children: ReactNode; minWidth?: number; cards?: boolean | "lead" }) {
  const scroll = useScrollable("table");
  return (
    <div className="t-wrap" {...scroll}>
      <table className={cards ? `t cards ${cards === "lead" ? "lead" : ""}` : "t"} style={{ minWidth }}>{children}</table>
    </div>
  );
}

export function Code({ children }: { children: string }) {
  const scroll = useScrollable("code");
  return <div className="code" {...scroll}><pre>{children}</pre></div>;
}

export function Slider({ label, value, min, max, step = 1, unit = "", onChange, format, hint }: {
  label: string; value: number; min: number; max: number; step?: number; unit?: string;
  onChange: (v: number) => void; format?: (v: number) => string; hint?: string;
}) {
  const shown = format ? format(value) : `${value}${unit}`;
  return (
    <label className="ctl" title={hint}>
      <span className="ctl-l">
        <span>{label}</span>
        <b>{shown}</b>
      </span>
      <input type="range" min={min} max={max} step={step} value={value} aria-label={label} aria-valuetext={shown}
        style={{ "--fill": `${((value - min) / (max - min)) * 100}%` } as CSSProperties} onChange={(e) => onChange(Number(e.target.value))} />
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
      <input type="checkbox" role="switch" checked={value} onChange={(e) => onChange(e.target.checked)} />
      <span className="tg" />
      {label}
    </label>
  );
}

/** `text` sets the value in a smaller size, for words rather than figures. */
export function Stat({ label, value, unit, tone, sub, text }: {
  label: string; value: string; unit?: string; tone?: "good" | "warn" | "bad"; sub?: string; text?: boolean;
}) {
  return (
    <div className={`stat ${tone ?? ""} ${text ? "words" : ""}`}>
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
