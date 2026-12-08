"""Chatterbox engine management: lazy loading, caching, synthesis, and unload.

The rest of the application depends only on this small facade. Swapping in a
different open-source engine later means adding one adapter here, not changing
the API or UI.
"""

from __future__ import annotations

import contextlib
import gc
import hashlib
import io
import logging
import os
import shutil
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import numpy as np
import psutil
import soundfile as sf

from ..config import CONDITIONALS_DIR, DEFAULT_ENGINE
from .audio import SAMPLE_RATE, assemble_generation

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[str, float], None]

ENGINE_DEFINITIONS: dict[str, dict[str, Any]] = {
    "nano": {
        "id": "nano",
        "label": "Chatterbox Nano",
        "short_label": "Nano",
        "parameters": "110M",
        "repo_id": "ResembleAI/chatterbox-nano",
        "license": "MIT",
        "description": "The efficient English model tuned for CPU inference. Best balance for this computer.",
        "quality": "High",
        "speed": "Fastest on this PC",
        "download_gb": 3.0,
        "min_free_ram_gb": 1.8,
        "recommended": True,
        "nano": True,
        "sample_rate": SAMPLE_RATE,
    },
    "turbo": {
        "id": "turbo",
        "label": "Chatterbox Turbo",
        "short_label": "Turbo",
        "parameters": "350M",
        "repo_id": "ResembleAI/chatterbox-turbo",
        "license": "MIT",
        "description": "The most expressive English model, with richer detail but much slower CPU generation.",
        "quality": "Maximum",
        "speed": "Slower on this PC",
        "download_gb": 4.0,
        "min_free_ram_gb": 2.6,
        "recommended": False,
        "nano": False,
        "sample_rate": SAMPLE_RATE,
    },
}


class EngineError(Exception):
    """Model error safe to display to the user."""

    def __init__(self, message: str, code: str = "engine_error") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass
class GenerationResult:
    audio_path: Path
    duration: float
    waveform: list[float]
    sample_rate: int
    generation_seconds: float
    rtf: float
    chunks: int


