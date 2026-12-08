"""Pydantic request/response schemas."""

from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .config import MAX_TEXT_CHARS


class AnalyzeMetrics(BaseModel):
    quality_score: int
    quality_label: str
    peak_dbfs: float
    rms_dbfs: float
    noise_floor_dbfs: float
    estimated_snr_db: float
    silence_ratio: float
    clipping_percent: float
    warnings: list[str]
    notes: list[str]


class AnalyzeResponse(BaseModel):
    upload_id: str
    original_name: str
    duration: float
    sample_rate: int
    waveform: list[float]
    metrics: AnalyzeMetrics
    preview_url: str
    source: dict[str, Any]


class VoiceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=60)
    upload_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    consent: bool

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = " ".join(value.split()).strip()
        if not value:
            raise ValueError("Voice name cannot be empty.")
        return value


class VoiceOut(BaseModel):
    id: str
    name: str
    duration: float
    original_name: str | None = None
    source_sample_rate: int | None = None
    engine: str
    created_at: str
    waveform: list[float]
    metrics: dict[str, Any]
    sample_url: str
    download_url: str


class GenerationSettings(BaseModel):
    speed: float = Field(1.0, ge=0.8, le=1.2)
    temperature: float = Field(0.8, ge=0.3, le=1.1)
    pause_ms: int = Field(180, ge=0, le=600)
    normalize_output: bool = True


class GenerationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    voice_id: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)
    engine: Literal["nano", "turbo"] | None = None
    speed: float = Field(1.0, ge=0.8, le=1.2)
    temperature: float = Field(0.8, ge=0.3, le=1.1)
    pause_ms: int = Field(180, ge=0, le=600)
    normalize_output: bool = True


class GenerationOut(BaseModel):
    id: str
    voice_id: str | None
    voice_name: str
    text: str
    engine: str
    settings: dict[str, Any]
    status: str
    stage: str
    progress: float
    error: str | None
    duration: float | None
    created_at: str
    completed_at: str | None
    generation_seconds: float | None
    rtf: float | None
    waveform: list[float]
    audio_url: str | None
    download_wav_url: str | None
    download_mp3_url: str | None
    words: int
    characters: int


class TextValidationRequest(BaseModel):
    text: str = ""


class TextValidationResponse(BaseModel):
    valid: bool
    language: str
    language_name: str
    confidence: float
    reason: str
    char_count: int
    word_count: int
    chunks: int = 0


class SettingsOut(BaseModel):
    default_engine: Literal["nano", "turbo"]
    default_speed: float
    default_temperature: float
    default_pause_ms: int
    normalize_output: bool
    confirm_delete: bool


class SettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    default_engine: Literal["nano", "turbo"] | None = None
    default_speed: float | None = Field(None, ge=0.8, le=1.2)
    default_temperature: float | None = Field(None, ge=0.3, le=1.1)
    default_pause_ms: int | None = Field(None, ge=0, le=600)
    normalize_output: bool | None = None
    confirm_delete: bool | None = None


class ModelLoadRequest(BaseModel):
    engine: Literal["nano", "turbo"] | None = None


class OpenFolderRequest(BaseModel):
    kind: Literal["data", "voices", "generations", "models"]
