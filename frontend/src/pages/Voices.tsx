import { useCallback, useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { api, ApiError } from "../api";
import type { Voice } from "../types";
import { AddVoiceDialog } from "../components/AddVoiceDialog";
import { AudioPlayer } from "../components/AudioPlayer";
import { Icon } from "../components/Icons";
import { ConfirmDialog } from "../components/Modal";
import { useToast } from "../components/Toasts";
import { formatDuration, initials, qualityTone, timeAgo } from "../lib/format";

export function Voices() {
  const toast = useToast();
  const location = useLocation();
  const navigate = useNavigate();
  const wantsAdd = new URLSearchParams(location.search).get("add") === "1";

  const [voices, setVoices] = useState<Voice[]>([]);
  const [loading, setLoading] = useState(true);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [pendingDelete, setPendingDelete] = useState<Voice | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(true);

  const load = useCallback(async () => {
    try {
      const [nextVoices, settings] = await Promise.all([api.voices(), api.settings()]);
      setVoices(nextVoices);
      setConfirmDelete(settings.confirm_delete);
    } catch (error) {
      if (error instanceof ApiError) toast.error(error.message, "Could not load voices");
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (wantsAdd) setDialogOpen(true);
  }, [wantsAdd]);

  const closeDialog = () => {
    setDialogOpen(false);
    if (wantsAdd) navigate("/voices", { replace: true });
  };

  const performDelete = async (voice: Voice) => {
    setDeleting(true);
    try {
      await api.deleteVoice(voice.id);
      setVoices((current) => current.filter((item) => item.id !== voice.id));
      setPendingDelete(null);
      toast.success(`"${voice.name}" was removed from the library.`, "Voice deleted");
    } catch (error) {
      toast.error(
        error instanceof ApiError ? error.message : "The voice could not be deleted.",
        "Delete failed",
      );
    } finally {
      setDeleting(false);
    }
  };

  const requestDelete = (voice: Voice) => {
    if (confirmDelete) {
      setPendingDelete(voice);
    } else {
      void performDelete(voice);
    }
  };

  return (
    <div className="page">
      <header className="page-head">
        <div className="page-head-copy">
          <span className="eyebrow">Voice library</span>
          <h1 className="page-title">Your voices</h1>
          <p className="page-lede">
            Each voice is a reference clip plus its prepared speaker conditioning. A clean
            10â€“20 second sample produces the most faithful clone.
          </p>
        </div>
        <div className="head-actions">
          <button type="button" className="btn btn-primary" onClick={() => setDialogOpen(true)}>
            <Icon name="plus" size={15} />
            Add a voice
          </button>
        </div>
      </header>

      {loading ? (
        <div className="voice-grid">
          {[0, 1, 2].map((index) => (
            <div key={index} className="skeleton" style={{ height: 176 }} />
          ))}
        </div>
      ) : voices.length === 0 ? (
        <div className="empty">
          <span className="empty-art">
            <Icon name="waveform" size={24} />
          </span>
          <h2 className="empty-title">No voices saved yet</h2>
          <p className="empty-copy">
            Upload a recording of yourself â€” or a speaker who has given you permission â€” to start
            cloning. WAV, MP3, M4A, FLAC and OGG are supported.
          </p>
          <div className="empty-actions">
            <button type="button" className="btn btn-primary" onClick={() => setDialogOpen(true)}>
              <Icon name="upload" size={15} />
              Upload a recording
            </button>
            <Link to="/studio" className="btn btn-ghost">
              Open the studio
            </Link>
          </div>
        </div>
      ) : (
        <div className="voice-grid">
          {voices.map((voice) => {
            const tone = qualityTone(voice.metrics.quality_score);
            const warnings = voice.metrics.warnings ?? [];
            return (
              <article key={voice.id} className="voice-card">
                <div className="voice-top">
                  <span className="avatar">{initials(voice.name)}</span>
                  <div style={{ minWidth: 0, flex: 1 }}>
                    <div className="voice-name" title={voice.name}>
                      {voice.name}
                    </div>
                    <div className="voice-sub">
                      {formatDuration(voice.duration)} sample Â· added {timeAgo(voice.created_at)}
                    </div>
                  </div>
                  <span
                    className={`quality ${tone === "unknown" ? "" : `quality-${tone}`}`}
                    title={warnings.length ? warnings.join(" ") : "Reference quality"}
                  >
                    {voice.metrics.quality_label ?? "Saved"}
                  </span>
                </div>

                <div className="voice-wave">
                  <AudioPlayer src={voice.sample_url} values={voice.waveform} compact />
                </div>

                <div className="voice-actions">
                  <Link
                    to={`/studio?voice=${voice.id}`}
                    className="btn btn-sm btn-primary"
                    aria-label={`Use ${voice.name} in the studio`}
                  >
                    <Icon name="mic" size={14} />
                    Use voice
                  </Link>
                  <a
                    className="btn-icon"
                    href={voice.download_url}
                    aria-label={`Download ${voice.name} sample`}
                    title="Download reference WAV"
                  >
                    <Icon name="download" size={15} />
                  </a>
                  <button
                    type="button"
                    className="btn-icon danger"
                    onClick={() => requestDelete(voice)}
                    aria-label={`Delete ${voice.name}`}
                    title="Delete voice"
                  >
                    <Icon name="trash" size={15} />
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      )}

      {!loading && voices.length > 0 ? (
        <p className="hint" style={{ marginTop: 16 }}>
          {voices.length} voice{voices.length === 1 ? "" : "s"} stored in{" "}
          <span className="mono">voices/</span> inside your local Voxa data folder. Deleting a voice
          removes its files and leaves past generations intact.
        </p>
      ) : null}

      <AddVoiceDialog
        open={dialogOpen}
        onClose={closeDialog}
        onSaved={(voice) => setVoices((current) => [voice, ...current])}
      />

      <ConfirmDialog
        open={Boolean(pendingDelete)}
        title="Delete this voice?"
        message={
          pendingDelete
            ? `"${pendingDelete.name}" and its reference recording will be removed from this computer. Existing generations keep their audio, but this voice can no longer be selected.`
            : ""
        }
        confirmLabel="Delete voice"
        busy={deleting}
        onCancel={() => setPendingDelete(null)}
        onConfirm={() => {
          if (pendingDelete) void performDelete(pendingDelete);
        }}
      />
    </div>
  );
}

