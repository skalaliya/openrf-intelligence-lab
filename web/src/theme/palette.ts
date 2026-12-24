// The one place colour values live in TypeScript. Canvas and SVG read from here; CSS reads the
// custom properties in styles.css. A test keeps the two in step and rejects colour literals
// anywhere else in the components and pages.

/** Interface tokens. Each key is a CSS custom property of the same name (camelCase → kebab-case). */
export const tokens = {
  bg: "#08080c",
  surface1: "#11111a",
  surface2: "#1a1a27",
  surface3: "#242436",
  text: "#f4f4f7",
  textMuted: "#a8aabc",
  textSubtle: "#8e90a2",
  border: "#28283c",
  borderStrong: "#3c3c58",
  borderInput: "#686a8a",
  brand: "#a78bfa",
  brandStrong: "#8b5cf6",
  accent: "#22d3ee",
  success: "#34d399",
  warning: "#fbbf24",
  danger: "#f87171",
  info: "#60a5fa",
  analog: "#f472b6",
} as const;

/** `#rrggbb` with an alpha, for canvas fills and washes. */
export function alpha(hex: string, a: number): string {
  const [r, g, b] = rgb(hex);
  return `rgba(${r},${g},${b},${a})`;
}

export function rgb(hex: string): [number, number, number] {
  return [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)) as [number, number, number];
}

/** Where a signal physically lives. Used by every signal-chain diagram. */
export const domain = {
  em: tokens.warning,
  analog: tokens.analog,
  digital: tokens.accent,
  data: tokens.brand,
} as const;

/** Chart furniture. */
export const chart = {
  grid: alpha(tokens.text, 0.08),
  axis: tokens.textSubtle,
  reference: tokens.textMuted,
  surface: tokens.surface1,
  i: domain.digital,
  q: domain.analog,
  trace: tokens.accent,
  hold: tokens.warning,
  ideal: tokens.warning,
  cloudAlpha: 0.75,
} as const;

/**
 * Categorical series colours. Chosen by search so that every pair, not only neighbours, stays
 * apart under simulated protanopia and deuteranopia; palette.test.ts re-checks this.
 */
export const series = {
  violet: "#a78bfa",
  cyan: "#22d3ee",
  orange: "#fb5d02",
  green: "#2ea774",
  sand: "#f3cb6c",
  blue: "#2461cf",
  magenta: "#b3397f",
} as const;

/** Baselines and "everything else": context, never an identity. */
export const neutral = tokens.textSubtle;

/** Ordered bins, low to high (one hue, so order reads without a legend). */
export const ramp = ["#1d6e84", "#1f8aa4", "#22a5c0", "#39c1da", "#7fdcec", "#d3f6fc"] as const;

const MODULATION: Record<string, string> = {
  BPSK: series.cyan, QPSK: series.violet, QAM16: series.orange, FSK2: series.green,
  AM: series.sand, FM: series.blue, OOK: series.magenta,
};
/** A modulation keeps its colour in every chart. */
export const modulationColor = (m: string): string => MODULATION[m] ?? neutral;

const MODEL: Record<string, string> = {
  svm_14: series.sand, svm_13: series.orange, spectrogram_cnn: series.violet, fusion: series.blue,
  iq_resnet: series.magenta, iq_resnet_cfo: series.green, iq_resnet_shift: series.cyan,
  // The 14-feature SVM goes by other names in the experiments that introduced and reused it.
  svm_rbf: series.sand, "svm_features (EXP-001 reference)": series.sand,
};
/** A model keeps its colour in every chart; anything unlisted is context. */
export const modelColor = (m: string): string => MODEL[m] ?? neutral;

/** Many unordered groups: seven hues, then the same hues drawn hollow. */
export function groupStyle(i: number): { color: string; hollow: boolean } {
  const hues = Object.values(series);
  return { color: hues[i % hues.length], hollow: i >= hues.length };
}

/** Frequency bands on the overview, low to high. */
export const bands = [neutral, series.blue, series.cyan, series.violet, series.magenta] as const;

/** Perceptually uniform "inferno" colormap (matplotlib stops). */
export const inferno = [
  "#000004", "#1b0c41", "#4a0c6b", "#781c6d", "#a52c60", "#cf4446", "#ed6925", "#fb9b06", "#f7d13d", "#fcffa4",
] as const;

// ------------------------------------------------------------------ contrast

const luminance = (c: readonly number[]) => {
  const [r, g, b] = c.map((v) => (v / 255 <= 0.04045 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};

/** WCAG 2 contrast ratio. */
export function contrast(a: readonly number[], b: readonly number[]): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

const INK = { light: "#ffffff", dark: "#000000" };

/** The colour that results from laying `hex` over the panel surface at an alpha. */
export function over(hex: string, a: number): number[] {
  const under = rgb(tokens.surface1);
  return rgb(hex).map((v, i) => v * a + under[i] * (1 - a));
}

/** A colour laid over the panel surface at an alpha, and the ink that reads best on it.
 *  Pure white and black, because only the full range clears 4.5:1 on every mid-tone. */
export function wash(hex: string, a: number): { background: string; color: string; ratio: number } {
  const mix = over(hex, a);
  const light = contrast(rgb(INK.light), mix);
  const dark = contrast(rgb(INK.dark), mix);
  return { background: alpha(hex, a), color: light >= dark ? INK.light : INK.dark, ratio: Math.max(light, dark) };
}
