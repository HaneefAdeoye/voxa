import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "../api";
import type { AnalyzeResult, Voice } from "../types";
import { formatBytes, formatDuration, qualityTone } from "../lib/format";
import { AudioPlayer } from "./AudioPlayer";
import { Icon } from "./Icons";
import { Modal } from "./Modal";
import { useToast } from "./Toasts";

const ALLOWED = ["wav", "mp3", "m4a", "flac", "ogg"];
const MAX_BYTES = 50 * 1024 * 1024;

type Stage = "choose" | "analyzing" | "ready" | "saving";

interface AddVoiceDialogProps {
  open: boolean;
  onClose: () => void;
  onSaved: (voice: Voice) => void;
}

function validateFile(file: File): string | null {
  const extension = file.name.split(".").pop()?.toLowerCase() ?? "";
  if (!ALLOWED.includes(extension)) {
    return "Unsupported file. Upload a WAV, MP3, M4A, FLAC or OGG recording.";
  }
  if (file.size > MAX_BYTES) {
    return "That file is larger than 50 MB. A 30–60 second clip is ideal for natural emotion.";
  }
  if (file.size === 0) {
    return "That file is empty.";
  }
  return null;
}

function ScoreRing({ score }: { score: number }) {
  const tone = qualityTone(score);
  const color = tone === "good" ? "var(--accent)" : tone === "fair" ? "var(--warn)" : "var(--danger)";
  const radius = 28;
  const circumference = 2 * Math.PI * radius;
  return (
    <div className="score-ring">
      <svg viewBox="0 0 66 66">
        <circle cx="33" cy="33" r={radius} fill="none" stroke="rgba(255,255,255,0.08)" strokeWidth="4" />
        <circle
          cx="33"
          cy="33"
          r={radius}
          fill="none"
          stroke={color}
          strokeWidth="4"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={circumference * (1 - Math.min(100, Math.max(0, score)) / 100)}
        />
      </svg>
      <div style={{ display: "grid", placeItems: "center" }}>
        <span className="score-num">{score}</span>
        <span className="score-caption">score</span>
      </div>
    </div>
  );
}

