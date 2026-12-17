// In-browser port of openrf.sim + openrf.dsp (signals, channel, ADC, analysis).
// Same conventions as the Python package: unit-power baseband, SNR over the
// full sampling bandwidth, tone-calibrated dBFS spectrum. Used when the Python
// backend is not running (e.g. the GitHub Pages demo).

import { blackmanHarris, carray, clamp, db, fft, hann, Rng, type CArray } from "./math";

export type Modulation = "TONE" | "BPSK" | "QPSK" | "QAM16" | "FSK2" | "OOK" | "AM" | "FM" | "NOISE";
export const MODULATIONS: Modulation[] = ["TONE", "BPSK", "QPSK", "QAM16", "FSK2", "OOK", "AM", "FM", "NOISE"];
export const LINEAR: Modulation[] = ["BPSK", "QPSK", "QAM16"];

export interface SimParams {
  modulation: Modulation;
  sample_rate: number;
  center_frequency: number;
  sps: number;
  beta: number;
  signal_offset_hz: number;
  tone_hz: number;
  snr_db: number;
  signal_level_dbfs: number;
  freq_offset_hz: number;
  phase_offset_rad: number;
  adc_bits: number;
  interferer_on: boolean;
  interferer_kind: "cw" | "narrowband" | "burst";
  interferer_offset_hz: number;
  interferer_dbc: number;
  dc_offset: number;
  iq_gain_imbalance_db: number;
  iq_phase_imbalance_deg: number;
}

export const DEFAULT_PARAMS: SimParams = {
  modulation: "QPSK",
  sample_rate: 2e6,
  center_frequency: 2.44e9,
  sps: 8,
  beta: 0.35,
  signal_offset_hz: 250e3,
  tone_hz: 0,
  snr_db: 20,
  signal_level_dbfs: -12,
  freq_offset_hz: 0,
  phase_offset_rad: 0,
  adc_bits: 12,
  interferer_on: false,
  interferer_kind: "cw",
  interferer_offset_hz: -400e3,
  interferer_dbc: -10,
  dc_offset: 0,
  iq_gain_imbalance_db: 0,
  iq_phase_imbalance_deg: 0,
};

const S2 = Math.SQRT1_2;
const CONST: Record<string, [number, number][]> = {
  BPSK: [[1, 0], [-1, 0]],
  QPSK: [[S2, S2], [S2, -S2], [-S2, S2], [-S2, -S2]],
  QAM16: (() => {
    const g = [-3, -1, 3, 1];
    const pts: [number, number][] = [];
    for (let i = 0; i < 16; i++) pts.push([g[i >> 2] / Math.sqrt(10), g[i & 3] / Math.sqrt(10)]);
    return pts;
  })(),
};
export const BITS_PER_SYMBOL: Record<string, number> = { BPSK: 1, QPSK: 2, QAM16: 4, FSK2: 1, OOK: 1 };
export const constellationPoints = (m: string) => CONST[m] ?? [];

export function rrcTaps(beta: number, sps: number, span: number): Float64Array {
  const n = span * sps + 1;
  const h = new Float64Array(n);
  let e = 0;
  for (let i = 0; i < n; i++) {
    const t = (i - (n - 1) / 2) / sps;
    let v: number;
    if (Math.abs(t) < 1e-9) v = 1 + beta * (4 / Math.PI - 1);
    else if (Math.abs(Math.abs(t) - 1 / (4 * beta)) < 1e-9)
      v = (beta / Math.SQRT2) * ((1 + 2 / Math.PI) * Math.sin(Math.PI / (4 * beta)) + (1 - 2 / Math.PI) * Math.cos(Math.PI / (4 * beta)));
    else
      v = (Math.sin(Math.PI * t * (1 - beta)) + 4 * beta * t * Math.cos(Math.PI * t * (1 + beta))) /
        (Math.PI * t * (1 - (4 * beta * t) ** 2));
    h[i] = v;
    e += v * v;
  }
  const s = 1 / Math.sqrt(e);
  for (let i = 0; i < n; i++) h[i] *= s;
  return h;
}

function firSame(x: CArray, h: Float64Array, gain = 1): CArray {
  const n = x.re.length;
  const d = (h.length - 1) >> 1;
  const y = carray(n);
  for (let i = 0; i < n; i++) {
    let sr = 0;
    let si = 0;
    for (let k = 0; k < h.length; k++) {
      const j = i + d - k;
      if (j >= 0 && j < n) {
        sr += h[k] * x.re[j];
        si += h[k] * x.im[j];
      }
    }
    y.re[i] = sr * gain;
    y.im[i] = si * gain;
  }
  return y;
}

