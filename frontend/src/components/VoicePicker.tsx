import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import type { Voice } from "../types";
import { formatDuration, initials } from "../lib/format";
import { Icon } from "./Icons";

interface VoicePickerProps {
  voices: Voice[];
  value: string | null;
  onChange: (id: string) => void;
  loading?: boolean;
}

export function VoicePicker({ voices, value, onChange, loading }: VoicePickerProps) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const selected = voices.find((voice) => voice.id === value) ?? null;

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: PointerEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  if (loading && voices.length === 0) {
    return <div className="skeleton" style={{ height: 46, borderRadius: 11 }} />;
  }

  if (voices.length === 0) {
    return (
      <div className="picker-empty">
        <span>No voices yet. Add a 10-second recording to begin.</span>
        <Link to="/voices?add=1" className="btn btn-sm btn-ghost">
          <Icon name="plus" size={14} />
          Add voice
        </Link>
      </div>
    );
  }

  return (
    <div className={`picker ${open ? "open" : ""}`} ref={rootRef}>
      <button
        type="button"
        className="picker-btn"
        onClick={() => setOpen((current) => !current)}
        aria-haspopup="listbox"
        aria-expanded={open}
      >
        <span className="avatar">{selected ? initials(selected.name) : <Icon name="mic" size={13} />}</span>
        <span className="picker-copy">
          <span className="picker-name">{selected?.name ?? "Choose a voice"}</span>
          <span className="picker-sub">
            {selected
              ? `${formatDuration(selected.duration)} sample · ${selected.metrics.quality_label ?? "Saved voice"}`
              : `${voices.length} saved voice${voices.length === 1 ? "" : "s"}`}
          </span>
        </span>
        <Icon name="chevron-down" size={15} className="picker-chevron" />
      </button>

      {open ? (
        <div className="picker-menu" role="listbox" aria-label="Saved voices">
          {voices.map((voice) => (
            <button
              key={voice.id}
              type="button"
              role="option"
              aria-selected={voice.id === value}
              className={`picker-option ${voice.id === value ? "selected" : ""}`}
              onClick={() => {
                onChange(voice.id);
                setOpen(false);
              }}
            >
              <span className="avatar">{initials(voice.name)}</span>
              <span className="picker-copy">
                <span className="picker-name">{voice.name}</span>
                <span className="picker-sub">
                  {formatDuration(voice.duration)} · {voice.metrics.quality_label ?? "Saved"}
                </span>
              </span>
              {voice.id === value ? <Icon name="check" size={14} /> : null}
            </button>
          ))}
          <Link to="/voices?add=1" className="picker-add" onClick={() => setOpen(false)}>
            <Icon name="plus" size={14} />
            Add another voice
          </Link>
        </div>
      ) : null}
    </div>
  );
}
