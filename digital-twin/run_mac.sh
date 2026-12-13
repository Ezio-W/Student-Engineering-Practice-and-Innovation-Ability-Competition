#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
PARENT_VENV="$ROOT_DIR/../backend/.venv/bin/python"
LOCAL_VENV="$ROOT_DIR/.venv/bin/python"

if [ -x "$LOCAL_VENV" ]; then
  PY="$LOCAL_VENV"
elif [ -x "$PARENT_VENV" ]; then
  PY="$PARENT_VENV"
else
  PY="$(command -v python3 || true)"
fi

if [ -z "$PY" ]; then
  echo "Error: python3 not found." >&2
  exit 1
fi

if ! "$PY" -c "import fastapi, uvicorn, pydantic" 2>/dev/null; then
  echo "Error: fastapi/uvicorn/pydantic missing in $PY" >&2
  echo "Run: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt" >&2
  exit 1
fi

REQ_PORT="${1:-8000}"
PORT="$("$PY" - "$REQ_PORT" <<'PYEOF'
import socket, sys
start = int(sys.argv[1])
for p in range(start, start + 12):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex(("127.0.0.1", p)) != 0:
            print(p)
            sys.exit(0)
print(start)
PYEOF
)"

LAN_IP="$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || echo '127.0.0.1')"

# Note: intentionally omit _vendor because it bundles a Windows .pyd binary for pydantic_core.
export PYTHONPATH="$ROOT_DIR/backend"
export DCN_PORT="$PORT"
export PYTHONIOENCODING="utf-8"
export PYTHONDONTWRITEBYTECODE="1"

echo "=========================================================="
echo " Teammate Digital-Twin Prototype (macOS Launcher)"
echo "----------------------------------------------------------"
echo " Python   : $PY"
echo " Port     : $PORT"
echo " Twin UI  : http://127.0.0.1:${PORT}/twin"
echo " Pad  UI  : http://${LAN_IP}:${PORT}/pad"
echo "=========================================================="

exec "$PY" -m uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --log-level info
