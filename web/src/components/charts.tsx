// Lightweight plotting: canvas for real-time views, SVG for static research charts.
import { useEffect, useId, useImperativeHandle, useRef, useState, forwardRef, type KeyboardEvent, type PointerEvent, type ReactNode } from "react";
import { formatHz } from "../engine/math";
import { useFontsReady, useOverflow, useSize, useWidth } from "../lib/hooks";
import { logTicks, niceRange, niceTicks, tickDigits } from "../lib/ticks";
import { alpha, chart, groupStyle, inferno, rgb, tokens, wash } from "../theme/palette";

const GRID = chart.grid;
const AXIS = chart.axis;
const FONT = '11px "Inter Variable", system-ui, sans-serif';

function useCanvas(draw: (ctx: CanvasRenderingContext2D, w: number, h: number) => void, deps: unknown[]) {
  const ref = useRef<HTMLCanvasElement>(null);
  const width = useWidth(ref, 0);
  const fonts = useFontsReady();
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
  }, [...deps, width, fonts]);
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
      ctx.strokeStyle = alpha(chart.hold, 0.7);
      ctx.beginPath();
      hold.forEach((v, i) => (i ? ctx.lineTo(x(i), y(v)) : ctx.moveTo(x(i), y(v))));
      ctx.stroke();
    }
    if (!db.length) return;
    const g = ctx.createLinearGradient(0, PAD.t, 0, h - PAD.b);
    g.addColorStop(0, alpha(chart.trace, 0.28));
    g.addColorStop(1, alpha(chart.trace, 0));
    ctx.beginPath();
    db.forEach((v, i) => (i ? ctx.lineTo(x(i), y(v)) : ctx.moveTo(x(i), y(v))));
    ctx.lineTo(x(db.length - 1), h - PAD.b);
    ctx.lineTo(x(0), h - PAD.b);
    ctx.closePath();
    ctx.fillStyle = g;
    ctx.fill();
    ctx.strokeStyle = chart.trace;
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    db.forEach((v, i) => (i ? ctx.lineTo(x(i), y(v)) : ctx.moveTo(x(i), y(v))));
    ctx.stroke();
    ctx.fillStyle = AXIS;
    ctx.fillText("dBFS", 6, h - 7);
  }, [db, fStart, fStop, minDb, maxDb, hold, markers]);
  return <canvas ref={ref} className="cv" role="img" aria-label="Live spectrum, power in dBFS against frequency" />;
}

// The inferno stops, linearly interpolated to 256 entries.
const COLORMAP: [number, number, number][] = Array.from({ length: 256 }, (_, i) => {
  const t = (i / 255) * (inferno.length - 1);
  const k = Math.min(Math.floor(t), inferno.length - 2);
  const a = rgb(inferno[k]);
  const b = rgb(inferno[k + 1]);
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
  return <canvas ref={cv} className="cv wf" role="img" aria-label="Waterfall: spectrum history, newest on top" />;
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
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      arr.forEach((v, k) => (k ? ctx.lineTo(x(k), y(v)) : ctx.moveTo(x(k), y(v))));
      ctx.stroke();
    };
    line(i, chart.i);
    line(q, chart.q);
    ctx.fillStyle = AXIS;
    ctx.fillText(`±${m.toFixed(3)} FS`, 4, PAD.t + 10);
    ctx.fillText(`${((i.length * dt) * 1e6).toFixed(0)} µs`, w - 60, h - 7);
    for (const [k, [name, c]] of ([["I", chart.i], ["Q", chart.q]] as const).entries()) {
      ctx.fillStyle = c;
      ctx.fillRect(PAD.l + 6 + k * 34, h - 12, 12, 2.5);
      ctx.fillStyle = tokens.textMuted;
      ctx.fillText(name, PAD.l + 22 + k * 34, h - 7);
    }
  }, [i, q, dt]);
  return <canvas ref={ref} className="cv" role="img" aria-label="I and Q amplitude against time" />;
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
    ctx.fillStyle = alpha(tokens.brand, 0.6);
    for (const [a, b] of pts) ctx.fillRect(X(a) - 1.2, Y(b) - 1.2, 2.4, 2.4);
    ctx.strokeStyle = chart.ideal;
    ctx.lineWidth = 1.5;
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
  return <canvas ref={ref} className="cv square" role="img" aria-label="Constellation: received symbols on the I/Q plane, ideal points ringed" />;
}

// ------------------------------------------------------------------ SVG charts
// Drawn at the container's real width, so labels keep their size at every breakpoint.