export function AddVoiceDialog({ open, onClose, onSaved }: AddVoiceDialogProps) {
  const toast = useToast();
  const inputRef = useRef<HTMLInputElement>(null);
  const requestRef = useRef(0);
  const [stage, setStage] = useState<Stage>("choose");
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<AnalyzeResult | null>(null);
  const [name, setName] = useState("");
  const [consent, setConsent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);

  useEffect(() => {
    if (open) return;
    requestRef.current += 1;
    setStage("choose");
    setFile(null);
    setResult(null);
    setName("");
    setConsent(false);
    setError(null);
    setDragging(false);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const prevent = (event: DragEvent) => {
      if (event.dataTransfer?.types.includes("Files")) event.preventDefault();
    };
    document.addEventListener("dragover", prevent);
    document.addEventListener("drop", prevent);
    return () => {
      document.removeEventListener("dragover", prevent);
      document.removeEventListener("drop", prevent);
    };
  }, [open]);

  const analyze = async (chosen: File) => {
    const problem = validateFile(chosen);
    if (problem) {
      setError(problem);
      return;
    }
    const requestId = ++requestRef.current;
    setFile(chosen);
    setError(null);
    setStage("analyzing");
    try {
      const analysis = await api.analyzeVoice(chosen);
      if (requestRef.current !== requestId) return;
      setResult(analysis);
      const base = chosen.name
        .replace(/\.[^.]+$/, "")
        .replace(/[_-]+/g, " ")
        .replace(/\s+/g, " ")
        .trim();
      setName((base || "My voice").slice(0, 60));
      setStage("ready");
    } catch (caught) {
      if (requestRef.current !== requestId) return;
      setError(caught instanceof ApiError ? caught.message : "The recording could not be analyzed.");
      setStage("choose");
    }
  };

  const save = async () => {
    if (!result || !name.trim() || !consent) return;
    setStage("saving");
    setError(null);
    try {
      const voice = await api.createVoice(name.trim(), result.upload_id);
      toast.success(`"${voice.name}" is in your voice library.`, "Voice saved");
      onSaved(voice);
      onClose();
    } catch (caught) {
      setStage("ready");
      setError(caught instanceof ApiError ? caught.message : "The voice could not be saved.");
    }
  };

  const chooseAnother = () => {
    setStage("choose");
    setResult(null);
    setFile(null);
    setError(null);
    setConsent(false);
    window.setTimeout(() => inputRef.current?.click(), 40);
  };

  const busy = stage === "saving";

  const footer =
    stage === "ready" ? (
      <>
        <button type="button" className="btn btn-sm btn-ghost" onClick={chooseAnother} disabled={busy}>
          <Icon name="refresh" size={14} />
          Choose another
        </button>
        <div className="dialog-foot-right">
          <button type="button" className="btn btn-sm btn-ghost" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button
            type="button"
            className="btn btn-sm btn-primary"
            onClick={save}
            disabled={busy || !consent || !name.trim()}
          >
            {busy ? <Icon name="loader" size={14} className="spin" /> : <Icon name="check" size={14} />}
            {busy ? "Saving voice" : "Save voice"}
          </button>
        </div>
      </>
    ) : stage === "saving" ? null : (
      <>
        <span className="hint" style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
          <Icon name="shield" size={13} /> Stays on this PC
        </span>
        <div className="dialog-foot-right">
          <button type="button" className="btn btn-sm btn-ghost" onClick={onClose}>
            Cancel
          </button>
        </div>
      </>
    );

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={stage === "ready" ? "Review your sample" : "Add a voice"}
      subtitle={
        stage === "ready"
          ? "Check the quality, name the voice, and save it to your library."
          : "Upload a clean recording. The model clones tone and timbre, not content."
      }
      busy={busy}
      footer={footer}
      wide={stage === "ready"}
    >
      <input
        ref={inputRef}
        type="file"
        accept=".wav,.mp3,.m4a,.flac,.ogg,audio/*"
        className="dropzone-input"
        onChange={(event) => {
          const chosen = event.currentTarget.files?.[0];
          event.currentTarget.value = "";
          if (chosen) void analyze(chosen);
        }}
      />

      {stage === "choose" || stage === "analyzing" ? (
        <>
          {error ? (
            <div className="notice notice-error" style={{ marginBottom: 12 }}>
              <Icon name="alert" size={15} />
              <span>{error}</span>
            </div>
          ) : null}

          {stage === "analyzing" ? (
            <div className="analyzing">
              <span className="analyzing-icon">
                <Icon name="loader" size={20} className="spin" />
              </span>
              <div>
                <p style={{ fontSize: 13.5, fontWeight: 600 }}>Analyzing your recording</p>
                <p className="hint" style={{ marginTop: 4 }}>
                  Trimming silence, checking noise, and preparing the voice reference…
                </p>
              </div>
              {file ? (
                <div className="file-row" style={{ maxWidth: 360 }}>
                  <span className="file-icon">
                    <Icon name="file-audio" size={15} />
                  </span>
                  <span className="file-name">{file.name}</span>
                  <span className="hint">{formatBytes(file.size)}</span>
                </div>
              ) : null}
            </div>
          ) : (
            <>
              <div
                className={`dropzone ${dragging ? "drag" : ""}`}
                role="button"
                tabIndex={0}
                onClick={() => inputRef.current?.click()}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    inputRef.current?.click();
                  }
                }}
                onDragEnter={(event) => {
                  event.preventDefault();
                  setDragging(true);
                }}
                onDragOver={(event) => {
                  event.preventDefault();
                  setDragging(true);
                }}
                onDragLeave={() => setDragging(false)}
                onDrop={(event) => {
                  event.preventDefault();
                  setDragging(false);
                  const dropped = event.dataTransfer.files?.[0];
                  if (dropped) void analyze(dropped);
                }}
              >
                <span className="dropzone-icon">
                  <Icon name="upload" size={21} />
                </span>
                <span className="dropzone-title">
                  {dragging ? "Drop the recording here" : "Drop a recording, or browse"}
                </span>
                <span className="dropzone-hint">
                  WAV, MP3, M4A, FLAC or OGG · up to 50 MB
                  <br />
                  30–60 seconds of continuous speech is ideal for natural emotion
                </span>
              </div>

              <div className="notice" style={{ marginTop: 12 }}>
                <Icon name="mic" size={15} />
                <span>
                  Use a quiet room, one speaker, and a close microphone. The clone keeps the accent,
                  pitch and delivery of this clip.
                </span>
              </div>
            </>
          )}
        </>
      ) : null}

      {stage === "ready" && result ? (
        <>
          {error ? (
            <div className="notice notice-error" style={{ marginBottom: 12 }}>
              <Icon name="alert" size={15} />
              <span>{error}</span>
            </div>
          ) : null}

          <div className="analysis-head">
            <ScoreRing score={result.metrics.quality_score} />
            <div style={{ minWidth: 0 }}>
              <p className="analysis-title">Sample ready · {result.metrics.quality_label}</p>
              <p className="analysis-sub">
                {formatDuration(result.duration)} of usable speech ·{" "}
                {(result.sample_rate / 1000).toFixed(1)} kHz · {result.original_name}
              </p>
            </div>
          </div>

          <AudioPlayer src={result.preview_url} label="Voice sample" values={result.waveform} />

          <div className="metric-grid">
            <div className="metric">
              <div className="metric-label">Duration</div>
              <div className="metric-value">{formatDuration(result.duration)}</div>
            </div>
            <div className="metric">
              <div className="metric-label">Sample rate</div>
              <div className="metric-value">{(result.sample_rate / 1000).toFixed(1)} kHz</div>
            </div>
            <div className="metric">
              <div className="metric-label">SNR</div>
              <div className="metric-value">{result.metrics.estimated_snr_db} dB</div>
            </div>
            <div className="metric">
              <div className="metric-label">Peak</div>
              <div className="metric-value">{result.metrics.peak_dbfs} dBFS</div>
            </div>
          </div>

          {result.metrics.warnings.length > 0 ? (
            <div className="notice notice-warn" style={{ marginTop: 12 }}>
              <Icon name="alert" size={15} />
              <ul className="notice-list">
                {result.metrics.warnings.slice(0, 3).map((warning) => (
                  <li key={warning}>{warning}</li>
                ))}
              </ul>
            </div>
          ) : (
            <div className="notice notice-success" style={{ marginTop: 12 }}>
              <Icon name="check" size={15} />
              <span>Clean recording with enough speech for a natural clone.</span>
            </div>
          )}

          <div className="field" style={{ marginTop: 14 }}>
            <label className="label" htmlFor="voice-name">
              Voice name
              <span className="label-note">{name.length}/60</span>
            </label>
            <input
              id="voice-name"
              className="input"
              value={name}
              maxLength={60}
              onChange={(event) => setName(event.currentTarget.value)}
              placeholder="e.g. Narrator — warm"
              autoComplete="off"
            />
          </div>

          <label className="consent" style={{ marginTop: 10 }}>
            <input
              type="checkbox"
              checked={consent}
              onChange={(event) => setConsent(event.currentTarget.checked)}
            />
            <span className="consent-text">
              <strong>I have the right to use this voice.</strong>
              This is my own voice, or I have explicit permission from the speaker to clone it.
              Cloning someone without consent is not allowed.
            </span>
          </label>

          <p className="hint" style={{ marginTop: 9 }}>
            The first {formatDuration(Math.min(result.duration, 60))} of speech becomes the voice
            reference. Generated audio carries an imperceptible Perth watermark.
          </p>
        </>
      ) : null}
    </Modal>
  );
}
