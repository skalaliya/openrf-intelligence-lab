// Lightweight plotting: canvas for real-time views, SVG for static research charts.
import { Fragment, useEffect, useImperativeHandle, useRef, forwardRef, type ReactNode } from "react";
import { formatHz } from "../engine/math";

const GRID = "rgba(148,163,184,0.12)";
const AXIS = "rgba(148,163,184,0.55)";
const FONT = "11px ui-monospace, SFMono-Regular, Menlo, monospace";

function useCanvas(draw: (ctx: CanvasRenderingContext2D, w: number, h: number) => void, deps: unknown[]) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const c = ref.current;
    if (!c) return;
    const dpr = window.devicePixelRatio || 1;
    const w = c.clientWidth;
    const h = c.clientHeight;
    if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) {
      c.width = Math.round(w * dpr);
      c.height = Math.round(h * dpr);
    }
    const ctx = c.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    draw(ctx, w, h);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return ref;
}

const PAD = { l: 46, r: 10, t: 10, b: 24 };

export function SpectrumCanvas({ db, fStart, fStop, center = 0, minDb = -120, maxDb = 0, hold, markers = [] }: {
  db: number[]; fStart: number; fStop: number; center?: number; minDb?: number; maxDb?: number; hold?: number[];
  markers?: { f: number; label: string; color: string }[];
}) {
  const ref = useCanvas((ctx, w, h) => {
    const pw = w - PAD.l - PAD.r;
    const ph = h - PAD.t - PAD.b;
    const x = (i: number) => PAD.l + (i / (db.length - 1)) * pw;
    const y = (v: number) => PAD.t + ((maxDb - Math.max(minDb, Math.min(maxDb, v))) / (maxDb - minDb)) * ph;
    ctx.font = FONT;
    ctx.strokeStyle = GRID;
    ctx.fillStyle = AXIS;
    ctx.lineWidth = 1;
    for (let v = maxDb; v >= minDb; v -= 20) {
      ctx.beginPath();
      ctx.moveTo(PAD.l, y(v));
      ctx.lineTo(w - PAD.r, y(v));
      ctx.stroke();
      ctx.fillText(`${v}`, 6, y(v) + 4);
    }
    for (let k = 0; k <= 8; k++) {
      const xx = PAD.l + (k / 8) * pw;
      ctx.beginPath();
      ctx.moveTo(xx, PAD.t);
      ctx.lineTo(xx, h - PAD.b);
      ctx.stroke();
      const every = pw < 420 ? 4 : 2;
      if (k % every === 0) {
        const s = formatHz(fStart + (k / 8) * (fStop - fStart) + center);
        const tw = ctx.measureText(s).width;
        ctx.fillText(s, Math.min(Math.max(xx - tw / 2, PAD.l), w - PAD.r - tw), h - 7);
      }
    }
    for (const m of markers) {
      const xx = PAD.l + ((m.f - fStart) / (fStop - fStart)) * pw;
      ctx.strokeStyle = m.color;
      ctx.setLineDash([4, 4]);
      ctx.beginPath();
      ctx.moveTo(xx, PAD.t);
      ctx.lineTo(xx, h - PAD.b);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = m.color;
      ctx.fillText(m.label, xx + 4, PAD.t + 12);
    }
    if (hold?.length) {
      ctx.strokeStyle = "rgba(251,191,36,0.55)";
      ctx.beginPath();
      hold.forEach((v, i) => (i ? ctx.lineTo(x(i), y(v)) : ctx.moveTo(x(i), y(v))));
      ctx.stroke();
    }
    if (!db.length) return;
    const g = ctx.createLinearGradient(0, PAD.t, 0, h - PAD.b);
    g.addColorStop(0, "rgba(34,211,238,0.35)");
    g.addColorStop(1, "rgba(34,211,238,0.0)");
    ctx.beginPath();
    db.forEach((v, i) => (i ? ctx.lineTo(x(i), y(v)) : ctx.moveTo(x(i), y(v))));
    ctx.lineTo(x(db.length - 1), h - PAD.b);
    ctx.lineTo(x(0), h - PAD.b);
    ctx.closePath();
    ctx.fillStyle = g;
    ctx.fill();
    ctx.strokeStyle = "#22d3ee";
    ctx.lineWidth = 1.4;
    ctx.beginPath();
    db.forEach((v, i) => (i ? ctx.lineTo(x(i), y(v)) : ctx.moveTo(x(i), y(v))));
    ctx.stroke();
    ctx.fillStyle = AXIS;
    ctx.fillText("dBFS", 6, h - 7);
  }, [db, fStart, fStop, minDb, maxDb, hold, markers]);
  return <canvas ref={ref} className="cv" />;
}