type Marker = "circle" | "square" | "diamond";
export interface Series {
  name: string;
  color: string;
  points: [number, number][];
  dashed?: boolean;
  dots?: boolean;
  marker?: Marker;
}
/** Unconnected points, listed in the legend like a series. */
export interface Cloud { name: string; color: string; xs: number[]; ys: number[] }
/** A labelled line across the plot at one x or one y, or between two points. */
export type Reference = { label: string } & ({ x: number } | { y: number } | { from: [number, number]; to: [number, number] });

function Mark({ x, y, r, shape = "circle", color }: { x: number; y: number; r: number; shape?: Marker; color: string }) {
  const ring = { fill: color, stroke: chart.surface, strokeWidth: 1.5 };
  if (shape === "circle") return <circle cx={x} cy={y} r={r} {...ring} />;
  const s = r * 1.8;
  return <rect x={x - s / 2} y={y - s / 2} width={s} height={s} transform={shape === "diamond" ? `rotate(45 ${x} ${y})` : undefined} {...ring} />;
}

function Key({ color, dashed, dots, marker, line = true }: { color: string; dashed?: boolean; dots?: boolean; marker?: Marker; line?: boolean }) {
  return (
    <svg width="22" height="10" aria-hidden="true">
      {line && <line x1={0} x2={22} y1={5} y2={5} stroke={color} strokeWidth={2} strokeDasharray={dashed ? "5 3" : undefined} />}
      {(dots || !line) && <Mark x={11} y={5} r={3.5} shape={marker} color={color} />}
    </svg>
  );
}

const superscript = (n: number) => `10${[...String(n)].map((c) => (c === "-" ? "⁻" : "⁰¹²³⁴⁵⁶⁷⁸⁹"[Number(c)])).join("")}`;

/** Pointer or arrow keys read the values at one x. `fill` stretches the plot to its panel's height,
 *  never below `height`. */
