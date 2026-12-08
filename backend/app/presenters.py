"""Convert database rows into API-facing objects with stable URLs."""

from __future__ import annotations

from typing import Any

from .schemas import VoiceOut, GenerationOut
from .services.chunking import plan_script


def present_voice(voice: dict[str, Any]) -> VoiceOut:
    voice_id = voice["id"]
    return VoiceOut(
        id=voice_id,
        name=voice["name"],
        duration=voice["duration"],
        original_name=voice.get("original_name"),
        source_sample_rate=voice.get("source_sample_rate"),
        engine=voice.get("engine", "nano"),
        created_at=voice["created_at"],
        waveform=voice.get("waveform_json") or [],
        metrics=voice.get("metrics_json") or {},
        sample_url=f"/api/voices/{voice_id}/sample",
        download_url=f"/api/voices/{voice_id}/sample?download=1",
    )


def present_generation(generation: dict[str, Any]) -> GenerationOut:
    generation_id = generation["id"]
    completed = generation.get("status") == "completed"
    settings = generation.get("settings_json") or {}
    text = generation.get("text") or ""
    return GenerationOut(
        id=generation_id,
        voice_id=generation.get("voice_id"),
        voice_name=generation.get("voice_name") or "Unknown voice",
        text=text,
        engine=generation.get("engine") or "nano",
        settings=settings,
        status=generation.get("status") or "queued",
        stage=generation.get("stage") or "Queued",
        progress=float(generation.get("progress") or 0.0),
        error=generation.get("error"),
        duration=generation.get("duration"),
        created_at=generation["created_at"],
        completed_at=generation.get("completed_at"),
        generation_seconds=generation.get("generation_seconds"),
        rtf=generation.get("rtf"),
        waveform=generation.get("waveform_json") or [],
        audio_url=f"/api/generations/{generation_id}/audio?format=wav" if completed else None,
        download_wav_url=(
            f"/api/generations/{generation_id}/audio?format=wav&download=1" if completed else None
        ),
        download_mp3_url=(
            f"/api/generations/{generation_id}/audio?format=mp3&download=1" if completed else None
        ),
        words=len(text.split()),
        characters=len(text),
    )
