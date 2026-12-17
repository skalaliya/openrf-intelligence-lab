import { useEffect, useState } from "react";
import { Panel, StatusPill } from "../components/ui";
import type { EngineKind } from "../lib/backend";

interface SourceInfo { id: string; kind: string; description: string; provenance: string; validation: string; available: boolean; notes: string }

const STATIC_SOURCES: SourceInfo[] = [
  { id: "sim", kind: "simulated", description: "Software-simulated receiver (signal + channel + ADC model)", provenance: "SIMULATED", validation: "SOFTWARE_TESTED", available: true, notes: "" },
  { id: "file:<recording>", kind: "sigmf-file", description: "SigMF recording playback; provenance from file metadata", provenance: "per file", validation: "SOFTWARE_TESTED", available: true, notes: "Available when running the Python backend" },
  { id: "soapy:default", kind: "soapysdr", description: "Physical SDR via SoapySDR (RTL-SDR, Airspy, HackRF RX, …)", provenance: "LIVE", validation: "UNVALIDATED", available: false, notes: "Receive-only adapter written, not yet bench-tested" },
];

const BLOCKS = [
  { x: 10, n: "Antenna", s: "discone / LPDA", d: "Wideband receive antenna; SMA/N-type feed" },
  { x: 120, n: "Protection", s: "limiter · ESD · DC block", d: "Survives nearby transmitters and static" },
  { x: 230, n: "Band filter", s: "SAW / cavity", d: "Rejects strong out-of-band signals (e.g. cellular)" },
  { x: 340, n: "LNA", s: "NF ≈ 1 dB", d: "Sets system noise figure (Friis)" },
  { x: 450, n: "Mixer + LO", s: "PLL synthesiser", d: "Quadrature down-conversion to I/Q" },
  { x: 560, n: "Baseband", s: "anti-alias LPF + VGA", d: "Gain control keeps the ADC within range" },
  { x: 670, n: "ADC ×2", s: "12-bit, ≥10 MS/s", d: "Shared low-jitter clock reference" },
  { x: 780, n: "FPGA / MCU", s: "decimate · packetise", d: "Only if the data rate requires it" },
  { x: 890, n: "USB / Ethernet", s: "→ Linux host", d: "SoapySDR driver → OpenRF HAL" },
];

export default function MonitoringPage({ engine }: { engine: EngineKind }) {
  const [sources, setSources] = useState<SourceInfo[]>(STATIC_SOURCES);
  useEffect(() => {
    if (engine !== "python") return;
    fetch("/api/sources")
      .then((r) => r.json())
      .then((s: SourceInfo[]) => {
        const files = s.filter((x) => x.kind === "sigmf-file");
        const rest = s.filter((x) => x.kind !== "sigmf-file");
        const more = files.length > 3 ? [{ ...files[0], id: `… +${files.length - 3} more recordings`, description: "", notes: "" }] : [];
        setSources([rest[0], ...files.slice(0, 3), ...more, ...rest.slice(1)].filter(Boolean));
      })
      .catch(() => undefined);
  }, [engine]);
  return (
    <>
      <header className="page-h">
        <div>
          <span className="eyebrow">Engineer · Passive RF observation</span>
          <h1>Independent RF monitoring station</h1>
          <p>
            A field station that observes the RF environment with its own antenna and receiver. It never joins, decodes
            or interferes with anyone else's link. It measures occupancy, power, bandwidth and anomalies, and nothing more.
          </p>
        </div>
      </header>

      <Panel title="Receive-only architecture" subtitle="Designed, not built. Each block maps to a hardware milestone on the roadmap.">
        <svg viewBox="0 0 1000 150" className="chart svgdiag">
          {BLOCKS.map((b, i) => (
            <g key={b.n}>
              <rect x={b.x} y={20} width={100} height={70} rx={9} fill="#0b1322" stroke={i < 6 ? "#f472b6" : "#22d3ee"} strokeOpacity={0.6} />
              <text x={b.x + 50} y={45} textAnchor="middle" style={{ fill: "#e2e8f0", fontSize: 12, fontWeight: 600 }}>{b.n}</text>
              <text x={b.x + 50} y={62} textAnchor="middle" style={{ fill: "#8a9ab5", fontSize: 9.5 }}>{b.s}</text>
              {i < BLOCKS.length - 1 && <path d={`M${b.x + 100} 55 H${b.x + 110}`} stroke="#5d6b85" />}
              <foreignObject x={b.x} y={96} width={102} height={54}>
                <div style={{ fontSize: 9.5, color: "#5d6b85", lineHeight: 1.25 }}>{b.d}</div>
              </foreignObject>
            </g>
          ))}
        </svg>
      </Panel>

      <div className="grid g2" style={{ marginTop: 14 }}>
        <Panel title="Why receiver-only first" subtitle="An engineering decision, recorded as ADR-0004">
          <ul className="clean">
            <li><b>Passive observation needs no transmitter.</b> Measuring spectrum occupancy, power and bandwidth only requires capturing energy that is already present.</li>
            <li><b>Legal simplicity.</b> In Australia, receiving is generally not licensed, but transmitting is regulated by the ACMA (class licences such as the LIPD Class Licence, or apparatus licences). A TX path would bring compliance obligations I don't need for this research.</li>
            <li><b>Engineering risk.</b> TX adds PA linearity, harmonics, spurious emissions and antenna isolation problems. It is a separate capability with its own test plan.</li>
            <li><b>Safety posture.</b> The software has no transmit path at all, so the platform cannot be repurposed for jamming or spoofing by changing a flag.</li>
          </ul>
        </Panel>
        <Panel title="Hardware abstraction layer: registered sources" subtitle={engine === "python" ? "Live from /api/sources" : "Static listing (Python backend not running)"}>
          <table className="t">
            <thead><tr><th>Source</th><th>Provenance</th><th>Adapter status</th><th>Available</th></tr></thead>
            <tbody>
              {sources.map((s) => (
                <tr key={s.id}>
                  <td><span className="mono">{s.id}</span><br /><span style={{ color: "var(--dim)", fontSize: 12 }}>{s.description}</span>{s.notes && <><br /><span style={{ color: "var(--dim)", fontSize: 11.5 }}>{s.notes}</span></>}</td>
                  <td><span className="mono" style={{ fontSize: 11 }}>{s.provenance}</span></td>
                  <td><StatusPill status={s.validation} /></td>
                  <td className="mono">{s.available ? "yes" : "no"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="sub" style={{ color: "var(--muted)" }}>
            Every receiver sits behind one <code>SampleSource</code> interface (<code>read(n) → complex samples</code>), so
            DSP, the pipeline and this UI don't change when hardware arrives. Provenance (what the data is) and validation
            status (how much I trust the adapter) are separate fields.
          </p>
        </Panel>
      </div>
    </>
  );
}
