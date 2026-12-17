import { useEffect, useMemo, useRef, useState } from "react";
import { LineChart } from "../components/charts";
import { fmt, Panel, ProvenanceBadge, Slider, Stat } from "../components/ui";
import { fft, formatHz } from "../engine/math";

const alias = (f: number, fs: number) => {
  const r = ((f % fs) + fs) % fs;
  return r > fs / 2 ? fs - r : r;
};

function SamplingView({ fin, fs }: { fin: number; fs: number }) {
  const W = 600;
  const H = 200;
  const T = 0.01; // 10 ms window
  const fa = alias(fin, fs);
  const X = (t: number) => 20 + (t / T) * (W - 40);
  const Y = (v: number) => H / 2 - v * (H / 2 - 16);
  const cont = Array.from({ length: 1200 }, (_, i) => (i / 1199) * T);
  const samples = Array.from({ length: Math.floor(T * fs) + 1 }, (_, i) => i / fs);
  // phase-consistent alias: the sampled values of cos(2π fin t) equal cos(2π fa t) (± sign of phase)
  const sign = ((fin % fs) + fs) % fs > fs / 2 ? -1 : 1;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="chart">
      <line x1={20} x2={W - 20} y1={H / 2} y2={H / 2} className="grid" />
      <polyline fill="none" stroke="#22d3ee" strokeWidth={1.4} opacity={0.75} points={cont.map((t) => `${X(t)},${Y(Math.cos(2 * Math.PI * fin * t))}`).join(" ")} />
      {fa !== fin && (
        <polyline fill="none" stroke="#f87171" strokeWidth={2} strokeDasharray="6 4" points={cont.map((t) => `${X(t)},${Y(Math.cos(2 * Math.PI * fa * t * sign) )}`).join(" ")} />
      )}
      {samples.map((t, i) => (
        <g key={i}>
          <line x1={X(t)} x2={X(t)} y1={H / 2} y2={Y(Math.cos(2 * Math.PI * fin * t))} stroke="#fbbf24" opacity={0.4} />
          <circle cx={X(t)} cy={Y(Math.cos(2 * Math.PI * fin * t))} r={3.2} fill="#fbbf24" />
        </g>
      ))}
      <text x={24} y={14}>continuous input {formatHz(fin)} (cyan) · samples at fs = {formatHz(fs)} (amber){fa !== fin ? ` · what the ADC "sees": ${formatHz(fa)} (red)` : ""}</text>
      <text x={W - 60} y={H - 4}>10 ms</text>
    </svg>
  );
}

function quantStats(bits: number, amp: number) {
  const n = 4096;
  const L = Math.pow(2, bits);
  const lsb = 2 / L;
  let ps = 0;
  let pe = 0;
  let clip = 0;
  const wave: [number, number][] = [];
  const stair: [number, number][] = [];
  for (let i = 0; i < n; i++) {
    const x = amp * Math.sin(2 * Math.PI * 0.0123456 * i);
    let c = Math.round(x / lsb);
    if (c < -L / 2 || c > L / 2 - 1) clip++;
    c = Math.max(-L / 2, Math.min(L / 2 - 1, c));
    const q = c * lsb;
    ps += x * x;
    pe += (q - x) ** 2;
    if (i < 160) {
      wave.push([i, x]);
      stair.push([i, q]);
    }
  }
  return { sqnr: 10 * Math.log10(ps / Math.max(pe, 1e-30)), wave, stair, clip: clip / n };
}

function spectrumOf(re: Float64Array, im: Float64Array, fs: number): [number, number][] {
  const n = re.length;
  const w = Float64Array.from({ length: n }, (_, i) => 0.5 - 0.5 * Math.cos((2 * Math.PI * i) / n));
  const r = re.map((v, i) => v * w[i]);
  const q = im.map((v, i) => v * w[i]);
  fft(r, q);
  const out: [number, number][] = [];
  for (let k = 0; k < n; k++) {
    const j = (k + n / 2) % n;
    out.push([((k - n / 2) * fs) / n / 1e3, 20 * Math.log10(Math.max(Math.hypot(r[j], q[j]) / (n / 2), 1e-6))]);
  }
  return out;
}

