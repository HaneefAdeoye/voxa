<#
.SYNOPSIS
    Launches Voxa backend and opens the UI in the default browser.

.DESCRIPTION
    This script starts the Voxa application:
    1. Activates the .venv virtual environment
    2. Sets HF_HOME to the local model cache
    3. Starts the FastAPI backend on http://127.0.0.1:8000
    4. Opens the UI in your default browser

.NOTES
    Run this after running install.ps1 once.
    The backend runs in this terminal window. Close the window to stop Voxa.
    Log level: set VOXA_LOG_LEVEL=debug for verbose output.
#>

$ErrorActionPreference = "Stop"

$PROJECT_ROOT = $PSScriptRoot
$VENV_DIR = Join-Path $PROJECT_ROOT ".venv"
$BACKEND_DIR = Join-Path $PROJECT_ROOT "backend"
$HF_HOME = Join-Path $env:LOCALAPPDATA "Voxa" "models" "hf"

$GREEN = [ConsoleColor]::Green
$CYAN = [ConsoleColor]::Cyan
$GRAY = [ConsoleColor]::Gray
$YELLOW = [ConsoleColor]::Yellow

function Write-Status($msg) { Write-Host "  [$((Get-Date).ToString('HH:mm:ss'))] $msg" -ForegroundColor $CYAN }
function Write-Success($msg) { Write-Host "  ✓ $msg" -ForegroundColor $GREEN }
function Write-Warning($msg) { Write-Host "  ⚠ $msg" -ForegroundColor $YELLOW }

# Check .venv exists
if (-not (Test-Path $VENV_DIR)) {
    Write-Error "Virtual environment not found at .venv"
    Write-Host "Run .\install.ps1 first." -ForegroundColor $CYAN
    exit 1
}

$venvPython = Join-Path $VENV_DIR "Scripts" "python.exe"

# Set environment variables
$env:HF_HOME = $HF_HOME
$env:HF_HUB_DISABLE_TELEMETRY = "1"
$env:TOKENIZERS_PARALLELISM = "false"
$env:PYTHONPATH = $PROJECT_ROOT

Write-Host "`n=== Starting Voxa ===" -ForegroundColor $CYAN
Write-Host "Project: $PROJECT_ROOT" -ForegroundColor $GRAY
Write-Host "Model cache: $HF_HOME" -ForegroundColor $GRAY
Write-Host "Backend: http://127.0.0.1:8000" -ForegroundColor $GRAY
Write-Host "Press Ctrl+C to stop" -ForegroundColor $GRAY
Write-Host ""

# Start backend (blocking)
Write-Status "Starting FastAPI backend..."
try {
    & $venvPython backend/run.py
}
catch {
    Write-Error "Backend failed to start: $_"
    exit 1
}