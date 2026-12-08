import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../api";
import type { Generation } from "../types";
import { AudioPlayer } from "../components/AudioPlayer";
import { Icon } from "../components/Icons";
import { ConfirmDialog } from "../components/Modal";
import { useToast } from "../components/Toasts";
import { formatDate, formatDuration, truncate } from "../lib/format";

type Filter = "all" | "completed" | "active" | "failed";

const FILTERS: { id: Filter; label: string }[] = [
  { id: "all", label: "All" },
  { id: "completed", label: "Completed" },
  { id: "active", label: "Processing" },
  { id: "failed", label: "Failed" },
];

function statusChip(generation: Generation) {
  switch (generation.status) {
    case "completed":
      return <span className="chip chip-good">Completed</span>;
    case "running":
      return (
        <span className="chip chip-accent">
          <Icon name="loader" size={10} className="spin" /> Generating
        </span>
      );
    case "queued":
      return <span className="chip chip-warn">Queued</span>;
    default:
      return <span className="chip chip-bad">Failed</span>;
  }
}

export function History() {
  const toast = useToast();
  const [items, setItems] = useState<Generation[]>([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState<Filter>("all");
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [pendingDelete, setPendingDelete] = useState<Generation | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(
    async (silent = false) => {
      if (!silent) setRefreshing(true);
      try {
        const next = await api.generations(100);
        setItems(next);
      } catch (error) {
        if (error instanceof ApiError) toast.error(error.message, "Could not load history");
      } finally {
        setRefreshing(false);
        setLoading(false);
      }
    },
    [toast],
  );

  useEffect(() => {
    void load();
    api
      .settings()
      .then((settings) => setConfirmDelete(settings.confirm_delete))
      .catch(() => undefined);
  }, [load]);

  const hasActive = items.some((item) => item.status === "queued" || item.status === "running");

  useEffect(() => {
    if (!hasActive) return;
    const timer = window.setInterval(() => {
      void load(true);
    }, 1800);
    return () => window.clearInterval(timer);
  }, [hasActive, load]);

  const counts = {
    all: items.length,
    completed: items.filter((item) => item.status === "completed").length,
    active: items.filter((item) => item.status === "queued" || item.status === "running").length,
    failed: items.filter((item) => item.status === "failed").length,
  };

  const visible = items.filter((item) => {
    if (filter === "all") return true;
    if (filter === "completed") return item.status === "completed";
    if (filter === "active") return item.status === "queued" || item.status === "running";
    return item.status === "failed";
  });

  const toggleExpanded = (id: string) => {
    setExpanded((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const performDelete = async (generation: Generation) => {
    setDeleting(true);
    try {
      await api.deleteGeneration(generation.id);
      setItems((current) => current.filter((item) => item.id !== generation.id));
      setPendingDelete(null);
      toast.success("The audio and its history entry were deleted.", "Generation deleted");
    } catch (error) {
      toast.error(
        error instanceof ApiError ? error.message : "The generation could not be deleted.",
        "Delete failed",
      );
    } finally {
      setDeleting(false);
    }
  };

  const requestDelete = (generation: Generation) => {
    if (confirmDelete) setPendingDelete(generation);
    else void performDelete(generation);
  };

  return (
    <div className="page">
      <header className="page-head">
        <div className="page-head-copy">
          <span className="eyebrow">Generation history</span>
          <h1 className="page-title">Everything you’ve voiced</h1>
          <p className="page-lede">
            Every completed clip is stored locally with its voice, script and render time. Download
            a copy or delete audio when you no longer need it.
          </p>
        </div>
        <div className="head-actions">
          <button
            type="button"
            className="btn btn-ghost"
            onClick={() => void load()}
            disabled={refreshing}
          >
            <Icon name="refresh" size={15} className={refreshing ? "spin" : ""} />
            Refresh
          </button>
          <Link to="/studio" className="btn btn-primary">
            <Icon name="sparkles" size={15} />
            New generation
          </Link>
        </div>
      </header>

      <div className="toolbar">
        <div className="filters">
          {FILTERS.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`filter ${filter === item.id ? "active" : ""}`}
              onClick={() => setFilter(item.id)}
            >
              {item.label}
              <span style={{ marginLeft: 5, color: "var(--faint)", fontWeight: 500 }}>
                {counts[item.id]}
              </span>
            </button>
          ))}
        </div>
        {hasActive ? (
          <span className="hint" style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
            <Icon name="loader" size={12} className="spin" /> A generation is running — this list
            refreshes itself.
          </span>
        ) : null}
      </div>

      {loading ? (
        <div className="gen-list">
          {[0, 1, 2].map((index) => (
            <div key={index} className="skeleton" style={{ height: 116 }} />
          ))}
        </div>
      ) : visible.length === 0 ? (
        <div className="empty">
          <span className="empty-art">
            <Icon name="history" size={24} />
          </span>
          <h2 className="empty-title">
            {items.length === 0 ? "No generations yet" : "Nothing in this filter"}
          </h2>
          <p className="empty-copy">
            {items.length === 0
              ? "Your first rendered clip will appear here with its script, duration and downloads."
              : "Try a different status filter, or start a new generation."}
          </p>
          <div className="empty-actions">
            <Link to="/studio" className="btn btn-primary">
              <Icon name="sparkles" size={15} />
              Open the studio
            </Link>
          </div>
        </div>
      ) : (
        <div className="gen-list">
          {visible.map((generation) => {
            const isOpen = expanded.has(generation.id);
            const running = generation.status === "running" || generation.status === "queued";
            return (
              <article key={generation.id} className="gen-card">
                <div className="gen-head">
                  {statusChip(generation)}
                  <span className="gen-voice">
                    <Icon name="mic" size={13} style={{ color: "var(--faint)" }} />
                    {generation.voice_name}
                  </span>
                  <span className="gen-date">{formatDate(generation.created_at)}</span>
                  <span className="gen-spacer" />
                  {generation.duration ? (
                    <span className="chip">{formatDuration(generation.duration)}</span>
                  ) : null}
                  <button
                    type="button"
                    className="btn-icon"
                    onClick={() => toggleExpanded(generation.id)}
                    aria-label={isOpen ? "Collapse script" : "Expand script"}
                    title={isOpen ? "Collapse script" : "Show full script"}
                  >
                    <Icon name={isOpen ? "chevron-down" : "chevron-right"} size={15} />
                  </button>
                </div>

                <p className={`gen-text ${isOpen ? "open" : ""}`}>
                  {isOpen ? generation.text : truncate(generation.text, 200)}
                </p>

                {running ? (
                  <div style={{ marginTop: 12 }}>
                    <div className="progress">
                      <div
                        className="progress-fill"
                        style={{ width: `${Math.max(3, generation.progress)}%` }}
                      />
                    </div>
                    <div className="run-meta" style={{ marginTop: 6 }}>
                      <span>{generation.stage}</span>
                      <span>{Math.round(generation.progress)}%</span>
                    </div>
                  </div>
                ) : null}

                {generation.status === "failed" ? (
                  <div className="notice notice-error gen-error">
                    <Icon name="alert" size={14} />
                    <span>{generation.error ?? "This generation failed."}</span>
                  </div>
                ) : null}

                {generation.status === "completed" && generation.audio_url ? (
                  <div className="gen-foot">
                    <div className="gen-wave">
                      <AudioPlayer
                        src={generation.audio_url}
                        values={generation.waveform}
                        compact
                      />
                    </div>
                    <div className="gen-actions">
                      <a
                        className="btn btn-sm btn-ghost"
                        href={generation.download_wav_url ?? "#"}
                        title="Download WAV"
                      >
                        <Icon name="download" size={13} />
                        WAV
                      </a>
                      <a
                        className="btn btn-sm btn-ghost"
                        href={generation.download_mp3_url ?? "#"}
                        title="Download MP3"
                      >
                        <Icon name="download" size={13} />
                        MP3
                      </a>
                      <button
                        type="button"
                        className="btn-icon danger"
                        onClick={() => requestDelete(generation)}
                        aria-label="Delete generation"
                        title="Delete generation"
                      >
                        <Icon name="trash" size={15} />
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="gen-foot" style={{ justifyContent: "flex-end" }}>
                    <button
                      type="button"
                      className="btn-icon danger"
                      onClick={() => requestDelete(generation)}
                      disabled={running}
                      aria-label="Delete generation"
                      title={running ? "Wait for the generation to finish" : "Delete generation"}
                    >
                      <Icon name="trash" size={15} />
                    </button>
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}

      <ConfirmDialog
        open={Boolean(pendingDelete)}
        title="Delete this generation?"
        message={
          pendingDelete
            ? `The ${formatDuration(pendingDelete.duration)} clip for "${truncate(pendingDelete.text, 60)}" will be removed from this computer. This cannot be undone.`
            : ""
        }
        confirmLabel="Delete audio"
        busy={deleting}
        onCancel={() => setPendingDelete(null)}
        onConfirm={() => {
          if (pendingDelete) void performDelete(pendingDelete);
        }}
      />
    </div>
  );
}
