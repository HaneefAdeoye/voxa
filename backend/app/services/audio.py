"""Audio ingestion, processing, and export helpers.

All speech processing is local. FFmpeg handles format decoding and encoding;
SoundFile/NumPy handle analysis and chunk assembly.
"""

from __future__ import annotations

import json
import logging
import math
import os
import re
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Awaitable, Callable

import numpy as np
import soundfile as sf

from ..config import (
    ALLOWED_AUDIO_EXTENSIONS,
    HARD_MAX_REFERENCE_SECONDS,
    MAX_REFERENCE_SECONDS,
    MAX_UPLOAD_BYTES,
    MIN_REFERENCE_SECONDS,
    TEMP_DIR,
)

logger = logging.getLogger(__name__)

SAMPLE_RATE = 24_000
UPLOAD_ID_RE = re.compile(r"^[a-f0-9]{32}$")


class AudioError(Exception):
    """An audio problem that can be explained safely to a normal user."""


def _binary(name: str, env_key: str) -> str | None:
    override = os.environ.get(env_key)
    if override and Path(override).exists():
        return override
    return shutil.which(name)


def ffmpeg_bin() -> str:
    binary = _binary("ffmpeg", "VOXA_FFMPEG")
    if not binary:
        raise AudioError(
            "FFmpeg was not found. Install FFmpeg and restart Voxa. "
            "See the README for the one-line Windows install command."
        )
    return binary


def ffprobe_bin() -> str:
    binary = _binary("ffprobe", "VOXA_FFPROBE")
    if not binary:
        raise AudioError(
            "FFprobe was not found. Install FFmpeg (which includes FFprobe) and restart Voxa."
        )
    return binary


