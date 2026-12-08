"""Application configuration and local storage paths."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "Voxa"
APP_VERSION = "1.0.0"
ROOT_DIR = Path(__file__).resolve().parents[2]
FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"


def _default_data_dir() -> Path:
    override = os.environ.get("VOXA_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        return base / "Voxa"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Voxa"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "voxa"


DATA_DIR = _default_data_dir()
VOICES_DIR = DATA_DIR / "voices"
GENERATIONS_DIR = DATA_DIR / "generations"
TEMP_DIR = DATA_DIR / "tmp"
MODELS_DIR = Path(os.environ.get("VOXA_MODELS_DIR", DATA_DIR / "models")).resolve()
HF_HOME = Path(os.environ.get("HF_HOME", MODELS_DIR / "hf")).resolve()
DB_PATH = Path(os.environ.get("VOXA_DB_PATH", DATA_DIR / "voxa.db")).resolve()
CONDITIONALS_DIR = Path(os.environ.get("VOXA_CONDITIONALS_DIR", DATA_DIR / "conditionals")).resolve()

# These must be set before transformers / huggingface_hub are imported.
os.environ.setdefault("HF_HOME", str(HF_HOME))
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("TQDM_DISABLE", "1")
os.environ.setdefault("PYTHONIOENCODING", "utf-8")

MAX_UPLOAD_BYTES = 50 * 1024 * 1024
MAX_REFERENCE_SECONDS = 60.0
MIN_REFERENCE_SECONDS = 5.0
HARD_MAX_REFERENCE_SECONDS = 300.0
MAX_TEXT_CHARS = 200_000
MAX_CHUNK_CHARS = 280
# 200,000 characters at the 280-character chunk size is ~715 segments. Sentence
# boundaries can shorten chunks, so allow 25% headroom before rejecting a script.
MAX_GENERATION_CHUNKS = 900
ALLOWED_AUDIO_EXTENSIONS = {".wav", ".mp3", ".m4a", ".flac", ".ogg"}
DEFAULT_ENGINE = os.environ.get("VOXA_ENGINE", "nano").strip().lower()
if DEFAULT_ENGINE not in {"nano", "turbo"}:
    DEFAULT_ENGINE = "nano"

CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
]

DATA_DIR.mkdir(parents=True, exist_ok=True)
VOICES_DIR.mkdir(parents=True, exist_ok=True)
GENERATIONS_DIR.mkdir(parents=True, exist_ok=True)
TEMP_DIR.mkdir(parents=True, exist_ok=True)
MODELS_DIR.mkdir(parents=True, exist_ok=True)
HF_HOME.mkdir(parents=True, exist_ok=True)
CONDITIONALS_DIR.mkdir(parents=True, exist_ok=True)


def resolve_data_relative(path_value: str) -> Path:
    path = Path(path_value)
    if not path.is_absolute():
        path = DATA_DIR / path
    return path.resolve()


def is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False