export function generate(p: SimParams, n: number, rng: Rng): CArray {
  const x = carray(n);
  const fs = p.sample_rate;
  const sps = Math.max(2, Math.round(p.sps));
  switch (p.modulation) {
    case "TONE":
      for (let i = 0; i < n; i++) {
        x.re[i] = Math.cos((2 * Math.PI * p.tone_hz * i) / fs);
        x.im[i] = Math.sin((2 * Math.PI * p.tone_hz * i) / fs);
      }
      return x;
    case "NOISE":
      for (let i = 0; i < n; i++) {
        x.re[i] = rng.gauss() * S2;
        x.im[i] = rng.gauss() * S2;
      }
      return x;
    case "BPSK":
    case "QPSK":
    case "QAM16": {
      const pts = CONST[p.modulation];
      for (let i = 0; i < n; i += sps) {
        const [a, b] = pts[rng.int(pts.length)];
        x.re[i] = a;
        x.im[i] = b;
      }
      return firSame(x, rrcTaps(p.beta, sps, 10), Math.sqrt(sps));
    }
    case "FSK2": {
      const rs = fs / sps;
      let ph = 0;
      let f = 0;
      for (let i = 0; i < n; i++) {
        if (i % sps === 0) f = (rng.int(2) * 2 - 1) * (rs / 2);
        ph += (2 * Math.PI * f) / fs;
        x.re[i] = Math.cos(ph);
        x.im[i] = Math.sin(ph);
      }
      return x;
    }
    case "OOK": {
      let on = 0;
      let cnt = 0;
      for (let i = 0; i < n; i++) {
        if (i % sps === 0) on = rng.int(2);
        x.re[i] = on;
        cnt += on;
      }
      const s = 1 / Math.sqrt(Math.max(cnt / n, 1e-9));
      for (let i = 0; i < n; i++) x.re[i] *= s;
      return x;
    }
    case "AM":
    case "FM": {
      const fm1 = p.tone_hz > 0 ? p.tone_hz : fs / 211;
      const fm2 = fm1 * 1.618;
      let ph = 0;
      let pw = 0;
      for (let i = 0; i < n; i++) {
        const m = 0.6 * Math.cos((2 * Math.PI * fm1 * i) / fs) + 0.4 * Math.sin((2 * Math.PI * fm2 * i) / fs);
        if (p.modulation === "AM") {
          x.re[i] = 1 + 0.7 * m;
        } else {
          ph += (2 * Math.PI * 5 * fm1 * m) / fs;
          x.re[i] = Math.cos(ph);
          x.im[i] = Math.sin(ph);
        }
        pw += x.re[i] ** 2 + x.im[i] ** 2;
      }
      const s = 1 / Math.sqrt(pw / n);
      for (let i = 0; i < n; i++) {
        x.re[i] *= s;
        x.im[i] *= s;
      }
      return x;
    }
  }
}

/** Signal -> channel (offset, interference, AWGN, IQ imbalance) -> level -> ADC. */
export function render(p: SimParams, n: number, rng: Rng): CArray {
  const fs = p.sample_rate;
  const x = generate(p, n, rng);
  const f0 = p.signal_offset_hz + p.freq_offset_hz;
  const sigma = Math.sqrt(Math.pow(10, -p.snr_db / 10) / 2);
  const itfAmp = Math.sqrt(Math.pow(10, p.interferer_dbc / 10));
  const nb = p.interferer_on && p.interferer_kind === "narrowband" ? narrowbandNoise(n, fs / 40, fs, rng) : null;
  const g = Math.pow(10, p.iq_gain_imbalance_db / 20);
  const phi = (p.iq_phase_imbalance_deg * Math.PI) / 180;
  const lvl = Math.pow(10, p.signal_level_dbfs / 20);
  const levels = Math.pow(2, clamp(Math.round(p.adc_bits), 1, 16));
  const lsb = 2 / levels;
  const qmin = -levels / 2;
  const qmax = levels / 2 - 1;
  const period = Math.max(1, Math.floor(n / 4));
  for (let i = 0; i < n; i++) {
    const ang = (2 * Math.PI * f0 * i) / fs + p.phase_offset_rad;
    const c = Math.cos(ang);
    const s = Math.sin(ang);
    let re = x.re[i] * c - x.im[i] * s;
    let im = x.re[i] * s + x.im[i] * c;
    if (p.interferer_on) {
      const a = (2 * Math.PI * p.interferer_offset_hz * i) / fs;
      if (p.interferer_kind === "cw") {
        re += itfAmp * Math.cos(a);
        im += itfAmp * Math.sin(a);
      } else if (p.interferer_kind === "burst") {
        if (i % period < 0.2 * period) {
          re += (itfAmp / Math.sqrt(0.2)) * Math.cos(a);
          im += (itfAmp / Math.sqrt(0.2)) * Math.sin(a);
        }
      } else if (nb) {
        re += itfAmp * (nb.re[i] * Math.cos(a) - nb.im[i] * Math.sin(a));
        im += itfAmp * (nb.re[i] * Math.sin(a) + nb.im[i] * Math.cos(a));
      }
    }
    re += sigma * rng.gauss();
    im += sigma * rng.gauss();
    if (g !== 1 || phi !== 0) {
      const q = g * (Math.sin(phi) * re + Math.cos(phi) * im);
      im = q;
    }
    re = re * lvl + p.dc_offset;
    im = im * lvl;
    x.re[i] = clamp(Math.round(re / lsb), qmin, qmax) * lsb;
    x.im[i] = clamp(Math.round(im / lsb), qmin, qmax) * lsb;
  }
  return x;
}

