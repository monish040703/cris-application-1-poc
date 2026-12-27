#!/bin/bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
BACKEND_DIR="$PROJECT_DIR/backend"
PYTHON="$BACKEND_DIR/.venv/bin/python"

if [[ ! -x "$PYTHON" ]]; then
  echo "Missing backend virtual environment. See docs/MAC-DEVELOPMENT.md." >&2
  exit 1
fi

if [[ ! -d "$PROJECT_DIR/.local/mac-dev/postgres" ]]; then
  echo "Local ERP database is not initialized. See docs/MAC-DEVELOPMENT.md." >&2
  exit 1
fi

if [[ ! -f "$PROJECT_DIR/frontend/dist/cris-build-mode.txt" ]]; then
  echo "Build the frontend first with VITE_APP_MODE=real npm --prefix frontend run build." >&2
  exit 1
fi

cd "$BACKEND_DIR"
export PYTHONPATH=.
echo "Starting CRIS ERP at https://127.0.0.1:5443/"
exec "$PYTHON" scripts/mac_dev.py serve
