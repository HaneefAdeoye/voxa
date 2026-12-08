"""Shared pytest fixtures.

The app reads VOXA_DATA_DIR at import time, so this must run before any
application module is imported. Each test session gets an isolated data folder
in the system temp directory; the real voice library is never touched.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

import pytest

TEST_DATA_DIR = Path(tempfile.mkdtemp(prefix="voxa-test-"))
os.environ["VOXA_DATA_DIR"] = str(TEST_DATA_DIR)
os.environ.setdefault("HF_HOME", str(TEST_DATA_DIR / "models" / "hf"))
os.environ.setdefault("TQDM_DISABLE", "1")

import sys  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def reference_wav(tmp_path_factory) -> Path:
    """Prefer the real speech benchmark clip; fall back to a synthetic tone."""
    source = Path(__file__).resolve().parents[1] / "benchmarks" / "reference.wav"
    if source.exists():
        return source

    import numpy as np
    import soundfile as sf

    sample_rate = 24_000
    duration = 8.0
    t = np.linspace(0, duration, int(sample_rate * duration), endpoint=False)
    carrier = 150 + 70 * np.sin(2 * np.pi * 2.2 * t)
    wave = 0.25 * np.sin(2 * np.pi * carrier * t) * (0.55 + 0.45 * np.sin(2 * np.pi * 3.1 * t))
    path = tmp_path_factory.mktemp("audio") / "synthetic.wav"
    sf.write(str(path), wave.astype("float32"), sample_rate)
    return path


@pytest.fixture(scope="session", autouse=True)
def cleanup_data_dir():
    db.init_db()
    yield
    from app.services.engine import engine_manager

    try:
        engine_manager.unload()
    except Exception:
        pass
    shutil.rmtree(TEST_DATA_DIR, ignore_errors=True)
