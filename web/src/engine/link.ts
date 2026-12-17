// Link budget + generic frame simulation (TypeScript port of
// openrf.sim.propagation and openrf.sim.drone_link). The frame simulation here
// works at symbol level (matched-filter output statistics), which is
// statistically equivalent to the Python waveform-level model for AWGN.

import { constellationPoints, BITS_PER_SYMBOL } from "./sim";
import { qfunc, Rng } from "./math";

export const C = 299_792_458;

export const wavelength = (f: number) => C / f;
export const fsplDb = (d: number, f: number) => 20 * Math.log10((4 * Math.PI * Math.max(d, 1e-3) * f) / C);
export const logDistancePl = (d: number, f: number, n = 2, d0 = 1) =>
  fsplDb(d0, f) + 10 * n * Math.log10(Math.max(d, d0) / d0);
export const polarizationLossDb = (deg: number, iso = 25) =>
  -10 * Math.log10(Math.max(Math.cos((deg * Math.PI) / 180) ** 2, Math.pow(10, -iso / 10)));
export const thermalNoiseDbm = (bw: number, nf = 0, T = 290) => 10 * Math.log10(1.380649e-23 * T * bw * 1e3) + nf;

export function berTheory(mod: string, ebn0Db: number): number {
  const g = Math.pow(10, ebn0Db / 10);
  if (mod === "BPSK" || mod === "QPSK") return qfunc(Math.sqrt(2 * g));
  if (mod === "QAM16") return 0.75 * qfunc(Math.sqrt(0.8 * g));
  return 0.5 * Math.exp(-g / 2);
}
export const perFromBer = (ber: number, nBits: number) => 1 - Math.pow(1 - ber, nBits);

export interface LinkParams {
  freq_hz: number;
  tx_power_dbm: number;
  tx_gain_dbi: number;
  rx_gain_dbi: number;
  distance_m: number;
  path_loss_exponent: number;
  obstacle_loss_db: number;
  polarization_mismatch_deg: number;
  misc_loss_db: number;
  bandwidth_hz: number;
  noise_figure_db: number;
  interference_dbm: number | null;
  required_snr_db: number;
}

export interface LinkBudget {
  eirp_dbm: number;
  path_loss_db: number;
  fspl_db: number;
  polarization_loss_db: number;
  obstacle_loss_db: number;
  misc_loss_db: number;
  rx_power_dbm: number;
  noise_floor_dbm: number;
  interference_dbm: number | null;
  sinr_db: number;
  link_margin_db: number;
  wavelength_m: number;
}

export function linkBudget(p: LinkParams): LinkBudget {
  const pl = logDistancePl(p.distance_m, p.freq_hz, p.path_loss_exponent);
  const pol = polarizationLossDb(p.polarization_mismatch_deg);
  const eirp = p.tx_power_dbm + p.tx_gain_dbi;
  const prx = eirp - pl - pol - p.obstacle_loss_db - p.misc_loss_db + p.rx_gain_dbi;
  const n = thermalNoiseDbm(p.bandwidth_hz, p.noise_figure_db);
  let nl = Math.pow(10, n / 10);
  if (p.interference_dbm !== null) nl += Math.pow(10, p.interference_dbm / 10);
  const sinr = prx - 10 * Math.log10(nl);
  return {
    eirp_dbm: eirp,
    path_loss_db: pl,
    fspl_db: fsplDb(p.distance_m, p.freq_hz),
    polarization_loss_db: pol,
    obstacle_loss_db: p.obstacle_loss_db,
    misc_loss_db: p.misc_loss_db,
    rx_power_dbm: prx,
    noise_floor_dbm: n,
    interference_dbm: p.interference_dbm,
    sinr_db: sinr,
    link_margin_db: sinr - p.required_snr_db,
    wavelength_m: wavelength(p.freq_hz),
  };
}

export function maxRange(p: LinkParams): number {
  let lo = 1;
  let hi = 1e6;
  for (let i = 0; i < 80; i++) {
    const mid = Math.sqrt(lo * hi);
    if (linkBudget({ ...p, distance_m: mid }).link_margin_db > 0) lo = mid;
    else hi = mid;
  }
  return lo;
}

// ---------------------------------------------------------------- framing

export function crc16(bytes: number[]): number {
  let crc = 0xffff;
  for (const b of bytes) {
    crc ^= b << 8;
    for (let i = 0; i < 8; i++) crc = (crc & 0x8000 ? (crc << 1) ^ 0x1021 : crc << 1) & 0xffff;
  }
  return crc;
}

const toBits = (v: number, w: number) => Array.from({ length: w }, (_, i) => (v >> (w - 1 - i)) & 1);
const fromBits = (b: number[]) => b.reduce((a, x) => (a << 1) | x, 0);
const bitsToBytes = (b: number[]) => {
  const p = [...b, ...Array((8 - (b.length % 8)) % 8).fill(0)];
  return Array.from({ length: p.length / 8 }, (_, i) => fromBits(p.slice(i * 8, i * 8 + 8)));
};

export const SYNC_UP = 0x2dd4;
export const SYNC_DOWN = 0xd42d;
export const stickToCode = (v: number) => Math.round(((Math.max(-1, Math.min(1, v)) + 1) / 2) * 2047);

