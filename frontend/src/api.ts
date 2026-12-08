import type {
  AnalyzeResult,
  AppSettings,
  EngineInfo,
  EngineId,
  Generation,
  SystemInfo,
  Validation,
  Voice,
} from "./types";

export class ApiError extends Error {
  status: number;
  code?: string;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch {
    throw new ApiError(
      "Voxa cannot reach its local engine. Make sure the backend is running and try again.",
      0,
      "network",
    );
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const raw = await response.text();
  let payload: unknown = null;
  if (raw) {
    try {
      payload = JSON.parse(raw);
    } catch {
      payload = null;
    }
  }

  if (!response.ok) {
    const body = payload as { detail?: string; code?: string } | null;
    throw new ApiError(
      body?.detail || `The request failed (${response.status}).`,
      response.status,
      body?.code,
    );
  }

  return payload as T;
}

function json<T>(path: string, method: string, body?: unknown): Promise<T> {
  return request<T>(path, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

export const api = {
  system: () => request<SystemInfo>("/api/system"),
  engines: () =>
    request<{ engines: EngineInfo[]; default: EngineId }>("/api/engines"),

  voices: () => request<Voice[]>("/api/voices"),
  analyzeVoice: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<AnalyzeResult>("/api/voices/analyze", { method: "POST", body: form });
  },
  createVoice: (name: string, uploadId: string) =>
    json<Voice>("/api/voices", "POST", { name, upload_id: uploadId, consent: true }),
  deleteVoice: (id: string) => request<void>(`/api/voices/${id}`, { method: "DELETE" }),

  validateText: (text: string) =>
    json<Validation>("/api/text/validate", "POST", { text }),

  createGeneration: (input: {
    voice_id: string;
    text: string;
    engine: EngineId;
    speed: number;
    temperature: number;
    pause_ms: number;
    normalize_output: boolean;
  }) => json<Generation>("/api/generations", "POST", input),
  generation: (id: string) => request<Generation>(`/api/generations/${id}`),
  generations: (limit = 100) => request<Generation[]>(`/api/generations?limit=${limit}`),
  deleteGeneration: (id: string) =>
    request<void>(`/api/generations/${id}`, { method: "DELETE" }),

  settings: () => request<AppSettings>("/api/settings"),
  updateSettings: (patch: Partial<AppSettings>) =>
    json<AppSettings>("/api/settings", "PATCH", patch),

  loadModel: (engine?: EngineId) =>
    json<SystemInfo["model"]>("/api/models/load", "POST", engine ? { engine } : {}),
  unloadModel: () => json<SystemInfo["model"]>("/api/models/unload", "POST"),
  openFolder: (kind: "data" | "voices" | "generations" | "models") =>
    json<{ opened: boolean; path: string }>("/api/system/open-folder", "POST", { kind }),
};
