<# 
.SYNOPSIS
    One-time setup for Voxa: creates .venv, installs pinned dependencies, downloads models, builds frontend.

.DESCRIPTION
    This script sets up the complete Voxa environment on Windows:
    1. Checks prerequisites (Python 3.13, Node.js 20+, FFmpeg)
    2. Creates a Python virtual environment at .venv
    3. Installs exact pinned dependencies from requirements-lock.txt (torch CPU build)
    4. Downloads Chatterbox Nano and Turbo models to %LOCALAPPDATA%\Voxa\models\hf
    5. Builds the React frontend (npm run build)

    Run this once after cloning. Subsequent runs are idempotent.

.NOTES
    Requires: Windows 10/11, PowerShell 5.1+, Administrator not required.
    Disk space: ~5 GB for model cache + ~1 GB for .venv + ~100 MB for frontend build.
#>

# Stop on any error
$ErrorActionPreference = "Stop"

# ============================================================================
# CONFIGURATION
# ============================================================================
$PROJECT_ROOT = $PSScriptRoot
$VENV_DIR = Join-Path $PROJECT_ROOT ".venv"
$REQUIREMENTS_LOCK = Join-Path $PROJECT_ROOT "requirements-lock.txt"
$FRONTEND_DIR = Join-Path $PROJECT_ROOT "frontend"
$HF_HOME = Join-Path $env:LOCALAPPDATA "Voxa" "models" "hf"

# Colors for output
$GREEN = [ConsoleColor]::Green
$YELLOW = [ConsoleColor]::Yellow
$RED = [ConsoleColor]::Red
$CYAN = [ConsoleColor]::Cyan
$GRAY = [ConsoleColor]::Gray

function Write-Status($msg) { Write-Host "  [$((Get-Date).ToString('HH:mm:ss'))] $msg" -ForegroundColor $CYAN }
function Write-Success($msg) { Write-Host "  ✓ $msg" -ForegroundColor $GREEN }
function Write-Warning($msg) { Write-Host "  ⚠ $msg" -ForegroundColor $YELLOW }
function Write-ErrorMsg($msg) { Write-Host "  ✗ $msg" -ForegroundColor $RED }

# ============================================================================
# PRE-REQUISITE CHECKS
# ============================================================================
Write-Host "`n=== Voxa Install ===" -ForegroundColor $CYAN
Write-Host "Project: $PROJECT_ROOT" -ForegroundColor $GRAY

# Python 3.13 check
Write-Status "Checking Python..."
$pythonPath = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $pythonPath) { $pythonPath = (Get-Command python3 -ErrorAction SilentlyContinue).Source }
if (-not $pythonPath) {
    Write-ErrorMsg "Python not found in PATH. Install Python 3.13 from https://www.python.org/downloads/"
    exit 1
}
$pythonVersion = & $pythonPath --version 2>&1
if ($pythonVersion -notmatch '3\.13') {
    Write-Warning "Python version: $pythonVersion (expected 3.13.x — other 3.x may work but untested)"
} else {
    Write-Success "Python: $pythonVersion"
}

# Node.js 20+ check
Write-Status "Checking Node.js..."
$nodePath = (Get-Command node -ErrorAction SilentlyContinue).Source
if (-not $nodePath) {
    Write-ErrorMsg "Node.js not found in PATH. Install Node.js 20+ from https://nodejs.org/"
    exit 1
}
$nodeVersion = & node --version
$nodeMajor = [int]($nodeVersion.TrimStart('v').Split('.')[0])
if ($nodeMajor -lt 20) {
    Write-ErrorMsg "Node.js $nodeVersion found, but 20+ is required."
    exit 1
}
Write-Success "Node.js: $nodeVersion"

# npm check
Write-Status "Checking npm..."
$npmPath = (Get-Command npm -ErrorAction SilentlyContinue).Source
if (-not $npmPath) {
    Write-ErrorMsg "npm not found. Reinstall Node.js."
    exit 1
}
$npmVersion = & npm --version
Write-Success "npm: $npmVersion"

# FFmpeg check
Write-Status "Checking FFmpeg..."
$ffmpegPath = (Get-Command ffmpeg -ErrorAction SilentlyContinue).Source
if (-not $ffmpegPath) {
    Write-Warning "FFmpeg not found in PATH."
    Write-Host "  Install with: winget install Gyan.FFmpeg" -ForegroundColor $GRAY
    Write-Host "  Or download from https://ffmpeg.org/download.html" -ForegroundColor $GRAY
    $choice = Read-Host "  Continue anyway? (y/N)"
    if ($choice -notmatch '^y') { exit 1 }
} else {
    $ffmpegVersion = & ffmpeg -version 2>&1 | Select-Object -First 1
    Write-Success "FFmpeg: $ffmpegVersion"
}