// Perceptually uniform "inferno" colormap (matplotlib stops), linearly interpolated to 256 entries.
const INFERNO = ["#000004", "#1b0c41", "#4a0c6b", "#781c6d", "#a52c60", "#cf4446", "#ed6925", "#fb9b06", "#f7d13d", "#fcffa4"];
const hex = (h: string) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
const COLORMAP: [number, number, number][] = Array.from({ length: 256 }, (_, i) => {
  const t = (i / 255) * (INFERNO.length - 1);
  const k = Math.min(Math.floor(t), INFERNO.length - 2);
  const a = hex(INFERNO[k]);
  const b = hex(INFERNO[k + 1]);
  const f = t - k;
  return [0, 1, 2].map((j) => Math.round(a[j] + (b[j] - a[j]) * f)) as [number, number, number];
});

export interface WaterfallHandle {
  push(row: number[]): void;
  clear(): void;
}

export const Waterfall = forwardRef<WaterfallHandle, { minDb?: number; maxDb?: number }>(function Waterfall(
  { minDb = -110, maxDb = -10 },
  ref,
) {
  const cv = useRef<HTMLCanvasElement>(null);
  useImperativeHandle(ref, () => ({
    push(row: number[]) {
      const c = cv.current;
      if (!c) return;
      const ctx = c.getContext("2d");
      if (!ctx) return;
      const w = row.length;
      if (c.width !== w) {
        c.width = w;
        c.height = 240;
      }
      ctx.drawImage(c, 0, 0, w, c.height - 1, 0, 1, w, c.height - 1);
      const img = ctx.createImageData(w, 1);
      for (let i = 0; i < w; i++) {
        const t = Math.max(0, Math.min(255, Math.round(((row[i] - minDb) / (maxDb - minDb)) * 255)));
        const [r, g, b] = COLORMAP[t];
        img.data.set([r, g, b, 255], i * 4);
      }
      ctx.putImageData(img, 0, 0);
    },
    clear() {
      const c = cv.current;
      c?.getContext("2d")?.clearRect(0, 0, c.width, c.height);
    },
  }), [minDb, maxDb]);
  return <canvas ref={cv} className="cv wf" />;
});

export function TimeCanvas({ i, q, dt }: { i: number[]; q: number[]; dt: number }) {
  const ref = useCanvas((ctx, w, h) => {
    let m = 1e-9;
    for (let k = 0; k < i.length; k++) m = Math.max(m, Math.abs(i[k]), Math.abs(q[k]));
    const pw = w - PAD.l - PAD.r;
    const ph = h - PAD.t - PAD.b;
    const x = (k: number) => PAD.l + (k / Math.max(i.length - 1, 1)) * pw;
    const y = (v: number) => PAD.t + ph / 2 - (v / m) * (ph / 2) * 0.92;
    ctx.font = FONT;
    ctx.strokeStyle = GRID;
    ctx.beginPath();
    ctx.moveTo(PAD.l, y(0));
    ctx.lineTo(w - PAD.r, y(0));
    ctx.stroke();
    const line = (arr: number[], c: string) => {
      ctx.strokeStyle = c;
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      arr.forEach((v, k) => (k ? ctx.lineTo(x(k), y(v)) : ctx.moveTo(x(k), y(v))));
      ctx.stroke();
    };
    line(i, "#22d3ee");
    line(q, "#f472b6");
    ctx.fillStyle = AXIS;
    ctx.fillText(`±${m.toFixed(3)} FS`, 4, PAD.t + 10);
    ctx.fillText(`${((i.length * dt) * 1e6).toFixed(0)} µs`, w - 60, h - 7);
    ctx.fillStyle = "#22d3ee";
    ctx.fillText("I", PAD.l + 6, h - 7);
    ctx.fillStyle = "#f472b6";
    ctx.fillText("Q", PAD.l + 20, h - 7);
  }, [i, q, dt]);
  return <canvas ref={ref} className="cv" />;
}

