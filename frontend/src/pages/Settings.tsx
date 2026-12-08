import { useEffect, useMemo, useState, type CSSProperties } from "react";
import { api, ApiError } from "../api";
import type { AppSettings, EngineId, SystemInfo } from "../types";
import { Icon } from "../components/Icons";
import { useToast } from "../components/Toasts";
import { formatBytes } from "../lib/format";

interface FormState {
  engine: EngineId;
  speed: number;
  temperature: number;
  pauseMs: number;
  normalize: boolean;
  confirmDelete: boolean;
}

function fromSettings(settings: AppSettings): FormState {
  return {
    engine: settings.default_engine,
    speed: settings.default_speed,
    temperature: settings.default_temperature,
    pauseMs: settings.default_pause_ms,
    normalize: settings.normalize_output,
    confirmDelete: settings.confirm_delete,
  };
}

function sliderFill(value: number, min: number, max: number): CSSProperties {
  return { "--fill": `${((value - min) / (max - min)) * 100}%` } as CSSProperties;
}

function stateTone(state: SystemInfo["model"]["state"]): string {
  if (state === "ready") return "ready";
  if (state === "loading") return "loading";
  if (state === "error") return "error";
  return "";
}

export function Settings() {
  const toast = useToast();
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [form, setForm] = useState<FormState | null>(null);
  const [system, setSystem] = useState<SystemInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [modelBusy, setModelBusy] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    Promise.all([api.settings(), api.system()])
      .then(([nextSettings, nextSystem]) => {
        if (!alive) return;
        setSettings(nextSettings);
        setForm(fromSettings(nextSettings));
        setSystem(nextSystem);
        setFailed(null);
      })
      .catch((error: unknown) => {
        if (alive) {
          setFailed(error instanceof ApiError ? error.message : "Settings could not be loaded.");
        }
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    if (system?.model.state !== "loading") return;
    const timer = window.setInterval(async () => {
      try {
        const next = await api.system();
        setSystem(next);
      } catch {
        /* keep polling quietly */
      }
    }, 2000);
    return () => window.clearInterval(timer);
  }, [system?.model.state]);

  const dirty = useMemo(() => {
    if (!settings || !form) return false;
    return (
      form.engine !== settings.default_engine ||
      Math.abs(form.speed - settings.default_speed) > 0.001 ||
      Math.abs(form.temperature - settings.default_temperature) > 0.001 ||
      form.pauseMs !== settings.default_pause_ms ||
      form.normalize !== settings.normalize_output ||
      form.confirmDelete !== settings.confirm_delete
    );
  }, [settings, form]);

  const save = async () => {
    if (!form || !settings) return;
    setSaving(true);
    try {
      const next = await api.updateSettings({
        default_engine: form.engine,
        default_speed: form.speed,
        default_temperature: form.temperature,
        default_pause_ms: form.pauseMs,
        normalize_output: form.normalize,
        confirm_delete: form.confirmDelete,
      });
      setSettings(next);
      setForm(fromSettings(next));
      toast.success("New generations will use these defaults.", "Defaults saved");
    } catch (error) {
      toast.error(
        error instanceof ApiError ? error.message : "The defaults could not be saved.",
        "Save failed",
      );
    } finally {
      setSaving(false);
    }
  };

  const loadModel = async () => {
    if (!form) return;
    setModelBusy(true);
    try {
      const status = await api.loadModel(form.engine);
      setSystem((current) => (current ? { ...current, model: status } : current));
      toast.info("The model is loading in the background. First load can take a minute.", "Preparing model");
    } catch (error) {
      toast.error(
        error instanceof ApiError ? error.message : "The model could not be loaded.",
        "Model not started",
      );
    } finally {
      setModelBusy(false);
    }
  };

  const unloadModel = async () => {
    setModelBusy(true);
    try {
      await api.unloadModel();
      const next = await api.system();
      setSystem(next);
      toast.success("Model unloaded. Memory is available for other apps.", "Model released");
    } catch (error) {
      toast.error(
        error instanceof ApiError ? error.message : "The model could not be unloaded.",
        "Unload failed",
      );
    } finally {
      setModelBusy(false);
    }
  };

  const openFolder = async (kind: "data" | "models") => {
    try {
      const result = await api.openFolder(kind);
      toast.info(result.path, "Folder opened");
    } catch (error) {
      toast.error(
        error instanceof ApiError ? error.message : "The folder could not be opened.",
        "Folder unavailable",
      );
    }
  };

  const refreshStatus = async () => {
    try {
      setSystem(await api.system());
    } catch (error) {
      if (error instanceof ApiError) toast.error(error.message, "Status unavailable");
    }
  };

  if (loading) {
    return (
      <div className="page">
        <div className="gen-list">
          {[0, 1, 2].map((index) => (
            <div key={index} className="skeleton" style={{ height: 150 }} />
          ))}
        </div>
      </div>
    );
  }

  if (failed || !system || !form) {
    return (
      <div className="page">
        <header className="page-head">
          <div className="page-head-copy">
            <span className="eyebrow">Settings</span>
            <h1 className="page-title">Setup</h1>
          </div>
        </header>
        <div className="notice notice-error">
          <Icon name="alert" size={15} />
          <span>{failed ?? "Settings could not be loaded."}</span>
        </div>
      </div>
    );
  }

  const model = system.model;
  const storage = system.storage;
  const totalBytes = Math.max(storage.data_bytes, 1);
  const device = system.hardware.accelerated
    ? system.hardware.gpu ?? system.hardware.device.toUpperCase()
    : "CPU";

  const storageRows = [
    { label: "Model cache", bytes: storage.models_bytes, color: "var(--accent)" },
    { label: "Voice library", bytes: storage.voices_bytes, color: "#8ec5ff" },
    { label: "Generations", bytes: storage.generations_bytes, color: "#f0c48a" },
    { label: "Temporary uploads", bytes: storage.temp_bytes, color: "#c7a6ff" },
    { label: "Database", bytes: storage.database_bytes, color: "#9aa3a5" },
  ];

  const infoItems = [
    { label: "Processor", value: system.hardware.cpu, hint: system.hardware.cpu },
    {
      label: "Cores",
      value: `${system.hardware.physical_cores} physical / ${system.hardware.logical_cores} threads`,
      hint: undefined,
    },
    {
      label: "Memory",
      value: `${system.hardware.available_ram_gb} GB free of ${system.hardware.total_ram_gb} GB`,
      hint: undefined,
    },
    { label: "Accelerator", value: device, hint: undefined },
    { label: "Python", value: system.runtime.python, hint: undefined },
    { label: "PyTorch", value: system.runtime.torch ?? "Not detected", hint: undefined },
    {
      label: "Transformers",
      value: system.runtime.transformers ?? "Not detected",
      hint: undefined,
    },
    { label: "FFmpeg", value: system.ffmpeg ?? "Not found", hint: undefined },
    { label: "Platform", value: system.runtime.platform, hint: system.runtime.platform },
  ];

  return (
    <div className="page">
      <header className="page-head">
        <div className="page-head-copy">
          <span className="eyebrow">Settings</span>
          <h1 className="page-title">Setup & storage</h1>
          <p className="page-lede">
            Choose which open-source model loads, set generation defaults, and see exactly where
            Voxa keeps its files on this computer.
          </p>
        </div>
        <div className="head-actions">
          <button type="button" className="btn btn-ghost" onClick={() => void refreshStatus()}>
            <Icon name="refresh" size={15} />
            Refresh status
          </button>
        </div>
      </header>

      <div className="settings-stack">
        <section className="panel settings-section">
          <div className="settings-section-head">
            <div>
              <h2 className="settings-section-title">
                <Icon name="cpu" size={16} />
                Speech model
              </h2>
              <p className="settings-section-sub">
                Only one model stays in memory at a time. Nano is the better fit for this CPU; Turbo
                adds detail at roughly half the speed. Both are MIT-licensed and run fully offline
                once cached.
              </p>
            </div>
          </div>

          <div className="engine-grid">
            {system.engines.map((engineInfo) => {
              const active = form.engine === engineInfo.id;
              return (
                <button
                  key={engineInfo.id}
                  type="button"
                  className={`engine-card ${active ? "active" : ""}`}
                  onClick={() => setForm((current) => (current ? { ...current, engine: engineInfo.id } : current))}
                  aria-pressed={active}
                >
                  <div className="engine-top">
                    <Icon
                      name="check"
                      size={13}
                      style={{ color: active ? "var(--accent)" : "var(--faint)", opacity: active ? 1 : 0.4 }}
                    />
                    <span className="engine-name">{engineInfo.label}</span>
                    <span className="engine-size">{engineInfo.parameters}</span>
                  </div>
                  <p className="engine-desc">{engineInfo.description}</p>
                  <div className="engine-tags">
                    {engineInfo.recommended ? <span className="chip chip-accent">Recommended</span> : null}
                    <span className="chip">{engineInfo.quality} quality</span>
                    <span className="chip">{engineInfo.speed}</span>
                  </div>
                </button>
              );
            })}
          </div>

          <div className="notice" style={{ marginTop: 12 }}>
            <span className={`status-dot ${stateTone(model.state)}`} style={{ marginTop: 5 }} />
            <div style={{ minWidth: 0, flex: 1 }}>
              <div style={{ color: "var(--text-soft)", fontWeight: 600, fontSize: 12 }}>
                {model.state === "ready"
                  ? `${model.label} is loaded on ${model.device.toUpperCase()}`
                  : model.state === "loading"
                    ? "Loading the model"
                    : model.state === "error"
                      ? "The model could not load"
                      : "No model in memory"}
              </div>
              <div style={{ marginTop: 2, fontSize: 11.5, color: "var(--faint)" }}>
                {model.state === "ready"
                  ? `Ready since ${new Date(model.loaded_at ?? Date.now()).toLocaleTimeString()}${
                      model.load_seconds ? ` · loaded in ${Math.round(model.load_seconds)}s` : ""
                    } · ${model.cached_voices} cached voice${
                      model.cached_voices === 1 ? "" : "s"
                    }`
                  : model.state === "loading"
                    ? `First load reads from the local cache. ${Math.round(model.loading_elapsed ?? 0)}s elapsed.`
                    : model.state === "error"
                      ? model.error ?? "Check the console log for details."
                      : "It loads automatically on the first generation. You can pre-load it now to avoid the wait."}
              </div>
              {model.state === "ready" && model.engine !== form.engine ? (
                <div style={{ marginTop: 5, fontSize: 11, color: "var(--warn)" }}>
                  Selected engine differs from the loaded one. It switches when you load it or start
                  a generation.
                </div>
              ) : null}
            </div>
            <div className="row" style={{ flex: "none" }}>
              {model.state === "ready" ? (
                <button
                  type="button"
                  className="btn btn-sm btn-ghost"
                  onClick={() => void unloadModel()}
                  disabled={modelBusy}
                >
                  {modelBusy ? <Icon name="loader" size={14} className="spin" /> : null}
                  Unload
                </button>
              ) : (
                <button
                  type="button"
                  className="btn btn-sm btn-primary"
                  onClick={() => void loadModel()}
                  disabled={modelBusy || model.state === "loading"}
                >
                  {modelBusy || model.state === "loading" ? (
                    <Icon name="loader" size={14} className="spin" />
                  ) : (
                    <Icon name="zap" size={14} />
                  )}
                  {model.state === "loading" ? "Loading…" : "Load model"}
                </button>
              )}
            </div>
          </div>
        </section>

        <section className="panel settings-section">
          <div className="settings-section-head">
            <div>
              <h2 className="settings-section-title">
                <Icon name="settings" size={16} />
                Generation defaults
              </h2>
              <p className="settings-section-sub">
                These values pre-fill the studio. You can still change them per generation without
                touching these defaults.
              </p>
            </div>
          </div>

          <div className="setting-row">
            <div className="setting-copy">
              <div className="setting-title">Speed</div>
              <div className="setting-sub">Tempo adjustment applied after generation. Pitch is preserved.</div>
            </div>
            <div className="setting-control wide">
              <input
                className="range"
                type="range"
                min={0.8}
                max={1.2}
                step={0.05}
                value={form.speed}
                style={sliderFill(form.speed, 0.8, 1.2)}
                onChange={(event) =>
                  setForm((current) =>
                    current ? { ...current, speed: Number(event.currentTarget.value) } : current,
                  )
                }
              />
              <span className="setting-value">{form.speed.toFixed(2)}×</span>
            </div>
          </div>

          <div className="setting-row">
            <div className="setting-copy">
              <div className="setting-title">Temperature</div>
              <div className="setting-sub">Lower is steadier; higher varies intonation and timing.</div>
            </div>
            <div className="setting-control wide">
              <input
                className="range"
                type="range"
                min={0.3}
                max={1.1}
                step={0.05}
                value={form.temperature}
                style={sliderFill(form.temperature, 0.3, 1.1)}
                onChange={(event) =>
                  setForm((current) =>
                    current
                      ? { ...current, temperature: Number(event.currentTarget.value) }
                      : current,
                  )
                }
              />
              <span className="setting-value">{form.temperature.toFixed(2)}</span>
            </div>
          </div>

          <div className="setting-row">
            <div className="setting-copy">
              <div className="setting-title">Pause between segments</div>
              <div className="setting-sub">Silence inserted where the script is split for long text.</div>
            </div>
            <div className="setting-control wide">
              <input
                className="range"
                type="range"
                min={0}
                max={600}
                step={30}
                value={form.pauseMs}
                style={sliderFill(form.pauseMs, 0, 600)}
                onChange={(event) =>
                  setForm((current) =>
                    current ? { ...current, pauseMs: Number(event.currentTarget.value) } : current,
                  )
                }
              />
              <span className="setting-value">{form.pauseMs} ms</span>
            </div>
          </div>

          <div className="setting-row">
            <div className="setting-copy">
              <div className="setting-title">Normalize loudness</div>
              <div className="setting-sub">
                Apply −16 LUFS loudness normalization and a −1.5 dB true-peak ceiling to new clips.
              </div>
            </div>
            <div className="setting-control">
              <label className="switch">
                <input
                  type="checkbox"
                  checked={form.normalize}
                  onChange={(event) =>
                    setForm((current) =>
                      current ? { ...current, normalize: event.currentTarget.checked } : current,
                    )
                  }
                />
                <span className="switch-track" />
              </label>
            </div>
          </div>

          <div className="setting-row">
            <div className="setting-copy">
              <div className="setting-title">Confirm before deleting</div>
              <div className="setting-sub">
                Show a confirmation dialog before removing a voice or a generation.
              </div>
            </div>
            <div className="setting-control">
              <label className="switch">
                <input
                  type="checkbox"
                  checked={form.confirmDelete}
                  onChange={(event) =>
                    setForm((current) =>
                      current ? { ...current, confirmDelete: event.currentTarget.checked } : current,
                    )
                  }
                />
                <span className="switch-track" />
              </label>
            </div>
          </div>

          <div className="settings-actions">
            <span className="hint" style={{ marginRight: "auto" }}>
              {dirty ? "Unsaved changes" : "All defaults saved"}
            </span>
            <button
              type="button"
              className="btn btn-sm btn-primary"
              onClick={() => void save()}
              disabled={!dirty || saving}
            >
              {saving ? <Icon name="loader" size={14} className="spin" /> : <Icon name="check" size={14} />}
              Save defaults
            </button>
          </div>
        </section>

        <section className="panel settings-section">
          <div className="settings-section-head">
            <div>
              <h2 className="settings-section-title">
                <Icon name="folder" size={16} />
                Local storage
              </h2>
              <p className="settings-section-sub">
                {formatBytes(storage.data_bytes)} used in total. Model weights dominate the first
                download; voice and audio files are small by comparison.
              </p>
            </div>
            <div className="row" style={{ flex: "none" }}>
              <button type="button" className="btn btn-sm btn-ghost" onClick={() => void openFolder("data")}>
                <Icon name="folder" size={14} />
                Data folder
              </button>
              <button type="button" className="btn btn-sm btn-ghost" onClick={() => void openFolder("models")}>
                <Icon name="download" size={14} />
                Models
              </button>
            </div>
          </div>

          <div className="storage-list">
            {storageRows.map((row) => (
              <div key={row.label} className="storage-row">
                <div className="storage-head">
                  <span className="storage-name">
                    <span className="storage-swatch" style={{ background: row.color }} />
                    {row.label}
                  </span>
                  <span className="storage-size">{formatBytes(row.bytes)}</span>
                </div>
                <div className="storage-bar">
                  <div
                    className="storage-fill"
                    style={{
                      width: `${Math.max(row.bytes > 0 ? 1 : 0, (row.bytes / totalBytes) * 100)}%`,
                      background: row.color,
                    }}
                  />
                </div>
              </div>
            ))}
          </div>

          <div className="divider" />

          <div className="path-list">
            <div className="path-row">
              <span className="path-label">Data</span>
              <span className="path-code" title={system.paths.data}>
                {system.paths.data}
              </span>
            </div>
            <div className="path-row">
              <span className="path-label">Models</span>
              <span className="path-code" title={system.paths.models}>
                {system.paths.models}
              </span>
            </div>
            <div className="path-row">
              <span className="path-label">Library</span>
              <span className="path-code" title={system.paths.database}>
                {system.paths.database}
              </span>
            </div>
          </div>
        </section>

        <section className="panel settings-section">
          <div className="settings-section-head">
            <div>
              <h2 className="settings-section-title">
                <Icon name="cpu" size={16} />
                This computer
              </h2>
              <p className="settings-section-sub">
                Voxa selects CUDA, Apple Metal or CPU automatically when a model loads. This machine
                is currently using {device}.
              </p>
            </div>
          </div>

          <div className="info-grid">
            {infoItems.map((item) => (
              <div key={item.label} className="info-item">
                <div className="info-label">{item.label}</div>
                <div className="info-value" title={item.hint ?? item.value}>
                  {item.value}
                </div>
              </div>
            ))}
          </div>

          <div className="divider" />

          <div className="spread" style={{ alignItems: "flex-start", flexWrap: "wrap" }}>
            <div style={{ maxWidth: "66ch" }}>
              <div className="row" style={{ marginBottom: 6 }}>
                <span className="chip chip-accent">{system.app.name} {system.app.version}</span>
                <span className="chip">Offline ready</span>
                <span className="chip">MIT models</span>
              </div>
              <p className="hint" style={{ lineHeight: 1.65 }}>
                Voice cloning and speech synthesis run through Chatterbox Nano / Turbo by Resemble AI,
                under the MIT licence. No account, API key or cloud service is involved. Generated
                audio carries an imperceptible Perth watermark so it can be identified as synthetic.
                Only clone a voice you own or have explicit permission to use.
              </p>
            </div>
            <div className="hint" style={{ textAlign: "right" }}>
              <div>Models cached: {formatBytes(storage.models_bytes)}</div>
              <div>Voices: {system.counts.voices}</div>
              <div>Generations: {system.counts.generations}</div>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
