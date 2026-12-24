import { bands, domain, tokens } from "../theme/palette";

// The lab in one picture: a modulated carrier becomes samples, and the samples become a table
// of features. Illustrative geometry, computed here and not taken from any recording.
const W = 640;
const H = 300;
const MID = 142;
const END = 250; // continuous wave stops, samples carry on
const SAMPLES_END = 432;
const wave = (x: number) => (0.55 + 0.45 * Math.sin(x / 46 + 0.6)) * Math.sin(x / 9.5 + 0.9 * Math.sin(x / 60)) * 96;

const line = Array.from({ length: END - 7 }, (_, i) => `${i + 8},${(MID - wave(i + 8)).toFixed(1)}`).join(" ");
const samples = Array.from({ length: 23 }, (_, i) => END + 2 + i * 8).map((x) => ({ x, y: MID - Math.round(wave(x) / 12) * 12 }));
const COLS = 6;
const ROWS = 7;
const cells = Array.from({ length: COLS * ROWS }, (_, k) => {
  const [c, r] = [k % COLS, Math.floor(k / COLS)];
  return { x: 462 + c * 28, y: 46 + r * 28, a: 0.14 + 0.8 * Math.abs(Math.sin(1.7 * r + 0.9 * c * c + 0.4)) ** 1.6 };
});

export function SignalHero() {
  return (
    <svg className="hero-art" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="A radio wave turning into samples, then into a table of features">
      <defs>
        <linearGradient id="wave" x1="0" x2={END} y1="0" y2="0" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor={domain.em} stopOpacity="0" />
          <stop offset="0.3" stopColor={domain.em} />
          <stop offset="0.75" stopColor={domain.analog} />
          <stop offset="1" stopColor={domain.digital} />
        </linearGradient>
      </defs>
      <line x1={8} x2={SAMPLES_END} y1={MID} y2={MID} stroke={tokens.borderStrong} />
      <polyline points={line} fill="none" stroke="url(#wave)" strokeWidth={2.5} strokeLinejoin="round" />
      {samples.map((s) => (
        <g key={s.x}>
          <line x1={s.x} x2={s.x} y1={MID} y2={s.y} stroke={domain.digital} strokeOpacity={0.35} />
          <circle cx={s.x} cy={s.y} r={3} fill={domain.digital} />
        </g>
      ))}
      {cells.map((c) => <rect key={`${c.x}-${c.y}`} x={c.x} y={c.y} width={24} height={24} rx={5} fill={domain.data} fillOpacity={c.a} />)}
      <g className="hero-cap" fill={bands[0]}>
        <text x={129} y={282} textAnchor="middle">electromagnetic wave</text>
        <text x={341} y={282} textAnchor="middle">I/Q samples</text>
        <text x={544} y={282} textAnchor="middle">features</text>
      </g>
    </svg>
  );
}
