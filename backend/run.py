r"""Launch the Voxa backend.

Usage:
    .\.venv\Scripts\python.exe backend\run.py

Environment:
    VOXA_HOST   bind address (default 127.0.0.1)
    VOXA_PORT   port (default 8000)
    HF_HOME     model cache (default %LOCALAPPDATA%\\Voxa\\models\\hf)
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BACKEND_DIR.parent
synthesized_root = str(PROJECT_DIR)
if synthesized_root not in sys.path:
    sys.path.insert(0, synthesized_root)
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Point Hugging Face at the persistent local cache before anything imports it.
if sys.platform == "win32":
    default_data = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "Voxa"
else:
    default_data = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "voxa"
os.environ.setdefault("HF_HOME", str(Path(os.environ.get("VOXA_DATA_DIR", default_data)) / "models" / "hf"))
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

import uvicorn  # noqa: E402

if __name__ == "__main__":
    host = os.environ.get("VOXA_HOST", "127.0.0.1")
    port = int(os.environ.get("VOXA_PORT", "8000"))
    uvicorn.run(
        "app.main:app",
        host=host,
        port=port,
        reload=False,
        log_level=os.environ.get("VOXA_LOG_LEVEL", "info").lower(),
        access_log=False,
    )
