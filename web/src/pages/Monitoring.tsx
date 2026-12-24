import { useEffect, useState } from "react";
import { PageHeader, Panel, StatusPill, Table } from "../components/ui";
import { domain } from "../theme/palette";
import type { EngineKind } from "../lib/backend";

interface SourceInfo { id: string; kind: string; description: string; provenance: string; validation: string; available: boolean; notes: string }

const STATIC_SOURCES: SourceInfo[] = [
  { id: "sim", kind: "simulated", description: "Software-simulated receiver (signal + channel + ADC model)", provenance: "SIMULATED", validation: "SOFTWARE_TESTED", available: true, notes: "" },
  { id: "file:<recording>", kind: "sigmf-file", description: "SigMF recording playback; provenance from file metadata", provenance: "per file", validation: "SOFTWARE_TESTED", available: true, notes: "Available when running the Python backend" },
  { id: "soapy:default", kind: "soapysdr", description: "Physical SDR via SoapySDR (RTL-SDR, Airspy, HackRF RX, …)", provenance: "LIVE", validation: "UNVALIDATED", available: false, notes: "Receive-only adapter written, not yet bench-tested" },
];

const BLOCKS = [
  { domain: "analog", n: "Antenna", s: "discone / LPDA", d: "Wideband receive antenna; SMA/N-type feed" },
  { domain: "analog", n: "Protection", s: "limiter · ESD · DC block", d: "Survives nearby transmitters and static" },
  { domain: "analog", n: "Band filter", s: "SAW / cavity", d: "Rejects strong out-of-band signals (e.g. cellular)" },
  { domain: "analog", n: "LNA", s: "NF ≈ 1 dB", d: "Sets system noise figure (Friis)" },
  { domain: "analog", n: "Mixer + LO", s: "PLL synthesiser", d: "Quadrature down-conversion to I/Q" },
  { domain: "analog", n: "Baseband", s: "anti-alias LPF + VGA", d: "Gain control keeps the ADC within range" },
  { domain: "digital", n: "ADC ×2", s: "12-bit, ≥10 MS/s", d: "Shared low-jitter clock reference" },
  { domain: "digital", n: "FPGA / MCU", s: "decimate · packetise", d: "Only if the data rate requires it" },
  { domain: "digital", n: "USB / Ethernet", s: "→ Linux host", d: "SoapySDR driver → OpenRF HAL" },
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
      <PageHeader eyebrow="Engineer · Passive RF observation" title="Independent RF monitoring station">
          A field station that observes the RF environment with its own antenna and receiver. It never joins, decodes
          or interferes with anyone else's link. It measures occupancy, power, bandwidth and anomalies, and nothing more.
      </PageHeader>

      <Panel title="Receive-only architecture" subtitle="Designed, not built. Each block maps to a hardware milestone on the roadmap."
        right={<div className="legend"><span><i style={{ background: domain.analog }} />analogue</span><span><i style={{ background: domain.digital }} />digital</span></div>}>
        <ol className="flow">
          {BLOCKS.map((b) => (
            <li key={b.n} className={`dom-${b.domain}`}>
              <b>{b.n}</b>
              <span>{b.s}</span>
              <p>{b.d}</p>
            </li>
          ))}
        </ol>
      </Panel>

      <div className="grid g2">
        <Panel title="Why receiver-only first" subtitle="An engineering decision, recorded as ADR-0004">
          <ul className="clean">
            <li><b>Passive observation needs no transmitter.</b> Measuring spectrum occupancy, power and bandwidth only requires capturing energy that is already present.</li>
            <li><b>Legal simplicity.</b> In Australia, receiving is generally not licensed, but transmitting is regulated by the ACMA (class licences such as the LIPD Class Licence, or apparatus licences). A TX path would bring compliance obligations I don't need for this research.</li>
            <li><b>Engineering risk.</b> TX adds PA linearity, harmonics, spurious emissions and antenna isolation problems. It is a separate capability with its own test plan.</li>
            <li><b>Safety posture.</b> The software has no transmit path at all, so the platform cannot be repurposed for jamming or spoofing by changing a flag.</li>
          </ul>
        </Panel>
        <Panel title="Hardware abstraction layer: registered sources" subtitle={engine === "python" ? "Live from /api/sources" : "Static listing (Python backend not running)"}>
          <Table cards="lead">
            <thead><tr><th>Source</th><th>Provenance</th><th>Adapter status</th><th>Available</th></tr></thead>
            <tbody>
              {sources.map((s) => (
                <tr key={s.id}>
                  <td><span className="mono">{s.id}</span><br /><span className="fine">{s.description}</span>{s.notes && <><br /><span className="fine">{s.notes}</span></>}</td>
                  <td data-label="Provenance"><span className="mono">{s.provenance}</span></td>
                  <td data-label="Adapter status"><StatusPill status={s.validation} /></td>
                  <td data-label="Available" className="mono">{s.available ? "yes" : "no"}</td>
                </tr>
              ))}
            </tbody>
          </Table>
          <p className="muted">
            Every receiver sits behind one <code>SampleSource</code> interface (<code>read(n) → complex samples</code>), so
            DSP, the pipeline and this UI don't change when hardware arrives. Provenance (what the data is) and validation
            status (how much I trust the adapter) are separate fields.
          </p>
        </Panel>
      </div>
    </>
  );
}
