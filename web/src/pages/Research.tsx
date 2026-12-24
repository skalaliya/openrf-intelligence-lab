/* eslint-disable @typescript-eslint/no-explicit-any */
import { useEffect, useState } from "react";
import { BarChart, Heatmap, LineChart, ScatterChart } from "../components/charts";
import { PageHeader, Panel, ProvenanceBadge, Stat, Table } from "../components/ui";
import { loadJson, type EngineKind } from "../lib/backend";
import { mainFinding, modelLabel, outcomes, pct, type Bundle } from "../lib/findings";
import { kilo } from "../lib/ticks";
import { modelColor, modulationColor, neutral, ramp, series, tokens } from "../theme/palette";

/** Bring an experiment card into view and move the reading position to it. */
function reveal(id: string) {
  const card = document.getElementById(id);
  if (!card) return;
  card.scrollIntoView({ block: "start" });
  card.querySelector<HTMLElement>("h2")?.focus({ preventScroll: true });
}


function Card({ id, title, q, h, children }: { id: string; title: string; q: string; h: string; children: React.ReactNode }) {
  return (
    <Panel id={id.toLowerCase()} className="exp" title={`${id} · ${title}`} right={
      <span className="exp-links">
        <a href="#/research/register" onClick={() => reveal("register")}>Back to register</a>
        <a href={`https://github.com/skalaliya/openrf-intelligence-lab/tree/main/experiments`} target="_blank" rel="noreferrer">report ↗</a>
      </span>}>
      <dl className="qh">
        <div><dt>Question</dt><dd>{q}</dd></div>
        <div><dt>Hypothesis</dt><dd>{h}</dd></div>
      </dl>
      {children}
    </Panel>
  );
}

