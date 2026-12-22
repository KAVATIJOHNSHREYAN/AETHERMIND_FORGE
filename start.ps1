# Aethermind Forge v1.0.0 — One-Command Local Startup (Windows PowerShell)
$ErrorActionPreference = "Stop"

Write-Host "Starting Aethermind Forge v1.0.0..." -ForegroundColor Cyan

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Error "Virtual environment .venv not found. Run: python -m venv .venv; .\.venv\Scripts\pip.exe install -r requirements.txt"
}

Write-Host "Applying database migrations..." -ForegroundColor Yellow
.\.venv\Scripts\alembic.exe upgrade head

Write-Host "Launching FastAPI on http://127.0.0.1:8000 ..." -ForegroundColor Green
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir app
