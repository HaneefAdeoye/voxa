import { useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { Link, useLocation } from "react-router-dom";
import { api, ApiError } from "../api";
import type {
  AppSettings,
  EngineId,
  Generation,
  SystemInfo,
  Validation,
  Voice,
} from "../types";
import { AudioPlayer } from "../components/AudioPlayer";
import { Icon } from "../components/Icons";
import { useToast } from "../components/Toasts";
import { VoicePicker } from "../components/VoicePicker";
import {
  estimateGenerationSeconds,
  estimateSpeechSeconds,
  formatDuration,
  formatEstimate,
  truncate,
} from "../lib/format";
import { REACTION_TAGS, autoTagScript, type ReactionTag } from "../lib/tagging";

const MAX_TEXT_CHARS = 200_000;
const NEAR_LIMIT = Math.floor(MAX_TEXT_CHARS * 0.98);

function sliderFill(value: number, min: number, max: number): CSSProperties {
  const percent = ((value - min) / (max - min)) * 100;
  return { "--fill": `${percent}%` } as CSSProperties;
}

export function Studio() {
  const toast = useToast();
  const location = useLocation();
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const textareaUsedRef = useRef(false);
  const resultRef = useRef<HTMLDivElement>(null);
  const checkRef = useRef(0);
  const startedAtRef = useRef<number | null>(null);

  const [voices, setVoices] = useState<Voice[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loadingVoices, setLoadingVoices] = useState(true);
  const [system, setSystem] = useState<SystemInfo | null>(null);

  const [text, setText] = useState(() => sessionStorage.getItem("voxa.draft") ?? "");
  const textRef = useRef(text);
  const warmRef = useRef<EngineId | null>(null);
  const [validation, setValidation] = useState<Validation | null>(null);
  const [checking, setChecking] = useState(false);

  const [engine, setEngine] = useState<EngineId>("nano");
  const [speed, setSpeed] = useState(1);
  const [temperature, setTemperature] = useState(0.8);
  const [pauseMs, setPauseMs] = useState(180);
  const [normalize, setNormalize] = useState(true);

  const [active, setActive] = useState<Generation | null>(null);
  const [starting, setStarting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [now, setNow] = useState(Date.now());

  useEffect(() => {
    const timer = window.setInterval(() => {
      api
        .system()
        .then((next) => setSystem(next))
        .catch(() => undefined);
    }, 12000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    let alive = true;
    Promise.all([api.voices(), api.settings(), api.system()])
      .then(([nextVoices, settings, nextSystem]: [Voice[], AppSettings, SystemInfo]) => {
        if (!alive) return;
        setVoices(nextVoices);
        setSystem(nextSystem);
        setEngine(settings.default_engine);
        setSpeed(settings.default_speed);
        setTemperature(settings.default_temperature);
        setPauseMs(settings.default_pause_ms);
        setNormalize(settings.normalize_output);
        const wanted = new URLSearchParams(location.search).get("voice");
        const chosen =
          nextVoices.find((voice) => voice.id === wanted)?.id ?? nextVoices[0]?.id ?? null;
        setSelectedId(chosen);
      })
      .catch((error: unknown) => {
        if (alive && error instanceof ApiError) {
          toast.error(error.message, "Could not load the studio");
        }
      })
      .finally(() => {
        if (alive) setLoadingVoices(false);
      });
    return () => {
      alive = false;
    };
  }, [location.search, toast]);

  useEffect(() => {
    sessionStorage.setItem("voxa.draft", text);
    textRef.current = text;
  }, [text]);

  useEffect(() => {
    const trimmed = text.trim();
    if (!trimmed) {
      setValidation(null);
      setChecking(false);
      return;
    }
    const requestId = ++checkRef.current;
    setChecking(true);
    const timer = window.setTimeout(async () => {
      try {
        const result = await api.validateText(text);
        if (checkRef.current !== requestId) return;
        setValidation(result);
      } catch {
        if (checkRef.current !== requestId) return;
        setValidation(null);
      } finally {
        if (checkRef.current === requestId) setChecking(false);
      }
    }, 380);
    return () => window.clearTimeout(timer);
  }, [text]);

  useEffect(() => {
    if (!text.trim() || !selectedId || loadingVoices || !system) return;
    if (system.model.state !== "not_loaded") return;
    if (warmRef.current === engine) return;
    // Warm the model while the person writes, so pressing Generate does not
    // sit through the cold load. One attempt per engine; the debounce avoids
    // starting on a single keystroke and a failed load does not retry forever.
    const timer = window.setTimeout(() => {
      warmRef.current = engine;
      api
        .loadModel(engine)
        .then((model) => setSystem((current) => (current ? { ...current, model } : current)))
        .catch(() => undefined);
    }, 1800);
    return () => window.clearTimeout(timer);
  }, [text, engine, selectedId, loadingVoices, system]);

  useEffect(() => {
    if (!active || (active.status !== "completed" && active.status !== "failed")) return;
    api
      .system()
      .then((next) => setSystem(next))
      .catch(() => undefined);
  }, [active?.status]);

  useEffect(() => {
    if (!active || active.status === "completed" || active.status === "failed") return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [active?.id, active?.status]);

  useEffect(() => {
    if (!active) return;
    if (active.status === "completed" || active.status === "failed") return;
    const generationId = active.id;
    let cancelled = false;
    let timer = 0;

    const tick = async () => {
      try {
        const next = await api.generation(generationId);
        if (cancelled) return;
        setActive(next);
        if (next.status === "completed") {
          toast.success(
            `${formatDuration(next.duration)} of speech is ready to play and download.`,
            "Generation complete",
          );
          return;
        }
        if (next.status === "failed") {
          toast.error(next.error ?? "The generation stopped unexpectedly.", "Generation failed");
          return;
        }
        timer = window.setTimeout(tick, 1100);
      } catch {
        if (!cancelled) timer = window.setTimeout(tick, 2400);
      }
    };

    timer = window.setTimeout(tick, 700);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [active?.id, active?.status, toast]);

  const selectedVoice = useMemo(
    () => voices.find((voice) => voice.id === selectedId) ?? null,
    [voices, selectedId],
  );

  const words = validation?.word_count ?? (text.trim() ? text.trim().split(/\s+/).length : 0);
  const speechSeconds = estimateSpeechSeconds(words);
  const modelReady = system?.model.state === "ready" && system.model.engine === engine;
  const voiceCached = modelReady && (system?.model.cached_voices ?? 0) > 0;
  const estimate = estimateGenerationSeconds(words, engine, Boolean(modelReady), voiceCached);

  const running = active?.status === "queued" || active?.status === "running";
  const elapsed = active
    ? Math.max(
        0,
        Math.round((now - (startedAtRef.current ?? Date.parse(active.created_at))) / 1000),
      )
    : 0;

  let blocked: string | null = null;
  if (!selectedId || !selectedVoice) blocked = "Add a voice to the library before generating.";
  else if (!text.trim()) blocked = "Write an English script to generate speech.";
  else if (checking || !validation) blocked = "Checking the script…";
  else if (!validation.valid) blocked = validation.reason;
  else if (running) blocked = "A generation is already running. Wait for it to finish.";

  const applyText = (next: string) => {
    textRef.current = next;
    setText(next);
  };

  const insertTag = (tag: ReactionTag) => {
    const node = textareaRef.current;
    const current = textRef.current;
    const start = node && textareaUsedRef.current ? node.selectionStart : current.length;
    const end = node && textareaUsedRef.current ? node.selectionEnd : start;
    const before = current.slice(0, start);
    const after = current.slice(end);
    const lead = before.length > 0 && !/\s$/.test(before) ? " " : "";
    const trail = after.length > 0 && !/^[\s.,!?;:]/.test(after) ? " " : "";
    const inserted = `${lead}${tag}${trail}`;
    applyText(before + inserted + after);
    window.requestAnimationFrame(() => {
      const element = textareaRef.current;
      if (!element) return;
      element.focus();
      const caret = start + inserted.length;
      element.setSelectionRange(caret, caret);
    });
  };

  const autoTag = () => {
    const before = textRef.current;
    const result = autoTagScript(before);
    if (result.insertions.length === 0) {
      toast.info(
        "No laughter or cough cues were found. Add a tag manually where the voice should react.",
        "Nothing to auto-tag",
      );
      return;
    }
    applyText(result.text);
    const count = result.insertions.length;
    toast.success(
      `${count} reaction ${count === 1 ? "tag was" : "tags were"} added after matching sentences. Review them before generating.`,
      "Auto-tag complete",
      {
        label: "Undo",
        onClick: () => {
          if (textRef.current !== result.text) {
            toast.info("The script changed after auto-tagging, so it was left as it is.");
            return;
          }
          applyText(before);
          toast.info("The auto-tag changes were undone.");
        },
      },
    );
  };

  const generate = async () => {
    if (!selectedId || !validation?.valid || starting || running) return;
    setStarting(true);
    setSubmitError(null);
    setNow(Date.now());
    try {
      const generation = await api.createGeneration({
        voice_id: selectedId,
        text,
        engine,
        speed,
        temperature,
        pause_ms: pauseMs,
        normalize_output: normalize,
      });
      startedAtRef.current = Date.now();
      setActive(generation);
      window.setTimeout(() => {
        resultRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }, 80);
    } catch (error) {
      const message =
        error instanceof ApiError ? error.message : "The generation could not be started.";
      setSubmitError(message);
      toast.error(message, "Could not start generation");
    } finally {
      setStarting(false);
    }
  };

  const statusChip = modelReady ? (
    <span className="chip chip-good">
      <span className="status-dot ready" style={{ width: 5, height: 5 }} />
      Model ready
    </span>
  ) : system?.model.state === "loading" ? (
    <span className="chip chip-warn">
      <span className="status-dot loading" style={{ width: 5, height: 5 }} />
      Loading model
    </span>
  ) : (
    <span className="chip">Model idle</span>
  );

  const resultBody = () => {
    if (starting && !active) {
      return (
        <div className="result-running">
          <div className="run-stage">
            <Icon name="loader" size={15} className="spin" />
            Starting generation
            <span className="run-percent">queued</span>
          </div>
          <div className="progress">
            <div className="progress-fill" style={{ width: "4%" }} />
          </div>
          <div className="run-hint">
            The request is queued. Audio appears here as soon as the model finishes.
          </div>
        </div>
      );
    }

    if (active && running) {
      return (
        <div className="result-running">
          <div className="run-stage">
            <Icon name="loader" size={15} className="spin" />
            {active.stage}
            <span className="run-percent">{Math.round(active.progress)}%</span>
          </div>
          <div className="progress">
            <div className="progress-fill" style={{ width: `${Math.max(3, active.progress)}%` }} />
          </div>
          <div className="run-meta">
            <span>{elapsed}s elapsed</span>
            <span>
              {active.settings.chunks
                ? `${active.settings.chunks} segment${active.settings.chunks === 1 ? "" : "s"}`
                : "Preparing"}
            </span>
          </div>
          <div className="run-hint">
            Generation runs on this CPU and continues if you switch pages. The model warms while
            you write; the very first run can still take a minute to load.
          </div>
        </div>
      );
    }

    if (active && active.status === "completed") {
      return (
        <div className="result-done">
          <div>
            <div className="done-title">
              <Icon name="check" size={16} style={{ color: "var(--accent)" }} />
              Speech ready
            </div>
            <div className="done-meta">
              <span className="chip chip-accent">{active.voice_name}</span>
              <span className="chip">{active.engine === "nano" ? "Nano" : "Turbo"}</span>
              <span className="chip">{formatDuration(active.duration)}</span>
            </div>
          </div>

          {active.audio_url ? (
            <AudioPlayer src={active.audio_url} values={active.waveform} label="Generated speech" />
          ) : null}

          <div className="result-metrics">
            <div className="rmetric">
              <div className="rmetric-label">Audio</div>
              <div className="rmetric-value">{formatDuration(active.duration)}</div>
            </div>
            <div className="rmetric">
              <div className="rmetric-label">Rendered in</div>
              <div className="rmetric-value">
                {active.generation_seconds ? `${Math.round(active.generation_seconds)}s` : "—"}
              </div>
            </div>
            <div className="rmetric">
              <div className="rmetric-label">Realtime</div>
              <div className="rmetric-value">
                {active.rtf ? `${active.rtf.toFixed(2)}×` : "—"}
              </div>
            </div>
          </div>

          <div className="result-script">{truncate(active.text, 240)}</div>

          <div className="download-row">
            <a className="btn btn-primary" href={active.download_wav_url ?? "#"}>
              <Icon name="download" size={15} />
              Download WAV
            </a>
            <a className="btn btn-ghost" href={active.download_mp3_url ?? "#"}>
              <Icon name="download" size={15} />
              MP3 · 160 kbps
            </a>
          </div>
          <div className="spread">
            <Link to="/history" className="link-btn">
              View in history <Icon name="chevron-right" size={12} />
            </Link>
            <span className="hint">Saved automatically</span>
          </div>
        </div>
      );
    }

    if (active?.status === "failed" || submitError) {
      const message =
        active?.status === "failed"
          ? active.error ?? "The generation stopped unexpectedly."
          : submitError ?? "The generation could not be started.";
      return (
        <div className="result-error">
          <span className="result-error-icon">
            <Icon name="alert" size={20} />
          </span>
          <p className="result-error-title">Generation failed</p>
          <p className="result-error-copy">{message}</p>
          <div className="row" style={{ marginTop: 8 }}>
            <button
              type="button"
              className="btn btn-sm btn-ghost"
              onClick={() => {
                setActive(null);
                setSubmitError(null);
              }}
            >
              Dismiss
            </button>
            <button
              type="button"
              className="btn btn-sm btn-primary"
              onClick={() => void generate()}
              disabled={Boolean(blocked) || starting}
            >
              <Icon name="refresh" size={13} />
              Try again
            </button>
          </div>
        </div>
      );
    }

    return (
      <div className="result-idle">
        <span className="result-idle-art">
          <Icon name="waveform" size={30} />
        </span>
        <p className="result-idle-title">Your audio will appear here</p>
        <p className="result-idle-copy">
          Choose a voice, write a script, and press Generate. The clip is saved to history
          automatically.
        </p>
      </div>
    );
  };

  return (
    <div className="page">
      <header className="page-head">
        <div className="page-head-copy">
          <span className="eyebrow">Text to speech</span>
          <h1 className="page-title">The studio</h1>
          <p className="page-lede">
            English scripts only. Long text is split at sentence boundaries, rendered segment by
            segment, then joined with natural pauses and leveled for playback.
          </p>
        </div>
        <div className="head-actions">
          {statusChip}
        </div>
      </header>

      <div className="studio-grid">
        <div className="studio-col">
          <div className="panel composer">
            <div className="composer-top">
              <div className="field">
                <div className="label">
                  Voice
                  <Link to="/voices" className="label-note" style={{ color: "var(--muted)" }}>
                    Manage library
                  </Link>
                </div>
                <VoicePicker
                  voices={voices}
                  value={selectedId}
                  onChange={setSelectedId}
                  loading={loadingVoices}
                />
                {selectedVoice ? (
                  <div style={{ marginTop: 8 }}>
                    <AudioPlayer src={selectedVoice.sample_url} values={selectedVoice.waveform} compact />
                  </div>
                ) : null}
              </div>

              <div className="field">
                <label className="label" htmlFor="script">
                  Script
                  <span className="label-note">
                    English · {MAX_TEXT_CHARS.toLocaleString()} character limit
                  </span>
                </label>
                <textarea
                  id="script"
                  ref={textareaRef}
                  className="textarea composer-textarea"
                  value={text}
                  maxLength={MAX_TEXT_CHARS}
                  spellCheck
                  placeholder="Write what the voice should say. Punctuation shapes the pacing: commas breathe, full stops land. Paragraph breaks add a longer pause."
                  onFocus={() => {
                    textareaUsedRef.current = true;
                  }}
                  onChange={(event) => applyText(event.currentTarget.value)}
                  onKeyDown={(event) => {
                    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
                      event.preventDefault();
                      if (!blocked) void generate();
                    }
                  }}
                />

                <div className="composer-foot">
                  <div className="composer-counts">
                    <span className={text.length > NEAR_LIMIT ? "over" : ""}>
                      {text.length.toLocaleString()}/{MAX_TEXT_CHARS.toLocaleString()}
                    </span>
                    <span>{words} words</span>
                    <span>~{formatDuration(speechSeconds)} audio</span>
                  </div>
                  {checking ? (
                    <span className="english-badge checking">
                      <Icon name="loader" size={12} className="spin" /> Checking
                    </span>
                  ) : validation?.valid ? (
                    <span className="english-badge ok">
                      <Icon name="check" size={12} /> English ·{" "}
                      {validation.chunks} segment{validation.chunks === 1 ? "" : "s"}
                    </span>
                  ) : validation && !validation.valid ? (
                    <span className="english-badge bad">
                      <Icon name="alert" size={12} /> Not accepted
                    </span>
                  ) : null}
                </div>

                <div className="tag-hint">
                  <span className="tag-hint-label">Add a reaction at the cursor:</span>
                  {REACTION_TAGS.map((tag) => (
                    <button
                      key={tag}
                      type="button"
                      className="tag"
                      onClick={() => insertTag(tag)}
                      title={`Insert ${tag} at the cursor`}
                    >
                      {tag}
                    </button>
                  ))}
                  <button
                    type="button"
                    className="tag tag-auto"
                    onClick={autoTag}
                    title="Scan for laughter and cough cues and add a reaction after each matching sentence"
                  >
                    <Icon name="sparkles" size={11} />
                    Auto-tag
                  </button>
                  <span className="tag-hint-note">tags are spoken as sounds, not words</span>
                </div>

                {validation && !validation.valid && !checking ? (
                  <div className="notice notice-error" style={{ marginTop: 10 }}>
                    <Icon name="alert" size={14} />
                    <span>{validation.reason}</span>
                  </div>
                ) : null}
              </div>
            </div>

            <div className="controls">
              <div className="control-grid">
                <div className="control">
                  <div className="control-head">
                    <span className="control-label">Engine</span>
                    {engine === "nano" ? (
                      <span className="chip chip-accent" style={{ height: 19, fontSize: 9 }}>
                        Recommended
                      </span>
                    ) : null}
                  </div>
                  <select
                    className="select"
                    value={engine}
                    onChange={(event) => setEngine(event.currentTarget.value as EngineId)}
                  >
                    <option value="nano">Chatterbox Nano · 110M</option>
                    <option value="turbo">Chatterbox Turbo · 350M</option>
                  </select>
                  <p className="control-note">
                    {engine === "nano"
                      ? "Fastest on this CPU, with strong similarity."
                      : "Richer detail, but roughly twice as slow on this machine."}
                  </p>
                </div>

                <div className="control">
                  <div className="control-head">
                    <span className="control-label">Speed</span>
                    <span className="control-value">{speed.toFixed(2)}×</span>
                  </div>
                  <input
                    className="range"
                    type="range"
                    min={0.8}
                    max={1.2}
                    step={0.05}
                    value={speed}
                    style={sliderFill(speed, 0.8, 1.2)}
                    onChange={(event) => setSpeed(Number(event.currentTarget.value))}
                  />
                  <p className="control-note">Tempo change only; pitch stays intact.</p>
                </div>

                <div className="control">
                  <div className="control-head">
                    <span className="control-label">Temperature</span>
                    <span className="control-value">{temperature.toFixed(2)}</span>
                  </div>
                  <input
                    className="range"
                    type="range"
                    min={0.3}
                    max={1.1}
                    step={0.05}
                    value={temperature}
                    style={sliderFill(temperature, 0.3, 1.1)}
                    onChange={(event) => setTemperature(Number(event.currentTarget.value))}
                  />
                  <p className="control-note">Higher values vary delivery and emphasis.</p>
                </div>

                <div className="control">
                  <div className="control-head">
                    <span className="control-label">Pause between segments</span>
                    <span className="control-value">{pauseMs} ms</span>
                  </div>
                  <input
                    className="range"
                    type="range"
                    min={0}
                    max={600}
                    step={30}
                    value={pauseMs}
                    style={sliderFill(pauseMs, 0, 600)}
                    onChange={(event) => setPauseMs(Number(event.currentTarget.value))}
                  />
                  <p className="control-note">Extra breath room where chunks are joined.</p>
                </div>
              </div>

              <div className="switch-row">
                <div className="switch-copy">
                  <div className="switch-title">Normalize loudness</div>
                  <div className="switch-sub">
                    Levels the final clip to −16 LUFS with a −1.5 dB true-peak ceiling.
                  </div>
                </div>
                <label className="switch">
                  <input
                    type="checkbox"
                    checked={normalize}
                    onChange={(event) => setNormalize(event.currentTarget.checked)}
                  />
                  <span className="switch-track" />
                </label>
              </div>

              <div className="estimate">
                <Icon name="clock" size={14} />
                <span>
                  Estimated generation:{" "}
                  <strong>{formatEstimate(estimate.low, estimate.high)}</strong> for{" "}
                  {formatDuration(speechSeconds)} of audio
                  {modelReady ? "" : " · includes model load"}
                </span>
              </div>

              <div className="generate-row">
                <button
                  type="button"
                  className="btn btn-primary generate-btn"
                  onClick={() => void generate()}
                  disabled={Boolean(blocked) || starting}
                >
                  {starting ? (
                    <Icon name="loader" size={17} className="spin" />
                  ) : (
                    <Icon name="sparkles" size={17} />
                  )}
                  {starting ? "Starting…" : "Generate speech"}
                </button>
                <p className="generate-note">
                  {blocked ?? "Ctrl + Enter to generate · saved to history automatically"}
                </p>
              </div>
            </div>
          </div>
        </div>

        <div className="studio-col result-sticky" ref={resultRef}>
          <div className="panel result">
            <div className="result-head">
              <div>
                <div className="result-eyebrow">Output</div>
                <div style={{ fontSize: 14, fontWeight: 600, marginTop: 2 }}>
                  {active?.status === "completed" ? "Last generation" : "This session"}
                </div>
              </div>
              {statusChip}
            </div>
            {resultBody()}
          </div>
        </div>
      </div>
    </div>
  );
}
