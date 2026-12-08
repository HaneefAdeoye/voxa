export type EngineId = "nano" | "turbo";
export type GenerationStatus = "queued" | "running" | "completed" | "failed";
export type ModelState = "not_loaded" | "loading" | "ready" | "error";

export interface QualityMetrics {
  quality_score: number;
  quality_label: string;
  peak_dbfs: number;
  rms_dbfs: number;
  noise_floor_dbfs: number;
  estimated_snr_db: number;
  silence_ratio: number;
  clipping_percent: number;
  warnings: string[];
  notes: string[];
}

export interface AnalyzeResult {
  upload_id: string;
  original_name: string;
  duration: number;
  sample_rate: number;
  waveform: number[];
  metrics: QualityMetrics;
  preview_url: string;
  source: {
    duration: number;
    sample_rate: number;
    channels: number;
    codec: string;
    format: string;
    bit_rate: number;
  };
}

export interface Voice {
  id: string;
  name: string;
  duration: number;
  original_name: string | null;
  source_sample_rate: number | null;
  engine: string;
  created_at: string;
  waveform: number[];
  metrics: Partial<QualityMetrics>;
  sample_url: string;
  download_url: string;
}

export interface GenerationSettings {
  speed: number;
  temperature: number;
  pause_ms: number;
  normalize_output: boolean;
  chunks?: number;
  words?: number;
}

export interface Generation {
  id: string;
  voice_id: string | null;
  voice_name: string;
  text: string;
  engine: EngineId;
  settings: GenerationSettings;
  status: GenerationStatus;
  stage: string;
  progress: number;
  error: string | null;
  duration: number | null;
  created_at: string;
  completed_at: string | null;
  generation_seconds: number | null;
  rtf: number | null;
  waveform: number[];
  audio_url: string | null;
  download_wav_url: string | null;
  download_mp3_url: string | null;
  words: number;
  characters: number;
}

export interface Validation {
  valid: boolean;
  language: string;
  language_name: string;
  confidence: number;
  reason: string;
  char_count: number;
  word_count: number;
  chunks: number;
}

export interface AppSettings {
  default_engine: EngineId;
  default_speed: number;
  default_temperature: number;
  default_pause_ms: number;
  normalize_output: boolean;
  confirm_delete: boolean;
}

export interface ModelStatus {
  state: ModelState;
  engine: EngineId | null;
  label: string | null;
  loaded_at: string | null;
  device: string;
  gpu: string | null;
  error: string | null;
  load_seconds: number | null;
  loading_elapsed: number | null;
  cached_voices: number;
}

export interface EngineInfo {
  id: EngineId;
  label: string;
  short_label: string;
  parameters: string;
  license: string;
  description: string;
  quality: string;
  speed: string;
  download_gb: number;
  recommended: boolean;
}

export interface StorageUsage {
  data_bytes: number;
  voices_bytes: number;
  generations_bytes: number;
  temp_bytes: number;
  models_bytes: number;
  database_bytes: number;
}

export interface SystemInfo {
  app: { name: string; version: string; offline_ready: boolean };
  hardware: {
    cpu: string;
    physical_cores: number;
    logical_cores: number;
    total_ram_gb: number;
    available_ram_gb: number;
    device: string;
    gpu: string | null;
    accelerated: boolean;
  };
  runtime: {
    python: string;
    platform: string;
    torch: string | null;
    transformers: string | null;
  };
  model: ModelStatus;
  ffmpeg: string | null;
  storage: StorageUsage;
  paths: {
    data: string;
    voices: string;
    generations: string;
    models: string;
    database: string;
    temp: string;
  };
  counts: { voices: number; generations: number; active: number };
  engines: EngineInfo[];
  recent_generation: boolean;
}
