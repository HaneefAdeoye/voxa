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
function Write-Success($msg) { Write-Host "  [ok] $msg" -ForegroundColor $GREEN }
function Write-Warn($msg) { Write-Host "  [!] $msg" -ForegroundColor $YELLOW }

# Check .venv exists
if (-not (Test-Path $VENV_DIR)) {
    Write-Host "Virtual environment not found at .venv" -ForegroundColor $YELLOW
    Write-Host "Run .\install.ps1 first." -ForegroundColor $CYAN
    exit 1
}

$venvPython = Join-Path $VENV_DIR "Scripts" "python.exe"

# Set environment variables
$env:HF_HOME = $HF_HOME
$env:HF_HUB_DISABLE_TELEMETRY = "1"
$env:TOKENIZERS_PARALLELISM = "false"
$env:PYTHONPATH = $PROJECT_ROOT

$port = if ($env:VOXA_PORT) { [int]$env:VOXA_PORT } else { 8000 }
$url = "http://127.0.0.1:$port"

$distIndex = Join-Path $PROJECT_ROOT "frontend" "dist" "index.html"
if (-not (Test-Path $distIndex)) {
    Write-Warn "Frontend build not found. Run .\install.bat once to build it."
}

Write-Host ""
Write-Host "=== Starting Voxa ===" -ForegroundColor $CYAN
Write-Host "Project: $PROJECT_ROOT" -ForegroundColor $GRAY
Write-Host "Model cache: $HF_HOME" -ForegroundColor $GRAY
Write-Host "Backend: $url" -ForegroundColor $GRAY
Write-Host "Press Ctrl+C to stop" -ForegroundColor $GRAY
Write-Host ""

# Open the UI once the server is accepting connections (runs in parallel)
$openJob = Start-Job -ScriptBlock {
    param($target)
    for ($i = 0; $i -lt 90; $i++) {
        try {
            $response = Invoke-WebRequest -Uri "$target/api/system" -UseBasicParsing -TimeoutSec 2
            if ($response.StatusCode -eq 200) {
                Start-Process $target
                return
            }
        } catch {
            Start-Sleep -Milliseconds 1000
        }
    }
} -ArgumentList $url

# Start backend (blocking)
Write-Status "Starting FastAPI backend..."
try {
    & $venvPython backend/run.py
}
catch {
    Write-Host "Backend failed to start: $_" -ForegroundColor $YELLOW
    exit 1
}
finally {
    Stop-Job $openJob -ErrorAction SilentlyContinue
    Remove-Job $openJob -Force -ErrorAction SilentlyContinue
}