export default function ResearchPage({ engine, section }: { engine: EngineKind; section?: string }) {
  const [b, setB] = useState<Bundle | null>(null);
  useEffect(() => {
    loadJson<Bundle>("experiments.json", "/api/experiments", engine).then(setB);
  }, [engine]);
  const loaded = b !== null;
  useEffect(() => {
    if (section && loaded) reveal(section);
  }, [section, loaded]);
  if (!b) return <div className="empty">Loading experiment results… (run <code>openrf experiments && openrf export-web</code>)</div>;
  const e1 = b["EXP-001-modulation-classification"];
  const e2 = b["EXP-002-window-leakage"];
  const e3 = b["EXP-003-snr-estimation"];
  const e4 = b["EXP-004-interference-detection"];
  const e5 = b["EXP-005-link-validation"];
  const e7 = b["EXP-007-deep-learning"];
  const svm7 = "svm_features (EXP-001 reference)";
  const e8 = b["EXP-008-feature-analysis"];
  const e9 = b["EXP-009-unsupervised-structure"];
  const e10 = b["EXP-010-closing-the-gaps"];
  const pts = (v: number) => `${v >= 0 ? "+" : ""}${(v * 100).toFixed(1)} pts`;
  const best = mainFinding(b);

  return (
    <>
      <PageHeader eyebrow="Research · Machine learning with a purpose" title="Experiment register"
        right={<ProvenanceBadge kind="SIMULATED" detail="Models trained and evaluated on simulated recordings only" />}>
        Each experiment states a question and a hypothesis, splits data <b>by recording</b>, reports a baseline next
        to every model, and writes its numbers from an actual run. All results below come from the simulated corpus,
        and they say nothing yet about real-world RF performance.
      </PageHeader>

      <div className={best ? "glance" : "glance solo"}>
        {best && (
          <section className="finding" aria-labelledby="finding-h">
            <h2 id="finding-h">The main finding</h2>
            <p className="finding-n">{pct(best.accuracy)}</p>
            <p className="finding-t">Building the receiver's nuisances into training beats hand-correcting them.</p>
            <p>
              A raw-I/Q ResNet trained with random carrier-offset shifts reaches {pct(best.accuracy)} on a simulated confirmation
              corpus never used to train or select these models (95% CI {pct(best.ci[0])}–{pct(best.ci[1])}). In the same experiment, the
              best feature-based SVM scores {pct(best.baselineAccuracy)}, and the same network without those shifts {pct(best.plainAccuracy)}.
              Each accuracy is averaged over five seeds' models.
            </p>
            <a href="#/research/exp-010" onClick={() => reveal("exp-010")}>Read the evidence in EXP-010</a>
          </section>
        )}
        <Panel id="register" title="All experiments at a glance" subtitle="Choose one to jump to its card.">
          <nav className="register" aria-label="Experiments on this page">
            {outcomes(b).map((o) => (
              <a key={o.id} href={`#/research/${o.id.toLowerCase()}`} onClick={() => reveal(o.id.toLowerCase())}>
                <span className="reg-id">{o.id}</span>
                <span className="reg-t">{o.title}</span>
                <span className="reg-r">{o.result}</span>
              </a>
            ))}
          </nav>
        </Panel>
      </div>

      <div className="grid">
        {e1 && (
          <Card id="EXP-001" title="Modulation classification" q="Can 14 interpretable I/Q features identify 7 modulation families on held-out recordings?"
            h="A learned classifier beats a shallow expert decision tree on the same physics, and accuracy rises with SNR.">
            <div className="grid g2">
            <BarChart highlight={modelLabel(e1.selected_model)}
              data={Object.entries(e1.metrics).map(([k, v]: [string, any]) => ({ label: modelLabel(k), value: v.test_accuracy, color: k === e1.selected_model ? modelColor(k) : undefined, tone: "base" }))} fmt={pct} />
            <div className="stats">
              <Stat text label="Selected (on val)" value={modelLabel(e1.selected_model)} />
              <Stat label="Test accuracy" value={pct(e1.metrics[e1.selected_model].test_accuracy)} sub={`95% CI ${pct(e1.test_accuracy_ci95_recording_bootstrap[0])}–${pct(e1.test_accuracy_ci95_recording_bootstrap[1])}`} />
              <Stat label="Per recording" value={pct(e1.recording_level_accuracy)} sub="majority vote of windows" />
            </div>
            </div>
            <div className="grid g2">
              <div>
                <h3>Confusion (row-normalised %, test)</h3>
                <Heatmap label="EXP-001 confusion" labels={e1.labels} matrix={e1.confusion_matrix} />
              </div>
              <LineChart height={220} xLabel="SNR bin centre (dB)" yLabel="accuracy" yMin={0} yMax={1}
                series={[
                  { name: modelLabel(e1.selected_model), color: modelColor(e1.selected_model), dots: true, points: e1.accuracy_by_snr.best.map((a: any) => [(a.lo + a.hi) / 2, a.accuracy]) },
                  { name: "Expert decision tree", color: neutral, dashed: true, dots: true, marker: "square", points: e1.accuracy_by_snr.expert.map((a: any) => [(a.lo + a.hi) / 2, a.accuracy]) },
                ]} />
            </div>
          </Card>
        )}

        {e2 && (
          <Card id="EXP-002" title="Leakage from overlapping windows" q="How much does a window-level random split overstate performance?"
            h="Because windows from one recording share emitter, channel and samples, random splits inflate scores substantially.">
            <div className="grid g2">
            <div className="stats two">
              <Stat label="Accuracy, random split" value={pct(e2.summary.acc_random.mean)} tone="bad" sub="leaky: memorises recordings" />
              <Stat label="Accuracy, grouped split" value={pct(e2.summary.acc_grouped.mean)} tone="good" sub={`± ${pct(e2.summary.acc_grouped.std)} over ${e2.n_seeds} seeds`} />
              <Stat label="SNR MAE, random" value={e2.summary.mae_random.mean.toFixed(2)} unit="dB" tone="bad" />
              <Stat label="SNR MAE, grouped" value={e2.summary.mae_grouped.mean.toFixed(2)} unit="dB" tone="good" />
            </div>
            <div>
              <BarChart fmt={pct} data={[
                { label: "random window split", value: e2.summary.acc_random.mean, tone: "bad" },
                { label: "recording-grouped split", value: e2.summary.acc_grouped.mean, tone: "good",
                  err: [e2.summary.acc_grouped.mean - e2.summary.acc_grouped.std, e2.summary.acc_grouped.mean + e2.summary.acc_grouped.std] },
              ]} />
            </div>
            </div>
            <p className="callout">
              With the random split, <b>{pct(e2.summary.test_recordings_also_in_train_random.mean)}</b> of test recordings
              also appear in training. The ~{((e2.summary.acc_random.mean - e2.summary.acc_grouped.mean) * 100).toFixed(0)}-point
              gap measures memorisation, not generalisation. The same trap applies to any time-series or sensor data cut
              into windows.
            </p>
          </Card>
        )}

        {e3 && (
          <Card id="EXP-003" title="SNR estimation" q="Can a learned regressor estimate SNR better than classical blind estimators across mixed modulations?"
            h="Classical estimators are accurate only within their assumptions (M2M4: constant envelope; PSD split: band-limited signal); a model using many features generalises across signal types.">
            <div className="grid g2">
              <LineChart height={260} xLabel="true SNR (dB)" yLabel="estimate (dB)" yMin={-10} yMax={35} series={[]}
                refs={[{ label: "ideal", from: [-4, -4], to: [24, 24] }]}
                clouds={[
                  { name: "M2M4 moments", color: neutral, xs: e3.scatter.true, ys: e3.scatter.m2m4 },
                  { name: "Gradient boosting", color: tokens.brand, xs: e3.scatter.true, ys: e3.scatter.hgb },
                ]} />
              <div className="stack">
              <BarChart fmt={(v) => `${v.toFixed(2)} dB`} max={Math.max(...Object.values(e3.mae_db as Record<string, number>))}
                data={Object.entries(e3.mae_db).map(([k, v]: [string, any]) => ({ label: modelLabel(k), value: v, tone: k.includes("hist") ? undefined : "base" }))} />
              <Table>
                <thead><tr><th>mod</th><th className="n">M2M4</th><th className="n">HGB</th></tr></thead>
                <tbody>
                  {Object.entries(e3.mae_db_by_modulation).map(([m, v]: [string, any]) => (
                    <tr key={m}><td>{m}</td><td className="n">{v["m2m4_moment_estimator (classical)"].toFixed(1)}</td><td className="n">{v.hist_gradient_boosting.toFixed(2)}</td></tr>
                  ))}
                </tbody>
              </Table>
              </div>
            </div>
          </Card>
        )}

        {e4 && (
          <Card id="EXP-004" title="Interference-like pattern detection" q="Can windows containing an injected interferer be flagged without decoding anything, and without labels?"
            h="An isolation forest trained only on clean recordings flags interference better than a single-feature heuristic.">
            <BarChart data={Object.entries(e4.metrics).map(([k, v]: [string, any]) => ({ label: modelLabel(k), value: v.test_roc_auc, tone: k.includes("heuristic") ? "base" : undefined }))} fmt={(v) => v.toFixed(3)} />
            <p className="callout">
              <b>Hypothesis not supported.</b> The unsupervised isolation forest (ROC-AUC {e4.metrics["isolation_forest (unsupervised, clean-only)"].test_roc_auc.toFixed(2)})
              does not beat the simple spectral-peak count ({e4.metrics["spectral_peaks count (heuristic)"].test_roc_auc.toFixed(2)}). It catches CW and narrowband interferers reliably
              (recall {Object.entries(e4.isolation_forest_recall_by_interferer_kind).map(([k, v]) => `${k} ${pct(v as number)}`).join(", ")}),
              but the natural variety of clean signals produces many false alarms. I report this as a negative result and
              list the next steps in the experiment report.
            </p>
          </Card>
        )}

        {e5 && (
          <Card id="EXP-005" title="Simulator validation (baseline experiment)" q="Does the simulator reproduce closed-form communication theory?"
            h="Monte-Carlo BER of the simulator's own modems matches theoretical AWGN curves, and frame error rate vs distance matches the link-budget prediction.">
            <div className="grid g2">
              <LineChart logY height={240} xLabel="Eb/N0 (dB)" yLabel="bit error rate" yMin={1e-6} yMax={0.5}
                series={Object.entries(e5.ber_curves).flatMap(([m, pts]: [string, any]) => [
                  { name: `${m} theory`, color: modulationColor(m), dashed: true, points: pts.map((p: any) => [p.ebn0_db, p.ber_theory]) },
                  { name: `${m} sim`, color: modulationColor(m), dots: true, points: pts.filter((p: any) => p.errors > 0).map((p: any) => [p.ebn0_db, p.ber_sim]) },
                ])} />
              <LineChart height={240} logX xLabel="distance (m)" yLabel="frame error rate" yMin={0} yMax={1}
                xFmt={kilo}
                series={[
                  { name: "theory (link budget + BER)", color: neutral, dashed: true, points: e5.per_vs_distance.map((p: any) => [p.distance_m, p.per_theory]) },
                  { name: "simulated frames", color: tokens.brand, dots: true, points: e5.per_vs_distance.map((p: any) => [p.distance_m, p.per_sim]) },
                ]} />
            </div>
            <p className="muted">
              Largest relative BER deviation (points with ≥ 50 errors): {Object.entries(e5.max_relative_ber_error_where_errors_ge_50).map(([k, v]) => `${k} ${pct(v as number)}`).join(" · ")}.
              The 16-QAM curve uses the nearest-neighbour approximation, which is not exact at low Eb/N0.
            </p>
          </Card>
        )}

        {e7 && (
          <Card id="EXP-007" title="Deep learning vs engineered features" q="Does a CNN on raw I/Q or on a spectrogram beat the 14 engineered features on unseen recordings?"
            h="(1) A 1-D ResNet on raw I/Q matches or beats the SVM. (2) A spectrogram CNN struggles with BPSK / QPSK / 16-QAM, because a magnitude spectrogram discards phase.">
            <div className="grid g2">
            <BarChart highlight={modelLabel(e7.selected_deep_model)}
              data={Object.entries(e7.metrics).map(([k, v]: [string, any]) => ({ label: modelLabel(k), value: v.test_accuracy, err: v.test_accuracy_ci95, color: modelColor(k) }))} fmt={pct} />
            <div className="stats">
              <Stat text label="Selected (on val)" value={modelLabel(e7.selected_deep_model)} />
              <Stat label="Test accuracy" value={pct(e7.metrics[e7.selected_deep_model].test_accuracy)} sub={`95% CI ${pct(e7.metrics[e7.selected_deep_model].test_accuracy_ci95[0])}–${pct(e7.metrics[e7.selected_deep_model].test_accuracy_ci95[1])}`} />
              <Stat label="Gain vs SVM" value={`${e7.metrics[e7.selected_deep_model].delta_vs_svm >= 0 ? "+" : ""}${(e7.metrics[e7.selected_deep_model].delta_vs_svm * 100).toFixed(1)} pts`} tone="warn"
                sub={`paired 95% CI ${(e7.metrics[e7.selected_deep_model].delta_vs_svm_ci95[0] * 100).toFixed(1)} to ${(e7.metrics[e7.selected_deep_model].delta_vs_svm_ci95[1] * 100).toFixed(1)}: not yet significant`} />
            </div>
            </div>
            <div className="grid g2">
              <div>
                <h3>Confusion, {modelLabel(e7.selected_deep_model)} (row-normalised %, test)</h3>
                <Heatmap label="EXP-007 confusion" labels={e7.labels} matrix={e7.metrics[e7.selected_deep_model].confusion_matrix} />
              </div>
              <LineChart height={220} xLabel="SNR bin centre (dB)" yLabel="accuracy" yMin={0} yMax={1}
                series={Object.entries(e7.metrics).map(([k, v]: [string, any]) => ({
                  name: modelLabel(k), color: modelColor(k), dots: true, dashed: k === svm7, marker: k === svm7 ? "square" as const : undefined,
                  points: v.accuracy_by_snr.map((a: any) => [(a.lo + a.hi) / 2, a.accuracy]),
                }))} />
            </div>
            <p className="callout">
              The spectrogram CNN is the most accurate model so far, but most of its errors are QPSK and 16-QAM confused with
              each other: they share a power spectrum. The raw-I/Q network did <b>worse</b> than the SVM, most likely because
              it never learned to ignore carrier offset. Next: fuse the CNN with the cumulant features built for exactly that pair.
            </p>
          </Card>
        )}

        {e8 && (
          <Card id="EXP-008" title="Which features matter, and which break?" q="Which of the 14 features carry the modulation signal, and does received power make the classifier fragile to a gain change?"
            h="(1) power_db is a shortcut: removing it will not hurt. (2) No PCA projection below 14 components helps the RBF SVM.">
            <div className="stats">
              <Stat label="Frozen on validation" value={`${e8.decision.features.length} features`}
                sub={`${e8.decision.keep_power_db ? "with" : "no"} power_db, ${e8.decision.pca_k ? `PCA ${e8.decision.pca_k}` : "no PCA"}; main test split not used`} />
              <Stat label="Validation accuracy" value={pct(e8.decision.val_accuracy)} />
              <Stat label="Keeping power_db" value={pts(e8.decision.power_db_worth_val)} tone="warn" sub={`mean of ${e8.seeds.length} re-splits; R1 needs more than +1 pt to keep it`} />
              {e8.confirmation
                ? <Stat label="Confirmation corpus" value={pct(e8.confirmation.frozen.accuracy)} tone="good"
                    sub={`scored once; 95% CI ${pct(e8.confirmation.frozen.ci95_recording_bootstrap[0])}–${pct(e8.confirmation.frozen.ci95_recording_bootstrap[1])}`} />
                : <Stat label="Confirmation corpus" value="not scored" sub="run once with --confirm" />}
            </div>
            <div className="grid g2">
              <div>
                <h3>Receiver gain shift (validation{e8.confirmation ? "; dashed: confirmation corpus" : ""})</h3>
                <LineChart height={220} xLabel="gain shift (dB)" yLabel="accuracy" yMin={0} yMax={1} xFmt={(v) => `${v > 0 ? "+" : ""}${v}`}
                  series={[
                    { name: "all 14 features", color: modelColor("svm_14"), dots: true, points: e8.gain_shift.all.map((g: any) => [g.shift_db, g.mean]) },
                    { name: "no power_db", color: modelColor("svm_13"), dots: true, points: e8.gain_shift.no_power.map((g: any) => [g.shift_db, g.mean]) },
                    ...(e8.confirmation ? [
                      { name: "all 14, confirmation", color: modelColor("svm_14"), dashed: true, points: e8.confirmation.reference.gain_shift.map((g: any) => [g.shift_db, g.accuracy]) },
                      { name: "frozen, confirmation", color: modelColor("svm_13"), dashed: true, points: e8.confirmation.frozen.gain_shift.map((g: any) => [g.shift_db, g.accuracy]) },
                    ] : []),
                  ]} />
              </div>
              <div>
                <h3>PCA sweep (validation)</h3>
                <LineChart height={220} xLabel="PCA components k" yLabel="accuracy" yMin={0} yMax={1}
                  series={[
                    { name: "all 14 → PCA k", color: modelColor("svm_14"), dots: true, points: e8.pca.all.map((x: any) => [x.k, x.mean]) },
                    { name: "no power_db → PCA k", color: modelColor("svm_13"), dots: true, points: e8.pca.no_power.map((x: any) => [x.k, x.mean]) },
                  ]} />
              </div>
            </div>
            <h3>Permutation importance, 14-feature model (validation accuracy lost when shuffled)</h3>
            <BarChart fmt={(v) => v.toFixed(3)} max={Math.max(...e8.drop_one.map((x: any) => x.permutation_importance))}
              data={e8.drop_one.map((x: any) => ({ label: x.feature, value: Math.max(0, x.permutation_importance), tone: x.feature === "power_db" ? "base" : undefined }))} />
            <p className="callout">
              Shuffling <code>power_db</code> costs nothing, yet a gain change the simulator never produced collapses the 14-feature
              model: a value far outside training drags every RBF kernel distance. Without it, accuracy does not move at any gain.
              On the confirmation corpus the two models are equally accurate (the two-point validation gain did not replicate), and
              the collapse reproduces. So power_db buys no accuracy and costs robustness. No PCA projection beats the plain SVM.
            </p>
          </Card>
        )}

        {e9 && (
          <Card id="EXP-009" title="What do clusters find?" q="Without labels, does the feature space organise itself by modulation, or by something else?"
            h="k-means groups windows by SNR rather than by modulation (judged on ARI and on NMI above a random baseline).">
            <div className="stats">
              <Stat label="Frozen k (no labels)" value={`${e9.decision.k_kmeans} / ${e9.decision.k_gmm}`} sub="k-means by silhouette / GMM by BIC" />
              <Stat label="k-means ARI, SNR bin" value={e9.scores.kmeans.snr_bin.ari.mean.toFixed(2)} tone="good" sub={`± ${e9.scores.kmeans.snr_bin.ari.std.toFixed(2)} over ${e9.seeds.length} re-splits`} />
              <Stat label="k-means ARI, modulation" value={e9.scores.kmeans.modulation.ari.mean.toFixed(2)} tone="warn" sub="random clusters score 0" />
              {e9.confirmation
                ? <Stat label="Confirmation corpus" value={e9.confirmation.supported.kmeans ? "holds" : "does not hold"} tone={e9.confirmation.supported.kmeans ? "good" : "bad"}
                    sub={`k-means ARI ${e9.confirmation.scores.kmeans.snr_bin.ari.toFixed(2)} SNR vs ${e9.confirmation.scores.kmeans.modulation.ari.toFixed(2)} modulation`} />
                : <Stat label="Confirmation corpus" value="not scored" sub="run once with --confirm" />}
            </div>
            <div className="grid g2">
              <ClusterScatter fig={e9.figure} />
              <div>
                <h3>Adjusted Rand index against each labelling (validation)</h3>
                <BarChart fmt={(v) => v.toFixed(2)} max={0.5}
                  data={(["kmeans", "gmm", "kmeans_k7"] as const).flatMap((m) => (["snr_bin", "modulation", "interference"] as const).map((t) => ({
                    label: `${{ kmeans: "k-means", gmm: "GMM", kmeans_k7: "k-means k=7" }[m]} · ${{ snr_bin: "SNR", modulation: "modulation", interference: "interference" }[t]}`,
                    value: e9.scores[m][t].ari.mean,
                    tone: t === "snr_bin" ? undefined : "base",
                  })))} />
              </div>
            </div>
            {e9.crosstab_kmeans_seed0 && (
              <div className="grid g2">
                {(["snr_bin", "modulation"] as const).map((t) => (
                  <div key={t}>
                    <h3>
                      What each k-means cluster holds: {t === "snr_bin" ? "SNR bin" : "modulation"} (row %, validation, seed 0)
                    </h3>
                    <Heatmap label={`EXP-009 clusters by ${t}`} labels={e9.crosstab_kmeans_seed0[t].clusters.map((c: number) => `cluster ${c}`)}
                      cols={e9.crosstab_kmeans_seed0[t].labels} matrix={e9.crosstab_kmeans_seed0[t].counts} />
                  </div>
                ))}
              </div>
            )}
            <p className="callout">
              The clusters are real (far above random) but they are not modulation classes. Below 5 dB most windows, whatever their modulation,
              share one of two noise-dominated clusters; above it, clusters turn modulation-specific (pure OOK, pure FSK, QPSK). Interference
              barely shapes them. The k-means result holds on the confirmation corpus; a Gaussian mixture's weaker lean reverses there, so
              the pattern depends on the method. For open-set detection on recorded data, features need SNR normalisation first.
            </p>
          </Card>
        )}

        {e10 && (
          <Card id="EXP-010" title="Closing the EXP-007 gaps" q="Does the spectrogram CNN really beat the SVM, can cumulants fix its QPSK / 16-QAM confusion, and does carrier-offset invariance rescue the raw-I/Q ResNet?"
            h="P1: spectrogram CNN beats the 13-feature SVM. P2: fusion recall on QPSK and 16-QAM is at least 0.8. P3: an offset-invariant ResNet comes within 1 point of the SVM.">
            <div className="stats">
              <Stat label="P1 · CNN − SVM, validation" value={pts(e10.delta_val["spectrogram_cnn-svm_13"].mean)}
                tone={e10.delta_val["spectrogram_cnn-svm_13"].mean > 0 ? "good" : "bad"}
                sub={`positive on ${e10.delta_val["spectrogram_cnn-svm_13"].seeds_positive} of ${e10.seeds.length} re-splits`} />
              <Stat label="P2 · fusion QPSK / 16-QAM" value={`${(e10.confirmation ?? { verdict: e10.verdict_val }).verdict.P2_fusion_recall.QPSK.toFixed(2)} / ${(e10.confirmation ?? { verdict: e10.verdict_val }).verdict.P2_fusion_recall.QAM16.toFixed(2)}`}
                tone={(e10.confirmation ?? { verdict: e10.verdict_val }).verdict.P2 ? "good" : "warn"} sub={`recall; target 0.80 · ${e10.confirmation ? "confirmation" : "validation"}`} />
              <Stat label="P3 · best offset-invariant ResNet" value={pct((e10.confirmation ?? { verdict: e10.verdict_val }).verdict.P3_best_iq)}
                tone={(e10.confirmation ?? { verdict: e10.verdict_val }).verdict.P3 ? "good" : "warn"} sub={`plain ResNet ${pct(e10.confirmation ? e10.confirmation.arms.iq_resnet.accuracy : e10.accuracy.iq_resnet.mean)}`} />
              {e10.confirmation
                ? <Stat label="P1 · confirmation corpus" value={pts(e10.confirmation.P1.delta)} tone={e10.confirmation.P1.significant ? (e10.confirmation.P1.delta > 0 ? "good" : "bad") : "warn"}
                    sub={`95% CI ${pts(e10.confirmation.P1.ci95[0])} to ${pts(e10.confirmation.P1.ci95[1])}`} />
                : <Stat label="P1 · confirmation corpus" value="not scored" sub="run once with --confirm" />}
            </div>
            <div className="grid g2">
              <div>
                <h3>
                  Accuracy ({e10.confirmation ? "confirmation corpus, averaged over five seeds' models" : `validation, mean of ${e10.seeds.length} re-splits`})
                </h3>
                <BarChart fmt={(v) => pct(v)}
                  data={Object.keys(e10.arms).map((a) => ({
                    label: e10.arms[a],
                    value: e10.confirmation ? e10.confirmation.arms[a].accuracy : e10.accuracy[a].mean,
                    color: modelColor(a),
                  }))} />
              </div>
              <div>
                <h3>Learning curve (validation)</h3>
                <LineChart height={220} xLabel="share of training recordings" yLabel="accuracy" xFmt={(v) => `${Math.round(v * 100)}%`}
                  series={[
                    { name: "SVM, 13 features", color: modelColor("svm_13"), dashed: true, dots: true, marker: "square", points: e10.learning_curve.svm_13.map((p: any) => [p.fraction, p.mean]) },
                    { name: "Spectrogram CNN", color: modelColor("spectrogram_cnn"), dots: true, points: e10.learning_curve.spectrogram_cnn.map((p: any) => [p.fraction, p.mean]) },
                    { name: "Fusion", color: modelColor("fusion"), dots: true, points: e10.learning_curve.fusion.map((p: any) => [p.fraction, p.mean]) },
                  ]} />
              </div>
            </div>
            {e10.validation_diagnostics && (
              <>
                <div className="grid g2">
                  {(["svm_13", "iq_resnet_shift"] as const).map((a) => (
                    <div key={a}>
                      <h3>Confusion, {e10.arms[a]} (row %, validation, five re-splits pooled)</h3>
                      <Heatmap label={`EXP-010 confusion ${a}`} labels={e10.labels} matrix={e10.validation_diagnostics.confusion_matrix[a]} />
                    </div>
                  ))}
                </div>
                <h3>Accuracy by SNR (validation, five re-splits pooled)</h3>
                <LineChart height={300} xLabel="SNR bin centre (dB)" yLabel="accuracy" yMin={0.6} yMax={1}
                  series={Object.keys(e10.arms).map((a) => ({
                    name: e10.arms[a], color: modelColor(a), dots: true, dashed: a.startsWith("svm"),
                    marker: a.startsWith("svm") ? "square" as const : a.startsWith("iq") ? "diamond" as const : undefined,
                    points: e10.validation_diagnostics.accuracy_by_snr[a].map((r: any) => [(r.lo + r.hi) / 2, r.accuracy]),
                  }))} />
              </>
            )}
            <p className="callout">
              Over five seeds and a corpus never used to train or select these models, EXP-007's spectrogram gain reverses: the CNN is 6.5 points below the SVM, with an
              interval clear of zero, and its checkpoints swing from 75 % to 87 %. Joining the cumulants adds 5.5 points but leaves QPSK and
              16-QAM confused. The surprise is raw I/Q: train the ResNet with random carrier-offset shifts and it reaches 94.6 %, best in the
              lab and the only model above 0.85 recall on both QPSK and 16-QAM. Building the receiver's nuisances into training beats
              hand-correcting them.
            </p>
          </Card>
        )}
      </div>
    </>
  );
}

