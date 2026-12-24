import { useMemo, useState } from "react";
import { ConstellationCanvas, LineChart, Scroll } from "../components/charts";
import { fmt, PageHeader, Panel, ProvenanceBadge, Select, Slider, Stat, Table, Toggle } from "../components/ui";
import {
  berTheory, commandPayload, decodeCommand, decodeTelemetry, linkBudget, maxRange, perFromBer, simulateFrame,
  SYNC_DOWN, SYNC_UP, telemetryPayload, type LinkParams,
} from "../engine/link";
import { formatHz, Rng } from "../engine/math";
import { BITS_PER_SYMBOL, constellationPoints } from "../engine/sim";
import { useAnimation } from "../lib/hooks";
import { kilo } from "../lib/ticks";
import { alpha, domain, series, tokens } from "../theme/palette";

const BANDS = [
  { value: "433", label: "433 MHz (ISM, long range)", f: 433.92e6 },
  { value: "915", label: "915–928 MHz (AU LIPD band)", f: 920e6 },
  { value: "2440", label: "2.4 GHz ISM (most controllers)", f: 2.44e9 },
  { value: "5800", label: "5.8 GHz (common for video)", f: 5.8e9 },
];
const ENVS = [
  { value: "2.0", label: "Open field, line of sight (n = 2.0)" },
  { value: "2.4", label: "Rural with ground reflection (n ≈ 2.4)" },
  { value: "2.8", label: "Suburban / light foliage (n ≈ 2.8)" },
  { value: "3.3", label: "Dense urban / forest (n ≈ 3.3)" },
];

interface Step { n: number; dir: "up" | "down"; title: string; text: string; hl: string[] }
const STEPS: Step[] = [
  { n: 1, dir: "up", title: "Operator input → digital command", text: "Each gimbal is a potentiometer or Hall-effect sensor, read by the controller MCU's ADC (11-bit here: codes 0–2047). The MCU packs 8 channels, a sequence number and flags into a 104-bit payload.", hl: ["c-in", "c-mcu"] },
  { n: 2, dir: "up", title: "Framing for the radio", text: "The radio adds a 16-bit preamble (receiver training and pilot symbols), a 16-bit sync word to mark the frame start, and a CRC-16 so the receiver can detect corruption. Real systems add FEC, hopping and encryption on top. This generic model deliberately leaves them out.", hl: ["c-mcu", "c-modem"] },
  { n: 3, dir: "up", title: "Modulation onto a carrier", text: "Bits map to symbols (BPSK, QPSK, 16-QAM or 2-FSK), are pulse-shaped and up-converted. The synthesiser (a PLL locked to a crystal reference) sets the carrier frequency.", hl: ["c-modem", "c-lo"] },
  { n: 4, dir: "up", title: "Power amplifier + antenna", text: "The PA raises the signal to the transmit power (EIRP is TX power + antenna gain). The antenna converts the RF current into a radiated electromagnetic wave.", hl: ["c-pa", "c-ant"] },
  { n: 5, dir: "up", title: "Propagation through the environment", text: "Power spreads with distance (free-space loss, 20 log10(4πdf/c)). It is then reduced further by clutter (path-loss exponent), obstacles, polarisation mismatch and interference sharing the channel.", hl: ["air"] },
  { n: 6, dir: "up", title: "Drone antenna + RF front end", text: "A band filter rejects out-of-band energy and the LNA adds gain while adding as little noise as possible. Noise figure and bandwidth set the noise floor, kTB·NF.", hl: ["d-ant", "d-lna"] },
  { n: 7, dir: "up", title: "Down-conversion + ADC", text: "An I/Q mixer driven by the drone's own LO brings the signal to complex baseband. The ADC turns I and Q into numbers. Any frequency error between the two LOs appears as a carrier offset that the receiver must remove.", hl: ["d-mix", "d-adc"] },
  { n: 8, dir: "up", title: "Demodulation → recovered command", text: "Matched filter, carrier/phase recovery (here pilot-aided), symbol decisions, sync search and the CRC check. Only frames with a valid CRC are passed on. The flight controller is a separate computer that receives decoded channels over a serial link.", hl: ["d-dsp", "d-mcu", "d-fc"] },
  { n: 9, dir: "down", title: "Telemetry generation", text: "The flight controller reports battery voltage and altitude, and the radio adds its own link-quality measurements. These are framed with their own sync word and CRC.", hl: ["d-fc", "d-mcu", "d-tx"] },
  { n: 10, dir: "down", title: "Return link to the controller", text: "The downlink traverses the same path in reverse, usually with less transmit power on the drone's side, so it often fails first. The controller demodulates, checks the CRC and displays the telemetry.", hl: ["air", "c-rx", "c-mcu"] },
];

