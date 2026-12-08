"""System information, model lifecycle, and settings endpoints."""

from __future__ import annotations

import logging
import os
import platform
import subprocess
import sys
import time
from importlib import metadata
from typing import Any

import psutil
from fastapi import APIRouter, HTTPException

from .. import db
from ..config import (
    APP_NAME,
    APP_VERSION,
    DATA_DIR,
    DB_PATH,
    GENERATIONS_DIR,
    MODELS_DIR,
    TEMP_DIR,
    VOICES_DIR,
)
from ..schemas import ModelLoadRequest, OpenFolderRequest, SettingsOut, SettingsUpdate
from ..services import audio
from ..services.engine import ENGINE_DEFINITIONS, EngineError, engine_manager

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["system"])

_STORAGE_CACHE: dict[str, Any] = {"at": 0.0, "value": None}
_FOLDER_KINDS = {
    "data": DATA_DIR,
    "voices": VOICES_DIR,
    "generations": GENERATIONS_DIR,
    "models": MODELS_DIR,
}


def _hardware() -> dict[str, Any]:
    memory = psutil.virtual_memory()
    status = engine_manager.status()
    device = status.get("device") or "cpu"
    return {
        "cpu": platform.processor() or platform.machine(),
        "physical_cores": psutil.cpu_count(logical=False) or 0,
        "logical_cores": psutil.cpu_count(logical=True) or 0,
        "total_ram_gb": round(memory.total / (1024**3), 2),
        "available_ram_gb": round(memory.available / (1024**3), 2),
        "device": device,
        "gpu": status.get("gpu"),
        "accelerated": device != "cpu",
    }


def _version(distribution: str) -> str | None:
    try:
        return metadata.version(distribution)
    except metadata.PackageNotFoundError:
        return None
    except Exception:
        return None


def _runtime() -> dict[str, Any]:
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "torch": _version("torch"),
        "transformers": _version("transformers"),
    }


def _storage(force: bool = False) -> dict[str, int]:
    now = time.time()
    if force or not _STORAGE_CACHE["value"] or now - _STORAGE_CACHE["at"] > 20:
        _STORAGE_CACHE["value"] = db.storage_usage()
        _STORAGE_CACHE["at"] = now
    return _STORAGE_CACHE["value"]  # type: ignore[return-value]


def _engines() -> list[dict[str, Any]]:
    items = []
    for key, definition in ENGINE_DEFINITIONS.items():
        items.append(
            {
                "id": key,
                "label": definition["label"],
                "short_label": definition["short_label"],
                "parameters": definition["parameters"],
                "license": definition["license"],
                "description": definition["description"],
                "quality": definition["quality"],
                "speed": definition["speed"],
                "download_gb": definition["download_gb"],
                "recommended": definition["recommended"],
            }
        )
    return items


@router.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "app": APP_NAME, "version": APP_VERSION}


@router.get("/engines")
def engines() -> dict[str, Any]:
    return {"engines": _engines(), "default": db.get_settings().get("default_engine", "nano")}


@router.get("/system")
def system() -> dict[str, Any]:
    voice_count = len(db.list_voices())
    generations = db.list_generations(limit=1)
    return {
        "app": {"name": APP_NAME, "version": APP_VERSION, "offline_ready": True},
        "hardware": _hardware(),
        "runtime": _runtime(),
        "model": engine_manager.status(),
        "ffmpeg": audio.ffmpeg_version(),
        "storage": _storage(),
        "paths": {
            "data": str(DATA_DIR),
            "voices": str(VOICES_DIR),
            "generations": str(GENERATIONS_DIR),
            "models": str(MODELS_DIR),
            "database": str(DB_PATH),
            "temp": str(TEMP_DIR),
        },
        "counts": {
            "voices": voice_count,
            "generations": len(db.list_generations(limit=500)),
            "active": db.active_generations_count(),
        },
        "engines": _engines(),
        "recent_generation": bool(generations),
    }


@router.post("/models/load")
def load_model(payload: ModelLoadRequest | None = None) -> dict[str, Any]:
    engine_name = payload.engine if payload and payload.engine else None
    if engine_name is None:
        engine_name = str(db.get_settings().get("default_engine", "nano"))
    if engine_name not in ENGINE_DEFINITIONS:
        raise HTTPException(status_code=400, detail="Unknown speech engine.")
    try:
        return engine_manager.start_background_load(engine_name)
    except EngineError as exc:
        raise HTTPException(status_code=503, detail=exc.message) from exc


@router.post("/models/unload")
def unload_model() -> dict[str, Any]:
    try:
        engine_manager.unload()
    except EngineError as exc:
        raise HTTPException(status_code=409, detail=exc.message) from exc
    return engine_manager.status()


@router.get("/settings", response_model=SettingsOut)
def read_settings() -> SettingsOut:
    return SettingsOut(**db.get_settings())


@router.patch("/settings", response_model=SettingsOut)
def update_settings(payload: SettingsUpdate) -> SettingsOut:
    updates = payload.model_dump(exclude_none=True)
    if not updates:
        return SettingsOut(**db.get_settings())
    return SettingsOut(**db.set_settings(updates))


@router.get("/storage")
def storage(force: bool = False) -> dict[str, int]:
    return _storage(force=force)


@router.post("/system/open-folder")
def open_folder(payload: OpenFolderRequest) -> dict[str, Any]:
    target = _FOLDER_KINDS.get(payload.kind)
    if target is None:
        raise HTTPException(status_code=400, detail="Unknown folder.")
    target.mkdir(parents=True, exist_ok=True)
    path = target.resolve()
    try:
        if os.name == "nt":
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except Exception as exc:
        logger.warning("Could not open folder %s: %s", path, exc)
        raise HTTPException(
            status_code=500,
            detail=f"The folder could not be opened automatically. It lives at: {path}",
        ) from exc
    return {"opened": True, "path": str(path)}


@router.post("/system/cleanup-temp")
def cleanup_temp() -> dict[str, Any]:
    removed = audio.cleanup_temp_uploads(max_age_hours=0)
    return {"removed": removed}
