#!/usr/bin/env bash
set -euo pipefail

# Load .env if present
if [ -f .env ]; then
  export $(grep -v '^#' .env | xargs)
fi

# Create venv if missing
if [ ! -d .venv ]; then
  python -m venv .venv
  .venv/bin/pip install -r requirements.txt
fi

# Activate venv and run uvicorn
. .venv/bin/activate
python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