function Box({ id, x, y, w = 98, label, sub, hl, color }: { id: string; x: number; y: number; w?: number; label: string; sub?: string; hl: string[]; color: string }) {
  const on = hl.includes(id);
  return (
    <g>
      <rect x={x} y={y} width={w} height={40} rx={7} fill={on ? alpha(tokens.brand, 0.22) : tokens.surface2} stroke={on ? tokens.brand : tokens.borderStrong} strokeWidth={on ? 2 : 1} />
      <text x={x + w / 2} y={y + 17} textAnchor="middle" style={{ fill: tokens.text, fontSize: 12, fontWeight: 600 }}>{label}</text>
      {sub && <text x={x + w / 2} y={y + 31} textAnchor="middle" style={{ fill: color, fontSize: 10.8, letterSpacing: -0.25 }}>{sub}</text>}
    </g>
  );
}

function Diagram({ step, margins, obstacle, running }: { running: boolean; step: Step; margins: { up: number; down: number }; obstacle: number }) {
  const hl = step.hl;
  const col = (m: number) => (m > 10 ? tokens.success : m > 0 ? tokens.warning : tokens.danger);
  const A = domain.analog;
  const D = domain.digital;
  return (
    <svg viewBox="0 0 980 330" className="chart svgdiag" role="img" aria-label={`Controller and drone block diagram, step ${step.n}: ${step.title}`}>
      <defs>
        <marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill={tokens.textSubtle} /></marker>
      </defs>
      <rect x={6} y={6} width={330} height={318} rx={14} fill="none" stroke={tokens.borderStrong} strokeDasharray="4 4" />
      <text x={20} y={26} style={{ fill: tokens.textMuted, fontSize: 12, fontWeight: 700 }}>REMOTE CONTROLLER</text>
      <rect x={644} y={6} width={330} height={318} rx={14} fill="none" stroke={tokens.borderStrong} strokeDasharray="4 4" />
      <text x={658} y={26} style={{ fill: tokens.textMuted, fontSize: 12, fontWeight: 700 }}>DRONE</text>

      {/* controller TX chain */}
      <Box id="c-in" x={15} y={44} label="Gimbals" sub="analogue sensors" hl={hl} color={A} />
      <Box id="c-mcu" x={121} y={44} label="MCU" sub="ADC · framing" hl={hl} color={D} />
      <Box id="c-modem" x={227} y={44} label="Modulator" sub="baseband → IF" hl={hl} color={D} />
      <Box id="c-lo" x={227} y={110} label="PLL / LO" sub="synthesiser" hl={hl} color={A} />
      <Box id="c-pa" x={121} y={110} label="PA" sub="TX power" hl={hl} color={A} />
      <Box id="c-ant" x={121} y={176} label="Antenna" sub="T/R switch" hl={hl} color={A} />
      <Box id="c-rx" x={9} w={109} y={176} label="RX chain" sub="LNA·mix·ADC·demod" hl={hl} color={A} />
      <Box id="c-ui" x={15} y={242} label="Display" sub="telemetry" hl={hl} color={D} />
      <path d="M113 64 H121 M219 64 H227 M276 84 V110 M227 130 H219 M170 150 V176 M121 196 H118 M64 216 V242" stroke={tokens.textSubtle} fill="none" markerEnd="url(#ar)" />

      {/* drone chain */}
      <Box id="d-ant" x={761} y={176} label="Antenna" sub="T/R switch" hl={hl} color={A} />
      <Box id="d-lna" x={867} y={176} label="Filter+LNA" sub="noise figure" hl={hl} color={A} />
      <Box id="d-mix" x={867} y={110} label="I/Q mixer" sub="own LO" hl={hl} color={A} />
      <Box id="d-adc" x={867} y={44} label="ADC" sub="I/Q samples" hl={hl} color={D} />
      <Box id="d-dsp" x={761} y={44} label="DSP demod" sub="sync · CRC" hl={hl} color={D} />
      <Box id="d-mcu" x={655} y={44} label="Radio MCU" sub="channels out" hl={hl} color={D} />
      <Box id="d-fc" x={655} y={110} label="Flight ctrl" sub="separate computer" hl={hl} color={D} />
      <Box id="d-tx" x={761} y={110} label="TX chain" sub="telemetry" hl={hl} color={A} />
      <Box id="d-esc" x={655} y={242} label="ESCs/motors" sub="not radio" hl={hl} color={tokens.textMuted} />
      <path d="M859 196 H867 M916 176 V150 M916 110 V84 M867 64 H859 M761 64 H753 M704 84 V110 M753 130 H761 M810 150 V176 M704 150 V242" stroke={tokens.textSubtle} fill="none" markerEnd="url(#ar)" />
      <text style={{ fill: tokens.textMuted, fontSize: 11 }}><tspan x={764} y={260}>Radio system ≠ flight-control system: </tspan><tspan x={764} y={275}>they meet at a serial interface.</tspan></text>

      {/* air gap */}
      <g opacity={hl.includes("air") ? 1 : 0.8}>
        <path d="M219 186 C 360 150, 620 150, 761 186" stroke={col(margins.up)} strokeWidth={2.5} fill="none" markerEnd="url(#ar)" strokeDasharray={step.dir === "up" ? "8 5" : undefined}>
          {running && step.dir === "up" && <animate attributeName="stroke-dashoffset" from="26" to="0" dur="0.8s" repeatCount="indefinite" />}
        </path>
        <path d="M761 206 C 620 250, 360 250, 219 206" stroke={col(margins.down)} strokeWidth={2.5} fill="none" markerEnd="url(#ar)" strokeDasharray={step.dir === "down" ? "8 5" : undefined}>
          {running && step.dir === "down" && <animate attributeName="stroke-dashoffset" from="26" to="0" dur="0.8s" repeatCount="indefinite" />}
        </path>
        <text x={490} y={150} textAnchor="middle" style={{ fill: col(margins.up), fontSize: 13, fontWeight: 700 }}>UPLINK · commands · margin {margins.up.toFixed(1)} dB</text>
        <text x={490} y={268} textAnchor="middle" style={{ fill: col(margins.down), fontSize: 13, fontWeight: 700 }}>DOWNLINK · telemetry · margin {margins.down.toFixed(1)} dB</text>
        {obstacle > 0 && (
          <g>
            <rect x={470} y={170} width={40} height={52} rx={4} fill={tokens.surface3} stroke={tokens.borderInput} opacity={Math.min(1, 0.3 + obstacle / 30)} />
            <text x={490} y={236} textAnchor="middle" style={{ fill: tokens.textMuted, fontSize: 11 }}>obstacle −{obstacle} dB</text>
          </g>
        )}
      </g>
    </svg>
  );
}