# ============================================================================
# PYTHON VIRTUAL ENVIRONMENT
# ============================================================================
Write-Host "`n=== Python Environment ===" -ForegroundColor $CYAN

if (Test-Path $VENV_DIR) {
    Write-Status "Virtual environment exists at .venv — skipping creation"
} else {
    Write-Status "Creating virtual environment at .venv..."
    & $pythonPath -m venv $VENV_DIR
    Write-Success "Virtual environment created"
}

$venvPython = Join-Path $VENV_DIR "Scripts" "python.exe"
$venvPip = Join-Path $VENV_DIR "Scripts" "pip.exe"

# Upgrade pip/setuptools
Write-Status "Upgrading pip and setuptools..."
& $venvPip install --upgrade pip setuptools -q
Write-Success "pip and setuptools upgraded"

# ============================================================================
# INSTALL PINNED DEPENDENCIES
# ============================================================================
Write-Host "`n=== Installing Dependencies ===" -ForegroundColor $CYAN

if (-not (Test-Path $REQUIREMENTS_LOCK)) {
    Write-ErrorMsg "requirements-lock.txt not found at $REQUIREMENTS_LOCK"
    exit 1
}

Write-Status "Installing from requirements-lock.txt (this may take a few minutes)..."
# Use --no-deps for chatterbox-tts which is a direct URL in lock file
# The lock file already contains the exact URL with hash
& $venvPip install -r $REQUIREMENTS_LOCK
if ($LASTEXITCODE -ne 0) {
    Write-ErrorMsg "pip install failed. Check output above."
    exit 1
}
Write-Success "All Python dependencies installed"

# ============================================================================
# DOWNLOAD MODELS (offline-ready cache)
# ============================================================================
Write-Host "`n=== Downloading Models ===" -ForegroundColor $CYAN

$env:HF_HOME = $HF_HOME
$env:HF_HUB_DISABLE_TELEMETRY = "1"
$env:TOKENIZERS_PARALLELISM = "false"

Write-Status "Model cache directory: $HF_HOME"
Write-Status "Downloading Chatterbox Nano (~1.8 GB) and Turbo (~2.8 GB)..."
Write-Status "This only happens once. Subsequent runs use the local cache."

$downloadScript = @"
import os
os.environ['HF_HOME'] = r'$HF_HOME'
os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
from huggingface_hub import snapshot_download

repos = [
    'ResembleAI/chatterbox-nano',
    'ResembleAI/chatterbox-turbo'
]

for repo in repos:
    print(f'Downloading {repo}...')
    try:
        path = snapshot_download(
            repo_id=repo,
            local_files_only=False,
            resume_download=True,
        )
        print(f'  ✓ {repo} -> {path}')
    except Exception as e:
        print(f'  ✗ {repo} failed: {e}')
        raise
print('All models downloaded.')
"@

& $venvPython -c $downloadScript
if ($LASTEXITCODE -ne 0) {
    Write-ErrorMsg "Model download failed. Check network and disk space."
    exit 1
}
Write-Success "Models cached at $HF_HOME"

# ============================================================================
# BUILD FRONTEND
# ============================================================================
Write-Host "`n=== Building Frontend ===" -ForegroundColor $CYAN

Write-Status "Installing npm dependencies..."
Push-Location $FRONTEND_DIR
& npm ci
if ($LASTEXITCODE -ne 0) {
    Write-ErrorMsg "npm ci failed."
    Pop-Location
    exit 1
}
Write-Success "npm dependencies installed"

Write-Status "Building production bundle (npm run build)..."
& npm run build
if ($LASTEXITCODE -ne 0) {
    Write-ErrorMsg "npm run build failed."
    Pop-Location
    exit 1
}
Pop-Location
Write-Success "Frontend built to frontend/dist"

# ============================================================================
# VERIFY
# ============================================================================
Write-Host "`n=== Verification ===" -ForegroundColor $CYAN

# Quick import test
Write-Status "Verifying Python imports..."
& $venvPython -c "
import torch
import fastapi
import chatterbox
print(f'  torch {torch.__version__} (CUDA: {torch.cuda.is_available()})')
print(f'  fastapi {fastapi.__version__}')
print(f'  chatterbox imported OK')
"
if ($LASTEXITCODE -ne 0) {
    Write-ErrorMsg "Import verification failed."
    exit 1
}
Write-Success "Python imports verified"

# ============================================================================
# DONE
# ============================================================================
Write-Host "`n=== Install Complete ===" -ForegroundColor $GREEN
Write-Host "Next step: Run .\start.ps1 to launch Voxa" -ForegroundColor $CYAN
Write-Host "  Backend will start at http://127.0.0.1:8000" -ForegroundColor $GRAY
Write-Host "  Data folder: $env:LOCALAPPDATA\Voxa" -ForegroundColor $GRAY
Write-Host "  Model cache: $HF_HOME" -ForegroundColor $GRAY