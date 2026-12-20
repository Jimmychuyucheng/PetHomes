#!/usr/bin/env bash
# One-command start (macOS / Linux): installs dependencies, builds the frontend,
# then serves everything on http://127.0.0.1:8000
set -e
cd "$(dirname "$0")"
python3 -m venv .venv
. .venv/bin/activate
pip install -r backend/requirements.txt
(cd frontend && npm install && npm run build)
cd backend
exec python -m app