export function ConstellationCanvas({ pts, ideal = [], range = 2 }: { pts: [number, number][]; ideal?: [number, number][]; range?: number }) {
  const ref = useCanvas((ctx, w, h) => {
    const s = Math.min(w, h);
    const ox = (w - s) / 2;
    const oy = (h - s) / 2;
    const X = (v: number) => ox + s / 2 + (v / range) * (s / 2) * 0.95;
    const Y = (v: number) => oy + s / 2 - (v / range) * (s / 2) * 0.95;
    ctx.strokeStyle = GRID;
    ctx.beginPath();
    ctx.moveTo(X(-range), Y(0));
    ctx.lineTo(X(range), Y(0));
    ctx.moveTo(X(0), Y(-range));
    ctx.lineTo(X(0), Y(range));
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(X(0), Y(0), (s / 2) * 0.95 / range, 0, 2 * Math.PI);
    ctx.stroke();
    ctx.fillStyle = "rgba(167,139,250,0.55)";
    for (const [a, b] of pts) ctx.fillRect(X(a) - 1.2, Y(b) - 1.2, 2.4, 2.4);
    ctx.strokeStyle = "#fbbf24";
    for (const [a, b] of ideal) {
      ctx.beginPath();
      ctx.arc(X(a), Y(b), 4, 0, 2 * Math.PI);
      ctx.stroke();
    }
    ctx.font = FONT;
    ctx.fillStyle = AXIS;
    ctx.fillText("I", X(range) - 10, Y(0) - 4);
    ctx.fillText("Q", X(0) + 4, Y(range) + 10);
  }, [pts, ideal, range]);
  return <canvas ref={ref} className="cv square" />;
}

// ------------------------------------------------------------------ SVG charts

export interface Series {
  name: string;
  color: string;
  points: [number, number][];
  dashed?: boolean;
  dots?: boolean;
}

