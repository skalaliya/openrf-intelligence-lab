import { describe, expect, it } from "vitest";
import css from "../../styles.css?raw";
import { chart, contrast, modelColor, modulationColor, neutral, over, ramp, rgb, series, tokens, wash } from "../palette";

const kebab = (k: string) => k.replace(/([A-Z])/g, "-$1").replace(/(\d)/, "-$1").toLowerCase();

describe("one palette", () => {
  it.each(Object.entries(tokens))("CSS --%s matches the TypeScript token", (key, value) => {
    const m = new RegExp(`--${kebab(key)}:\\s*(\\d+) (\\d+) (\\d+)`).exec(css);
    expect(m?.slice(1).map(Number)).toEqual(rgb(value));
  });

  it("components, pages and the app shell contain no colour literals", () => {
    const files = import.meta.glob<string>(["../../**/*.tsx", "!../../**/__tests__/**"], { query: "?raw", import: "default", eager: true });
    expect(Object.keys(files).length).toBeGreaterThan(8);
    const found = Object.entries(files).flatMap(([f, src]) =>
      (src.match(/#[0-9a-fA-F]{3,8}\b|\b(?:rgba?|hsla?)\(\s*\d[^)]*\)/g) ?? []).map((c) => `${f}: ${c}`));
    expect(found).toEqual([]);
  });
});

describe("contrast", () => {
  const surfaces = [tokens.bg, tokens.surface1, tokens.surface2];
  it("text tokens clear 4.5:1 on every surface text sits on", () => {
    for (const t of ["text", "textMuted", "textSubtle", "brand", "accent", "success", "warning", "danger", "info", "analog"] as const)
      for (const s of surfaces) expect(contrast(rgb(tokens[t]), rgb(s)), `${t} on ${s}`).toBeGreaterThanOrEqual(4.5);
  });
  it("control boundaries and chart series clear 3:1", () => {
    for (const s of surfaces) expect(contrast(rgb(tokens.borderInput), rgb(s))).toBeGreaterThanOrEqual(3);
    for (const c of Object.values(series)) expect(contrast(rgb(c), rgb(tokens.surface1)), c).toBeGreaterThanOrEqual(3);
  });
  it("ordered bins clear 3:1 and only get lighter", () => {
    const steps = ramp.map((c) => contrast(rgb(c), rgb(tokens.surface1)));
    for (const [i, c] of steps.entries()) expect(c, ramp[i]).toBeGreaterThanOrEqual(3);
    for (let i = 1; i < steps.length; i++) expect(steps[i] / steps[i - 1], ramp[i]).toBeGreaterThanOrEqual(1.25);
  });
  it("translucent point clouds clear 3:1 as drawn", () => {
    for (const c of [neutral, tokens.brand]) expect(contrast(over(c, chart.cloudAlpha), rgb(tokens.surface1)), c).toBeGreaterThanOrEqual(3);
  });
  it("heatmap ink clears 4.5:1 at every fill strength", () => {
    for (const c of [tokens.success, tokens.danger, tokens.brand])
      for (let a = 0; a <= 1; a += 0.02) expect(wash(c, a).ratio, `${c} at ${a.toFixed(2)}`).toBeGreaterThanOrEqual(4.5);
  });
});

// Distance in OKLab (×100) after the Machado et al. (2009) full-severity simulations.
type V3 = [number, number, number];
const mul = (m: number[][], v: V3) => m.map((r) => r[0] * v[0] + r[1] * v[1] + r[2] * v[2]) as V3;
const SIM: Record<string, number[][]> = {
  normal: [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
  protan: [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]],
  deutan: [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.01182, 0.04294, 0.968881]],
};
function oklab(hex: string, sim: string): V3 {
  const lin = rgb(hex).map((v) => (v / 255 <= 0.04045 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4)) as V3;
  const c = mul(SIM[sim], lin).map((v) => Math.min(1, Math.max(0, v))) as V3;
  const lms = mul([[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566], [0.0883024619, 0.2817188376, 0.6299787005]], c).map(Math.cbrt) as V3;
  return mul([[0.2104542553, 0.793617785, -0.0040720468], [1.9779984951, -2.428592205, 0.4505937099], [0.0259040371, 0.7827717662, -0.808675766]], lms);
}

describe("series stay distinguishable", () => {
  const hues = Object.values(series);
  it.each([["normal", 15], ["protan", 8], ["deutan", 8]] as const)("every pair, %s vision", (sim, min) => {
    for (let i = 0; i < hues.length; i++)
      for (let j = i + 1; j < hues.length; j++) {
        const [a, b] = [oklab(hues[i], sim), oklab(hues[j], sim)];
        expect(100 * Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]), `${hues[i]} / ${hues[j]}`).toBeGreaterThanOrEqual(min);
      }
  });
  it("models and modulations each have their own colour", () => {
    const models = ["svm_13", "svm_14", "spectrogram_cnn", "fusion", "iq_resnet", "iq_resnet_cfo", "iq_resnet_shift"];
    expect(new Set(models.map(modelColor)).size).toBe(models.length);
    const mods = ["AM", "BPSK", "FM", "FSK2", "OOK", "QAM16", "QPSK"];
    expect(new Set(mods.map(modulationColor)).size).toBe(mods.length);
    expect(modelColor("svm_rbf")).toBe(modelColor("svm_14"));
  });
});
