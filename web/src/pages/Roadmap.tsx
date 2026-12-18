import { Panel, StatusPill } from "../components/ui";

const HW = [
  { stage: "H0", name: "Commercial RX-only SDR via SoapySDR", status: "UNVALIDATED", what: "Adapter code exists; first bench test with an RTL-SDR v4 against a calibrated signal source. Validates the HAL and pipeline on real captures (RECORDED / LIVE provenance)." },
  { stage: "H1", name: "Educational circuits in KiCad", status: "PLANNED", what: "LC band-pass filter, attenuator pad and a 50 Ω microstrip test coupon, measured with a VNA that reaches 2.4 GHz (LiteVNA 64), because the coupon sets the H2 trace width. Teaches impedance control, footprints, Gerbers and BOMs on low-risk boards." },
  { stage: "H2", name: "LNA + filter front-end board", status: "DESIGNED", what: "SMA in → ESD/limiter → SAW filter → MMIC LNA (≈ 1 dB NF) → SMA out. 4-layer, grounded coplanar waveguide, via fencing. Plugs in front of a receive-only SDR that tunes 2.4 GHz (RigExpert Fobos SDR); the H0 RTL-SDR stops at about 1.7 GHz. Design notes: docs/hardware/02-front-end.md" },
  { stage: "H3", name: "Quadrature down-converter + dual ADC", status: "DESIGNED", what: "Integrated I/Q demodulator, fractional-N PLL LO, baseband anti-alias filters, dual 12-bit ADC with a shared low-jitter clock. The clock-jitter SNR limit is calculated in docs/hardware/03-adc-iq.md." },
  { stage: "H4", name: "FPGA / SoC capture interface", status: "PLANNED", what: "Only if the data rate requires it (> USB 2.0 practical throughput). An iCE40/ECP5 or Zynq evaluation board does decimation and packetising, then USB 3 or Ethernet to Linux." },
  { stage: "H5", name: "Field monitoring station", status: "NOT_STARTED", what: "Weatherproof enclosure, GNSS-disciplined clock, power budget, remote Linux host. Lawful passive measurements only; recordings are reviewed before any publication." },
];

const RELEASES = [
  { v: "v0.1", title: "Software vertical slice", status: "IMPLEMENTED", items: ["Simulation core validated against theory", "DSP library + estimators", "SigMF pipeline → Parquet", "EXP-001…005 with grouped splits", "FastAPI + WebSocket + React lab", "Browser engine with parity tests"] },
  { v: "v0.2", title: "Evidence", status: "IMPLEMENTED", items: ["EXP-007 deep learning vs engineered features (done)", "Confirmation corpus + test-use ledger (done)", "EXP-008 feature ablation, PCA, gain-shift test (done)", "EXP-009 unsupervised structure, k-means / GMM (done)", "EXP-010 fusion, offset invariance, five seeds (done)", "Data-quality contract + fault-injection tests (done)", "End-to-end CI: corpus → pipeline → experiments → browser (done)", "Dated hardware bill of materials (AUD) (done)", "Research page diagnostics, model card, CITATION.cff (done)"] },
  { v: "v0.3", title: "First real captures", status: "PLANNED", items: ["Bench-validate SoapySDR adapter (H0)", "RECORDED-provenance SigMF corpus", "Sim-to-real gap experiment (EXP-006)", "Recording review / privacy checklist"] },
  { v: "v0.4", title: "Advanced DSP", status: "PLANNED", items: ["Timing recovery (Gardner) + Costas loop", "Open-set detection of unknown emitters", "SNR trend forecasting on recorded data"] },
  { v: "v0.5", title: "Custom RF hardware", status: "PLANNED", items: ["H1 boards fabricated + measured", "H2 LNA board fabricated, S-parameters measured", "Noise-figure measurement method documented"] },
  { v: "v1.0", title: "Monitoring station", status: "PLANNED", items: ["H3/H4 receiver", "Field deployment (H5)", "Published datasets with licences and provenance"] },
];

export default function RoadmapPage() {
  return (
    <>
      <header className="page-h">
        <div>
          <span className="eyebrow">Research · Hardware</span>
          <h1>Hardware programme & roadmap</h1>
          <p>
            I don't want this project to depend on buying an SDR. The hardware is developed in stages, from simple
            measurable circuits up to a custom quadrature receiver. Status words have strict meanings:{" "}
            <b>designed</b> (on paper or in KiCad), <b>simulated</b>, <b>manufactured</b>, and <b>validated</b> (measured
            on a bench, with evidence in the repo). No board has been manufactured yet.
          </p>
        </div>
      </header>

      <Panel title="Hardware stages" subtitle="Every stage ends with a measurement, not just a design">
        <table className="t">
          <thead><tr><th>Stage</th><th>Deliverable</th><th>Status</th><th>Scope</th></tr></thead>
          <tbody>
            {HW.map((h) => (
              <tr key={h.stage}><td className="mono">{h.stage}</td><td><b>{h.name}</b></td><td><StatusPill status={h.status} /></td><td style={{ color: "var(--muted)" }}>{h.what}</td></tr>
            ))}
          </tbody>
        </table>
      </Panel>

      <div className="grid g2" style={{ marginTop: 14 }}>
        <Panel title="Direct sampling vs down-conversion" subtitle="Summary of docs/hardware/01-architecture-tradeoffs.md">
          <table className="t">
            <thead><tr><th /><th>Direct RF sampling</th><th>Superheterodyne / zero-IF</th></tr></thead>
            <tbody>
              <tr><td>ADC rate</td><td>≥ 2× highest RF (or band-pass in a higher Nyquist zone)</td><td>≥ channel bandwidth (complex)</td></tr>
              <tr><td>Analogue complexity</td><td>Low: filter + LNA</td><td>Mixer, LO/PLL, I/Q matching</td></tr>
              <tr><td>Problems</td><td>Clock jitter (SNR ≤ −20·log10(2π f σ)), cost, power, data rate</td><td>DC offset, I/Q imbalance, LO leakage, images</td></tr>
              <tr><td>Good for</td><td>HF, wideband surveillance with RFSoC-class parts</td><td>VHF–6 GHz on a hobby budget (my choice for H3)</td></tr>
            </tbody>
          </table>
        </Panel>
        <Panel title="Responsible engineering boundaries">
          <ul className="clean">
            <li>Receive-only. There is no transmit code path, and none is planned without a compliant, authorised lab setup.</li>
            <li>No jamming, spoofing, interception of private communications, decryption, or control of third-party drones.</li>
            <li>Drone-link models are generic and teach the physics. They don't imitate any vendor protocol.</li>
            <li>Before any future TX experiment: check ACMA class-licence conditions (e.g. the LIPD Class Licence) or use a shielded or conducted test setup.</li>
            <li>Field recordings are reviewed before publication; content-bearing captures are never published.</li>
          </ul>
        </Panel>
      </div>

      <Panel title="Release roadmap" subtitle="Reflects actual progress; nothing is marked done because documentation exists" className="">
        <div className="grid g3" style={{ marginTop: 4 }}>
          {RELEASES.map((r) => (
            <div key={r.v} className="stat" style={{ gap: 6 }}>
              <span className="row" style={{ justifyContent: "space-between" }}><b className="mono">{r.v}</b><StatusPill status={r.status} /></span>
              <b>{r.title}</b>
              <ul className="clean" style={{ margin: 0 }}>{r.items.map((i) => <li key={i}>{i}</li>)}</ul>
            </div>
          ))}
        </div>
      </Panel>
    </>
  );
}
