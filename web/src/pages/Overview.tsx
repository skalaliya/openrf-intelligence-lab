import { useState } from "react";
import { Panel, Slider, StatusPill } from "../components/ui";
import { C } from "../engine/link";
import { formatHz } from "../engine/math";

type Domain = "em" | "analog" | "digital" | "data";
interface Stage { id: string; name: string; domain: Domain; short: string; body: string; eq?: string; where: string }

const STAGES: Stage[] = [
  { id: "em", name: "EM wave", domain: "em", short: "Field in free space",
    body: "Radio is electromagnetic radiation: coupled electric and magnetic fields oscillating at frequency f and travelling at c. Information rides on the wave's amplitude, phase or frequency. Its power spreads over a growing sphere, so received power falls with distance squared in free space.",
    eq: "λ = c / f      FSPL = 20·log10(4π d f / c)", where: "Link simulator · propagation model" },
  { id: "ant", name: "Antenna", domain: "analog", short: "Field ↔ voltage",
    body: "An antenna turns a propagating field into a voltage at its terminals, and the reverse when transmitting. Gain (dBi), polarisation and impedance match (50 Ω) decide how much of the passing energy it captures. Crossed linear polarisations can cost more than 20 dB.",
    eq: "P_loss,pol = −10·log10(cos²θ)", where: "Link simulator · antenna orientation" },
  { id: "fe", name: "Filter + LNA", domain: "analog", short: "Select band, add gain",
    body: "A band-select filter rejects strong out-of-band signals before they can overload anything. The low-noise amplifier then sets the system noise figure. By the Friis cascade formula, the first stage dominates the noise of the whole receiver.",
    eq: "F = F1 + (F2−1)/G1 + (F3−1)/(G1·G2) + …", where: "Monitoring station · front-end design" },
  { id: "mix", name: "Mixer + LO", domain: "analog", short: "Shift to baseband",
    body: "Multiplying by a local oscillator shifts the wanted band down in frequency. A quadrature (I/Q) mixer uses two LOs 90° apart. That yields a complex baseband signal, so positive and negative frequencies stay distinct and the image problem of a real mixer disappears.",
    eq: "x(t)·e^(−j2πf_LO t)  →  I(t) + jQ(t)", where: "ADC & I/Q lab · I/Q imbalance" },
  { id: "adc", name: "ADC", domain: "digital", short: "Volts → integers",
    body: "The ADC samples I and Q at rate fs and quantises each sample to N bits. Sampling preserves everything below fs/2 (Nyquist); anything above folds back as an alias. Each extra bit buys about 6 dB of dynamic range.",
    eq: "SQNR ≈ 6.02·N + 1.76 dB", where: "ADC & I/Q lab" },
  { id: "iq", name: "I/Q samples", domain: "digital", short: "x[n] = I[n] + jQ[n]",
    body: "The receiver's output is a stream of complex numbers. I store it as interleaved little-endian float32 pairs (cf32_le) in SigMF: 8 bytes per sample and memory-mappable. A JSON sidecar records the sample rate, centre frequency, hardware and provenance.",
    eq: "1 s @ 2 MS/s cf32 = 16 MB", where: "Data pipeline · SigMF" },
  { id: "dsp", name: "DSP", domain: "digital", short: "FFT, filters, sync",
    body: "Spectral analysis (windowed FFT, Welch PSD, spectrograms), filtering and resampling, measurement (power, SNR, bandwidth, frequency), then demodulation: matched filtering, carrier-offset estimation and phase recovery.",
    eq: "X[k] = Σ x[n]·e^(−j2πkn/N)", where: "Spectrum analyser · Python openrf.dsp" },
  { id: "feat", name: "Features", domain: "data", short: "Windows → table",
    body: "The pipeline cuts recordings into windows and computes features with a physical meaning: higher-order statistics, envelope spread, spectral flatness, occupied bandwidth and SNR estimates. They are stored as Parquet next to their labels and lineage.",
    eq: "|C42| / C21² : BPSK 2 · QPSK 1 · 16QAM 0.68", where: "Data pipeline · Parquet" },
  { id: "ml", name: "ML", domain: "data", short: "Hypothesis-driven",
    body: "Every experiment states its hypothesis and compares against a simple baseline. Splits are made by recording, never by overlapping window; EXP-002 shows how badly a window split leaks.",
    eq: "split by recording_id, never by window", where: "ML research" },
];

const BANDS = [
  { name: "LF/MF/HF", lo: 30e3, hi: 30e6, c: "#64748b" },
  { name: "VHF", lo: 30e6, hi: 300e6, c: "#60a5fa" },
  { name: "UHF", lo: 300e6, hi: 3e9, c: "#22d3ee" },
  { name: "SHF", lo: 3e9, hi: 30e9, c: "#a78bfa" },
  { name: "EHF (mmWave)", lo: 30e9, hi: 300e9, c: "#f472b6" },
];
const MARKS = [
  { f: 433.92e6, l: "433 MHz ISM" }, { f: 915e6, l: "915–928 MHz (AU LIPD)" }, { f: 1575.42e6, l: "GPS L1" },
  { f: 2.44e9, l: "2.4 GHz ISM" }, { f: 5.8e9, l: "5.8 GHz" },
];