function narrowbandNoise(n: number, bw: number, fs: number, rng: Rng): CArray {
  const N = 1 << Math.ceil(Math.log2(n));
  const re = new Float64Array(N);
  const im = new Float64Array(N);
  for (let i = 0; i < N; i++) {
    re[i] = rng.gauss();
    im[i] = rng.gauss();
  }
  fft(re, im);
  for (let k = 0; k < N; k++) {
    const f = (k < N / 2 ? k : k - N) * (fs / N);
    if (Math.abs(f) > bw / 2) {
      re[k] = 0;
      im[k] = 0;
    }
  }
  fft(re, im, true);
  let p = 0;
  for (let i = 0; i < n; i++) p += re[i] ** 2 + im[i] ** 2;
  const s = 1 / Math.sqrt(p / n);
  return { re: re.subarray(0, n).map((v) => v * s), im: im.subarray(0, n).map((v) => v * s) };
}

/** Tone-calibrated spectrum in dBFS, fftshift-ed. */
export function spectrumDbfs(x: CArray, nfft: number, start = 0): Float64Array {
  const w = blackmanHarris(nfft);
  let ws = 0;
  for (let i = 0; i < nfft; i++) ws += w[i];
  const re = new Float64Array(nfft);
  const im = new Float64Array(nfft);
  for (let i = 0; i < nfft; i++) {
    re[i] = x.re[start + i] * w[i];
    im[i] = x.im[start + i] * w[i];
  }
  fft(re, im);
  const out = new Float64Array(nfft);
  for (let k = 0; k < nfft; k++) {
    const j = (k + nfft / 2) % nfft;
    out[k] = 20 * Math.log10(Math.max(Math.hypot(re[j], im[j]) / ws, 1e-15));
  }
  return out;
}

/** Welch PSD (linear, power/Hz), fftshift-ed. */
export function welch(x: CArray, fs: number, nseg = 256): Float64Array {
  const w = hann(nseg);
  let u = 0;
  for (let i = 0; i < nseg; i++) u += w[i] * w[i];
  const acc = new Float64Array(nseg);
  let count = 0;
  const re = new Float64Array(nseg);
  const im = new Float64Array(nseg);
  for (let s = 0; s + nseg <= x.re.length; s += nseg / 2) {
    for (let i = 0; i < nseg; i++) {
      re[i] = x.re[s + i] * w[i];
      im[i] = x.im[s + i] * w[i];
    }
    fft(re, im);
    for (let k = 0; k < nseg; k++) acc[(k + nseg / 2) % nseg] += (re[k] ** 2 + im[k] ** 2) / (fs * u);
    count++;
  }
  for (let k = 0; k < nseg; k++) acc[k] /= Math.max(count, 1);
  return acc;
}

export interface Measurements {
  power_dbfs: number;
  papr_db: number;
  dc_offset_dbfs: number;
  peak_freq_hz: number;
  occupied_bw_hz: number;
  snr_db: number | null;
  snr_m2m4_db: number;
}