function Bits({ tx, rx, payloadLen }: { tx: number[]; rx: number[]; payloadLen: number }) {
  return (
    <div className="bitstream">
      {tx.map((b, i) => {
        const cls = i < 16 ? "f-pre" : i < 32 ? "f-sync" : i < 32 + payloadLen ? "f-pay" : "f-crc";
        return <span key={i} className={`${cls} ${rx[i] !== b ? "err" : ""}`}>{rx[i] ?? "·"}{(i + 1) % 8 === 0 ? " " : ""}</span>;
      })}
    </div>
  );
}

export default function DroneLinkPage() {
  const [running, toggle] = useAnimation();
  const [band, setBand] = useState("2440");
  const [logD, setLogD] = useState(Math.log10(800));
  const [env, setEnv] = useState("2.0");
  const [obstacle, setObstacle] = useState(0);
  const [pol, setPol] = useState(0);
  const [itfOn, setItfOn] = useState(false);
  const [itf, setItf] = useState(-100);
  const [mod, setMod] = useState("QPSK");
  const [ctx, setCtx] = useState(20);
  const [dtx, setDtx] = useState(14);
  const [stepN, setStepN] = useState(1);
  const [sticks, setSticks] = useState([0.25, -0.4, 0.6, 0]);
  const [seed, setSeed] = useState(1);

  const f = BANDS.find((b) => b.value === band)!.f;
  const d = Math.pow(10, logD);
  const rs = 250e3;
  const k = BITS_PER_SYMBOL[mod];
  const base: Omit<LinkParams, "tx_power_dbm"> = {
    freq_hz: f, tx_gain_dbi: 2, rx_gain_dbi: 2, distance_m: d, path_loss_exponent: Number(env), obstacle_loss_db: obstacle,
    polarization_mismatch_deg: pol, misc_loss_db: 2, bandwidth_hz: rs, noise_figure_db: 6,
    interference_dbm: itfOn ? itf : null, required_snr_db: 10 + 10 * Math.log10(k),
  };
  const up = linkBudget({ ...base, tx_power_dbm: ctx });
  const down = linkBudget({ ...base, tx_power_dbm: dtx });
  const step = STEPS[stepN - 1];

  const trace = useMemo(() => {
    const rng = new Rng(seed * 7919 + 1);
    const cmdPayload = commandPayload(seed & 0xff, [...sticks, 1, -1, -1, -1]);
    const telPayload = telemetryPayload(seed & 0xff, 15800 - seed * 3, 452, 100, Math.round(up.rx_power_dbm));
    const u = simulateFrame(cmdPayload, SYNC_UP, mod, up.sinr_db, rng);
    const dn = simulateFrame(telPayload, SYNC_DOWN, mod, down.sinr_db, rng);
    return { u, dn };
  }, [seed, sticks, mod, up.sinr_db, down.sinr_db, up.rx_power_dbm]);

  const curve = useMemo(() => {
    const pts: { d: number; up: number; down: number }[] = [];
    for (let e = 1; e <= 5; e += 0.05) {
      const dd = Math.pow(10, e);
      pts.push({ d: dd, up: linkBudget({ ...base, distance_m: dd, tx_power_dbm: ctx }).link_margin_db, down: linkBudget({ ...base, distance_m: dd, tx_power_dbm: dtx }).link_margin_db });
    }
    return pts;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [f, env, obstacle, pol, itfOn, itf, mod, ctx, dtx]);

  const frameBits = 48 + 104;
  const ebn0 = (s: number) => s - 10 * Math.log10(k);
  const perUp = perFromBer(berTheory(mod, ebn0(up.sinr_db)), frameBits);
  const perDown = perFromBer(berTheory(mod, ebn0(down.sinr_db)), frameBits);
  const rangeUp = maxRange({ ...base, tx_power_dbm: ctx });
  const rangeDown = maxRange({ ...base, tx_power_dbm: dtx });
  const decoded = trace.u.crcOk ? decodeCommand(trace.u.rxBits.slice(32, 32 + trace.u.payloadLen)) : null;
  const tel = trace.dn.crcOk ? decodeTelemetry(trace.dn.rxBits.slice(32, 32 + trace.dn.payloadLen)) : null;
  const rows: [string, keyof typeof up, string][] = [
    ["EIRP (TX power + antenna gain)", "eirp_dbm", "dBm"], ["Path loss (log-distance)", "path_loss_db", "dB"],
    ["  of which free-space at d", "fspl_db", "dB"], ["Polarisation mismatch", "polarization_loss_db", "dB"],
    ["Obstacles", "obstacle_loss_db", "dB"], ["Cables / airframe", "misc_loss_db", "dB"], ["Received power", "rx_power_dbm", "dBm"],
    ["Noise floor kTB·NF", "noise_floor_dbm", "dBm"], ["SINR (≈ Es/N0)", "sinr_db", "dB"], ["Link margin", "link_margin_db", "dB"],
  ];

  return (
    <>
      <PageHeader eyebrow="Explore · Wireless systems" title="Drone ↔ controller communication ecosystem"
        right={<ProvenanceBadge kind="SIMULATED" detail="Link budget and frame simulation computed in your browser" />}>
          A generic reference architecture, not any manufacturer's protocol. Real links vary widely: FHSS, LoRa/chirp
          spread spectrum, OFDM video links, proprietary FEC and encryption. This model shows the physics and the
          processing chain both ways. It contains no transmit code and decodes nothing but its own frames.
      </PageHeader>

      <div className="grid split">
        <Panel title="Walk the link" subtitle="10 steps, both directions">
          <div className="steps">
            {STEPS.map((s) => (
              <button key={s.n} className={`step ${s.dir === "down" ? "down" : ""} ${s.n === stepN ? "on" : ""}`} aria-current={s.n === stepN ? "step" : undefined} onClick={() => setStepN(s.n)}>
                <span className="num">{s.n}</span>
                <span><b>{s.title}</b>{s.n === stepN && <span className="step-t">{s.text}</span>}</span>
              </button>
            ))}
          </div>
        </Panel>
        <div className="grid top">
          <Panel title="System diagram" subtitle="Analogue blocks in pink, digital blocks in cyan. Link colour shows margin: green > 10 dB, amber 0–10 dB, red failing."
            right={<button onClick={toggle}>{running ? "Pause" : "Run"}</button>}>
            <Scroll minWidth={910} label="System diagram"><Diagram running={running} step={step} margins={{ up: up.link_margin_db, down: down.link_margin_db }} obstacle={obstacle} /></Scroll>
          </Panel>
          <div className="grid g3">
            <Panel title="Environment">
              <div className="controls">
                <Select label="Band" value={band} options={BANDS} onChange={setBand} />
                <Slider label="Distance" value={logD} min={1} max={4.7} step={0.01} onChange={setLogD} format={() => (d >= 1000 ? `${(d / 1000).toFixed(2)} km` : `${d.toFixed(0)} m`)} />
                <Select label="Environment" value={env} options={ENVS} onChange={setEnv} />
                <Slider label="Obstacle loss" value={obstacle} min={0} max={40} step={1} unit=" dB" onChange={setObstacle} hint="tree ≈ 5–12 dB, brick wall ≈ 10–20 dB at 2.4 GHz" />
              </div>
            </Panel>
            <Panel title="Antennas & interference">
              <div className="controls">
                <Slider label="Polarisation mismatch" value={pol} min={0} max={90} step={1} unit="°" onChange={setPol} hint="angle between linear antennas, e.g. drone banking" />
                <Toggle label="In-band interference" value={itfOn} onChange={setItfOn} />
                <Slider label="Interference power" value={itf} min={-125} max={-60} step={1} unit=" dBm" onChange={setItf} />
                <Select label="Modulation" value={mod} options={["BPSK", "QPSK", "QAM16", "FSK2"] as const} onChange={setMod} />
              </div>
            </Panel>
            <Panel title="Radios">
              <div className="controls">
                <Slider label="Controller TX power" value={ctx} min={-10} max={30} step={1} unit=" dBm" onChange={setCtx} />
                <Slider label="Drone TX power" value={dtx} min={-10} max={30} step={1} unit=" dBm" onChange={setDtx} />
                <p className="fine">
                  Symbol rate 250 kBd, NF 6 dB, 2 dBi antennas. Legal limits are set per band by the regulator (in Australia, the ACMA LIPD class licence).
                </p>
              </div>
            </Panel>
          </div>
        </div>
      </div>

      <div className="grid g2">
        <Panel title={`Link budget at ${d >= 1000 ? (d / 1000).toFixed(2) + " km" : d.toFixed(0) + " m"}, ${formatHz(f)}`} subtitle="Every term in dB, so they add up">
          <Table>
            <thead><tr><th>Term</th><th className="n">Uplink</th><th className="n">Downlink</th></tr></thead>
            <tbody>
              {rows.map(([l, key, u]) => (
                <tr key={key} className={key === "link_margin_db" ? "total" : ""}>
                  <td>{l}</td>
                  <td className="n">{fmt(up[key] as number)} {u}</td>
                  <td className="n">{fmt(down[key] as number)} {u}</td>
                </tr>
              ))}
              <tr><td>Predicted frame error rate (no FEC)</td><td className="n">{(perUp * 100).toFixed(perUp < 0.01 ? 3 : 1)} %</td><td className="n">{(perDown * 100).toFixed(perDown < 0.01 ? 3 : 1)} %</td></tr>
              <tr><td>Range at 0 dB margin</td><td className="n">{(rangeUp / 1000).toFixed(2)} km</td><td className="n">{(rangeDown / 1000).toFixed(2)} km</td></tr>
            </tbody>
          </Table>
        </Panel>
        <Panel title="Link margin vs distance" subtitle="The downlink usually fails first because the drone transmits with less power">
          <LineChart fill logX xLabel="distance (m)" yLabel="margin (dB)" yMin={-40} yMax={80}
            xFmt={kilo}
            series={[
              { name: "uplink", color: series.cyan, points: curve.map((c) => [c.d, c.up]) },
              { name: "downlink", color: series.violet, points: curve.map((c) => [c.d, c.down]) },
            ]} refs={[{ label: "0 dB", y: 0 }, { label: "current distance", x: d }]} />
        </Panel>
      </div>

      <div className="grid g3">
        <Panel title="Operator sticks → uplink frame" right={<button className="primary" onClick={() => setSeed((s) => s + 1)}>Send next frame</button>}>
          <div className="controls">
            {["Roll", "Pitch", "Throttle", "Yaw"].map((n, i) => (
              <Slider key={n} label={n} value={sticks[i]} min={-1} max={1} step={0.01} onChange={(v) => setSticks((s) => s.map((x, j) => (j === i ? v : x)))}
                format={(v) => `${v.toFixed(2)} → code ${Math.round(((v + 1) / 2) * 2047)}`} />
            ))}
          </div>
        </Panel>
        <Panel title="Received uplink symbols" subtitle={`Es/N0 ${fmt(up.sinr_db)} dB after pilot-aided phase correction`}>
          <ConstellationCanvas pts={trace.u.symbols} ideal={mod === "FSK2" ? [] : constellationPoints(mod)} range={mod === "FSK2" ? 2.5 : 1.8} />
        </Panel>
        <Panel title="What the drone recovered">
          <div className="stats two">
            <Stat label="Bit errors (uplink)" value={`${trace.u.bitErrors}`} sub={`of ${trace.u.txBits.length}`} tone={trace.u.bitErrors ? "warn" : "good"} />
            <Stat label="CRC" value={trace.u.crcOk ? "VALID" : "FAILED"} tone={trace.u.crcOk ? "good" : "bad"} sub={trace.u.crcOk ? "frame accepted" : "frame dropped (failsafe after timeout)"} />
          </div>
          {decoded ? (
            <Table>
              <thead><tr><th>Channel</th><th className="n">sent</th><th className="n">received</th></tr></thead>
              <tbody>{["Roll", "Pitch", "Throttle", "Yaw"].map((n, i) => <tr key={n}><td>{n}</td><td className="n">{sticks[i].toFixed(3)}</td><td className="n">{decoded[i].toFixed(3)}</td></tr>)}</tbody>
            </Table>
          ) : <p className="callout">No valid command this frame. A real flight controller holds the last command, then triggers failsafe if frames keep failing.</p>}
        </Panel>
      </div>

      <div className="grid g2">
        <Panel title="Uplink bitstream (as received)" subtitle="preamble · sync · payload · CRC. Red bits differ from what was sent.">
          <div className="legend">
            <span><i style={{ background: tokens.textSubtle }} />preamble</span><span><i style={{ background: tokens.brand }} />sync</span>
            <span><i style={{ background: tokens.accent }} />payload</span><span><i style={{ background: tokens.warning }} />CRC-16</span>
          </div>
          <Bits tx={trace.u.txBits} rx={trace.u.rxBits} payloadLen={trace.u.payloadLen} />
        </Panel>
        <Panel title="Downlink telemetry (as received by controller)">
          <div className="stats three">
            <Stat label="CRC" value={trace.dn.crcOk ? "VALID" : "FAILED"} tone={trace.dn.crcOk ? "good" : "bad"} />
            <Stat label="Battery" value={tel ? (tel.battery_mv / 1000).toFixed(2) : "—"} unit="V" />
            <Stat label="Altitude" value={tel ? (tel.altitude_dm / 10).toFixed(1) : "—"} unit="m" />
            <Stat label="RSSI (reported)" value={tel ? `${tel.rssi_dbm}` : "—"} unit="dBm" />
            <Stat label="Bit errors" value={`${trace.dn.bitErrors}`} tone={trace.dn.bitErrors ? "warn" : "good"} />
            <Stat label="Downlink Es/N0" value={fmt(down.sinr_db)} unit="dB" />
          </div>
          <Bits tx={trace.dn.txBits} rx={trace.dn.rxBits} payloadLen={trace.dn.payloadLen} />
        </Panel>
      </div>
    </>
  );
}