export function LineChart({ series, clouds = [], refs = [], xLabel, yLabel, logY, logX, height = 260, fill, yMin, yMax, xFmt, yFmt }: {
  series: Series[]; clouds?: Cloud[]; refs?: Reference[]; xLabel: string; yLabel: string; logY?: boolean; logX?: boolean; height?: number; fill?: boolean;
  yMin?: number; yMax?: number; xFmt?: (v: number) => string; yFmt?: (v: number) => string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const size = useSize(box, 560, height);
  const W = size.w;
  const [at, setAt] = useState<{ x: number; keyed: boolean } | null>(null);
  const plotArea = useId();
  const hover = at && at.x;
  const H = fill ? Math.max(height, size.h) : height;
  const p = { l: 44, r: 14, t: 26, b: 40 };
  const all = [...series.flatMap((s) => s.points), ...clouds.flatMap((c) => c.xs.map((x, i) => [x, c.ys[i]] as [number, number]))]
    .filter(([x, y]) => Number.isFinite(x) && Number.isFinite(y) && (!logY || y > 0));
  if (!all.length) return <div className="empty">no data</div>;
  const tx = (v: number) => (logX ? Math.log10(v) : v);
  const ty = (v: number) => (logY ? Math.log10(Math.max(v, 1e-300)) : v);
  const xs = all.map(([x]) => x);
  const ys = all.map(([, y]) => y);
  const [xLo, xHi] = [Math.min(...xs), Math.max(...xs)];
  // An open linear axis ends on round values, so no point sits outside the labelled range.
  const [yLo, yHi] = logY ? [yMin ?? Math.min(...ys), yMax ?? Math.max(...ys)] : niceRange(yMin ?? Math.min(...ys), yMax ?? Math.max(...ys), yMin === undefined, yMax === undefined);
  const [x0, x1, y0, y1] = [tx(xLo), tx(xHi), ty(yLo), ty(yHi)];
  const X = (v: number) => p.l + ((tx(v) - x0) / (x1 - x0 || 1)) * (W - p.l - p.r);
  // Lines keep their true slope and are clipped at the edge of the plot; single points are held inside it.
  const free = (v: number) => p.t + (1 - (ty(v) - y0) / (y1 - y0 || 1)) * (H - p.t - p.b);
  const Y = (v: number) => Math.min(Math.max(free(v), p.t), H - p.b);
  const inside = (v: number) => ty(v) >= y0 - 1e-9 && ty(v) <= y1 + 1e-9;
  const yt = logY ? logTicks(yLo, yHi).filter((v) => Number.isInteger(Math.round(Math.log10(v) * 1e6) / 1e6)) : niceTicks(yLo, yHi, 5);
  const xt = logX ? logTicks(xLo, xHi) : niceTicks(xLo, xHi, W < 420 ? 4 : 6);
  const [xd, yd] = [tickDigits(xt), tickDigits(yt)];
  const fx = xFmt ?? ((v: number) => v.toFixed(xd));
  const fy = yFmt ?? ((v: number) => (logY ? superscript(Math.round(Math.log10(v))) : v.toFixed(yd)));

  // Hover: snap to the nearest x that any series has, then read every series there.
  const near = (pts: [number, number][], px: number) =>
    pts.reduce<[number, number] | null>((b, q) => (Number.isFinite(q[1]) && (!b || Math.abs(X(q[0]) - px) < Math.abs(X(b[0]) - px)) ? q : b), null);
  const move = (e: PointerEvent<SVGSVGElement>) => {
    const px = e.clientX - e.currentTarget.getBoundingClientRect().left;
    const q = near(series.flatMap((s) => s.points), px);
    setAt(q && px > p.l - 8 ? { x: q[0], keyed: false } : null);
  };
  const stops = [...new Set(series.flatMap((s) => s.points).filter(([x, y]) => Number.isFinite(x) && Number.isFinite(y)).map(([x]) => x))].sort((a, b) => a - b);
  const step = (e: KeyboardEvent) => {
    const last = stops.length - 1;
    if (e.key === "Escape") return setAt(null);
    const i = hover === null ? -1 : stops.reduce((b, x, k) => (Math.abs(x - hover) < Math.abs(stops[b] - hover) ? k : b), 0);
    const to = { ArrowRight: i + 1, ArrowLeft: i < 0 ? last : i - 1, Home: 0, End: last }[e.key];
    if (to === undefined || e.metaKey || e.ctrlKey || e.altKey) return;
    e.preventDefault();
    setAt({ x: stops[Math.min(Math.max(to, 0), last)], keyed: true });
  };
  const read = hover === null ? [] : series.flatMap((s) => {
    const q = near(s.points, X(hover));
    return q && Math.abs(X(q[0]) - X(hover)) < 6 ? [{ s, q }] : [];
  });
  const digits = Math.max(yd + 1, 2);
  const value = (v: number) => (logY ? v.toExponential(1) : v.toFixed(digits));
  const heading = hover === null ? "" : `${xLabel}: ${xFmt ? xFmt(hover) : Number(hover.toPrecision(4))}`;
  const name = `${yLabel} against ${xLabel}${series.length ? `: ${series.map((s) => s.name).join(", ")}` : ""}`;
  const keys = stops.length > 0 && { tabIndex: 0, role: "group", "aria-label": `${name}. Left and right arrow keys read the values.`, onKeyDown: step, onBlur: () => setAt(null) };

  return (
    <div className={fill ? "plot fill" : "plot"}>
      <ul className="legend">
        {series.map((s) => <li key={s.name}><Key {...s} />{s.name}</li>)}
        {clouds.map((c) => <li key={c.name}><Key color={c.color} line={false} />{c.name}</li>)}
      </ul>
      <div className="plot-b" ref={box} style={{ minHeight: height }} {...keys}>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} className="chart" role="img" aria-label={name}
        onPointerMove={move} onPointerDown={move} onPointerLeave={() => setAt((a) => (a?.keyed ? a : null))}>
        <clipPath id={plotArea}><rect x={p.l - 1} y={p.t - 1} width={W - p.l - p.r + 2} height={H - p.t - p.b + 2} /></clipPath>
        <text x={0} y={11} className="lbl">{yLabel}</text>
        {yt.map((v) => (
          <g key={`y${v}`}>
            <line x1={p.l} x2={W - p.r} y1={Y(v)} y2={Y(v)} className="grid-line" />
            <text x={p.l - 8} y={Y(v) + 4} textAnchor="end">{fy(v)}</text>
          </g>
        ))}
        {xt.map((v) => (
          <text key={`x${v}`} x={Math.min(X(v), W - 17)} y={H - p.b + 17} textAnchor="middle">{fx(v)}</text>
        ))}
        <text x={(W + p.l) / 2} y={H - 5} textAnchor="middle" className="lbl">{xLabel}</text>
        {refs.map((r) => {
          const [a, b] = "x" in r ? [[X(r.x), p.t], [X(r.x), H - p.b]] : "y" in r ? [[p.l, Y(r.y)], [W - p.r, Y(r.y)]]
            : [r.from, r.to].map(([x]) => {
              const end = Math.min(Math.max(x, xLo), xHi); // stops at the axis, not at the next label
              return [X(end), Y(r.from[1] + ((end - r.from[0]) / (r.to[0] - r.from[0])) * (r.to[1] - r.from[1]))];
            });
          const right = "x" in r && b[0] > W * 0.7;
          return (
            <g key={r.label}>
              <line x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} stroke={chart.reference} strokeWidth={1.25} strokeDasharray="5 4" />
              {"x" in r ? <text x={a[0] + (right ? -6 : 6)} y={a[1] + 10} textAnchor={right ? "end" : "start"} className="leg">{r.label}</text>
                : "y" in r ? <text x={a[0] + 6} y={a[1] - 6} className="leg">{r.label}</text>
                  : <text x={b[0]} y={b[1] - 10} textAnchor="end" className="leg">{r.label}</text>}
            </g>
          );
        })}
        {clouds.map((c) => (
          <g key={c.name} fill={c.color} fillOpacity={chart.cloudAlpha}>
            {c.xs.map((x, i) => <circle key={i} cx={X(x)} cy={Y(c.ys[i])} r={2} />)}
          </g>
        ))}
        {hover !== null && <line x1={X(hover)} x2={X(hover)} y1={p.t} y2={H - p.b} stroke={tokens.borderInput} />}
        {series.map((s) => {
          const pts = s.points.filter(([x, y]) => Number.isFinite(y) && (!logY || y > 0) && Number.isFinite(x));
          return (
            <g key={s.name}>
              <polyline fill="none" stroke={s.color} strokeWidth={2} strokeLinejoin="round" strokeLinecap={s.dashed ? "butt" : "round"} strokeDasharray={s.dashed ? "6 4" : undefined} clipPath={`url(#${plotArea})`}
                points={pts.map(([x, y]) => `${X(x)},${free(y)}`).join(" ")} />
              {s.dots && pts.filter(([, y]) => inside(y)).map(([x, y], k) => <Mark key={k} x={X(x)} y={Y(y)} r={4} shape={s.marker} color={s.color} />)}
            </g>
          );
        })}
        {read.filter(({ q }) => inside(q[1])).map(({ s, q }) => <Mark key={s.name} x={X(q[0])} y={Y(q[1])} r={5} shape={s.marker} color={s.color} />)}
      </svg>
      {hover !== null && read.length > 0 && (
        <div className="tip" style={X(hover) > W / 2 ? { right: W - X(hover) + 12 } : { left: X(hover) + 12 }}>
          <b>{heading}</b>
          {read.map(({ s, q }) => <span key={s.name}><Key {...s} />{s.name}<em>{value(q[1])}</em></span>)}
        </div>
      )}
      </div>
      {stops.length > 0 && (
        <p className="sr-only" aria-live="polite">{at?.keyed && `${heading}. ${read.map(({ s, q }) => `${s.name} ${value(q[1])}`).join(", ")}`}</p>
      )}
    </div>
  );
}