export function measure(x: CArray, fs: number): Measurements {
  const n = x.re.length;
  let p = 0;
  let pk = 0;
  let mr = 0;
  let mi = 0;
  let m4 = 0;
  for (let i = 0; i < n; i++) {
    const a = x.re[i] ** 2 + x.im[i] ** 2;
    p += a;
    m4 += a * a;
    pk = Math.max(pk, a);
    mr += x.re[i];
    mi += x.im[i];
  }
  p /= n;
  m4 /= n;
  // peak frequency with Candan interpolation on a 4096-point FFT
  const N = Math.min(4096, 1 << Math.floor(Math.log2(n)));
  const re = x.re.slice(0, N);
  const im = x.im.slice(0, N);
  fft(re, im);
  let k = 0;
  let best = -1;
  for (let i = 0; i < N; i++) {
    const m = re[i] ** 2 + im[i] ** 2;
    if (m > best) {
      best = m;
      k = i;
    }
  }
  const a = (k - 1 + N) % N;
  const c = (k + 1) % N;
  const nr = re[a] - re[c];
  const ni = im[a] - im[c];
  const dr = 2 * re[k] - re[a] - re[c];
  const di = 2 * im[k] - im[a] - im[c];
  const den = dr * dr + di * di;
  let delta = den > 0 ? (nr * dr + ni * di) / den : 0;
  delta *= Math.tan(Math.PI / N) / (Math.PI / N);
  let f = ((k + delta) * fs) / N;
  if (f >= fs / 2) f -= fs;
  // occupied bandwidth + SNR from Welch PSD
  const psd = welch(x, fs, 256);
  const df = fs / psd.length;
  const cum = new Float64Array(psd.length);
  let tot = 0;
  for (let i = 0; i < psd.length; i++) cum[i] = tot += psd[i];
  const at = (q: number) => {
    for (let i = 0; i < cum.length; i++) if (cum[i] >= q * tot) return -fs / 2 + i * df;
    return fs / 2;
  };
  const obw = at(0.995) - at(0.005);
  const snr = snrPsd(psd, fs);
  const s = 2 * p * p - m4;
  let m2m4 = -20;
  if (s > 0) {
    const sh = Math.sqrt(s);
    m2m4 = p - sh > 0 ? 10 * Math.log10(sh / (p - sh)) : 60;
  }
  return {
    power_dbfs: db(p),
    papr_db: db(pk / p),
    dc_offset_dbfs: 20 * Math.log10(Math.max(Math.hypot(mr / n, mi / n), 1e-15)),
    peak_freq_hz: f,
    occupied_bw_hz: obw,
    snr_db: snr,
    snr_m2m4_db: m2m4,
  };
}

function snrPsd(p: Float64Array, fs: number): number | null {
  const n = p.length;
  const sorted = Array.from(p).sort((a, b) => a - b);
  const med = sorted[n >> 1];
  const thr = med * Math.pow(10, 0.6);
  const sm = p.map((_, i) => {
    let s = 0;
    let c = 0;
    for (let j = i - 2; j <= i + 2; j++) if (j >= 0 && j < n) { s += p[j]; c++; }
    return s / c;
  });
  let k = 0;
  for (let i = 1; i < n; i++) if (sm[i] > sm[k]) k = i;
  let lo = k;
  let hi = k;
  while (lo > 0 && sm[lo - 1] > thr) lo--;
  while (hi < n - 1 && sm[hi + 1] > thr) hi++;
  let outSum = 0;
  let outN = 0;
  let tot = 0;
  for (let i = 0; i < n; i++) {
    tot += p[i];
    if (i < lo || i > hi) {
      outSum += p[i];
      outN++;
    }
  }
  if (outN < 8) return null;
  const df = fs / n;
  const noise = (outSum / outN) * fs;
  const sig = Math.max(tot * df - noise, 1e-30);
  return 10 * Math.log10(sig / noise);
}

/** Receiver view: remove tuned channel offset, matched-filter, sample symbols. */
export function constellation(x: CArray, p: SimParams, maxPts = 512): [number, number][] {
  const n = x.re.length;
  const fs = p.sample_rate;
  const y = carray(n);
  for (let i = 0; i < n; i++) {
    const a = (-2 * Math.PI * p.signal_offset_hz * i) / fs;
    y.re[i] = x.re[i] * Math.cos(a) - x.im[i] * Math.sin(a);
    y.im[i] = x.re[i] * Math.sin(a) + x.im[i] * Math.cos(a);
  }
  const pts: [number, number][] = [];
  if (LINEAR.includes(p.modulation)) {
    const sps = Math.max(2, Math.round(p.sps));
    const seg = Math.min(n, (maxPts + 24) * sps);
    const z = firSame({ re: y.re.subarray(0, seg), im: y.im.subarray(0, seg) }, rrcTaps(p.beta, sps, 10), 1 / Math.sqrt(sps));
    for (let i = 12 * sps; i < seg && pts.length < maxPts; i += sps) pts.push([z.re[i], z.im[i]]);
  } else {
    const step = Math.max(1, Math.floor(n / maxPts));
    for (let i = 0; i < n && pts.length < maxPts; i += step) pts.push([y.re[i], y.im[i]]);
  }
  let pw = 0;
  for (const [a, b] of pts) pw += a * a + b * b;
  const s = 1 / Math.sqrt(Math.max(pw / pts.length, 1e-30));
  return pts.map(([a, b]) => [a * s, b * s]);
}
