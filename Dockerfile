# Voxa - Hugging Face Spaces Deployment
# Build: docker build -t voxa .
# Run: docker run -p 8000:8000 -v $(pwd)/data:/data voxa

FROM python:3.13-slim

# System deps: ffmpeg for audio, git for HF model downloads
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python deps (CPU torch via PyTorch CPU index)
COPY requirements.txt ./
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu -r requirements.txt

# Copy source
COPY backend ./backend
COPY frontend ./frontend

# Build frontend (outputs to frontend/dist)
RUN cd frontend && npm ci && npm run build

# Data directory (persisted on HF Spaces via /data mount)
ENV VOXA_DATA_DIR=/data
ENV HF_HOME=/data/models/hf

# Expose HF Spaces port
EXPOSE 8000

# Start server
CMD ["python", "backend/run.py"]