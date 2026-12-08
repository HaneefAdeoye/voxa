# Voxa

A private, on-device voice cloning and text-to-speech studio. Clone a voice from a short recording and render English speech without any cloud service.

[![License: MIT](https://img.shields.io/badge/license-MIT-86e7bb.svg)](LICENSE)
[![Python 3.13](https://img.shields.io/badge/python-3.13-3776AB.svg)](https://www.python.org/)
[![Platform: Windows](https://img.shields.io/badge/platform-Windows-0078D6.svg)](#requirements)
[![No cloud](https://img.shields.io/badge/cloud-none-86e7bb.svg)](#features)

![Voxa Studio](docs/images/studio.png)

## Features

- **Zero-shot voice cloning** — Upload 10–20 seconds of clean speech; Voxa prepares a speaker embedding locally.
- **Natural English speech** — Chatterbox Nano (110M) or Turbo (350M) models, MIT-licensed, running through PyTorch on your CPU.
- **Long-text support** — Scripts up to 200,000 characters are split at sentence boundaries, rendered segment-by-segment, streamed to disk, and joined with musical pauses. The waveform/assembly step no longer holds the whole audiobook in memory.
- **Fully local** — Models, voices, and generated audio never leave your machine. Works offline after the initial model download.
- **WAV & MP3 export** — Leveled WAV (24 kHz mono, 16-bit) and 160 kbps MP3 (LAME, MPEG-2 Layer III limit).
- **Reaction tags at the cursor** — `[laugh]`, `[chuckle]`, `[cough]` are inserted where the caret sits. **Auto-tag** scans for explicit laughter/cough cues, skips negated or already-tagged sentences, reports how many tags it added, and offers an undo.
- **Consent required** — You must confirm ownership or explicit permission before a voice is saved.
- **One-click Windows startup** — `install.bat` sets up the environment; `start.bat` launches the backend and opens the UI.

## Quick Start (Windows)

```powershell
# Clone the repository
git clone https://github.com/HaneefAdeoye/voxa.git
cd voxa

# One-time setup (creates .venv, installs dependencies, downloads models, builds UI)
.\install.bat

# Launch Voxa (starts backend, opens http://127.0.0.1:8000 in your browser)
.\start.bat
```

The `.bat` launchers call the PowerShell scripts with `-ExecutionPolicy Bypass`, so they work even when script execution is disabled. PowerShell users can run `.\install.ps1` and `.\start.ps1` directly instead.

### Requirements

- Windows 10/11 (64-bit)
- Python 3.13 (64-bit) — [python.org](https://www.python.org/downloads/)
- Node.js 22.12+ (or 20.19+) — [nodejs.org](https://nodejs.org/)
- FFmpeg — `winget install Gyan.FFmpeg` (or [ffmpeg.org](https://ffmpeg.org/download.html))
- ~5 GB free disk space for model cache (first run only)

### What `install.ps1` does

1. Creates a Python virtual environment at `.venv`
2. Installs exact pinned dependencies from `requirements-lock.txt` (236 packages, including torch CPU build)
3. Downloads Chatterbox Nano (~1.8 GB) and Turbo (~2.8 GB) to `%LOCALAPPDATA%\Voxa\models\hf`
4. Builds the React frontend (`npm run build`)

### What `start.ps1` does

1. Activates `.venv`
2. Sets `HF_HOME` to the local model cache
3. Starts the FastAPI backend on `http://127.0.0.1:8000`
4. Opens the UI in your default browser

## Usage

1. **Add a voice** — Go to *Voice Library* → *Add a voice*. Upload 10–20 seconds of clean, single-speaker audio (WAV, MP3, M4A, FLAC, OGG). Confirm consent. Voxa trims silence, checks noise, and saves the voice.
2. **Write a script** — Open *The Studio*. Select a voice. Type or paste English text (up to 200,000 characters; this is roughly two hours of speech). Punctuation shapes pacing; paragraph breaks add longer pauses. Click a reaction tag to insert it at the caret, or use *Auto-tag* to add tags after lines that explicitly describe laughter or a cough.
3. **Generate** — Press *Generate speech* (or `Ctrl+Enter`). The model warms while you write and first-use conditioning is cached to disk, so later runs skip the load and ~45 s speaker-analysis step. On the 4-core/8-thread test machine Nano measured 0.19–0.23× realtime; eight threads measured about 20% faster than four. A full 200,000-character script is still a multi-hour render on a CPU, and the studio shows the estimate before you start.
4. **Listen & download** — Play the result in-browser. Download WAV or 160 kbps MP3. Every generation is saved to *History* automatically.

## Screenshots

| Home | Voice Library | Studio | History | Settings |
|------|---------------|--------|---------|----------|
| ![Home](docs/images/home.png) | ![Voices](docs/images/voices.png) | ![Studio](docs/images/studio.png) | ![History](docs/images/history.png) | ![Settings](docs/images/settings.png) |

## Configuration

| Setting | Environment Variable | Default |
|---------|---------------------|---------|
| Data folder | `VOXA_DATA_DIR` | `%LOCALAPPDATA%\Voxa` |
| Model cache | `HF_HOME` | `%LOCALAPPDATA%\Voxa\models\hf` |
| Database path | `VOXA_DB_PATH` | `%LOCALAPPDATA%\Voxa\voxa.db` |
| Backend host | `VOXA_HOST` | `127.0.0.1` |
| Backend port | `VOXA_PORT` | `8000` |
| Default engine | `VOXA_ENGINE` | `nano` |
| Log level | `VOXA_LOG_LEVEL` | `info` |

All data lives under the data folder:
```
%LOCALAPPDATA%\Voxa\
├── voices\           # Saved voice references + conditioning
├── generations\      # Generated audio (WAV + MP3)
├── models\hf\        # Hugging Face model cache (shared Nano/Turbo)
├── tmp\              # Temporary uploads (auto-cleaned after 24h)
└── voxa.db           # SQLite database (voices, generations, settings)
```

## Measured Performance (i5-8265U, 4C/8T, 7.8 GB RAM, no GPU)

| Engine | Parameters | Cold Load | Voice Conditioning | Warm Generation (audio per wall second) |
|--------|------------|-----------|-------------------|----------------------------------------|
| Nano   | 110M       | ~40–70 s  | ~45 s (cached voice skipped) | ~0.20–0.28× (9 s audio in 33–47 s) |
| Turbo  | 350M       | ~1–2 min  | ~20 s             | ~0.12× (15 s audio in 126 s) |

- MP3 export: 160 kbps (24 kHz mono LAME ceiling)
- Reference audio: 5 s minimum, 20 s used (first 20 s of upload)

## English-Only Validation

The model is English-only. Validation is conservative:

- Clear non-English input is rejected (French, Japanese, German, Spanish, etc.)
- Short English phrases and proper nouns are never blocked
- Unsupported scripts (Cyrillic, Arabic, Devanagari, etc.) are rejected immediately

## Consent & Ethics

**Only clone a voice you own or have explicit permission to use.**

- Voxa requires a consent checkbox before saving any voice
- Generated audio carries an imperceptible [Perth watermark](https://github.com/resemble-ai/perth) identifying it as synthetic
- No telemetry, no cloud uploads, no accounts

## Tech Stack

- **Backend**: FastAPI, PyTorch (CPU), Chatterbox TTS, SQLite, FFmpeg
- **Frontend**: React 19, TypeScript, Vite, React Router 7, plain CSS (dark theme)
- **Models**: [ResembleAI/chatterbox-nano](https://huggingface.co/ResembleAI/chatterbox-nano), [ResembleAI/chatterbox-turbo](https://huggingface.co/ResembleAI/chatterbox-turbo) (MIT license)

## License

Voxa is released under the MIT License. See [LICENSE](LICENSE).

Third-party components and their licenses are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). The Chatterbox models and Perth watermarking are MIT-licensed by Resemble AI.

## Acknowledgements

- [Resemble AI](https://github.com/resemble-ai) for Chatterbox TTS and Perth watermarking
- The open-source Python/JS ecosystem (PyTorch, Hugging Face Transformers, FastAPI, React, Vite, etc.)