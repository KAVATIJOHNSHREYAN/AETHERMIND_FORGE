#!/usr/bin/env bash
set -e

echo "Starting Aethermind Forge v1.0.0..."
./.venv/bin/alembic upgrade head
exec ./.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir app
