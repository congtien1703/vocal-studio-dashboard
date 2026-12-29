#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"

cleanup() {
  echo ""
  echo "==> Shutting down Vocal Studio Dashboard..."
  [ -n "${BACK_PID:-}" ] && kill "$BACK_PID" 2>/dev/null || true
  [ -n "${FRONT_PID:-}" ] && kill "$FRONT_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "==> Starting Python CoreAudio backend on http://127.0.0.1:8000 ..."
(
  cd "$ROOT_DIR/backend"
  exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
) &
BACK_PID=$!

echo "==> Starting Studio Dashboard UI on http://localhost:5173 ..."
(
  cd "$ROOT_DIR/frontend"
  exec npm run dev -- --port 5173
) &
FRONT_PID=$!

for _ in $(seq 1 20); do
  if curl -sf http://127.0.0.1:8000/api/health >/dev/null 2>&1; then
    break
  fi
  sleep 0.5
done

echo "==> Opening http://localhost:5173 ..."
open "http://localhost:5173" 2>/dev/null || true

wait