export function commandPayload(seq: number, channels: number[], flags = 0): number[] {
  return [...toBits(seq & 0xff, 8), ...channels.slice(0, 8).flatMap((c) => toBits(stickToCode(c), 11)), ...toBits(flags, 8)];
}

export function telemetryPayload(seq: number, batteryMv: number, altitudeDm: number, lq: number, rssi: number): number[] {
  return [
    ...toBits(seq & 0xff, 8),
    ...toBits(batteryMv & 0xffff, 16),
    ...toBits(altitudeDm & 0xffff, 16),
    ...toBits(lq & 0xff, 8),
    ...toBits(rssi & 0xff, 8),
  ];
}

export function buildFrame(payload: number[], sync: number): number[] {
  return [...toBits(0xaaaa, 16), ...toBits(sync, 16), ...payload, ...toBits(crc16(bitsToBytes(payload)), 16)];
}

export interface FrameTrace {
  txBits: number[];
  rxBits: number[];
  bitErrors: number;
  syncOk: boolean;
  crcOk: boolean;
  symbols: [number, number][];
  payloadLen: number;
}

/** Symbol-level AWGN with random carrier phase, pilot-aided phase correction. */
export function simulateFrame(payload: number[], sync: number, mod: string, esn0Db: number, rng: Rng): FrameTrace {
  const bits = buildFrame(payload, sync);
  const k = BITS_PER_SYMBOL[mod] ?? 1;
  const padded = [...bits, ...Array((k - (bits.length % k)) % k).fill(0)];
  const sigma = Math.sqrt(Math.pow(10, -esn0Db / 10) / 2);
  const rx: number[] = [];
  const syms: [number, number][] = [];
  if (mod === "FSK2") {
    // Non-coherent orthogonal FSK: two correlator outputs per symbol
    for (const b of padded) {
      const ph = rng.uniform() * 2 * Math.PI;
      const z1 = [b ? Math.cos(ph) : 0, b ? Math.sin(ph) : 0];
      const z0 = [b ? 0 : Math.cos(ph), b ? 0 : Math.sin(ph)];
      const e1 = Math.hypot(z1[0] + sigma * rng.gauss(), z1[1] + sigma * rng.gauss());
      const e0 = Math.hypot(z0[0] + sigma * rng.gauss(), z0[1] + sigma * rng.gauss());
      rx.push(e1 > e0 ? 1 : 0);
      syms.push([e1 - e0, 0]);
    }
  } else {
    const pts = constellationPoints(mod);
    const phase = rng.uniform() * 2 * Math.PI;
    const [c, s] = [Math.cos(phase), Math.sin(phase)];
    const raw: [number, number][] = [];
    for (let i = 0; i < padded.length; i += k) {
      const [a, b] = pts[fromBits(padded.slice(i, i + k))];
      raw.push([a * c - b * s + sigma * rng.gauss(), a * s + b * c + sigma * rng.gauss()]);
    }
    // pilot-aided one-tap equaliser on the 16-bit preamble
    const np = 16 / k;
    let gr = 0;
    let gi = 0;
    let e = 0;
    for (let i = 0; i < np; i++) {
      const [pa, pb] = pts[fromBits(padded.slice(i * k, i * k + k))];
      gr += raw[i][0] * pa + raw[i][1] * pb;
      gi += raw[i][1] * pa - raw[i][0] * pb;
      e += pa * pa + pb * pb;
    }
    gr /= e;
    gi /= e;
    const gm = gr * gr + gi * gi;
    for (const [r, i] of raw) {
      const zr = (r * gr + i * gi) / gm;
      const zi = (i * gr - r * gi) / gm;
      syms.push([zr, zi]);
      let best = 0;
      let bd = Infinity;
      pts.forEach(([a, b], idx) => {
        const d = (zr - a) ** 2 + (zi - b) ** 2;
        if (d < bd) {
          bd = d;
          best = idx;
        }
      });
      rx.push(...toBits(best, k));
    }
  }
  const rxBits = rx.slice(0, bits.length);
  const pl = payload.length;
  const crcRx = fromBits(rxBits.slice(32 + pl, 48 + pl));
  return {
    txBits: bits,
    rxBits,
    bitErrors: bits.reduce((a, b, i) => a + (b !== rxBits[i] ? 1 : 0), 0),
    syncOk: fromBits(rxBits.slice(16, 32)) === sync,
    crcOk: crc16(bitsToBytes(rxBits.slice(32, 32 + pl))) === crcRx,
    symbols: syms,
    payloadLen: pl,
  };
}

export function decodeCommand(bits: number[]): number[] {
  return Array.from({ length: 8 }, (_, i) => fromBits(bits.slice(8 + i * 11, 19 + i * 11)) / 2047 * 2 - 1);
}
export function decodeTelemetry(bits: number[]) {
  const alt = fromBits(bits.slice(24, 40));
  const rssi = fromBits(bits.slice(48, 56));
  return {
    seq: fromBits(bits.slice(0, 8)),
    battery_mv: fromBits(bits.slice(8, 24)),
    altitude_dm: alt & 0x8000 ? alt - 0x10000 : alt,
    link_quality: fromBits(bits.slice(40, 48)),
    rssi_dbm: rssi & 0x80 ? rssi - 0x100 : rssi,
  };
}
