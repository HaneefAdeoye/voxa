# Third-Party Notices

Voxa is MIT-licensed. It depends on the following open-source projects; their
licenses apply to their own code and model weights.

## Models and speech engine

- **Chatterbox TTS** (Nano and Turbo models) - Resemble AI - MIT License
  https://github.com/resemble-ai/chatterbox
- **Perth watermarking** - Resemble AI - MIT License
  https://github.com/resemble-ai/perth

## Backend

- **PyTorch** - BSD-3-Clause License - https://pytorch.org/
- **Hugging Face Transformers** - Apache-2.0 License
  https://github.com/huggingface/transformers
- **Hugging Face Hub** - Apache-2.0 License
  https://github.com/huggingface/huggingface_hub
- **FastAPI** - MIT License - https://github.com/fastapi/fastapi
- **Uvicorn** - BSD-3-Clause License - https://github.com/encode/uvicorn
- **Pydantic** - MIT License - https://github.com/pydantic/pydantic
- **NumPy** - BSD-3-Clause License - https://numpy.org/
- **librosa** - ISC License - https://github.com/librosa/librosa
- **soundfile** - BSD-3-Clause License - https://github.com/bastibe/python-soundfile
- **pyloudnorm** - MIT License - https://github.com/csteinmetz1/pyloudnorm
- **langdetect** - Apache-2.0 License - https://github.com/Mimino666/langdetect
- **psutil** - BSD-3-Clause License - https://github.com/giampaolo/psutil

## Frontend

- **React** - MIT License - https://github.com/facebook/react
- **React Router** - MIT License - https://github.com/remix-run/react-router
- **Vite** - MIT License - https://github.com/vitejs/vite
- **TypeScript** - Apache-2.0 License - https://github.com/microsoft/TypeScript

## Media

- **FFmpeg** - LGPL/GPL (depending on the build) - https://ffmpeg.org/
  Voxa invokes a separately installed FFmpeg binary; it is not bundled.

The full dependency tree and exact pinned versions are recorded in
`requirements-lock.txt` and `frontend/package-lock.json`. Each package ships
its own license text in the installed distribution.
