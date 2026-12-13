#!/usr/bin/env bash
#
# Start the FastAPI backend and the Vite frontend together.
# Both services share this terminal; press Ctrl+C once to stop both.
#
# Usage:
#   ./run.sh
#   BACKEND_PORT=8001 FRONTEND_PORT=5174 ./run.sh
#
set -euo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"

BACKEND_HOST="${BACKEND_HOST:-127.0.0.1}"
BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"

log() { printf '[run] %s\n' "$*"; }
die() { printf '[run] error: %s\n' "$*" >&2; exit 1; }

# --- preflight -------------------------------------------------------------

[[ -f "$BACKEND_DIR/app/main.py" ]] || die "backend/app/main.py not found (run this from the repository root)."
[[ -f "$FRONTEND_DIR/package.json" ]] || die "frontend/package.json not found (run this from the repository root)."
command -v node >/dev/null 2>&1 || die "node is not installed or not on PATH."

if [[ -x "$ROOT_DIR/.venv/bin/python" ]]; then
    PYTHON="$ROOT_DIR/.venv/bin/python"
elif [[ -x "$ROOT_DIR/.venv/Scripts/python.exe" ]]; then
    PYTHON="$ROOT_DIR/.venv/Scripts/python.exe"
elif command -v python3 >/dev/null 2>&1; then
    PYTHON="$(command -v python3)"
    log "warning: .venv not found, falling back to python3."
elif command -v python >/dev/null 2>&1; then
    PYTHON="$(command -v python)"
    log "warning: .venv not found, falling back to python."
else
    die "no Python interpreter found. Create .venv and install backend/requirements-dev.txt."
fi

"$PYTHON" -c "import uvicorn, fastapi" >/dev/null 2>&1 \
    || die "backend dependencies missing. Run: $PYTHON -m pip install -r backend/requirements-dev.txt"

[[ -d "$FRONTEND_DIR/node_modules" ]] \
    || die "frontend dependencies missing. Run: cd frontend && npm install"

VITE_BIN="$FRONTEND_DIR/node_modules/vite/bin/vite.js"
[[ -f "$VITE_BIN" ]] || die "vite not found. Run: cd frontend && npm install"

# --- process management ----------------------------------------------------

BACKEND_PID=""
FRONTEND_PID=""

cleanup() {
    trap - EXIT INT TERM
    log "stopping services..."
    if [[ -n "$BACKEND_PID" ]]; then kill "$BACKEND_PID" 2>/dev/null || true; fi
    if [[ -n "$FRONTEND_PID" ]]; then kill "$FRONTEND_PID" 2>/dev/null || true; fi
    wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

log "backend  -> http://$BACKEND_HOST:$BACKEND_PORT  (docs: /api/docs)"
log "frontend -> http://localhost:$FRONTEND_PORT"
log "press Ctrl+C to stop both"

# Backend: launch through serve.py so backend/ is on sys.path.
(
    exec "$PYTHON" "$ROOT_DIR/serve.py" --host "$BACKEND_HOST" --port "$BACKEND_PORT"
) &
BACKEND_PID=$!

# Frontend: run Vite directly so the PID we track is the server itself.
(
    cd "$FRONTEND_DIR"
    exec node "$VITE_BIN" --port "$FRONTEND_PORT" --strictPort
) &
FRONTEND_PID=$!

# Stop the survivor as soon as either service exits.
set +e
if (( BASH_VERSINFO[0] > 4 || (BASH_VERSINFO[0] == 4 && BASH_VERSINFO[1] >= 3) )); then
    wait -n "$BACKEND_PID" "$FRONTEND_PID"
    STATUS=$?
    log "a service exited (status $STATUS); shutting down the other."
    exit "$STATUS"
else
    log "bash < 4.3: waiting for both services (Ctrl+C to stop)."
    wait "$BACKEND_PID" "$FRONTEND_PID"
    exit 0
fi