function Phasor() {
  const ref = useRef<SVGSVGElement>(null);
  const [t, setT] = useState(0);
  useEffect(() => {
    let raf = 0;
    const loop = (ts: number) => {
      setT(ts / 1000);
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, []);
  const ph = 2 * Math.PI * 0.25 * t;
  const I = Math.cos(ph);
  const Q = Math.sin(ph);
  const cx = 110;
  const cy = 110;
  const r = 80;
  const hist = Array.from({ length: 120 }, (_, k) => ph - k * 0.05);
  return (
    <svg ref={ref} viewBox="0 0 560 220" className="chart">
      <circle cx={cx} cy={cy} r={r} fill="none" stroke="#26344f" />
      <line x1={cx - r - 10} x2={cx + r + 10} y1={cy} y2={cy} className="grid" />
      <line x1={cx} x2={cx} y1={cy - r - 10} y2={cy + r + 10} className="grid" />
      <line x1={cx} y1={cy} x2={cx + r * I} y2={cy - r * Q} stroke="#a78bfa" strokeWidth={3} />
      <line x1={cx + r * I} y1={cy - r * Q} x2={cx + r * I} y2={cy} stroke="#22d3ee" strokeDasharray="3 3" />
      <line x1={cx + r * I} y1={cy - r * Q} x2={cx} y2={cy - r * Q} stroke="#f472b6" strokeDasharray="3 3" />
      <circle cx={cx + r * I} cy={cy - r * Q} r={5} fill="#a78bfa" />
      <text x={cx + r + 12} y={cy + 4}>I</text>
      <text x={cx - 4} y={cy - r - 14}>Q</text>
      {/* I(t) and Q(t) traces */}
      <polyline fill="none" stroke="#22d3ee" strokeWidth={1.6} points={hist.map((p, k) => `${230 + k * 2.6},${70 - 40 * Math.cos(p)}`).join(" ")} />
      <polyline fill="none" stroke="#f472b6" strokeWidth={1.6} points={hist.map((p, k) => `${230 + k * 2.6},${170 - 40 * Math.sin(p)}`).join(" ")} />
      <text x={232} y={22}>I[n] = A·cos(φ[n])</text>
      <text x={232} y={124}>Q[n] = A·sin(φ[n])</text>
      <text x={20} y={214}>x[n] = I[n] + jQ[n] = A·e^(jφ[n]). Counter-clockwise rotation = positive frequency.</text>
    </svg>
  );
}

const FORMATS = [
  { name: "cu8 (RTL-SDR native)", bytes: 2, note: "8-bit I + 8-bit Q, offset binary" },
  { name: "ci16_le", bytes: 4, note: "12–16-bit ADCs, e.g. HackRF/USRP wire format" },
  { name: "cf32_le (OpenRF raw)", bytes: 8, note: "float32 I/Q; DSP-ready, memory-mappable" },
  { name: "cf64 / complex128", bytes: 16, note: "NumPy default in RAM; rarely worth storing" },
  { name: "CSV text \"0.0123,-0.4511\"", bytes: 20, note: "~2.5× cf32, lossy unless 9 digits, slow to parse" },
];

export default function AdcPage() {
  const [fin, setFin] = useState(700);
  const [fs, setFs] = useState(1000);
  const [bits, setBits] = useState(4);
  const [amp, setAmp] = useState(0.95);
  const [rate, setRate] = useState(2.4);
  const fa = alias(fin, fs);
  const zone = Math.floor(fin / (fs / 2)) + 1;
  const q = useMemo(() => quantStats(bits, amp), [bits, amp]);
  const theory = 6.02 * bits + 1.76;

  const spectra = useMemo(() => {
    const n = 1024;
    const fsx = 1000;
    const f1 = 150;
    const f2 = -260;
    const re = new Float64Array(n);
    const im = new Float64Array(n);
    const rr = new Float64Array(n);
    for (let i = 0; i < n; i++) {
      const t = i / fsx;
      re[i] = Math.cos(2 * Math.PI * f1 * t) + 0.5 * Math.cos(2 * Math.PI * f2 * t);
      im[i] = Math.sin(2 * Math.PI * f1 * t) + 0.5 * Math.sin(2 * Math.PI * f2 * t);
      rr[i] = re[i];
    }
    return { complex: spectrumOf(re, im, fsx), real: spectrumOf(rr, new Float64Array(n), fsx) };
  }, []);

  return (
    <>
      <header className="page-h">
        <div>
          <span className="eyebrow">Explore · Converters</span>
          <h1>ADC & I/Q engineering lab</h1>
          <p>
            An ADC does two things: it samples (discretises time) and quantises (discretises amplitude). Sampling limits
            the bandwidth you can see without ambiguity; quantisation limits the dynamic range. A quadrature receiver uses
            two ADCs to capture the complex signal x[n] = I[n] + jQ[n].
          </p>
        </div>
        <ProvenanceBadge kind="SIMULATED" detail="Synthetic waveforms computed in the browser" />
      </header>

      <div className="grid g2">
        <Panel title="1 · Sampling and aliasing" subtitle="Nyquist–Shannon: a real signal sampled at fs is unambiguous only below fs/2">
          <SamplingView fin={fin} fs={fs} />
          <div className="grid g2" style={{ marginTop: 10 }}>
            <Slider label="Input frequency" value={fin} min={20} max={3000} step={10} unit=" Hz" onChange={setFin} />
            <Slider label="Sample rate fs" value={fs} min={200} max={4000} step={10} unit=" S/s" onChange={setFs} />
          </div>
          <div className="stats" style={{ marginTop: 10 }}>
            <Stat label="Nyquist fs/2" value={`${fs / 2}`} unit="Hz" />
            <Stat label="Apparent (alias)" value={`${fa.toFixed(0)}`} unit="Hz" tone={fa !== fin ? "bad" : "good"} />
            <Stat label="Nyquist zone" value={`${zone}`} sub={zone > 1 ? "folded: needs an anti-alias filter, or deliberate band-pass sampling" : "baseband"} />
          </div>
          <p className="callout info" style={{ marginTop: 10 }}>
            This is why every receiver puts an <b>anti-aliasing filter</b> in front of the ADC. It also shows why a
            2.4 GHz carrier is not digitised directly by a cheap ADC. The front end first <b>down-converts</b> the band
            of interest to near 0 Hz, so a few MS/s cover the channel. Direct RF sampling exists, but it needs GS/s
            converters and careful planning of which Nyquist zone the signal sits in.
          </p>
        </Panel>

        <Panel title="2 · Quantisation and bit depth" subtitle="N bits → 2^N levels; each bit adds ≈ 6.02 dB of SQNR">
          <LineChart height={210} xLabel="sample index" yLabel="amplitude (FS)" yMin={-1.05} yMax={1.05}
            series={[
              { name: "analogue input", color: "#22d3ee", points: q.wave },
              { name: `${bits}-bit ADC output`, color: "#fbbf24", points: q.stair },
            ]} />
          <div className="grid g2" style={{ marginTop: 8 }}>
            <Slider label="Resolution" value={bits} min={1} max={14} step={1} unit=" bit" onChange={setBits} />
            <Slider label="Input amplitude" value={amp} min={0.05} max={1.6} step={0.01} unit=" FS" onChange={setAmp} />
          </div>
          <div className="stats" style={{ marginTop: 10 }}>
            <Stat label="Measured SQNR" value={fmt(q.sqnr)} unit="dB" tone={q.clip > 0 ? "bad" : undefined} />
            <Stat label="Theory (full-scale sine)" value={fmt(theory)} unit="dB" sub="6.02·N + 1.76" />
            <Stat label="Levels" value={`${Math.pow(2, bits)}`} />
            <Stat label="Clipped samples" value={`${(q.clip * 100).toFixed(1)}`} unit="%" tone={q.clip > 0 ? "bad" : "good"} />
          </div>
          <p className="sub" style={{ color: "var(--muted)", marginBottom: 0 }}>
            Lower the amplitude and SQNR drops 1 dB per dB of back-off. Raise it past full scale and clipping destroys the
            signal. Gain control (AGC) keeps the input in that window.
          </p>
        </Panel>

        <Panel title="3 · Real vs complex (I/Q) sampling" subtitle="Input: tones at +150 Hz and −260 Hz (half amplitude), fs = 1 kS/s">
          <div className="grid g2">
            <LineChart height={200} xLabel="frequency (kHz)" yLabel="dB" yMin={-80} yMax={5}
              series={[{ name: "real-only sampling", color: "#f87171", points: spectra.real }]} />
            <LineChart height={200} xLabel="frequency (kHz)" yLabel="dB" yMin={-80} yMax={5}
              series={[{ name: "complex I/Q sampling", color: "#22d3ee", points: spectra.complex }]} />
          </div>
          <p style={{ marginBottom: 0 }}>
            A real signal's spectrum is always mirror-symmetric, so +150 Hz and −150 Hz cannot be told apart and the
            −260 Hz tone shows up at ±260 Hz too. Complex sampling keeps the sign of frequency. One I/Q pair per instant
            therefore covers a full fs of bandwidth (−fs/2…+fs/2), which is why SDRs deliver I/Q.
          </p>
        </Panel>

        <Panel title="4 · The I/Q phasor" subtitle="A complex sample is a point on the plane: magnitude = amplitude, angle = phase">
          <Phasor />
        </Panel>

        <Panel title="5 · Storing I/Q: why binary, not CSV" className="span2" subtitle="Data volume is the first thing an SDR data pipeline has to handle">
          <Slider label="Sample rate" value={rate} min={0.25} max={61.44} step={0.01} unit=" MS/s" onChange={setRate} />
          <table className="t" style={{ marginTop: 10 }}>
            <thead><tr><th>Format</th><th style={{ textAlign: "right" }}>bytes/sample</th><th style={{ textAlign: "right" }}>MB/s</th><th style={{ textAlign: "right" }}>GB/hour</th><th>Notes</th></tr></thead>
            <tbody>
              {FORMATS.map((f) => (
                <tr key={f.name}>
                  <td className="mono">{f.name}</td>
                  <td className="n">{f.bytes}</td>
                  <td className="n">{(rate * f.bytes).toFixed(1)}</td>
                  <td className="n">{((rate * f.bytes * 3600) / 1000).toFixed(1)}</td>
                  <td style={{ color: "var(--muted)" }}>{f.note}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p style={{ marginBottom: 0 }}>
            OpenRF stores raw captures as <code>cf32_le</code> in <b>SigMF</b> (<code>.sigmf-data</code> plus a JSON{" "}
            <code>.sigmf-meta</code> with sample rate, centre frequency, hardware, licence and provenance). Extracted
            features, which are small, tabular and typed, go to <b>Parquet</b>. CSV is kept only for human-readable
            samples. HDF5 would suit many arrays with shared metadata in one file, but SigMF is the interoperable choice
            for I/Q.
          </p>
        </Panel>
      </div>
    </>
  );
}
