#!/usr/bin/env bash
# Start app and stream logs until Ctrl+C.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"
mkdir -p data/uploads

./init.sh

echo ""
echo "Streaming logs (Ctrl+C to stop all services)..."
echo "  tail -f data/backend.log data/frontend.log"
echo ""

cleanup() {
  echo ""
  echo "Stopping app..."
  pkill -f "uvicorn app.main:app" 2>/dev/null || true
  pkill -f "vite.*${FRONTEND_PORT}" 2>/dev/null || true
  exit 0
}
trap cleanup INT TERM

tail -f data/backend.log data/frontend.log
