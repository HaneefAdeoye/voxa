"""Text-to-speech generation and history endpoints."""

from __future__ import annotations

import logging
import re
import shutil
import uuid
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import FileResponse

from .. import db
from ..config import GENERATIONS_DIR, MAX_GENERATION_CHUNKS
from ..presenters import present_generation
from ..schemas import (
    GenerationCreate,
    GenerationOut,
    TextValidationRequest,
    TextValidationResponse,
)
from ..services import audio
from ..services.chunking import plan_script
from ..services.jobs import generation_runner
from ..services.language import normalize_for_speech, validate_english

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/generations", tags=["generations"])
text_router = APIRouter(prefix="/api/text", tags=["text"])


@text_router.post("/validate", response_model=TextValidationResponse)
def validate_text(payload: TextValidationRequest) -> TextValidationResponse:
    validation = validate_english(payload.text)
    plan = plan_script(validation.normalized_text) if validation.valid else None
    return TextValidationResponse(
        **validation.to_dict(),
        chunks=plan.count if plan else 0,
    )


@router.get("", response_model=list[GenerationOut])
def list_generations(limit: int = Query(100, ge=1, le=500)) -> list[GenerationOut]:
    return [present_generation(item) for item in db.list_generations(limit=limit)]


@router.post("", response_model=GenerationOut, status_code=status.HTTP_202_ACCEPTED)
def create_generation(payload: GenerationCreate) -> GenerationOut:
    voice = db.get_voice(payload.voice_id)
    if not voice:
        raise HTTPException(status_code=404, detail="That voice is no longer in your library.")

    validation = validate_english(payload.text)
    if not validation.valid:
        raise HTTPException(status_code=400, detail=validation.reason)

    text = normalize_for_speech(validation.normalized_text)
    plan = plan_script(text)
    if plan.count == 0:
        raise HTTPException(status_code=400, detail="Enter some English text to generate.")
    if plan.count > MAX_GENERATION_CHUNKS:
        raise HTTPException(
            status_code=400,
            detail="This script is longer than one generation can render. Split it into two or more parts.",
        )

    if payload.engine:
        engine_name = payload.engine
    else:
        engine_name = db.get_settings().get("default_engine", "nano")
    if engine_name not in {"nano", "turbo"}:
        engine_name = "nano"

    generation_id = uuid.uuid4().hex
    output_dir = GENERATIONS_DIR / generation_id
    output_dir.mkdir(parents=True, exist_ok=True)

    settings = {
        "speed": round(float(payload.speed), 3),
        "temperature": round(float(payload.temperature), 3),
        "pause_ms": int(payload.pause_ms),
        "normalize_output": bool(payload.normalize_output),
        "chunks": plan.count,
        "words": plan.words,
    }
    try:
        generation = db.insert_generation(
            {
                "id": generation_id,
                "voice_id": voice["id"],
                "voice_name": voice["name"],
                "voice_reference_path": voice["reference_path"],
                "text": text,
                "engine": engine_name,
                "settings": settings,
                "status": "queued",
                "stage": "Queued",
                "progress": 0.0,
                "created_at": db.utc_now(),
            }
        )
    except Exception:
        shutil.rmtree(output_dir, ignore_errors=True)
        logger.exception("Could not create generation record")
        raise HTTPException(status_code=500, detail="The generation could not be queued.")

    assert generation is not None
    generation_runner.submit(generation_id)
    return present_generation(generation)


@router.get("/{generation_id}", response_model=GenerationOut)
def get_generation(generation_id: str) -> GenerationOut:
    generation = db.get_generation(generation_id)
    if not generation:
        raise HTTPException(status_code=404, detail="Generation not found.")
    return present_generation(generation)


@router.get("/{generation_id}/audio")
def get_generation_audio(
    generation_id: str,
    format: Literal["wav", "mp3"] = Query("wav"),
    download: bool = Query(False),
) -> FileResponse:
    generation = db.get_generation(generation_id)
    if not generation:
        raise HTTPException(status_code=404, detail="Generation not found.")
    if generation["status"] != "completed":
        raise HTTPException(status_code=409, detail="This generation is not finished yet.")

    raw_path = generation.get("audio_path")
    if not raw_path:
        raise HTTPException(status_code=404, detail="The generated audio file is missing.")
    wav_path = Path(raw_path)
    try:
        wav_path.resolve().relative_to(GENERATIONS_DIR.resolve())
    except ValueError:
        raise HTTPException(status_code=500, detail="The generated audio path is invalid.")
    if not wav_path.exists():
        raise HTTPException(status_code=404, detail="The generated audio file is missing.")

    if format == "mp3":
        mp3_path = wav_path.with_suffix(".mp3")
        try:
            audio.ensure_mp3(wav_path, mp3_path)
        except audio.AudioError as exc:
            raise HTTPException(status_code=500, detail=exc.message) from exc
        path = mp3_path
        media_type = "audio/mpeg"
    else:
        path = wav_path
        media_type = "audio/wav"

    voice_slug = re.sub(r"[^A-Za-z0-9_-]+", "-", generation["voice_name"]).strip("-") or "voice"
    filename = f"voxa-{voice_slug[:40]}-{generation_id[:6]}.{format}"
    return FileResponse(
        path,
        media_type=media_type,
        filename=filename if download else None,
        content_disposition_type="attachment" if download else "inline",
    )


@router.delete("/{generation_id}", status_code=204)
def delete_generation(generation_id: str) -> None:
    generation = db.get_generation(generation_id)
    if not generation:
        raise HTTPException(status_code=404, detail="Generation not found.")
    if generation["status"] in {"queued", "running"}:
        raise HTTPException(
            status_code=409,
            detail="This generation is still running. Wait for it to finish before deleting it.",
        )
    db.delete_generation(generation_id)
    if generation.get("audio_path"):
        shutil.rmtree(Path(generation["audio_path"]).parent, ignore_errors=True)
    else:
        shutil.rmtree(GENERATIONS_DIR / generation_id, ignore_errors=True)
