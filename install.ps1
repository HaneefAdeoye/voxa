<#
.SYNOPSIS
    One-time setup for Voxa: creates .venv, installs pinned dependencies, downloads models, builds frontend.

.DESCRIPTION
    This script sets up the complete Voxa environment on Windows:
    1. Checks prerequisites (Python 3.13, Node.js 22.12+/20.19+, FFmpeg)
    2. Creates a Python virtual environment at .venv
    3. Installs exact pinned dependencies from requirements-lock.txt (torch CPU build)
    4. Downloads Chatterbox Nano and Turbo models to %LOCALAPPDATA%\Voxa\models\hf
    5. Builds the React frontend (npm run build)

    Run this once after cloning. Subsequent runs are idempotent.

.NOTES
    Requires: Windows 10/11, PowerShell 5.1+, Administrator not required.
    Disk space: ~5 GB for model cache + ~1 GB for .venv + ~100 MB for frontend build.
#>

# Stop on cmdlet errors. Native commands are checked explicitly via $LASTEXITCODE.
$ErrorActionPreference = "Stop"

# ============================================================================
# CONFIGURATION
# ============================================================================
$PROJECT_ROOT = $PSScriptRoot
$VENV_DIR = Join-Path $PROJECT_ROOT ".venv"
$REQUIREMENTS_LOCK = Join-Path $PROJECT_ROOT "requirements-lock.txt"
$FRONTEND_DIR = Join-Path $PROJECT_ROOT "frontend"
$HF_HOME = Join-Path $env:LOCALAPPDATA "Voxa" "models" "hf"

$GREEN = [ConsoleColor]::Green
$YELLOW = [ConsoleColor]::Yellow
$RED = [ConsoleColor]::Red
$CYAN = [ConsoleColor]::Cyan
$GRAY = [ConsoleColor]::Gray

function Write-Status($msg) { Write-Host "  [$((Get-Date).ToString('HH:mm:ss'))] $msg" -ForegroundColor $CYAN }
function Write-Success($msg) { Write-Host "  [ok] $msg" -ForegroundColor $GREEN }
function Write-Warn($msg) { Write-Host "  [!] $msg" -ForegroundColor $YELLOW }
function Write-Fail($msg) { Write-Host "  [x] $msg" -ForegroundColor $RED }

# ============================================================================
# PRE-REQUISITE CHECKS
# ============================================================================
Write-Host ""
Write-Host "=== Voxa Install ===" -ForegroundColor $CYAN
Write-Host "Project: $PROJECT_ROOT" -ForegroundColor $GRAY

# Python 3.13 check
Write-Status "Checking Python..."
$pythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pythonCmd) { $pythonCmd = Get-Command python3 -ErrorAction SilentlyContinue }
if (-not $pythonCmd) {
    Write-Fail "Python not found in PATH. Install Python 3.13 from https://www.python.org/downloads/"
    exit 1
}
$pythonPath = $pythonCmd.Source
$pythonVersion = & $pythonPath --version
if ($pythonVersion -notmatch '3\.13') {
    Write-Warn "Python version: $pythonVersion (expected 3.13.x - other 3.x may work but untested)"
} else {
    Write-Success "Python: $pythonVersion"
}

# Node.js 20.19+ / 22.12+ check (Vite 8 requirement)
Write-Status "Checking Node.js..."
$nodeCmd = Get-Command node -ErrorAction SilentlyContinue
if (-not $nodeCmd) {
    Write-Fail "Node.js not found in PATH. Install Node.js 22.12+ (or 20.19+) from https://nodejs.org/"
    exit 1
}
$nodeVersion = & $nodeCmd.Source --version
$nodeParts = $nodeVersion.TrimStart('v').Split('.')
$nodeMajor = [int]$nodeParts[0]
$nodeMinor = [int]$nodeParts[1]
$nodeOk = ($nodeMajor -eq 20 -and $nodeMinor -ge 19) -or ($nodeMajor -ge 22 -and ($nodeMajor -gt 22 -or $nodeMinor -ge 12))
if (-not $nodeOk) {
    Write-Fail "Node.js $nodeVersion found, but 22.12+ (or 20.19+) is required."
    exit 1
}
Write-Success "Node.js: $nodeVersion"

# npm check
Write-Status "Checking npm..."
$npmCmd = Get-Command npm -ErrorAction SilentlyContinue
if (-not $npmCmd) {
    Write-Fail "npm not found. Reinstall Node.js."
    exit 1
}
$npmVersion = & $npmCmd.Source --version
Write-Success "npm: $npmVersion"

