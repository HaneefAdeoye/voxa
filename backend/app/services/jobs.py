"""Background generation queue with durable progress state."""

from __future__ import annotations

import logging
import shutil
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from .. import db
from ..config import GENERATIONS_DIR
from .chunking import plan_script
from .engine import EngineError, engine_manager

logger = logging.getLogger(__name__)


class GenerationRunner:
    def __init__(self) -> None:
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="voxa-generation")

    def submit(self, generation_id: str) -> None:
        self._executor.submit(self._run, generation_id)

    def _progress(self, generation_id: str, stage: str, percent: float) -> None:
        db.update_generation(
            generation_id,
            stage=stage,
            progress=round(max(0.0, min(100.0, percent)), 1),
        )

    def _fail(self, generation_id: str, message: str) -> None:
        db.update_generation(
            generation_id,
            status="failed",
            stage="Failed",
            error=message,
            completed_at=db.utc_now(),
        )

    def _run(self, generation_id: str) -> None:
        generation = db.get_generation(generation_id)
        if not generation:
            logger.error("Generation %s disappeared before it started", generation_id)
            return

        output_dir = GENERATIONS_DIR / generation_id
        started = time.perf_counter()
        db.update_generation(generation_id, status="running", stage="Starting", progress=1.0, error=None)

        voice = db.get_voice(generation["voice_id"]) if generation.get("voice_id") else None
        if not voice:
            self._fail(
                generation_id,
                "The selected voice is no longer available. Choose another voice and try again.",
            )
            return

        reference_path = Path(voice["reference_path"])
        if not reference_path.exists():
            self._fail(
                generation_id,
                "The voice reference file is missing. Delete this voice and upload it again.",
            )
            return

        settings = generation.get("settings_json") or {}
        try:
            plan = plan_script(generation["text"])
            if plan.count == 0:
                raise EngineError("Enter some English text to generate.", "empty_text")

            def progress(stage: str, percent: float) -> None:
                self._progress(generation_id, stage, percent)

            result = engine_manager.synthesize_script(
                engine_name=generation["engine"],
                reference_path=reference_path,
                chunks=plan.chunks,
                output_dir=output_dir,
                speed=float(settings.get("speed", 1.0)),
                temperature=float(settings.get("temperature", 0.8)),
                pause_ms=int(settings.get("pause_ms", 180)),
                normalize_output=bool(settings.get("normalize_output", True)),
                progress=progress,
            )

            elapsed = time.perf_counter() - started
            db.update_generation(
                generation_id,
                status="completed",
                stage="Complete",
                progress=100.0,
                audio_path=str(result.audio_path),
                duration=result.duration,
                waveform=result.waveform,
                generation_seconds=round(elapsed, 2),
                rtf=result.rtf,
                completed_at=db.utc_now(),
                error=None,
            )
            logger.info(
                "Generation %s completed: %.1fs audio in %.1fs (%.2fx realtime)",
                generation_id,
                result.duration,
                elapsed,
                result.rtf,
            )
        except EngineError as exc:
            logger.warning("Generation %s failed: %s", generation_id, exc.message)
            shutil.rmtree(output_dir, ignore_errors=True)
            self._fail(generation_id, exc.message)
        except Exception:
            logger.error("Unexpected generation failure:\n%s", traceback.format_exc())
            shutil.rmtree(output_dir, ignore_errors=True)
            self._fail(
                generation_id,
                "Generation failed unexpectedly. Please try again, and use a shorter script if the "
                "problem continues.",
            )

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)


generation_runner = GenerationRunner()
