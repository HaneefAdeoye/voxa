import { useRef } from "react";

const FALLBACK = [
  0.18, 0.34, 0.52, 0.28, 0.66, 0.82, 0.44, 0.6, 0.36, 0.72, 0.9, 0.5, 0.32, 0.58,
  0.76, 0.42, 0.64, 0.88, 0.54, 0.3, 0.46, 0.7, 0.86, 0.48, 0.24, 0.56, 0.78, 0.38,
  0.62, 0.84, 0.5, 0.28, 0.44, 0.68, 0.9, 0.58, 0.34, 0.52, 0.74, 0.4, 0.64, 0.8,
  0.46, 0.26, 0.55, 0.72, 0.36, 0.6,
];

interface WaveformProps {
  values: number[];
  progress?: number;
  onSeek?: (ratio: number) => void;
  compact?: boolean;
  bars?: number;
}

export function Waveform({ values, progress = 0, onSeek, compact }: WaveformProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const source = values.length > 3 ? values : FALLBACK;
  const step = Math.max(1, Math.ceil(source.length / 96));
  const visible = source.filter((_, index) => index % step === 0);
  const played = Math.round(Math.min(1, Math.max(0, progress)) * visible.length);

  const seekFromEvent = (clientX: number) => {
    if (!onSeek) return;
    const element = containerRef.current;
    if (!element) return;
    const rect = element.getBoundingClientRect();
    if (rect.width <= 0) return;
    onSeek(Math.min(1, Math.max(0, (clientX - rect.left) / rect.width)));
  };

  return (
    <div
      ref={containerRef}
      className={`waveform ${onSeek ? "waveform-interactive" : ""}`}
      style={compact ? { height: 30 } : undefined}
      onPointerDown={
        onSeek
          ? (event) => {
              event.currentTarget.setPointerCapture(event.pointerId);
              seekFromEvent(event.clientX);
            }
          : undefined
      }
      onPointerMove={
        onSeek
          ? (event) => {
              if (event.buttons === 1) seekFromEvent(event.clientX);
            }
          : undefined
      }
      role={onSeek ? "slider" : undefined}
      aria-label={onSeek ? "Seek audio" : undefined}
      aria-valuemin={onSeek ? 0 : undefined}
      aria-valuemax={onSeek ? 100 : undefined}
      aria-valuenow={onSeek ? Math.round(progress * 100) : undefined}
    >
      {visible.map((value, index) => {
        const height = Math.max(8, Math.min(100, (value || 0.2) * 100));
        return (
          <span
            key={index}
            className={`waveform-bar ${index < played ? "on" : ""}`}
            style={{ height: `${height}%` }}
          />
        );
      })}
    </div>
  );
}
