import { useCallback, useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { api } from "./api";
import type { SystemInfo } from "./types";
import { Icon, LogoMark, type IconName } from "./components/Icons";

const NAV: { to: string; label: string; icon: IconName; end?: boolean }[] = [
  { to: "/", label: "Home", icon: "home", end: true },
  { to: "/voices", label: "Voice Library", icon: "mic" },
  { to: "/studio", label: "Text to Speech", icon: "waveform" },
  { to: "/history", label: "Generation History", icon: "history" },
  { to: "/settings", label: "Settings", icon: "settings" },
];

function modelCopy(system: SystemInfo | null): { label: string; meta: string; tone: string } {
  if (!system) return { label: "Connecting…", meta: "Local engine", tone: "loading" };
  const { model } = system;
  if (model.state === "ready") {
    return {
      label: `${model.label ?? "Chatterbox"} ready`,
      meta: `${model.device.toUpperCase()} · ${model.cached_voices} cached voice${
        model.cached_voices === 1 ? "" : "s"
      }`,
      tone: "ready",
    };
  }
  if (model.state === "loading") {
    return {
      label: "Loading model",
      meta: `${Math.round(model.loading_elapsed ?? 0)}s elapsed`,
      tone: "loading",
    };
  }
  if (model.state === "error") {
    return { label: "Model error", meta: "Check Settings", tone: "error" };
  }
  return { label: "Model idle", meta: "Loads on first generation", tone: "" };
}

export function App() {
  const location = useLocation();
  const [system, setSystem] = useState<SystemInfo | null>(null);
  const [online, setOnline] = useState(true);
  const refreshRef = useRef(0);

  const refresh = useCallback(async () => {
    const id = ++refreshRef.current;
    try {
      const next = await api.system();
      if (refreshRef.current === id) {
        setSystem(next);
        setOnline(true);
      }
    } catch {
      if (refreshRef.current === id) setOnline(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh, location.pathname]);

  useEffect(() => {
    const busy = system?.model.state === "loading";
    const timer = window.setInterval(() => {
      void refresh();
    }, busy ? 2000 : 15000);
    return () => window.clearInterval(timer);
  }, [refresh, system?.model.state]);

  const model = modelCopy(system);
  const voices = system?.counts.voices ?? 0;
  const generations = system?.counts.generations ?? 0;

  return (
    <div className="shell">
      <aside className="sidebar">
        <NavLink to="/" className="sidebar-brand" aria-label="Voxa home">
          <LogoMark size={32} />
          <span className="brand-copy">
            <span className="brand-name">Voxa</span>
            <span className="brand-sub">Local voice studio</span>
          </span>
        </NavLink>

        <nav className="nav" aria-label="Primary">
          <span className="nav-section-label">Workspace</span>
          {NAV.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) => `nav-item ${isActive ? "active" : ""}`}
              title={item.label}
            >
              <span className="nav-icon">
                <Icon name={item.icon} size={17} />
              </span>
              <span className="nav-label">{item.label}</span>
              {item.to === "/voices" && voices > 0 ? (
                <span className="nav-badge">{voices}</span>
              ) : null}
              {item.to === "/history" && generations > 0 ? (
                <span className="nav-badge">{generations > 99 ? "99+" : generations}</span>
              ) : null}
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-foot">
          <div className="model-card">
            <div className="model-line">
              <span className={`status-dot ${model.tone}`} />
              <span className="model-title">{online ? model.label : "Engine offline"}</span>
            </div>
            <div className="model-meta">
              {online ? model.meta : "Start the local server to reconnect"}
            </div>
            <NavLink to="/settings" className="model-link">
              Engine settings
              <Icon name="chevron-right" size={12} />
            </NavLink>
          </div>
          <p className="sidebar-note">
            <Icon name="shield" size={13} />
            <span>Audio and scripts stay on this computer. Nothing is uploaded.</span>
          </p>
        </div>
      </aside>

      <main className="main">
        <Outlet />
      </main>
    </div>
  );
}
