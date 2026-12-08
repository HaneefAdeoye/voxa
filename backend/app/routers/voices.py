"""Voice library and cloned-voice reference endpoints."""

from __future__ import annotations

import logging
import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse

from .. import db
from ..config import VOICES_DIR
from ..presenters import present_voice
from ..schemas import AnalyzeResponse, VoiceCreate, VoiceOut
from ..services import audio

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/voices", tags=["voices"])


@router.get("", response_model=list[VoiceOut])
def list_voices() -> list[VoiceOut]:
    return [present_voice(voice) for voice in db.list_voices()]


@router.post("/analyze", response_model=AnalyzeResponse)
async def analyze_voice(file: UploadFile = File(...)) -> AnalyzeResponse:
    upload_id = audio.new_upload_id()
    directory = audio.TEMP_DIR / upload_id
    directory.mkdir(parents=True, exist_ok=True)
    try:
        original_path, original_name, _ = await audio.save_upload_limited(file, directory)
        source_info = audio.probe_audio(original_path)
        reference_path = directory / "reference.wav"
        result = audio.process_reference(original_path, reference_path, source_info)
        audio.save_analysis(directory, result, source_info, original_name)
        return AnalyzeResponse(
            upload_id=upload_id,
            original_name=original_name,
            duration=result["duration"],
            sample_rate=result["sample_rate"],
            waveform=result["waveform"],
            metrics=result["metrics"],
            preview_url=f"/api/voices/preview/{upload_id}",
            source=source_info,
        )
    except audio.AudioError:
        shutil.rmtree(directory, ignore_errors=True)
        raise
    except Exception:
        shutil.rmtree(directory, ignore_errors=True)
        logger.exception("Reference analysis failed")
        raise audio.AudioError(
            "The recording could not be analyzed. Try a different WAV or MP3 file."
        )


@router.get("/preview/{upload_id}")
def preview_upload(upload_id: str) -> FileResponse:
    directory = audio.temp_upload_dir(upload_id)
    path = directory / "reference.wav"
    if not path.exists():
        raise HTTPException(status_code=404, detail="That upload has expired.")
    return FileResponse(
        path,
        media_type="audio/wav",
        filename="voice-preview.wav",
        content_disposition_type="inline",
    )


@router.post("", response_model=VoiceOut, status_code=201)
def create_voice(payload: VoiceCreate) -> VoiceOut:
    if not payload.consent:
        raise HTTPException(
            status_code=400,
            detail="Confirm that you own this voice or have explicit permission to clone it.",
        )
    directory = audio.temp_upload_dir(payload.upload_id)
    reference_path = directory / "reference.wav"
    if not reference_path.exists():
        raise HTTPException(status_code=404, detail="That upload has expired. Please choose the file again.")

    try:
        analysis = audio.load_analysis(directory)
    except audio.AudioError as exc:
        raise HTTPException(status_code=404, detail=exc.message) from exc

    voice_id = uuid.uuid4().hex
    destination = VOICES_DIR / voice_id
    try:
        shutil.move(str(directory), str(destination))
    except OSError as exc:
        logger.exception("Could not save voice files")
        raise HTTPException(
            status_code=500,
            detail="Voxa could not save the voice files. Check that the data folder is writable.",
        ) from exc

    original_path = next(destination.glob("original.*"), None)
    new_reference = destination / "reference.wav"
    try:
        voice = db.insert_voice(
            {
                "id": voice_id,
                "name": payload.name,
                "reference_path": str(new_reference),
                "original_path": str(original_path) if original_path else None,
                "original_name": analysis.get("original_name"),
                "duration": float(analysis["duration"]),
                "source_sample_rate": int(analysis.get("source", {}).get("sample_rate") or 0),
                "metrics": analysis.get("metrics", {}),
                "waveform": analysis.get("waveform", []),
                "engine": db.get_settings().get("default_engine", "nano"),
                "consent_at": db.utc_now(),
                "created_at": db.utc_now(),
            }
        )
    except Exception:
        shutil.rmtree(destination, ignore_errors=True)
        logger.exception("Could not persist voice")
        raise HTTPException(status_code=500, detail="The voice could not be saved to the library.")

    assert voice is not None
    return present_voice(voice)


@router.get("/{voice_id}/sample")
def voice_sample(voice_id: str, download: bool = Query(False)) -> FileResponse:
    voice = db.get_voice(voice_id)
    if not voice:
        raise HTTPException(status_code=404, detail="Voice not found.")
    path = Path(voice["reference_path"])
    if not path.exists():
        raise HTTPException(status_code=404, detail="The voice sample file is missing.")
    filename = f"{_safe_filename(voice['name'])}.wav"
    return FileResponse(
        path,
        media_type="audio/wav",
        filename=filename if download else None,
        content_disposition_type="attachment" if download else "inline",
    )


@router.delete("/{voice_id}", status_code=204)
def delete_voice(voice_id: str) -> None:
    voice = db.get_voice(voice_id)
    if not voice:
        raise HTTPException(status_code=404, detail="Voice not found.")
    if db.active_generations_for_voice(voice_id):
        raise HTTPException(
            status_code=409,
            detail="This voice is being used by a generation. Wait for it to finish, then delete it.",
        )
    db.delete_voice(voice_id)
    path = Path(voice["reference_path"]).parent
    # Only delete directories inside the app's voice library.
    try:
        path.resolve().relative_to(VOICES_DIR.resolve())
        shutil.rmtree(path, ignore_errors=True)
    except ValueError:
        logger.warning("Refused to delete voice directory outside library: %s", path)


def _safe_filename(name: str) -> str:
    safe = "".join(ch if ch.isalnum() or ch in " -_()" else "_" for ch in name).strip()
    return safe[:50] or "voice"
