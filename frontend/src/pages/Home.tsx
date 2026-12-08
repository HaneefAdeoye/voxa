import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../api";
import type { Generation, SystemInfo } from "../types";
import { AudioPlayer } from "../components/AudioPlayer";
import { Icon } from "../components/Icons";
import { useToast } from "../components/Toasts";
import { formatBytes, formatDuration, timeAgo, truncate } from "../lib/format";

const BAR_HEIGHTS = [16, 30, 48, 26, 62, 82, 44, 58, 34, 70, 92, 52, 28, 56, 76, 40, 64, 22];

function modelSummary(system: SystemInfo | null): { label: string; tone: string } {
  if (!system) return { label: "Connecting", tone: "" };
  switch (system.model.state) {
    case "ready":
      return { label: "Model ready", tone: "ready" };
    case "loading":
      return { label: "Model loading", tone: "loading" };
    case "error":
      return { label: "Model error", tone: "error" };
    default:
      return { label: "Model idle", tone: "" };
  }
}

export function Home() {
  const toast = useToast();
  const [system, setSystem] = useState<SystemInfo | null>(null);
  const [recent, setRecent] = useState<Generation[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let alive = true;
    Promise.all([api.system(), api.generations(6)])
      .then(([nextSystem, generations]) => {
        if (!alive) return;
        setSystem(nextSystem);
        setRecent(generations.filter((item) => item.status === "completed").slice(0, 4));
      })
      .catch((error: unknown) => {
        if (alive && error instanceof ApiError) toast.error(error.message, "Could not load dashboard");
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [toast]);

  const model = modelSummary(system);
  const engineLabel = system?.model.label ?? "Chatterbox Nano";
  const device = system?.hardware.accelerated
    ? system.hardware.gpu ?? system.hardware.device.toUpperCase()
    : "CPU";

  return (
    <div className="page">
      <section className="hero">
        <div className="hero-copy">
          <span className="hero-badge">
            <Icon name="shield" size={12} />
            Private Â· On-device
          </span>
          <h1 className="hero-title">
            Give your words
            <br />
            a <em>human voice.</em>
          </h1>
          <p className="hero-lede">
            Clone a voice from a short recording, then turn English scripts into natural speech.
            Every model, sample and waveform stays on this computer.
          </p>
          <div className="hero-actions">
            <Link to="/studio" className="btn btn-primary btn-lg">
              <Icon name="sparkles" size={16} />
              Create speech
            </Link>
            <Link to="/voices?add=1" className="btn btn-ghost btn-lg">
              <Icon name="upload" size={16} />
              Add a voice
            </Link>
          </div>
          <div className="hero-meta">
            <span>
              <Icon name="cpu" size={13} /> Runs on {device}
            </span>
            <span>
              <Icon name="volume" size={13} /> WAV & MP3 export
            </span>
            <span>
              <Icon name="clock" size={13} /> No cloud, no account
            </span>
          </div>
        </div>

        <div className="hero-visual" aria-hidden="true">
          <div className="orb">
            <div className="orb-bars">
              {BAR_HEIGHTS.map((height, index) => (
                <span
                  key={index}
                  style={{ height: `${height}%`, animationDelay: `${index * 0.09}s` }}
                />
              ))}
            </div>
          </div>
          <span className="float-tag ft-1">
            <Icon name="mic" size={12} /> 14.5s reference
          </span>
          <span className="float-tag ft-2">
            <Icon name="cpu" size={12} /> {engineLabel.replace("Chatterbox ", "")} Â· 110M
          </span>
          <span className="float-tag ft-3">English Â· 24 kHz</span>
        </div>
      </section>

      <div className="stat-grid" style={{ marginTop: 14 }}>
        <div className="stat">
          <div className="stat-label">
            <Icon name="waveform" size={12} /> Voices
          </div>
          <div className="stat-value">{system ? system.counts.voices : loading ? "â€”" : 0}</div>
          <div className="stat-foot">saved voice references</div>
        </div>
        <div className="stat">
          <div className="stat-label">
            <Icon name="file-audio" size={12} /> Generations
          </div>
          <div className="stat-value">{system ? system.counts.generations : loading ? "â€”" : 0}</div>
          <div className="stat-foot">clips rendered locally</div>
        </div>
        <div className="stat">
          <div className="stat-label">
            <Icon name="folder" size={12} /> Storage
          </div>
          <div className="stat-value">{system ? formatBytes(system.storage.data_bytes) : "â€”"}</div>
          <div className="stat-foot">models, voices and audio</div>
        </div>
        <div className="stat">
          <div className="stat-label">
            <Icon name="cpu" size={12} /> Engine
          </div>
          <div className="stat-value" style={{ display: "flex", alignItems: "center", gap: 7 }}>
            <span className={`status-dot ${model.tone}`} />
            {model.label}
          </div>
          <div className="stat-foot">
            {engineLabel} Â· {device.toUpperCase()}
          </div>
        </div>
      </div>

      <section className="section">
        <div className="section-head">
          <h2 className="section-title">Recent generations</h2>
          <Link to="/history" className="section-link">
            View all <Icon name="arrow-right" size={13} />
          </Link>
        </div>
        <div className="panel panel-pad">
          {recent.length === 0 ? (
            <div className="spread" style={{ flexWrap: "wrap" }}>
              <div>
                <p style={{ fontSize: 13, fontWeight: 600 }}>Nothing generated yet</p>
                <p className="hint" style={{ marginTop: 3 }}>
                  Pick a saved voice, write a line, and your first clip will land here.
                </p>
              </div>
              <Link to="/studio" className="btn btn-sm btn-ghost">
                Open the studio <Icon name="chevron-right" size={13} />
              </Link>
            </div>
          ) : (
            <div className="recent-list">
              {recent.map((item) => (
                <div key={item.id} className="recent-item">
                  <div className="recent-main">
                    <div className="recent-voice">
                      {item.voice_name}
                      <span>Â· {timeAgo(item.created_at)}</span>
                    </div>
                    <div className="recent-text">{truncate(item.text, 120)}</div>
                  </div>
                  <div className="recent-side">
                    {item.audio_url ? (
                      <div className="recent-player">
                        <AudioPlayer
                          src={item.audio_url}
                          values={item.waveform}
                          compact
                        />
                      </div>
                    ) : null}
                    <span className="chip">{formatDuration(item.duration)}</span>
                    {item.download_wav_url ? (
                      <a
                        className="btn-icon"
                        href={item.download_wav_url}
                        aria-label={`Download ${item.voice_name} generation`}
                      >
                        <Icon name="download" size={15} />
                      </a>
                    ) : null}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </section>

      <section className="section">
        <div className="section-head">
          <h2 className="section-title">How it works</h2>
          <span className="hint">Three steps, zero uploads</span>
        </div>
        <div className="steps">
          <div className="step">
            <span className="step-index">01</span>
            <h3 className="step-title">Add a reference voice</h3>
            <p className="step-copy">
              Upload 10â€“20 seconds of clean speech. Voxa trims silence, checks noise, and saves the
              voice locally. Consent is required.
            </p>
          </div>
          <div className="step">
            <span className="step-index">02</span>
            <h3 className="step-title">Write an English script</h3>
            <p className="step-copy">
              Type or paste up to 200,000 characters. Long scripts are split into natural segments.
              Add [laugh] or [cough] tags for reactions.
            </p>
          </div>
          <div className="step">
            <span className="step-index">03</span>
            <h3 className="step-title">Generate and download</h3>
            <p className="step-copy">
              The model runs on your processor. Listen, then export a leveled WAV or a 160 kbps MP3
              whenever you need it.
            </p>
          </div>
        </div>
      </section>

      <div className="privacy-strip">
        <Icon name="shield" size={17} />
        <span>
          Recordings, scripts and generated audio never leave this machine. The engine is
          Chatterbox Nano / Turbo (MIT-licensed), running through PyTorch on {device}.
          {system ? ` Data folder: ${system.paths.data}.` : ""}
        </span>
      </div>
    </div>
  );
}

