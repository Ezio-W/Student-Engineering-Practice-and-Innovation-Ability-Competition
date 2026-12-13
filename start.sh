#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
BACKEND_PY="$ROOT_DIR/backend/.venv/bin/python"
TEAMMATE_BACKEND="$ROOT_DIR/digital-twin/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"

if [ ! -x "$BACKEND_PY" ]; then
  echo "Error: $BACKEND_PY not found. Please set up backend/.venv first." >&2
  exit 1
fi

LAN_IP="$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || echo '127.0.0.1')"

cleanup() {
  echo ""
  echo "Stopping DCIM + SDN Digital Twin services..."
  kill "${BACKEND_PID:-}" "${FRONTEND_PID:-}" 2>/dev/null || true
}
trap cleanup INT TERM EXIT

echo "Starting Teammate dcn-twin/1.0 FastAPI backend on 0.0.0.0:8000 ..."
(
  cd "$TEAMMATE_BACKEND"
  export PYTHONPATH="$TEAMMATE_BACKEND"
  export DCN_PORT="8000"
  export PYTHONIOENCODING="utf-8"
  export PYTHONDONTWRITEBYTECODE="1"
  exec "$BACKEND_PY" -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --log-level info
) &
BACKEND_PID=$!

echo "Starting Bilingual 3D Digital Twin frontend on 0.0.0.0:5173 ..."
(
  cd "$FRONTEND_DIR"
  exec ./node_modules/.bin/vite --host 0.0.0.0 --port 5173
) &
FRONTEND_PID=$!

sleep 2
echo ""
echo "=========================================================="
echo " DCIM + SDN Digital Twin Console (Merged Edition) Ready"
echo "----------------------------------------------------------"
echo " Mac 3D Big Screen (/twin): http://localhost:5173/twin"
echo " iPad Field Pad    (/pad):  http://${LAN_IP}:5173/pad"
echo " (Teammate 2D Debug UI:     http://localhost:8000/twin)"
echo "=========================================================="
echo "Press Ctrl+C to stop both services."
wait
