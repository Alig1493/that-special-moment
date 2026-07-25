#!/usr/bin/env bash
# Boot backend + frontend and smoke-test health endpoints.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"
mkdir -p data/uploads

echo "Installing backend dependencies (uv)..."
cd backend && uv sync --extra dev
cd "$ROOT"

echo "Installing frontend dependencies (npm)..."
cd frontend && npm install --silent
cd "$ROOT"

echo "Installing e2e dependencies (npm)..."
cd e2e && npm install --silent
cd "$ROOT"

# Stop stale dev servers from prior sessions
stop_port() {
  local port=$1
  if command -v fuser >/dev/null 2>&1; then
    fuser -k "${port}/tcp" >/dev/null 2>&1 || true
  elif command -v lsof >/dev/null 2>&1; then
    lsof -ti ":${port}" -sTCP:LISTEN 2>/dev/null | xargs -r kill -TERM 2>/dev/null || true
  fi
  for _ in $(seq 1 10); do
    if ! ss -tln "sport = :${port}" 2>/dev/null | grep -q LISTEN; then
      return 0
    fi
    sleep 0.2
  done
  echo "ERROR: port ${port} still in use after cleanup."
  ss -tlnp "sport = :${port}" 2>/dev/null || lsof -i ":${port}" 2>/dev/null || true
  echo "Stop it manually: fuser -k ${port}/tcp"
  exit 1
}
for port in "$BACKEND_PORT" "$FRONTEND_PORT"; do
  stop_port "$port"
done

echo "Starting backend on :${BACKEND_PORT}..."
cd backend
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port "$BACKEND_PORT" \
  --reload-dir . --reload-dir "$ROOT" \
  > "$ROOT/data/backend.log" 2>&1 &
BACKEND_PID=$!
cd "$ROOT"

echo "Starting frontend on :${FRONTEND_PORT}..."
cd frontend
npm run dev -- --host 127.0.0.1 --port "$FRONTEND_PORT" > "$ROOT/data/frontend.log" 2>&1 &
FRONTEND_PID=$!
cd "$ROOT"

cleanup() {
  kill "$BACKEND_PID" "$FRONTEND_PID" 2>/dev/null || true
}
trap cleanup EXIT

echo "Waiting for services..."
for i in $(seq 1 30); do
  if curl -sf "http://127.0.0.1:${BACKEND_PORT}/health" >/dev/null && \
     curl -sf "http://127.0.0.1:${FRONTEND_PORT}/" >/dev/null; then
    break
  fi
  sleep 1
done

curl -sf "http://127.0.0.1:${BACKEND_PORT}/health" | grep -q '"status":"ok"' || {
  echo "Backend health check failed — see data/backend.log"
  exit 1
}
curl -sf "http://127.0.0.1:${FRONTEND_PORT}/" >/dev/null || {
  echo "Frontend failed to start — see data/frontend.log"
  exit 1
}

echo "Smoke test passed."
echo "Backend:  http://127.0.0.1:${BACKEND_PORT}/health (pid $BACKEND_PID)"
echo "Frontend: http://127.0.0.1:${FRONTEND_PORT}/ (pid $FRONTEND_PID)"
echo "Logs: data/backend.log, data/frontend.log"

# Leave servers running for dev — release trap so they survive init.sh exit
trap - EXIT