# FFmpeg check
Write-Status "Checking FFmpeg..."
$ffmpegCmd = Get-Command ffmpeg -ErrorAction SilentlyContinue
if (-not $ffmpegCmd) {
    Write-Warn "FFmpeg not found in PATH."
    Write-Host "  Install with: winget install Gyan.FFmpeg" -ForegroundColor $GRAY
    Write-Host "  Or download from https://ffmpeg.org/download.html" -ForegroundColor $GRAY
    $choice = Read-Host "  Continue anyway? (y/N)"
    if ($choice -notmatch '^y') { exit 1 }
} else {
    $ffmpegVersion = (& $ffmpegCmd.Source -version | Select-Object -First 1)
    Write-Success "FFmpeg: $ffmpegVersion"
}

# ============================================================================
# PYTHON VIRTUAL ENVIRONMENT
# ============================================================================
Write-Host ""
Write-Host "=== Python Environment ===" -ForegroundColor $CYAN

if (Test-Path $VENV_DIR) {
    Write-Status "Virtual environment exists at .venv - skipping creation"
} else {
    Write-Status "Creating virtual environment at .venv..."
    & $pythonPath -m venv $VENV_DIR
    if ($LASTEXITCODE -ne 0) {
        Write-Fail "Failed to create virtual environment."
        exit 1
    }
    Write-Success "Virtual environment created"
}

$venvPython = Join-Path $VENV_DIR "Scripts" "python.exe"
$venvPip = Join-Path $VENV_DIR "Scripts" "pip.exe"

if (-not (Test-Path $venvPython)) {
    Write-Fail "Virtual environment is missing python.exe. Delete .venv and retry."
    exit 1
}

# Upgrade pip/setuptools
Write-Status "Upgrading pip and setuptools..."
& $venvPip install --upgrade pip setuptools --quiet
if ($LASTEXITCODE -ne 0) {
    Write-Fail "pip upgrade failed."
    exit 1
}
Write-Success "pip and setuptools upgraded"

# ============================================================================
# INSTALL PINNED DEPENDENCIES
# ============================================================================
Write-Host ""
Write-Host "=== Installing Dependencies ===" -ForegroundColor $CYAN

if (-not (Test-Path $REQUIREMENTS_LOCK)) {
    Write-Fail "requirements-lock.txt not found at $REQUIREMENTS_LOCK"
    exit 1
}

Write-Status "Installing from requirements-lock.txt (this may take a few minutes)..."
& $venvPip install --requirement $REQUIREMENTS_LOCK
if ($LASTEXITCODE -ne 0) {
    Write-Fail "pip install failed. Check the output above."
    exit 1
}
Write-Success "All Python dependencies installed"

# ============================================================================
# DOWNLOAD MODELS (offline-ready cache)
# ============================================================================
Write-Host ""
Write-Host "=== Downloading Models ===" -ForegroundColor $CYAN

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
    'ResembleAI/chatterbox-turbo',
]

for repo in repos:
    print('Downloading ' + repo + '...')
    path = snapshot_download(repo_id=repo, local_files_only=False)
    print('  [ok] ' + repo + ' -> ' + path)
print('All models downloaded.')
"@

& $venvPython -c $downloadScript
if ($LASTEXITCODE -ne 0) {
    Write-Fail "Model download failed. Check network and disk space."
    exit 1
}
Write-Success "Models cached at $HF_HOME"

# ============================================================================
# BUILD FRONTEND
# ============================================================================
Write-Host ""
Write-Host "=== Building Frontend ===" -ForegroundColor $CYAN

Write-Status "Installing npm dependencies..."
Push-Location $FRONTEND_DIR
& $npmCmd.Source ci
if ($LASTEXITCODE -ne 0) {
    Write-Fail "npm ci failed."
    Pop-Location
    exit 1
}
Write-Success "npm dependencies installed"

Write-Status "Building production bundle (npm run build)..."
& $npmCmd.Source run build
if ($LASTEXITCODE -ne 0) {
    Write-Fail "npm run build failed."
    Pop-Location
    exit 1
}
Pop-Location
Write-Success "Frontend built to frontend/dist"

# ============================================================================
# VERIFY
# ============================================================================
Write-Host ""
Write-Host "=== Verification ===" -ForegroundColor $CYAN

Write-Status "Verifying Python imports..."
& $venvPython -c @"
import torch
import fastapi
import chatterbox
print('  torch ' + torch.__version__ + ' (CUDA: ' + str(torch.cuda.is_available()) + ')')
print('  fastapi ' + fastapi.__version__)
print('  chatterbox imported OK')
"@
if ($LASTEXITCODE -ne 0) {
    Write-Fail "Import verification failed."
    exit 1
}
Write-Success "Python imports verified"

# ============================================================================
# DONE
# ============================================================================
Write-Host ""
Write-Host "=== Install Complete ===" -ForegroundColor $GREEN
Write-Host "Next step: Run .\start.bat (or .\start.ps1) to launch Voxa" -ForegroundColor $CYAN
Write-Host "  Backend will start at http://127.0.0.1:8000" -ForegroundColor $GRAY
Write-Host "  Data folder: $env:LOCALAPPDATA\Voxa" -ForegroundColor $GRAY
Write-Host "  Model cache: $HF_HOME" -ForegroundColor $GRAY