export function LineChart({ series, xLabel, yLabel, logY, logX, height = 260, yMin, yMax, xFmt, yFmt, legend = "inside", children }: {
  series: Series[]; xLabel: string; yLabel: string; logY?: boolean; logX?: boolean; height?: number;
  yMin?: number; yMax?: number; xFmt?: (v: number) => string; yFmt?: (v: number) => string;
  /** "below" puts the legend under the plot in two columns, for charts with many series. */
  legend?: "inside" | "below"; children?: ReactNode;
}) {
  const W = 560;
  const H = height;
  const p = { l: 56, r: 14, t: 12, b: 38 };
  const all = series.flatMap((s) => s.points).filter(([x, y]) => Number.isFinite(x) && Number.isFinite(y) && (!logY || y > 0));
  if (!all.length) return <div className="empty">no data</div>;
  const tx = (v: number) => (logX ? Math.log10(v) : v);
  const ty = (v: number) => (logY ? Math.log10(Math.max(v, 1e-12)) : v);
  const xs = all.map(([x]) => tx(x));
  const ys = all.map(([, y]) => ty(y));
  const x0 = Math.min(...xs);
  const x1 = Math.max(...xs);
  const y0 = yMin !== undefined ? ty(yMin) : Math.min(...ys);
  const y1 = yMax !== undefined ? ty(yMax) : Math.max(...ys);
  const X = (v: number) => p.l + ((tx(v) - x0) / (x1 - x0 || 1)) * (W - p.l - p.r);
  const Y = (v: number) => p.t + (1 - (Math.min(Math.max(ty(v), y0), y1) - y0) / (y1 - y0 || 1)) * (H - p.t - p.b);
  const yt = logY
    ? Array.from({ length: Math.floor(y1) - Math.ceil(y0) + 1 }, (_, k) => Math.pow(10, Math.ceil(y0) + k))
    : Array.from({ length: 6 }, (_, k) => y0 + (k / 5) * (y1 - y0));
  const xt = logX
    ? Array.from({ length: Math.floor(x1) - Math.ceil(x0) + 1 }, (_, k) => Math.pow(10, Math.ceil(x0) + k))
    : Array.from({ length: 6 }, (_, k) => x0 + (k / 5) * (x1 - x0));
  return (
    <svg viewBox={`0 0 ${W} ${legend === "below" ? H + 8 + Math.ceil(series.length / 2) * 15 : H}`} className="chart" role="img" aria-label={`${yLabel} vs ${xLabel}`}>
      {yt.map((v) => (
        <g key={`y${v}`}>
          <line x1={p.l} x2={W - p.r} y1={Y(v)} y2={Y(v)} className="grid" />
          <text x={p.l - 6} y={Y(v) + 4} textAnchor="end">{yFmt ? yFmt(v) : logY ? `1e${Math.round(Math.log10(v))}` : v.toFixed(Math.abs(y1 - y0) < 5 ? 2 : 0)}</text>
        </g>
      ))}
      {xt.map((v) => (
        <text key={`x${v}`} x={X(v)} y={H - p.b + 16} textAnchor="middle">{xFmt ? xFmt(v) : v.toFixed(0)}</text>
      ))}
      <text x={(W + p.l) / 2} y={H - 4} textAnchor="middle" className="lbl">{xLabel}</text>
      <text x={12} y={(H - p.b) / 2} textAnchor="middle" className="lbl" transform={`rotate(-90 12 ${(H - p.b) / 2})`}>{yLabel}</text>
      {series.map((s) => {
        const pts = s.points.filter(([x, y]) => Number.isFinite(y) && (!logY || y > 0) && Number.isFinite(x));
        return (
          <g key={s.name}>
            <polyline fill="none" stroke={s.color} strokeWidth={1.8} strokeDasharray={s.dashed ? "5 4" : undefined}
              points={pts.map(([x, y]) => `${X(x)},${Y(y)}`).join(" ")} />
            {s.dots && pts.map(([x, y], k) => <circle key={k} cx={X(x)} cy={Y(y)} r={3} fill={s.color} />)}
          </g>
        );
      })}
      {children}
      <g transform={legend === "below" ? `translate(${p.l}, ${H + 6})` : `translate(${p.l + 8}, ${p.t + 6})`}>
        {series.map((s, k) => (
          <g key={s.name} transform={legend === "below"
            ? `translate(${(k % 2) * ((W - p.l - p.r) / 2)}, ${Math.floor(k / 2) * 15})`
            : `translate(0, ${k * 15})`}>
            <line x1={0} x2={16} y1={5} y2={5} stroke={s.color} strokeWidth={2} strokeDasharray={s.dashed ? "4 3" : undefined} />
            <text x={22} y={9} className="leg">{s.name}</text>
          </g>
        ))}
      </g>
    </svg>
  );
}

export function BarChart({ data, max = 1, fmt = (v: number) => v.toFixed(3), highlight }: {
  data: { label: string; value: number; err?: [number, number]; tone?: string }[]; max?: number; fmt?: (v: number) => string; highlight?: string;
}) {
  return (
    <div className="bars">
      {data.map((d) => (
        <div key={d.label} className={`bar-row ${d.label === highlight ? "hl" : ""}`}>
          <span className="bar-l" title={d.label}>{d.label}</span>
          <span className="bar-t">
            <span className={`bar-f ${d.tone ?? ""}`} style={{ width: `${Math.max(0, Math.min(1, d.value / max)) * 100}%` }} />
            {d.err && (
              <span className="bar-err" style={{ left: `${(d.err[0] / max) * 100}%`, width: `${((d.err[1] - d.err[0]) / max) * 100}%` }} />
            )}
          </span>
          <span className="bar-v">{fmt(d.value)}</span>
        </div>
      ))}
    </div>
  );
}

/**
 * Row-normalised count matrix. Square (a confusion matrix) unless `cols` is given:
 * then rows and columns are different labellings (a cross-tabulation) and every cell
 * shares one colour scale, since there is no diagonal to reward.
 */
