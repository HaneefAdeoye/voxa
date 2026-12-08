"""Benchmark Chatterbox Nano/Turbo on a single reference clip.

Usage:
    python scripts/bench_engine.py --engine nano --out benchmarks/nano.wav
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import time
from pathlib import Path

os.environ.setdefault("HF_HOME", str(Path.home() / "AppData/Local/Voxa/models/hf"))

import librosa
import numpy as np
import psutil
import torch

ROOT = Path(__file__).resolve().parent.parent
BENCH = ROOT / "benchmarks"
TEXT = (
    "The best voices are not manufactured. They are discovered. "
    "Every pause, every breath, and every small imperfection is part of what makes us sound human. "
    "Today, we are giving that voice a new way to be heard, without sending a single word to the cloud."
)


def speaker_embedding(model, path: Path) -> torch.Tensor:
    wav, _ = librosa.load(str(path), sr=16000, mono=True)
    emb = model.ve.embeds_from_wavs([wav], sample_rate=16000)
    return torch.from_numpy(np.asarray(emb)).mean(dim=0, keepdim=True)


def cosine(a: torch.Tensor, b: torch.Tensor) -> float:
    return float(torch.nn.functional.cosine_similarity(a, b).item())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--engine", choices=["nano", "turbo"], default="nano")
    parser.add_argument("--reference", type=Path, default=BENCH / "reference.wav")
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--text", default=TEXT)
    parser.add_argument("--threads", type=int, default=8)
    args = parser.parse_args()

    out = args.out or BENCH / f"bench_{args.engine}.wav"
    out.parent.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(args.threads)
    process = psutil.Process()
    gc.collect()

    base_rss = process.memory_info().rss
    started = time.perf_counter()
    from chatterbox.tts_turbo import ChatterboxTurboTTS

    print(f"Loading Chatterbox {args.engine} (first run downloads weights) ...", flush=True)
    model = ChatterboxTurboTTS.from_pretrained(device="cpu", nano=args.engine == "nano")
    load_s = time.perf_counter() - started
    loaded_rss = process.memory_info().rss

    t0 = time.perf_counter()
    model.prepare_conditionals(str(args.reference), norm_loudness=False)
    prep_s = time.perf_counter() - t0
    prep_rss = process.memory_info().rss

    t0 = time.perf_counter()
    wav = model.generate(args.text, audio_prompt_path=None)
    gen_s = time.perf_counter() - t0
    gen_rss = process.memory_info().rss
    peak_rss = max(loaded_rss, prep_rss, gen_rss)
    audio = wav.squeeze(0).cpu().numpy()
    import soundfile as sf

    sf.write(str(out), audio, model.sr)
    audio_s = len(audio) / model.sr

    ref_emb = speaker_embedding(model, args.reference)
    out_emb = speaker_embedding(model, out)
    similarity = cosine(ref_emb, out_emb)

    result = {
        "engine": args.engine,
        "device": "cpu",
        "threads": args.threads,
        "model_load_s": round(load_s, 2),
        "reference_prep_s": round(prep_s, 2),
        "generation_s": round(gen_s, 2),
        "audio_seconds": round(audio_s, 2),
        "realtime_factor": round(audio_s / gen_s, 3),
        "speaker_similarity": round(similarity, 4),
        "peak_rss_mb": round(peak_rss / 1024 / 1024, 1),
        "base_rss_mb": round(base_rss / 1024 / 1024, 1),
        "out": str(out),
        "text_words": len(args.text.split()),
    }
    print(json.dumps(result, indent=2))
    metrics_path = out.with_suffix(".json")
    metrics_path.write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
