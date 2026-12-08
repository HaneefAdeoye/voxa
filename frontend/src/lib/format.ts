export function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || Number.isNaN(seconds)) return "—";
  const total = Math.max(0, Math.round(seconds));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  if (hours > 0) return `${hours}:${String(minutes).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  return `${minutes}:${String(secs).padStart(2, "0")}`;
}

export function formatPrecise(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) return "—";
  if (seconds < 10) return `${seconds.toFixed(1)}s`;
  return `${Math.round(seconds)}s`;
}

export function formatDate(iso: string | null): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

export function timeAgo(iso: string | null): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  const diff = Date.now() - date.getTime();
  const minutes = Math.floor(diff / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} hr ago`;
  const days = Math.floor(hours / 24);
  if (days < 7) return `${days} day${days === 1 ? "" : "s"} ago`;
  return formatDate(iso);
}

export function formatBytes(bytes: number | null | undefined): string {
  if (!bytes || bytes <= 0) return "0 MB";
  const mb = bytes / (1024 * 1024);
  if (mb < 1) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  if (mb < 1024) return `${mb.toFixed(mb < 10 ? 1 : 0)} MB`;
  return `${(mb / 1024).toFixed(2)} GB`;
}

export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}

export function estimateSpeechSeconds(words: number): number {
  return words / 2.4;
}

/**
 * Budget from measured Nano runs on the 4-core/8-thread test machine: RTF
 * 0.19–0.23 with eight threads (benchmarks/bench_threads.json). 0.24 is used as
 * a slightly conservative planning figure. A cold run loads the model and
 * conditions the voice once; both are cached afterwards (the model in memory,
 * the conditioning on disk).
 */
export function estimateGenerationSeconds(
  words: number,
  engine: "nano" | "turbo",
  modelReady: boolean,
  voiceCached = true,
): { low: number; high: number } {
  const speech = estimateSpeechSeconds(words);
  const speed = engine === "turbo" ? 0.12 : 0.24;
  const base = speech / speed;
  const load = modelReady ? 0 : engine === "turbo" ? 90 : 35;
  const prepare = modelReady && voiceCached ? 0 : engine === "turbo" ? 20 : 45;
  const overhead = load + prepare;
  return { low: base * 0.9 + overhead, high: base * 1.45 + overhead + 12 };
}

export function formatEstimate(low: number, high: number): string {
  if (high < 60) return `~${Math.max(1, Math.round(low))}–${Math.round(high)} sec`;
  if (high < 3600) return `~${Math.round(low / 60)}–${Math.round(high / 60)} min`;
  const lowHours = low / 3600;
  const highHours = high / 3600;
  const formatHours = (hours: number) =>
    hours < 10 ? hours.toFixed(1).replace(/\.0$/, "") : String(Math.round(hours));
  return `~${formatHours(lowHours)}–${formatHours(highHours)} hours`;
}

export function truncate(text: string, length = 160): string {
  if (text.length <= length) return text;
  return `${text.slice(0, length).trimEnd()}…`;
}

export function qualityTone(score: number | undefined): "good" | "fair" | "poor" | "unknown" {
  if (score === undefined) return "unknown";
  if (score >= 80) return "good";
  if (score >= 60) return "fair";
  return "poor";
}
