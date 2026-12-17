import { useEffect, useState, type ReactElement } from "react";
import { EngineBadge } from "./components/ui";
import { useEngine, type EngineKind } from "./lib/backend";
import OverviewPage from "./pages/Overview";
import SpectrumPage from "./pages/Spectrum";
import DroneLinkPage from "./pages/DroneLink";
import AdcPage from "./pages/AdcLab";
import MonitoringPage from "./pages/Monitoring";
import PipelinePage from "./pages/Pipeline";
import ResearchPage from "./pages/Research";
import RoadmapPage from "./pages/Roadmap";

interface Route {
  id: string;
  label: string;
  group: string;
  el: (engine: EngineKind) => ReactElement;
}

const ROUTES: Route[] = [
  { id: "overview", label: "Signal Path", group: "Explore", el: () => <OverviewPage /> },
  { id: "spectrum", label: "Spectrum Analyser", group: "Explore", el: (e) => <SpectrumPage engine={e} /> },
  { id: "link", label: "Drone ↔ Controller Link", group: "Explore", el: () => <DroneLinkPage /> },
  { id: "adc", label: "ADC & I/Q Lab", group: "Explore", el: () => <AdcPage /> },
  { id: "monitoring", label: "Monitoring Station", group: "Engineer", el: (e) => <MonitoringPage engine={e} /> },
  { id: "pipeline", label: "Data Pipeline", group: "Engineer", el: (e) => <PipelinePage engine={e} /> },
  { id: "research", label: "ML Research", group: "Research", el: (e) => <ResearchPage engine={e} /> },
  { id: "roadmap", label: "Hardware & Roadmap", group: "Research", el: () => <RoadmapPage /> },
];

const routeFromHash = () => ROUTES.find((r) => `#/${r.id}` === location.hash)?.id ?? "overview";

export default function App() {
  const engine = useEngine();
  const [route, setRoute] = useState(routeFromHash);
  useEffect(() => {
    const on = () => setRoute(routeFromHash());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  const current = ROUTES.find((r) => r.id === route) ?? ROUTES[0];
  const groups = [...new Set(ROUTES.map((r) => r.group))];
  return (
    <div className="app">
      <aside className="side">
        <a className="brand" href="#/overview">
          <svg viewBox="0 0 32 32" width="30" height="30" aria-hidden>
            <rect width="32" height="32" rx="7" fill="#0b1324" stroke="#1f2a44" />
            <path d="M3 16 Q7 4 11 16 T19 16 T27 16" stroke="#22d3ee" strokeWidth="2.4" fill="none" />
          </svg>
          <span>
            OpenRF<b>Intelligence Lab</b>
          </span>
        </a>
        <nav>
          {groups.map((g) => (
            <div key={g} className="nav-g">
              <span className="nav-gl">{g}</span>
              {ROUTES.filter((r) => r.group === g).map((r) => (
                <a key={r.id} href={`#/${r.id}`} className={r.id === route ? "on" : ""}>
                  {r.label}
                </a>
              ))}
            </div>
          ))}
        </nav>
        <div className="side-f">
          <EngineBadge engine={engine} />
          <p>
            Receive-only research platform. No transmit capability, no protocol decoding of third-party systems.
          </p>
          <a href="https://github.com/skalaliya/openrf-intelligence-lab" target="_blank" rel="noreferrer">
            Source on GitHub ↗
          </a>
        </div>
      </aside>
      <main className="main" key={current.id}>
        {current.el(engine)}
      </main>
    </div>
  );
}