const SCATTER_VIEWS = [
  { key: "modulation", label: "modulation", colors: modulationColor },
  { key: "snr_bin", label: "SNR bin", colors: (_: string, i: number) => ramp[Math.min(i, ramp.length - 1)] },
  { key: "interference", label: "interference", colors: (c: string) => (c === "clean" ? neutral : series.orange) },
  { key: "kmeans", label: "k-means cluster", colors: undefined },
] as const;

function ClusterScatter({ fig }: { fig: Record<string, any> }) {
  const [key, setKey] = useState<(typeof SCATTER_VIEWS)[number]["key"]>("snr_bin");
  const view = SCATTER_VIEWS.find((v) => v.key === key)!;
  return (
    <div className="stack">
      <h3 id="scatter-h">2-D PCA of validation windows, coloured by</h3>
      <div className="segments" role="group" aria-labelledby="scatter-h">
        {SCATTER_VIEWS.map((v) => (
          <button key={v.key} type="button" aria-pressed={key === v.key} onClick={() => setKey(v.key)}>{v.label}</button>
        ))}
      </div>
      <ScatterChart x={fig.x} y={fig.y} category={fig[key]} colors={view.colors} height={280} label={`Validation windows on two principal components, coloured by ${view.label}`} />
    </div>
  );
}