class ChatterboxAdapter:
    def __init__(self, definition: dict[str, Any]) -> None:
        self.definition = definition
        self.model = None
        self.device = "cpu"
        self.gpu: str | None = None
        self.cached_voice_path: str | None = None
        self.voice_cache: dict[str, Any] = {}
        self.cache_order: list[str] = []
        self.loaded_at: str | None = None

    def load(self) -> None:
        try:
            import torch
        except ImportError as exc:
            raise EngineError(
                "PyTorch is missing from the local AI environment. Run the installer again.",
                "missing_torch",
            ) from exc

        device = self._pick_device(torch)
        self.device = device
        threads = _cpu_threads()
        torch.set_num_threads(threads)
        # One inference stream feeds the model; extra inter-op workers only add
        # scheduling overhead. Denormals are flushed to keep the CPU path fast.
        try:
            torch.set_num_interop_threads(1)
        except RuntimeError:
            pass
        with contextlib.suppress(Exception):
            torch.set_flush_denormal(True)
        if device == "cuda":
            torch.cuda.empty_cache()
            try:
                self.gpu = torch.cuda.get_device_name(0)
            except Exception:
                self.gpu = None

        try:
            from chatterbox.tts_turbo import ChatterboxTurboTTS
        except Exception as exc:  # pragma: no cover - environment failure
            logger.exception("Could not import Chatterbox")
            raise EngineError(
                "The local speech engine could not start. Re-run the installer to repair its dependencies.",
                "engine_import_failed",
            ) from exc

        try:
            # Chatterbox prints tqdm bars to stderr. Model load and inference are
            # wrapped so useful console logs stay readable; progress reaches the
            # UI through the job API instead.
            with contextlib.redirect_stderr(io.StringIO()):
                local_path = self._local_snapshot()
                if local_path is not None:
                    logger.info("Loading %s from the local cache (offline)", self.definition["label"])
                    self.model = ChatterboxTurboTTS.from_local(
                        local_path,
                        device,
                        nano=bool(self.definition["nano"]),
                    )
                else:
                    logger.info("Downloading %s weights (first run only)", self.definition["label"])
                    self.model = ChatterboxTurboTTS.from_pretrained(
                        device=device,
                        nano=bool(self.definition["nano"]),
                    )
        except Exception as exc:
            message = str(exc).lower()
            logger.exception("Model load failed")
            if any(token in message for token in ("out of memory", "cannot allocate", "paging file")):
                raise EngineError(
                    "There was not enough memory to load the voice model. Close other apps, "
                    "or switch to the smaller Nano model in Settings.",
                    "out_of_memory",
                ) from exc
            if any(
                marker in message
                for marker in (
                    "offline",
                    "connection",
                    "max retries",
                    "timed out",
                    "network",
                    "resolve",
                    "download",
                    "local file",
                )
            ):
                raise EngineError(
                    "The model has not finished downloading. Connect to the internet once, "
                    "then try again. After that, Voxa works fully offline.",
                    "model_download_required",
                ) from exc
            raise EngineError(
                "The voice model could not be loaded. Restart Voxa and try again. "
                "If it keeps happening, run the installer to repair the AI environment.",
                "model_load_failed",
            ) from exc

        self.loaded_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self.voice_cache.clear()
        self.cache_order.clear()
        self.cached_voice_path = None
        logger.info("Loaded %s on %s with %s CPU threads", self.definition["label"], device, threads)

    def _local_snapshot(self) -> str | None:
        """Return a complete cached snapshot, or None when a download is needed.

        Resolving the snapshot locally keeps model loading fully offline after
        the first download and skips the Hugging Face revision request.
        """
        try:
            from huggingface_hub import snapshot_download
        except Exception:
            return None
        try:
            path = snapshot_download(
                repo_id=self.definition["repo_id"],
                allow_patterns=["*.safetensors", "*.json", "*.txt", "*.pt", "*.model"],
                local_files_only=True,
            )
        except Exception:
            return None
        root = Path(path)
        required = [
            "ve.safetensors",
            "s3gen_meanflow.safetensors",
            "tokenizer_config.json",
            "vocab.json",
            "merges.txt",
            "t3_nano_v1.safetensors" if self.definition["nano"] else "t3_turbo_v1.safetensors",
        ]
        return path if all((root / name).is_file() for name in required) else None

    def _pick_device(self, torch) -> str:
        if torch.cuda.is_available():
            return "cuda"
        mps = getattr(torch.backends, "mps", None)
        if mps is not None and mps.is_available():
            return "mps"
        return "cpu"

    def _conditionals_cache_path(self, reference_path: Path) -> Path:
        stat = reference_path.stat()
        digest = hashlib.sha256()
        digest.update(str(self.definition["id"]).encode("utf-8"))
        digest.update(str(reference_path.resolve()).encode("utf-8"))
        digest.update(str(stat.st_size).encode("ascii"))
        digest.update(str(stat.st_mtime_ns).encode("ascii"))
        return CONDITIONALS_DIR / f"{digest.hexdigest()[:32]}.pt"

    def _restore_conditionals(self, cache_path: Path) -> bool:
        if not cache_path.is_file():
            return False
        try:
            from chatterbox.tts_turbo import Conditionals

            conds = Conditionals.load(cache_path, map_location=self.device).to(self.device)
            self.model.conds = conds
            logger.info("Loaded cached voice conditioning from disk")
            return True
        except Exception:
            logger.warning("Ignoring an unreadable voice cache file", exc_info=True)
            cache_path.unlink(missing_ok=True)
            return False

    def _store_conditionals(self, cache_path: Path) -> None:
        try:
            self.model.conds.save(cache_path)
            cached = sorted(
                CONDITIONALS_DIR.glob("*.pt"),
                key=lambda path: path.stat().st_mtime,
                reverse=True,
            )
            for stale in cached[64:]:
                stale.unlink(missing_ok=True)
        except Exception:
            logger.warning("Could not save the voice conditioning cache", exc_info=True)

    def _remember_voice(self, path_key: str) -> None:
        self.voice_cache[path_key] = self.model.conds
        if path_key in self.cache_order:
            self.cache_order.remove(path_key)
        self.cache_order.append(path_key)
        self.cached_voice_path = path_key
        while len(self.cache_order) > 8:
            oldest = self.cache_order.pop(0)
            self.voice_cache.pop(oldest, None)

    def prepare_voice(self, reference_path: Path) -> None:
        if self.model is None:
            raise EngineError("The speech model is not loaded.", "model_not_loaded")
        path_key = str(reference_path.resolve())
        if self.cached_voice_path == path_key:
            return
        if path_key in self.voice_cache:
            self.model.conds = self.voice_cache[path_key]
            self.cached_voice_path = path_key
            return

        try:
            cache_path = self._conditionals_cache_path(reference_path)
        except OSError:
            cache_path = None
        if cache_path is not None and self._restore_conditionals(cache_path):
            self._remember_voice(path_key)
            return

        try:
            with contextlib.redirect_stderr(io.StringIO()):
                self.model.prepare_conditionals(path_key, norm_loudness=False)
        except Exception as exc:
            logger.exception("Voice conditioning failed")
            message = str(exc).lower()
            if "longer than" in message or "5 seconds" in message:
                raise EngineError(
                    "The voice reference is too short for the model. Use a clip of at least 5 seconds.",
                    "reference_too_short",
                ) from exc
            if "out of memory" in message:
                raise EngineError(
                    "There was not enough memory to analyze this voice. Close other apps and try again.",
                    "out_of_memory",
                ) from exc
            raise EngineError(
                "This voice reference could not be processed. Try a clean 10–20 second recording.",
                "conditioning_failed",
            ) from exc

        if cache_path is not None:
            self._store_conditionals(cache_path)
        self._remember_voice(path_key)

    def synthesize(self, text: str, temperature: float) -> np.ndarray:
        if self.model is None:
            raise EngineError("The speech model is not loaded.", "model_not_loaded")
        try:
            import torch

            with torch.inference_mode(), contextlib.redirect_stderr(io.StringIO()):
                wav = self.model.generate(
                    text,
                    audio_prompt_path=None,
                    temperature=float(temperature),
                )
            audio = wav.squeeze(0).detach().cpu().float().numpy()
            return audio.astype(np.float32, copy=False)
        except EngineError:
            raise
        except Exception as exc:
            message = str(exc).lower()
            logger.exception("Synthesis failed")
            if "out of memory" in message or "cannot allocate" in message:
                raise EngineError(
                    "The computer ran out of memory while generating speech. Try a shorter script, "
                    "close other applications, or switch to Nano.",
                    "out_of_memory",
                ) from exc
            raise EngineError(
                "Speech generation stopped unexpectedly. Try the same line again, or shorten it.",
                "synthesis_failed",
            ) from exc

    def unload(self) -> None:
        self.model = None
        self.voice_cache.clear()
        self.cache_order.clear()
        self.cached_voice_path = None
        self.loaded_at = None
        gc.collect()
        try:
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass


def _cpu_threads() -> int:
    override = os.environ.get("VOXA_CPU_THREADS")
    if override:
        try:
            return max(1, min(16, int(override)))
        except ValueError:
            pass
    # The decoder is latency-bound, and using the logical cores measured about
    # 20% faster than the physical-core count on this 4C/8T CPU.
    logical = psutil.cpu_count(logical=True) or 4
    return max(1, min(8, logical))


def warm_runtime() -> None:
    """Import PyTorch and Chatterbox before the first generation.

    On Windows the first import of the speech stack can take tens of seconds
    (and much longer on a cold disk). Doing it in a background thread while the
    person browses means pressing Generate does not pay for it.
    """

    def work() -> None:
        started = time.perf_counter()
        try:
            import torch  # noqa: F401
            from chatterbox.tts_turbo import ChatterboxTurboTTS  # noqa: F401
        except Exception:
            logger.debug("Speech runtime preload failed", exc_info=True)
            return
        logger.info("Speech runtime preloaded in %.1fs", time.perf_counter() - started)

    threading.Thread(target=work, name="voxa-runtime-preload", daemon=True).start()


class EngineManager:
    """Serializes access to one resident model.

    Threading model: a lock covers loading/unloading, and a separate inference
    lock prevents two synthesis jobs from mutating the adapter concurrently.
    The status endpoint never waits for either lock.
    """

    def __init__(self) -> None:
        self._adapter: ChatterboxAdapter | None = None
        self._engine_name: str | None = None
        self._state = "not_loaded"
        self._error: str | None = None
        self._load_started_at: float | None = None
        self._last_load_seconds: float | None = None
        self._load_lock = threading.Lock()
        self._inference_lock = threading.RLock()
        self._background_lock = threading.Lock()
        self._load_thread: threading.Thread | None = None

    def _definition(self, name: str | None) -> dict[str, Any]:
        key = (name or DEFAULT_ENGINE).lower()
        if key not in ENGINE_DEFINITIONS:
            raise EngineError(f"Unknown speech engine: {key}", "unknown_engine")
        return ENGINE_DEFINITIONS[key]

    def ensure_loaded(self, name: str | None = None) -> ChatterboxAdapter:
        # Loading/switching a model must never happen while another request is
        # synthesizing with the current one. RLock allows synthesize_script to
        # call this while it already owns the inference lock.
        with self._inference_lock:
            return self._ensure_loaded_locked(name)

    def _ensure_loaded_locked(self, name: str | None = None) -> ChatterboxAdapter:
        definition = self._definition(name)
        if self._adapter is not None and self._engine_name == definition["id"]:
            self._state = "ready"
            return self._adapter

        with self._load_lock:
            if self._adapter is not None and self._engine_name == definition["id"]:
                self._state = "ready"
                return self._adapter

            available_gb = psutil.virtual_memory().available / (1024**3)
            if available_gb < definition["min_free_ram_gb"]:
                self._state = "error"
                self._error = "Not enough free memory."
                raise EngineError(
                    f"The {definition['short_label']} model needs about "
                    f"{definition['min_free_ram_gb']:.1f} GB of free memory. Only "
                    f"{available_gb:.1f} GB is available. Close other apps or switch to Nano.",
                    "insufficient_memory",
                )

            if self._adapter is not None:
                self._adapter.unload()
                self._adapter = None
                self._engine_name = None

            self._state = "loading"
            self._error = None
            started = time.perf_counter()
            self._load_started_at = started
            try:
                adapter = ChatterboxAdapter(definition)
                adapter.load()
            except EngineError as exc:
                self._state = "error"
                self._error = exc.message
                raise
            except Exception as exc:
                self._state = "error"
                self._error = "The model failed to load."
                logger.exception("Unexpected model load failure")
                raise EngineError(
                    "The voice model could not be loaded. Restart Voxa and try again.",
                    "model_load_failed",
                ) from exc
            self._last_load_seconds = round(time.perf_counter() - started, 1)
            self._adapter = adapter
            self._engine_name = definition["id"]
            self._state = "ready"
            self._error = None
            return adapter

    def start_background_load(self, name: str | None = None) -> dict[str, Any]:
        definition = self._definition(name)
        with self._background_lock:
            if self._state == "ready" and self._engine_name == definition["id"]:
                return self.status()
            if self._load_thread and self._load_thread.is_alive():
                return self.status()

            self._state = "loading"
            self._error = None
            self._load_started_at = time.perf_counter()

            def work() -> None:
                try:
                    self.ensure_loaded(definition["id"])
                except EngineError as exc:
                    self._state = "error"
                    self._error = exc.message
                    logger.warning("Model preload failed: %s", exc.message)
                except Exception:
                    self._state = "error"
                    self._error = "The model failed to load."
                    logger.exception("Unexpected model preload failure")
                finally:
                    with self._background_lock:
                        self._load_thread = None

            thread = threading.Thread(target=work, name="voxa-model-load", daemon=True)
            self._load_thread = thread
            thread.start()
        return self.status()

    def status(self) -> dict[str, Any]:
        name = self._engine_name
        definition = ENGINE_DEFINITIONS.get(name or "", None)
        loading_elapsed = (
            round(time.perf_counter() - self._load_started_at, 1)
            if self._state == "loading" and self._load_started_at
            else None
        )
        return {
            "state": self._state,
            "engine": name,
            "label": definition["label"] if definition else None,
            "loaded_at": self._adapter.loaded_at if self._adapter else None,
            "device": self._adapter.device if self._adapter else "cpu",
            "gpu": self._adapter.gpu if self._adapter else None,
            "error": self._error,
            "load_seconds": self._last_load_seconds,
            "loading_elapsed": loading_elapsed,
            "cached_voices": len(self._adapter.voice_cache) if self._adapter else 0,
        }

    def unload(self) -> None:
        with self._inference_lock:
            if self._load_thread and self._load_thread.is_alive():
                raise EngineError("Wait for the model to finish loading before unloading it.")
            with self._load_lock:
                if self._adapter is not None:
                    self._adapter.unload()
                self._adapter = None
                self._engine_name = None
                self._state = "not_loaded"
                self._error = None

    def synthesize_script(
        self,
        *,
        engine_name: str,
        reference_path: Path,
        chunks: list[Any],
        output_dir: Path,
        speed: float,
        temperature: float,
        pause_ms: int,
        normalize_output: bool,
        progress: ProgressCallback,
    ) -> GenerationResult:
        definition = self._definition(engine_name)
        started = time.perf_counter()
        output_dir.mkdir(parents=True, exist_ok=True)

        with self._inference_lock:
            if self._adapter is None or self._engine_name != definition["id"]:
                progress("Loading the voice model (first run may download weights)", 2.0)
            adapter = self.ensure_loaded(definition["id"])
            progress("Analyzing the voice reference", 8.0)
            adapter.prepare_voice(reference_path)

            chunk_dir = output_dir / "_chunks"
            chunk_dir.mkdir(parents=True, exist_ok=True)
            chunk_paths: list[Path] = []
            pauses: list[int] = []
            total_chunks = len(chunks)
            if total_chunks == 0:
                raise EngineError("There is no text to synthesize.", "empty_text")

            try:
                for index, chunk in enumerate(chunks):
                    text = getattr(chunk, "text", "")
                    base_progress = 12.0 + (index / total_chunks) * 76.0
                    progress(
                        f"Generating segment {index + 1} of {total_chunks}",
                        round(base_progress, 1),
                    )
                    audio = adapter.synthesize(text, temperature=temperature)
                    if audio.size < 200:
                        raise EngineError(
                            "The model returned an empty segment. Try rephrasing that sentence.",
                            "empty_audio",
                        )
                    chunk_path = chunk_dir / f"chunk_{index:05d}.wav"
                    sf.write(str(chunk_path), audio, SAMPLE_RATE, subtype="PCM_16")
                    chunk_paths.append(chunk_path)
                    extra = 150 if getattr(chunk, "paragraph_end", False) else 0
                    pauses.append(int(pause_ms) + extra)
                    progress(
                        f"Generated segment {index + 1} of {total_chunks}",
                        round(12.0 + ((index + 1) / total_chunks) * 76.0, 1),
                    )

                progress("Assembling audio and applying polish", 91.0)
                audio_path = output_dir / "audio.wav"
                result = assemble_generation(
                    chunk_paths=chunk_paths,
                    pause_after_ms=pauses,
                    speed=speed,
                    normalize_output=normalize_output,
                    output_path=audio_path,
                )
                elapsed = time.perf_counter() - started
                progress("Complete", 100.0)
                return GenerationResult(
                    audio_path=audio_path,
                    duration=float(result["duration"]),
                    waveform=list(result["waveform"]),
                    sample_rate=int(result["sample_rate"]),
                    generation_seconds=round(elapsed, 2),
                    rtf=round(result["duration"] / max(elapsed, 0.01), 3),
                    chunks=total_chunks,
                )
            finally:
                shutil.rmtree(chunk_dir, ignore_errors=True)


engine_manager = EngineManager()