export function BarChart({ data, max = 1, fmt = (v: number) => v.toFixed(3), highlight }: {
  data: { label: string; value: number; err?: [number, number]; tone?: string; color?: string }[]; max?: number; fmt?: (v: number) => string; highlight?: string;
}) {
  return (
    <div className="bars">
      {data.map((d) => (
        <div key={d.label} className={`bar-row ${d.label === highlight ? "hl" : ""}`}>
          <span className="bar-l">{d.label}</span>
          <span className="bar-t">
            <span className={`bar-f ${d.tone ?? ""}`} style={{ width: `${Math.max(0, Math.min(1, d.value / max)) * 100}%`, background: d.color }} />
            {d.err && (
              <span className="bar-err" title={`${fmt(d.err[0])} to ${fmt(d.err[1])}`}
                style={{ left: `${(d.err[0] / max) * 100}%`, width: `${((d.err[1] - d.err[0]) / max) * 100}%` }} />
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
    <div className="heat" role="table" aria-label={label} style={{ gridTemplateColumns: `max-content repeat(${colLabels.length}, minmax(0, 1fr))` }}>
      <div role="row">
        <span role="columnheader" aria-label={cols ? "group" : "true class"} />
        {colLabels.map((l) => <span key={`c${l}`} role="columnheader" className="heat-h">{l}</span>)}
      </div>
      {matrix.map((row, i) => (
        <div role="row" key={`row${i}`}>
          <span role="rowheader" className="heat-h r">{labels[i]}</span>
          {row.map((v, j) => {
            const f = v / rowSums[i];
            const [hue, a] = cols ? [tokens.brand, 0.85 * f] : i === j ? [tokens.success, 0.12 + 0.8 * f] : [tokens.danger, Math.min(0.95, f * 1.6)];
            const what = cols ? `${labels[i]} · ${colLabels[j]}` : `true ${labels[i]} → pred ${colLabels[j]}`;
            const { background, color } = wash(hue, a);
            const shown = (f * 100).toFixed(0);
            return (
              <span key={`${i}-${j}`} role="cell" className={`heat-c ${shown === "0" ? "zero" : ""}`} title={`${what}: ${v} (${(f * 100).toFixed(1)}%)`}
                style={{ background: shown === "0" ? undefined : background, color: shown === "0" ? undefined : color }}>
                {shown}
              </span>
            );
          })}
        </div>
      ))}
    </div>
  );
}

/** Sort "(5, 10]" after "(0, 5]" and "cluster 10" after "cluster 9". */
function naturalKey(s: string): [string, number] {
  const m = /-?\d+(\.\d+)?/.exec(s);
  return m ? [s.slice(0, m.index), parseFloat(m[0])] : [s, 0];
}

/** `colors` names each category's colour; without it, groups get seven hues, then the same hues hollow. */
export function ScatterChart({ x, y, category, colors, height = 280, label }: {
  x: number[]; y: number[]; category: string[]; colors?: (category: string, index: number) => string; height?: number; label: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const W = useWidth(box, 560);
  const [only, setOnly] = useState<string | null>(null);
  const H = height;
  const p = 12;
  const q = (v: number[], f: number) => [...v].sort((a, b) => a - b)[Math.floor(f * (v.length - 1))];
  const [x0, x1, y0, y1] = [q(x, 0.005), q(x, 0.995), q(y, 0.005), q(y, 0.995)];
  const sx = (v: number) => p + ((Math.min(Math.max(v, x0), x1) - x0) / (x1 - x0 || 1)) * (W - 2 * p);
  const sy = (v: number) => H - p - ((Math.min(Math.max(v, y0), y1) - y0) / (y1 - y0 || 1)) * (H - 2 * p);
  const cats = [...new Set(category)].sort((a, b) => {
    const [pa, na] = naturalKey(a);
    const [pb, nb] = naturalKey(b);
    return pa === pb ? na - nb : pa.localeCompare(pb);
  });
  const style = new Map(cats.map((c, i) => [c, colors ? { color: colors(c, i), hollow: false } : groupStyle(i)]));
  const active = only !== null && cats.includes(only) ? only : null;
  const dot = (c: string) => {
    const s = style.get(c)!;
    return s.hollow ? { fill: "none", stroke: s.color, strokeWidth: 1.3 } : { fill: s.color };
  };
  return (
    <div className="plot" ref={box}>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} className="chart framed" role="img" aria-label={label}>
        {x.map((xv, i) => (
          <circle key={i} cx={sx(xv)} cy={sy(y[i])} r={2.6} {...dot(category[i])} opacity={active === null || active === category[i] ? 1 : 0.08} />
        ))}
      </svg>
      <div className="legend picks" role="group" aria-label="Highlight one group">
        {cats.map((c) => (
          <button key={c} type="button" aria-pressed={active === c} onClick={() => setOnly(active === c ? null : c)}>
            <svg width="10" height="10" aria-hidden="true"><circle cx={5} cy={5} r={3.8} {...dot(c)} /></svg>{c}
          </button>
        ))}
      </div>
    </div>
  );
}

/** Lets a wide diagram or table scroll inside its panel instead of widening the page. */
export function Scroll({ children, minWidth, label, focus }: { children: ReactNode; minWidth?: number; label: string; focus?: number }) {
  const box = useRef<HTMLDivElement>(null);
  // `focus` (0 to 1) is the part worth seeing when it does not all fit.
  useEffect(() => {
    const el = box.current;
    if (el && focus !== undefined) el.scrollLeft = focus * el.scrollWidth - el.clientWidth / 2;
  }, [focus]);
  const over = useOverflow(box);
  return (
    <div className="scroll-x" ref={box} {...(over && { tabIndex: 0, role: "region", "aria-label": label })}>
      <div style={{ minWidth }}>{children}</div>
    </div>
  );
}