export default function OverviewPage() {
  const [sel, setSel] = useState("adc");
  const [logF, setLogF] = useState(Math.log10(2.44e9));
  const f = Math.pow(10, logF);
  const st = STAGES.find((s) => s.id === sel)!;
  const lam = C / f;
  const pos = (x: number) => ((Math.log10(x) - 4.5) / (11.5 - 4.5)) * 100;
  return (
    <>
      <header className="page-h">
        <div>
          <span className="eyebrow">OpenRF Intelligence Lab</span>
          <h1>From electromagnetic wave to machine-learning feature</h1>
          <p>
            One connected path from field physics, through RF electronics and the ADC, to DSP, data engineering and ML.
            Every stage is implemented in software and tested against theory. Data is simulated, and every display
            labels its provenance.
          </p>
        </div>
      </header>

      <Panel title="The receive signal path" subtitle="Click any stage. Colours mark where the signal lives physically.">
        <div className="legend" style={{ marginBottom: 10 }}>
          <span><i style={{ background: "var(--amber)" }} />electromagnetic</span>
          <span><i style={{ background: "var(--pink)" }} />analogue electronics</span>
          <span><i style={{ background: "var(--cyan)" }} />digital samples</span>
          <span><i style={{ background: "var(--violet)" }} />data / ML</span>
        </div>
        <div className="chain">
          {STAGES.map((s, i) => (
            <div key={s.id} style={{ display: "contents" }}>
              {i > 0 && <span className="chain-arrow">→</span>}
              <button className={`chain-node dom-${s.domain} ${s.id === sel ? "on" : ""}`} onClick={() => setSel(s.id)}>
                <span className="k">{String(i + 1).padStart(2, "0")} · {s.domain.toUpperCase()}</span>
                <span className="n">{s.name}</span>
                <span className="d">{s.short}</span>
              </button>
            </div>
          ))}
        </div>
        <div className="grid g2" style={{ marginTop: 8 }}>
          <div>
            <h3 style={{ marginBottom: 6 }}>{st.name}</h3>
            <p style={{ marginTop: 0 }}>{st.body}</p>
          </div>
          <div>
            {st.eq && <div className="eq">{st.eq}</div>}
            <p className="sub" style={{ color: "var(--muted)" }}>Explore it in: <b style={{ color: "var(--text)" }}>{st.where}</b></p>
          </div>
        </div>
      </Panel>

      <div className="grid g2" style={{ marginTop: 14 }}>
        <Panel title="Frequency ↔ wavelength" subtitle="λ = c / f. Antenna size scales with λ, which is why 2.4 GHz antennas are centimetres long.">
          <Slider label="Frequency" value={logF} min={5} max={11} step={0.001} onChange={setLogF} format={() => formatHz(f)} />
          <div className="stats" style={{ marginTop: 12 }}>
            <div className="stat"><span className="stat-l">wavelength λ</span><span className="stat-v">{lam >= 1 ? lam.toFixed(2) : (lam * 100).toFixed(2)}<small>{lam >= 1 ? "m" : "cm"}</small></span></div>
            <div className="stat"><span className="stat-l">λ/4 monopole</span><span className="stat-v">{(lam / 4 * 100).toFixed(1)}<small>cm</small></span></div>
            <div className="stat"><span className="stat-l">period</span><span className="stat-v">{(1e9 / f).toPrecision(3)}<small>ns</small></span></div>
          </div>
          <svg viewBox="0 0 600 116" className="chart svgdiag" style={{ marginTop: 14 }}>
            {BANDS.map((b) => (
              <g key={b.name}>
                <rect x={pos(b.lo) * 6} y={30} width={(pos(b.hi) - pos(b.lo)) * 6} height={18} fill={b.c} opacity={0.25} />
                <text x={(pos(b.lo) + pos(b.hi)) * 3} y={43} textAnchor="middle" style={{ fill: "#cbd5e1", fontSize: 10 }}>{b.name}</text>
              </g>
            ))}
            {MARKS.map((m, i) => (
              <g key={m.l}>
                <polyline points={`${pos(m.f) * 6},48 ${pos(m.f) * 6},${60 + (MARKS.length - 1 - i) * 12} 478,${60 + (MARKS.length - 1 - i) * 12}`} fill="none" stroke="#475569" />
                <text x={482} y={63 + (MARKS.length - 1 - i) * 12} style={{ fontSize: 9 }}>{m.l}</text>
              </g>
            ))}
            <line x1={pos(f) * 6} x2={pos(f) * 6} y1={12} y2={50} stroke="#fbbf24" strokeWidth={2} />
            <text x={pos(f) * 6} y={10} textAnchor="middle" style={{ fill: "#fbbf24", fontSize: 10 }}>{formatHz(f)}</text>
          </svg>
        </Panel>

        <Panel title="What is real in this release" subtitle="I keep simulated, software-tested and physically validated work strictly apart.">
          <table className="t">
            <thead><tr><th>Capability</th><th>Status</th></tr></thead>
            <tbody>
              <tr><td>Signal, channel, ADC and link simulation</td><td><StatusPill status="SOFTWARE_TESTED" /></td></tr>
              <tr><td>DSP library (FFT/PSD/filters/estimators/demod)</td><td><StatusPill status="SOFTWARE_TESTED" /></td></tr>
              <tr><td>SigMF data pipeline → Parquet</td><td><StatusPill status="SOFTWARE_TESTED" /></td></tr>
              <tr><td>ML experiments EXP-001…005, EXP-007 and EXP-008 (on simulated data)</td><td><StatusPill status="IMPLEMENTED" /></td></tr>
              <tr><td>SoapySDR receive adapter</td><td><StatusPill status="UNVALIDATED" /></td></tr>
              <tr><td>Custom RF front-end / ADC board</td><td><StatusPill status="DESIGNED" /></td></tr>
              <tr><td>Field measurements with real antennas</td><td><StatusPill status="NOT_STARTED" /></td></tr>
              <tr><td>Any transmit capability</td><td><StatusPill status="NOT_STARTED" /></td></tr>
            </tbody>
          </table>
        </Panel>
      </div>
    </>
  );
}
