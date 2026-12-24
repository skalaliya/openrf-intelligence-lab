/* eslint-disable @typescript-eslint/no-explicit-any */
// Headline figures and one-line outcomes, read from the loaded result files. Nothing here is a
// typed-in result, and an experiment that is absent from the bundle simply has no entry.

export type Bundle = Record<string, any>;
export interface Counts { n_recordings: number; n_windows: number }

export const pct = (v: number) => `${(v * 100).toFixed(1)}%`;

const MODEL_NAMES: Record<string, string> = {
  majority_class: "Majority class", hos_tree_depth4: "Expert decision tree", random_forest: "Random forest",
  hist_gradient_boosting: "Gradient boosting", svm_rbf: "SVM, 14 features", mlp: "MLP",
  svm_features: "SVM, 14 features", iq_resnet: "Raw-I/Q ResNet", spectrogram_cnn: "Spectrogram CNN",
  mean_snr: "Mean SNR", m2m4_moment_estimator: "M2M4 moments", psd_split_estimator: "PSD split", psd_split_calibrated: "PSD split, calibrated",
  peak_to_median_db: "Peak-to-median", "spectral_peaks count": "Spectral-peak count", isolation_forest: "Isolation forest", gradient_boosting: "Gradient boosting",
};
/** Readable name for a model key: the bracketed role is dropped, the name kept. */
export function modelLabel(key: string): string {
  const base = key.replace(/ \(.*\)/, "");
  return MODEL_NAMES[base] ?? base.replace(/_/g, " ");
}

export const find = (b: Bundle | null, id: string): any => {
  const key = b && Object.keys(b).find((k) => k.startsWith(`${id}-`));
  return key ? b[key] : undefined;
};

export interface Figure { label: string; value: string; note: string; href: string }

/** The strip on the overview page. */
export function headline(m: Counts | null, b: Bundle | null): Figure[] {
  const out: Figure[] = [];
  if (m) {
    out.push({ label: "Recordings", value: m.n_recordings.toLocaleString("en"), note: "simulated, in SigMF", href: "#/pipeline" });
    out.push({ label: "Feature windows", value: m.n_windows.toLocaleString("en"), note: "extracted to Parquet", href: "#/pipeline" });
  }
  if (b) out.push({ label: "Experiments", value: `${Object.keys(b).length}`, note: "each with a stated hypothesis", href: "#/research" });
  const best = mainFinding(b);
  if (best) out.push({ label: "Best model accuracy", value: pct(best.accuracy), note: "on the confirmation corpus", href: "#/research/exp-010" });
  const leak = find(b, "EXP-002")?.summary;
  if (leak) out.push({
    label: "Leakage from a careless split", value: `+${((leak.acc_random.mean - leak.acc_grouped.mean) * 100).toFixed(1)} pts`,
    note: "memorisation, not generalisation", href: "#/research/exp-002",
  });
  return out;
}

export interface MainFinding {
  model: string; accuracy: number; ci: [number, number];
  baseline: string; baselineAccuracy: number; plainAccuracy: number;
}

/** EXP-010's confirmation-corpus result, when that experiment is loaded, confirmed and still won by
 *  the frequency-shift-trained network. */
export function mainFinding(b: Bundle | null): MainFinding | null {
  const e = find(b, "EXP-010");
  const arms = e?.confirmation?.arms;
  if (!arms) return null;
  const [id, best] = Object.entries<any>(arms).sort((x, y) => y[1].accuracy - x[1].accuracy)[0];
  if (id !== "iq_resnet_shift") return null; // the page's sentence describes this model only
  return {
    model: e.arms[id], accuracy: best.accuracy, ci: best.ci95_recording_bootstrap,
    baseline: e.arms.svm_13, baselineAccuracy: arms.svm_13.accuracy, plainAccuracy: arms.iq_resnet.accuracy,
  };
}

export interface Outcome { id: string; title: string; result: string }

/** One line per loaded experiment, in register order. */
export function outcomes(b: Bundle): Outcome[] {
  const e10 = find(b, "EXP-010")?.confirmation;
  const rows: [string, string, (e: any) => string][] = [
    ["EXP-001", "Modulation classification", (e) => `${pct(e.metrics[e.selected_model].test_accuracy)} test accuracy, ${modelLabel(e.selected_model)}`],
    ["EXP-002", "Leakage from overlapping windows", (e) => `${pct(e.summary.acc_random.mean)} with a random split, ${pct(e.summary.acc_grouped.mean)} grouped by recording`],
    ["EXP-003", "SNR estimation", (e) => `${e.mae_db.hist_gradient_boosting.toFixed(2)} dB error learned, ${e.mae_db["psd_split_estimator (classical)"].toFixed(2)} dB PSD split`],
    ["EXP-004", "Interference-like pattern detection", (e) => {
      const [iso, peaks] = [e.metrics["isolation_forest (unsupervised, clean-only)"].test_roc_auc, e.metrics["spectral_peaks count (heuristic)"].test_roc_auc];
      return `${iso > peaks ? "" : "Not supported: "}ROC-AUC ${iso.toFixed(2)}, simple heuristic ${peaks.toFixed(2)}`;
    }],
    ["EXP-005", "Simulator validation", (e) => `BER within ${pct(Math.max(...Object.values<number>(e.max_relative_ber_error_where_errors_ge_50)))} of theory (points with ≥ 50 errors)`],
    ["EXP-007", "Deep learning vs engineered features", (e) => {
      const m = e.metrics[e.selected_deep_model];
      const reversed = e.selected_deep_model === "spectrogram_cnn" && e10?.P1.significant && e10.P1.delta < 0;
      return `${pct(m.test_accuracy)}, ${modelLabel(e.selected_deep_model)}${reversed ? "; reversed by EXP-010" : ""}`;
    }],
    ["EXP-008", "Which features matter, and which break?", (e) => (e.confirmation
      ? `${pct(e.confirmation.frozen.accuracy)} ${e.decision.keep_power_db ? "with" : "without"} received power, ${pct(e.confirmation.reference.accuracy)} with all 14`
      : `${pct(e.decision.val_accuracy)} on validation, ${e.decision.features.length} features`)],
    ["EXP-009", "What do clusters find?", (e) => `k-means ARI ${e.scores.kmeans.snr_bin.ari.mean.toFixed(2)} with SNR, ${e.scores.kmeans.modulation.ari.mean.toFixed(2)} with modulation`],
    ["EXP-010", "Closing the EXP-007 gaps", () => {
      const f = mainFinding(b);
      return f ? `${pct(f.accuracy)}, ${f.model.replace("Raw-I/Q ResNet, ", "ResNet with ")}` : "Validation only, not yet confirmed";
    }],
  ];
  return rows.flatMap(([id, title, line]) => {
    const e = find(b, id);
    return e ? [{ id, title, result: line(e) }] : [];
  });
}
