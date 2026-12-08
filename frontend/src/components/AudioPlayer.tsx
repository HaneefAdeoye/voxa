import { useEffect, useRef, useState } from "react";
import { formatDuration } from "../lib/format";
import { Icon } from "./Icons";
import { Waveform } from "./Waveform";

interface AudioPlayerProps {
  src: string;
  label?: string;
  values?: number[];
  compact?: boolean;
}

export function AudioPlayer({ src, label = "Preview", values = [], compact = false }: AudioPlayerProps) {
  const audioRef = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);
  const [current, setCurrent] = useState(0);
  const [duration, setDuration] = useState(0);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setPlaying(false);
    setCurrent(0);
    setDuration(0);
    setFailed(false);
  }, [src]);

  useEffect(() => {
    const audio = audioRef.current;
    return () => {
      audio?.pause();
    };
  }, []);

  useEffect(() => {
    const handler = (event: Event) => {
      const active = (event as CustomEvent<HTMLAudioElement>).detail;
      if (active !== audioRef.current) {
        audioRef.current?.pause();
      }
    };
    window.addEventListener("voxa:audio-play", handler);
    return () => window.removeEventListener("voxa:audio-play", handler);
  }, []);

  const toggle = async () => {
    const audio = audioRef.current;
    if (!audio || failed) return;
    if (audio.paused) {
      try {
        await audio.play();
      } catch {
        setFailed(true);
      }
    } else {
      audio.pause();
    }
  };

  const seek = (ratio: number) => {
    const audio = audioRef.current;
    if (!audio || !Number.isFinite(audio.duration)) return;
    audio.currentTime = Math.min(audio.duration - 0.05, Math.max(0, ratio * audio.duration));
    setCurrent(audio.currentTime);
  };

  const progress = duration > 0 ? current / duration : 0;

  const button = (
    <button
      type="button"
      className="player-btn"
      onClick={toggle}
      aria-label={playing ? "Pause audio" : "Play audio"}
      disabled={failed}
    >
      <Icon name={playing ? "pause" : "play"} size={compact ? 14 : 17} />
    </button>
  );

  const waveform = (
    <Waveform values={values} progress={progress} onSeek={seek} compact={compact} />
  );

  if (compact) {
    return (
      <div className="player-compact">
        <audio
          ref={audioRef}
          src={src}
          preload="metadata"
          onPlay={(event) => {
            window.dispatchEvent(
              new CustomEvent("voxa:audio-play", { detail: event.currentTarget }),
            );
            setPlaying(true);
          }}
          onPause={() => setPlaying(false)}
          onEnded={() => {
            setPlaying(false);
            setCurrent(0);
          }}
          onTimeUpdate={(event) => setCurrent(event.currentTarget.currentTime)}
          onLoadedMetadata={(event) => setDuration(event.currentTarget.duration || 0)}
          onError={() => setFailed(true)}
        />
        {button}
        {waveform}
        <span className="player-time">
          {formatDuration(duration || undefined)}
        </span>
      </div>
    );
  }

  return (
    <div className="player">
      <audio
        ref={audioRef}
        src={src}
        preload="metadata"
        onPlay={(event) => {
          window.dispatchEvent(
            new CustomEvent("voxa:audio-play", { detail: event.currentTarget }),
          );
          setPlaying(true);
        }}
        onPause={() => setPlaying(false)}
        onEnded={() => {
          setPlaying(false);
          setCurrent(0);
        }}
        onTimeUpdate={(event) => setCurrent(event.currentTarget.currentTime)}
        onLoadedMetadata={(event) => setDuration(event.currentTarget.duration || 0)}
        onError={() => setFailed(true)}
      />
      {button}
      <div className="player-body">
        <div className="player-top">
          <span className="player-label">{failed ? "Audio unavailable" : label}</span>
          <span className="player-time">
            {formatDuration(current)} / {formatDuration(duration || undefined)}
          </span>
        </div>
        {waveform}
      </div>
    </div>
  );
}