def ffmpeg_version() -> str | None:
    binary = _binary("ffmpeg", "VOXA_FFMPEG")
    if not binary:
        return None
    try:
        completed = subprocess.run(
            [binary, "-version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        first_line = (completed.stdout or "").splitlines()[0]
        match = re.search(r"ffmpeg version (\S+)", first_line)
        return match.group(1) if match else first_line[:80]
    except Exception:
        return None


def probe_audio(path: Path) -> dict:
    command = [
        ffprobe_bin(),
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_streams",
        "-show_format",
        str(path),
    ]
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except subprocess.TimeoutExpired as exc:
        raise AudioError("The audio file took too long to inspect. Try a shorter recording.") from exc
    if completed.returncode != 0:
        raise AudioError(
            "This file could not be read as audio. It may be corrupted or use an unsupported codec."
        )
    try:
        data = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise AudioError("The audio file could not be inspected.") from exc

    streams = [s for s in data.get("streams", []) if s.get("codec_type") == "audio"]
    if not streams:
        raise AudioError("No audio track was found in this file.")
    stream = streams[0]
    duration = 0.0
    for raw in (stream.get("duration"), data.get("format", {}).get("duration")):
        try:
            duration = float(raw)
            if duration > 0:
                break
        except (TypeError, ValueError):
            continue
    if duration <= 0:
        raise AudioError("The duration of this recording could not be determined.")
    return {
        "duration": duration,
        "sample_rate": int(stream.get("sample_rate") or 0),
        "channels": int(stream.get("channels") or 0),
        "codec": stream.get("codec_name") or "unknown",
        "format": data.get("format", {}).get("format_name") or "unknown",
        "bit_rate": int(stream.get("bit_rate") or data.get("format", {}).get("bit_rate") or 0),
    }


def new_upload_id() -> str:
    return uuid.uuid4().hex


def temp_upload_dir(upload_id: str) -> Path:
    if not UPLOAD_ID_RE.fullmatch(upload_id):
        raise AudioError("That upload could not be found. Please choose the file again.")
    path = TEMP_DIR / upload_id
    if not path.exists():
        raise AudioError("That upload has expired. Please choose the file again.")
    return path


async def save_upload_limited(upload, destination_dir: Path) -> tuple[Path, str, int]:
    """Stream an UploadFile to disk while enforcing the size limit."""
    original_name = Path(upload.filename or "recording").name
    extension = Path(original_name).suffix.lower()
    if extension not in ALLOWED_AUDIO_EXTENSIONS:
        supported = ", ".join(sorted(ext.upper().lstrip(".") for ext in ALLOWED_AUDIO_EXTENSIONS))
        raise AudioError(f"Unsupported file type. Upload one of: {supported}.")

    destination_dir.mkdir(parents=True, exist_ok=True)
    target = destination_dir / f"original{extension}"
    total = 0
    try:
        with target.open("wb") as handle:
            while True:
                chunk = await upload.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_UPLOAD_BYTES:
                    raise AudioError(
                        f"That file is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB. "
                        "A 10–20 second clip is enough."
                    )
                handle.write(chunk)
    finally:
        await upload.close()

    if total == 0:
        target.unlink(missing_ok=True)
        raise AudioError("The uploaded file is empty.")

    info = probe_audio(target)
    if info["duration"] < MIN_REFERENCE_SECONDS:
        target.unlink(missing_ok=True)
        raise AudioError(
            f"That recording is {info['duration']:.1f}s long. Please provide at least "
            f"{MIN_REFERENCE_SECONDS:.0f} seconds of continuous speech (30–60 seconds is ideal for natural emotion)."
        )
    if info["duration"] > HARD_MAX_REFERENCE_SECONDS:
        target.unlink(missing_ok=True)
        raise AudioError(
            "That recording is longer than 5 minutes. Please upload a shorter clip "
            "(up to 60 seconds of clean speech is best)."
        )
    return target, original_name, total


def process_reference(original_path: Path, output_path: Path, source_info: dict) -> dict:
    """Trim, denoise lightly, mono-sum and level a reference recording."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    filters = (
        "aformat=channel_layouts=mono,"
        "highpass=f=60,lowpass=f=9500,"
        "silenceremove=start_periods=1:start_duration=0.1:start_threshold=-45dB:"
        "stop_periods=-1:stop_duration=0.3:stop_threshold=-45dB,"
        f"atrim=0:{MAX_REFERENCE_SECONDS:.1f},"
        "loudnorm=I=-20:TP=-3:LRA=11,"
        "aresample=24000"
    )
    command = [
        ffmpeg_bin(),
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(original_path),
        "-vn",
        "-af",
        filters,
        "-ac",
        "1",
        "-ar",
        str(SAMPLE_RATE),
        "-c:a",
        "pcm_s16le",
        str(output_path),
    ]
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    if completed.returncode != 0 or not output_path.exists():
        logger.error("FFmpeg reference processing failed: %s", completed.stderr)
        raise AudioError(
            "The recording could not be prepared. Make sure it contains a clear, single voice "
            "and is not corrupted."
        )

    metrics = analyze_reference_wav(output_path, source_info)
    if metrics["duration"] < MIN_REFERENCE_SECONDS:
        output_path.unlink(missing_ok=True)
        raise AudioError(
            "Not enough continuous speech was found after trimming silence. "
            f"Please provide at least {MIN_REFERENCE_SECONDS:.0f} seconds of talking."
        )
    if metrics["metrics"]["silence_ratio"] > 0.82:
        output_path.unlink(missing_ok=True)
        raise AudioError(
            "This clip is mostly silence or background noise. Please record 10–20 seconds "
            "of steady speech with no long gaps."
        )
    return metrics


def _db(value: float) -> float:
    return 20.0 * math.log10(max(float(value), 1e-8))


def _resample_peaks(samples: np.ndarray, bars: int = 96) -> list[float]:
    if samples.size == 0:
        return []
    chunks = np.array_split(np.abs(samples), bars)
    peaks = np.array([float(chunk.max()) if chunk.size else 0.0 for chunk in chunks])
    ceiling = float(peaks.max()) if peaks.size else 0.0
    if ceiling <= 1e-8:
        return [0.0] * bars
    peaks = peaks / ceiling
    # Keep small details visible while preserving relative dynamics.
    peaks = np.power(peaks, 0.72)
    return [round(float(value), 4) for value in peaks]


def analyze_reference_wav(path: Path, source_info: dict) -> dict:
    try:
        audio, sample_rate = sf.read(str(path), dtype="float32", always_2d=False)
    except Exception as exc:
        raise AudioError("The prepared audio could not be analyzed.") from exc

    if isinstance(audio, np.ndarray) and audio.ndim > 1:
        audio = audio.mean(axis=1)
    if audio.size == 0:
        raise AudioError("The recording contains no audio samples.")

    duration = float(audio.size / sample_rate)
    peak = float(np.max(np.abs(audio)))
    rms = float(np.sqrt(np.mean(np.square(audio, dtype=np.float64))))
    peak_db = _db(peak)
    rms_db = _db(rms)
    clipping_ratio = float(np.mean(np.abs(audio) >= 0.985))

    frame_size = max(256, int(sample_rate * 0.03))
    hop = max(128, frame_size // 2)
    if audio.size >= frame_size:
        frame_count = 1 + (audio.size - frame_size) // hop
        indices = np.arange(frame_size)[None, :] + (np.arange(frame_count) * hop)[:, None]
        frames = audio[indices]
        frame_rms = np.sqrt(np.mean(np.square(frames, dtype=np.float64), axis=1))
    else:
        frame_rms = np.array([rms])
    frame_db = 20.0 * np.log10(np.maximum(frame_rms, 1e-8))
    silence_ratio = float(np.mean(frame_db < -45.0))
    noise_floor_db = float(np.percentile(frame_db, 10))
    speech_level_db = float(np.percentile(frame_db, 90))
    snr_db = speech_level_db - noise_floor_db

    warnings: list[str] = []
    notes: list[str] = []

    if duration < 8.0:
        warnings.append("Short sample. 10–20 seconds gives the model more voice detail.")
    if clipping_ratio > 0.01:
        warnings.append("Clipping detected. The microphone input was too loud; re-record with more headroom.")
    elif clipping_ratio > 0.001:
        warnings.append("A little clipping was detected. A cleaner take may improve the clone.")
    if snr_db < 12:
        warnings.append("Background noise is competing with the voice. Try a quieter room or a closer microphone.")
    elif snr_db < 18:
        warnings.append("Some room noise was detected. A cleaner sample will improve similarity.")
    if silence_ratio > 0.48:
        warnings.append("Long pauses were detected. Keep the delivery steady for the full clip.")
    if source_info.get("channels", 1) > 1:
        notes.append("Stereo audio was converted to mono for the voice model.")
    if source_info.get("sample_rate", 0) and source_info["sample_rate"] < 16_000:
        warnings.append("The upload has a low sample rate. A 44.1 kHz or 48 kHz recording is better.")
    if source_info.get("duration", 0) > MAX_REFERENCE_SECONDS + 1:
        notes.append(
            f"The first {MAX_REFERENCE_SECONDS:.0f} seconds of speech were used. "
            "This is normal for zero-shot voice cloning."
        )
    notes.append("AI-generated speech carries an imperceptible Perth watermark.")
    notes.append("Only clone a voice you own or have explicit permission to use.")

    score = 100.0
    if duration < 8:
        score -= 22
    elif duration < 10:
        score -= 9
    if clipping_ratio > 0.01:
        score -= 30
    elif clipping_ratio > 0.001:
        score -= 12
    if snr_db < 12:
        score -= 30
    elif snr_db < 18:
        score -= 12
    elif snr_db < 22:
        score -= 4
    if silence_ratio > 0.55:
        score -= 15
    elif silence_ratio > 0.4:
        score -= 7
    if source_info.get("sample_rate", 0) and source_info["sample_rate"] < 16_000:
        score -= 12
    if duration >= 25:
        score -= 5
    score = int(max(0, min(100, round(score))))

    if score >= 85:
        label = "Excellent"
    elif score >= 70:
        label = "Good"
    elif score >= 55:
        label = "Fair"
    else:
        label = "Needs attention"

    return {
        "duration": round(duration, 2),
        "sample_rate": sample_rate,
        "waveform": _resample_peaks(audio),
        "metrics": {
            "quality_score": score,
            "quality_label": label,
            "peak_dbfs": round(peak_db, 1),
            "rms_dbfs": round(rms_db, 1),
            "noise_floor_dbfs": round(noise_floor_db, 1),
            "estimated_snr_db": round(snr_db, 1),
            "silence_ratio": round(silence_ratio, 3),
            "clipping_percent": round(clipping_ratio * 100, 2),
            "warnings": warnings,
            "notes": notes,
        },
    }


def waveform_from_wav(path: Path, bars: int = 112) -> list[float]:
    try:
        with sf.SoundFile(str(path)) as handle:
            frames = len(handle)
            if frames <= 0:
                return []
            peaks: list[float] = []
            edges = np.linspace(0, frames, bars + 1).astype(np.int64)
            for index in range(bars):
                start = int(edges[index])
                length = max(1, int(edges[index + 1]) - start)
                handle.seek(start)
                block = handle.read(length, dtype="float32", always_2d=True)
                peaks.append(float(np.max(np.abs(block))) if block.size else 0.0)
    except Exception as exc:
        raise AudioError("The prepared audio could not be analyzed.") from exc

    values = np.asarray(peaks, dtype=np.float32)
    ceiling = float(values.max()) if values.size else 0.0
    if ceiling <= 1e-8:
        return [0.0] * bars
    values = np.power(values / ceiling, 0.72)
    return [round(float(value), 4) for value in values]


def save_analysis(directory: Path, metrics: dict, source_info: dict, original_name: str) -> dict:
    payload = {
        **metrics,
        "source": source_info,
        "original_name": original_name,
    }
    (directory / "analysis.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def load_analysis(directory: Path) -> dict:
    path = directory / "analysis.json"
    if not path.exists():
        raise AudioError("That upload has expired. Please choose the file again.")
    return json.loads(path.read_text(encoding="utf-8"))


def read_waveforms(path: Path) -> tuple[np.ndarray, int]:
    audio, sample_rate = sf.read(str(path), dtype="float32", always_2d=False)
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    return audio.astype(np.float32, copy=False), int(sample_rate)


def _soften_edges(audio: np.ndarray, sample_rate: int) -> np.ndarray:
    fade = min(int(sample_rate * 0.006), audio.size // 4)
    if fade <= 1:
        return audio
    ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)
    audio = audio.copy()
    audio[:fade] *= ramp
    audio[-fade:] *= ramp[::-1]
    return audio


def assemble_generation(
    chunk_paths: list[Path],
    pause_after_ms: list[int],
    speed: float,
    normalize_output: bool,
    output_path: Path,
) -> dict:
    """Join generated chunks with musical pauses, then tempo-adjust and level.

    Chunks are streamed into the joined WAV instead of concatenated in memory.
    A long script can produce hours of audio, and holding all of it in RAM (plus
    a second copy for the concatenation) would exhaust memory on a laptop.
    """
    if not chunk_paths:
        raise AudioError("No speech chunks were generated.")

    joined_path = output_path.with_name(f"{output_path.stem}_joined.wav")
    sample_rate = SAMPLE_RATE
    written_frames = 0
    peak = 0.0

    try:
        with sf.SoundFile(
            str(joined_path),
            mode="w",
            samplerate=sample_rate,
            channels=1,
            subtype="PCM_16",
        ) as out:
            for index, chunk_path in enumerate(chunk_paths):
                audio, sr = read_waveforms(chunk_path)
                if sr != sample_rate:
                    raise AudioError("The speech engine returned an unexpected sample rate.")
                audio = _soften_edges(audio, sample_rate)
                if audio.size:
                    peak = max(peak, float(np.max(np.abs(audio))))
                out.write(audio)
                written_frames += int(audio.size)
                if index < len(chunk_paths) - 1:
                    pause_ms = max(0, min(1200, int(pause_after_ms[index])))
                    if pause_ms:
                        silence = np.zeros(int(sample_rate * pause_ms / 1000), dtype=np.float32)
                        out.write(silence)
                        written_frames += int(silence.size)

        if peak < 1e-5:
            raise AudioError(
                "The model returned silence. This can happen with an unclear reference clip; "
                "try a cleaner recording or a shorter script."
            )

        joined_seconds = written_frames / sample_rate
        filters: list[str] = []
        if abs(speed - 1.0) > 0.001:
            filters.append(f"atempo={speed:.3f}")
        if normalize_output:
            filters.append("loudnorm=I=-16:TP=-1.5:LRA=11")
        else:
            filters.append("volume=0.89")
        filters.append(f"aresample={sample_rate}")
        command = [
            ffmpeg_bin(),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(joined_path),
            "-af",
            ",".join(filters),
            "-ar",
            str(sample_rate),
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(output_path),
        ]
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=max(180, int(joined_seconds * 1.5) + 60),
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        if completed.returncode != 0 or not output_path.exists():
            logger.error("FFmpeg post-processing failed: %s", completed.stderr)
            raise AudioError("The generated speech could not be finalized.")
    finally:
        joined_path.unlink(missing_ok=True)

    try:
        duration = float(sf.info(str(output_path)).frames) / sample_rate
    except Exception as exc:
        raise AudioError("The finalized audio could not be read.") from exc
    if duration <= 0:
        raise AudioError("The finalized audio is empty.")
    return {
        "duration": round(duration, 2),
        "waveform": waveform_from_wav(output_path),
        "sample_rate": sample_rate,
    }


def ensure_mp3(wav_path: Path, mp3_path: Path) -> Path:
    if mp3_path.exists() and mp3_path.stat().st_size > 0:
        return mp3_path
    mp3_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        duration = float(sf.info(str(wav_path)).frames) / SAMPLE_RATE
    except Exception:
        duration = 0.0
    command = [
        ffmpeg_bin(),
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(wav_path),
        "-c:a",
        "libmp3lame",
        # 24 kHz mono MPEG-2 Layer III tops out at 160 kbps with LAME.
        "-b:a",
        "160k",
        str(mp3_path),
    ]
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=max(180, int(duration * 0.5) + 60),
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    if completed.returncode != 0 or not mp3_path.exists():
        logger.error("MP3 encoding failed: %s", completed.stderr)
        raise AudioError("The MP3 could not be created. You can still download the WAV file.")
    return mp3_path


def cleanup_temp_uploads(max_age_hours: int = 24) -> int:
    import time

    removed = 0
    cutoff = time.time() - max_age_hours * 3600
    for directory in TEMP_DIR.iterdir() if TEMP_DIR.exists() else []:
        if not directory.is_dir():
            continue
        try:
            if directory.stat().st_mtime < cutoff:
                shutil.rmtree(directory, ignore_errors=True)
                removed += 1
        except OSError:
            continue
    return removed


def directory_size(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(file.stat().st_size for file in path.rglob("*") if file.is_file())