export function Heatmap({ labels, matrix, cols, label }: { labels: string[]; matrix: number[][]; cols?: string[]; label?: string }) {
  const rowSums = matrix.map((r) => r.reduce((a, b) => a + b, 0) || 1);
  const colLabels = cols ?? labels;
  return (
    <div className="heat" role="table" aria-label={label} style={{ gridTemplateColumns: `70px repeat(${colLabels.length}, 1fr)` }}>
      <span />
      {colLabels.map((l) => <span key={`c${l}`} className="heat-h">{l}</span>)}
      {matrix.map((row, i) => (
        <Fragment key={`row${i}`}>
          <span className="heat-h r">{labels[i]}</span>
          {row.map((v, j) => {
            const f = v / rowSums[i];
            const bg = cols ? `rgba(34,211,238,${0.06 + 0.85 * f})`
              : i === j ? `rgba(52,211,153,${0.12 + 0.8 * f})` : `rgba(248,113,113,${f * 1.6})`;
            const what = cols ? `${labels[i]} · ${colLabels[j]}` : `true ${labels[i]} → pred ${colLabels[j]}`;
            return (
              <span key={`${i}-${j}`} className="heat-c" title={`${what}: ${v} (${(f * 100).toFixed(1)}%)`} style={{ background: bg }}>
                {(f * 100).toFixed(0)}
              </span>
            );
          })}
        </Fragment>
      ))}
    </div>
  );
}

const CATEGORY_COLORS = ["#22d3ee", "#a78bfa", "#f472b6", "#34d399", "#fbbf24", "#f87171", "#60a5fa", "#c084fc", "#4ade80", "#fb923c", "#e879f9", "#2dd4bf", "#facc15", "#94a3b8"];

/** Sort "(5, 10]" after "(0, 5]" and "cluster 10" after "cluster 9". */
function naturalKey(s: string): [string, number] {
  const m = /-?\d+(\.\d+)?/.exec(s);
  return m ? [s.slice(0, m.index), parseFloat(m[0])] : [s, 0];
}

export function ScatterChart({ x, y, category, height = 280 }: { x: number[]; y: number[]; category: string[]; height?: number }) {
  const W = 560;
  const H = height;
  const p = { l: 12, r: 12, t: 12, b: 12 };
  const q = (v: number[], f: number) => [...v].sort((a, b) => a - b)[Math.floor(f * (v.length - 1))];
  const [x0, x1, y0, y1] = [q(x, 0.005), q(x, 0.995), q(y, 0.005), q(y, 0.995)];
  const sx = (v: number) => p.l + ((Math.min(Math.max(v, x0), x1) - x0) / (x1 - x0 || 1)) * (W - p.l - p.r);
  const sy = (v: number) => H - p.b - ((Math.min(Math.max(v, y0), y1) - y0) / (y1 - y0 || 1)) * (H - p.t - p.b);
  const cats = [...new Set(category)].sort((a, b) => {
    const [pa, na] = naturalKey(a);
    const [pb, nb] = naturalKey(b);
    return pa === pb ? na - nb : pa.localeCompare(pb);
  });
  const color = new Map(cats.map((c, i) => [c, CATEGORY_COLORS[i % CATEGORY_COLORS.length]]));
  return (
    <div>
      <svg viewBox={`0 0 ${W} ${H}`} className="chart" role="img" aria-label="scatter plot">
        <rect x={0.5} y={0.5} width={W - 1} height={H - 1} fill="none" stroke={GRID} />
        {x.map((xv, i) => (
          <circle key={i} cx={sx(xv)} cy={sy(y[i])} r={2.2} fill={color.get(category[i])} fillOpacity={0.75} />
        ))}
      </svg>
      <div className="row" style={{ gap: 12, fontSize: 11.5, color: "var(--muted)", marginTop: 6 }}>
        {cats.map((c) => (
          <span key={c} style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
            <span style={{ width: 9, height: 9, borderRadius: 9, background: color.get(c) }} />{c}
          </span>
        ))}
      </div>
    </div>
  );
}
