/** Widen the open ends of a range to the next round tick. */
export function niceRange(lo: number, hi: number, openLo: boolean, openHi: boolean): [number, number] {
  const t = niceTicks(lo, hi, 5);
  if (t.length < 2) return [lo, hi];
  const step = t[1] - t[0];
  const snap = (v: number, f: (x: number) => number) => Number((f(Number((v / step).toPrecision(9))) * step).toPrecision(12));
  return [openLo ? snap(lo, Math.floor) : lo, openHi ? snap(hi, Math.ceil) : hi];
}

/** Round tick values inside [lo, hi], about `n` of them. */
export function niceTicks(lo: number, hi: number, n = 5): number[] {
  if (!(hi > lo)) return [lo];
  const raw = (hi - lo) / n;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = mag * ([1, 2, 2.5, 5, 10].find((m) => m * mag >= raw * 0.999) ?? 10);
  const first = Math.ceil(lo / step - 1e-9);
  const last = Math.floor(hi / step + 1e-9);
  return Array.from({ length: last - first + 1 }, (_, k) => Number(((first + k) * step).toPrecision(12)));
}

/** Ticks for a log axis: decades, plus 2 and 5 within them when fewer than two decades fit. */
export function logTicks(lo: number, hi: number): number[] {
  const out: number[] = [];
  const dense = Math.log10(hi / lo) < 2;
  for (let e = Math.floor(Math.log10(lo)); e <= Math.ceil(Math.log10(hi)); e++)
    for (const m of dense ? [1, 2, 5] : [1]) {
      const v = Number((m * 10 ** e).toPrecision(12));
      if (v >= lo * 0.999 && v <= hi * 1.001) out.push(v);
    }
  return out;
}

/** Decimals needed to tell neighbouring ticks apart. */
export function tickDigits(ticks: number[]): number {
  if (ticks.length < 2) return 0;
  const step = Math.abs(ticks[1] - ticks[0]);
  for (let d = 0; d < 6; d++) if (Math.abs(step * 10 ** d - Math.round(step * 10 ** d)) < 1e-6) return d;
  return 6;
}

/** Three significant figures, in thousands from 1000 up: 850, 5.35k, 30k. */
export const kilo = (v: number): string => (v >= 1000 ? `${Number((v / 1000).toPrecision(3))}k` : `${Number(v.toPrecision(3))}`);
