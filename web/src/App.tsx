import { useEffect, useRef, useState, type MouseEvent, type ReactElement } from "react";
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
  icon: string; // 24 × 24 stroke path
  el: (engine: EngineKind, section?: string) => ReactElement;
}

const ROUTES: Route[] = [
  { id: "overview", label: "Signal Path", group: "Explore", icon: "M3 12h4m10 0h4M7 8h10v8H7zM12 4v4m0 8v4", el: (e) => <OverviewPage engine={e} /> },
  { id: "spectrum", label: "Spectrum Analyser", group: "Explore", icon: "M3 20h18M5 16l3-2 2 1 2-10 2 10 2-1 3 2", el: (e) => <SpectrumPage engine={e} /> },
  { id: "link", label: "Drone ↔ Controller Link", group: "Explore", icon: "M4 8h15l-4-4M20 16H5l4 4", el: () => <DroneLinkPage /> },
  { id: "adc", label: "ADC & I/Q Lab", group: "Explore", icon: "M3 19h4v-5h4V9h4V5h6", el: () => <AdcPage /> },
  { id: "monitoring", label: "Monitoring Station", group: "Engineer", icon: "M12 13v8M8 21h8M12 13a2 2 0 1 0 0-4 2 2 0 0 0 0 4M7 16a7 7 0 0 1 0-10m10 0a7 7 0 0 1 0 10", el: (e) => <MonitoringPage engine={e} /> },
  { id: "pipeline", label: "Data Pipeline", group: "Engineer", icon: "M4 6c0-3 16-3 16 0s-16 3-16 0v12c0 3 16 3 16 0V6M4 12c0 3 16 3 16 0", el: (e) => <PipelinePage engine={e} /> },
  { id: "research", label: "ML Research", group: "Research", icon: "M9 3h6M10 3v6l-6 10a1.5 1.5 0 0 0 1.3 2h13.4a1.5 1.5 0 0 0 1.3-2L14 9V3M7.5 15h9", el: (e, s) => <ResearchPage engine={e} section={s} /> },
  { id: "roadmap", label: "Hardware & Roadmap", group: "Research", icon: "M8 8h8v8H8zM5 5h14v14H5zM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3", el: () => <RoadmapPage /> },
];

/** "#/research/exp-010" is the research page, opened at one experiment. */
function fromHash(): { route: Route; section?: string } {
  const [id, section] = location.hash.replace(/^#\//, "").split("/");
  return { route: ROUTES.find((r) => r.id === id) ?? ROUTES[0], section };
}

export default function App() {
  const engine = useEngine();
  const [{ route, section }, setAt] = useState(fromHash);
  const [menu, setMenu] = useState(false);
  const main = useRef<HTMLElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  const shown = useRef(route.id);

  useEffect(() => {
    const on = () => {
      setAt(fromHash());
      setMenu(false);
    };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);

  // A new page starts at its top, with the keyboard and screen reader there too.
  useEffect(() => {
    document.title = `${route.label} · OpenRF Intelligence Lab`;
    if (shown.current === route.id) return;
    shown.current = route.id;
    if (!section) {
      window.scrollTo(0, 0);
      main.current?.focus({ preventScroll: true });
    }
  }, [route, section]);

  useEffect(() => {
    if (!menu) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setMenu(false);
      toggle.current?.focus();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [menu]);

  /** A link to the page already open: the hash may not change, so nothing else would move. */
  const follow = (id: string, e: MouseEvent) => {
    setMenu(false);
    if (id !== route.id || e.metaKey || e.ctrlKey || e.shiftKey) return;
    window.scrollTo(0, 0);
    main.current?.focus({ preventScroll: true });
  };

  const groups = [...new Set(ROUTES.map((r) => r.group))];
  return (
    <div className="app">
      <a className="skip" href="#main" onClick={(e) => {
        e.preventDefault(); // the hash belongs to the router
        main.current?.focus();
      }}>Skip to content</a>
      <aside className={`side ${menu ? "open" : ""}`} onBlur={(e) => {
        if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget)) setMenu(false);
      }}>
        <div className="side-top">
          <a className="brand" href="#/overview" onClick={(e) => follow("overview", e)}>
            <svg viewBox="0 0 32 32" width="34" height="34" aria-hidden="true">
              <defs>
                <linearGradient id="mark" x1="3" y1="0" x2="29" y2="0" gradientUnits="userSpaceOnUse">
                  <stop offset="0" stopColor="rgb(var(--brand))" /><stop offset="1" stopColor="rgb(var(--accent))" />
                </linearGradient>
              </defs>
              <rect x="0.5" y="0.5" width="31" height="31" rx="8" fill="rgb(var(--surface-2))" stroke="rgb(var(--border-strong))" />
              <path d="M4 16 Q8 4 12 16 T20 16 T28 16" stroke="url(#mark)" strokeWidth="2.6" strokeLinecap="round" fill="none" />
            </svg>
            <span>
              OpenRF<b>Intelligence Lab</b>
            </span>
          </a>
          <button ref={toggle} type="button" className="menu-b" aria-expanded={menu} aria-controls="site-menu" onClick={() => setMenu((m) => !m)}>
            <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d={menu ? "M6 6l12 12M18 6L6 18" : "M4 7h16M4 12h16M4 17h16"} /></svg>
            Menu
          </button>
        </div>
        <div className="side-body" id="site-menu">
          <nav aria-label="Lab pages">
            {groups.map((g) => (
              <div key={g} className="nav-g" role="group" aria-label={g}>
                <span className="nav-gl" aria-hidden="true">{g}</span>
                {ROUTES.filter((r) => r.group === g).map((r) => (
                  <a key={r.id} href={`#/${r.id}`} aria-current={r.id === route.id ? "page" : undefined} onClick={(e) => follow(r.id, e)}>
                    <svg viewBox="0 0 24 24" width="17" height="17" aria-hidden="true"><path d={r.icon} /></svg>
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
            <p className="credit">
              <a href="https://algorythmos.com" target="_blank" rel="noreferrer">An Algorythmos research project</a>
              <a href="https://github.com/skalaliya/openrf-intelligence-lab" target="_blank" rel="noreferrer">Source on GitHub ↗</a>
            </p>
          </div>
        </div>
      </aside>
      <main className="main" id="main" key={route.id} ref={main} tabIndex={-1}>
        {route.el(engine, section)}
      </main>
    </div>
  );
}
