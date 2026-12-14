#!/usr/bin/env bash
# TypÅHgrapher — start the local app (macOS / Linux).
# First run creates a private Python environment in .venv; later runs start in seconds.
set -euo pipefail
cd "$(dirname "$0")"
PORT="${PORT:-8765}"

if [ ! -d .venv ]; then
  echo "Setting up Python environment (first run only)…"
  python3 -m venv .venv
  .venv/bin/pip install --quiet --upgrade pip
  .venv/bin/pip install --quiet -r requirements.txt
fi

if [ ! -f web/dist/index.html ]; then
  if command -v npm >/dev/null; then
    echo "Building the interface…"
    (cd web && npm install --no-audit --no-fund --silent && npx vite build >/dev/null)
  else
    echo "web/dist is missing and npm is not installed. Install Node.js 20+ and run again." >&2
    exit 1
  fi
fi

URL="http://127.0.0.1:${PORT}"
( sleep 1.5; (command -v open >/dev/null && open "$URL") || (command -v xdg-open >/dev/null && xdg-open "$URL") || true ) &
exec env PORT="$PORT" .venv/bin/python -m server.app
