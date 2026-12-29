#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
PYTHON_BIN="${PYTHON_BIN:-/usr/local/bin/python3.12}"

if [ ! -x "$PYTHON_BIN" ]; then
  PYTHON_BIN="$(command -v python3)"
fi

echo "==> Setting up Python backend venv ($PYTHON_BIN)..."
"$PYTHON_BIN" -m venv "$ROOT_DIR/backend/.venv"
"$ROOT_DIR/backend/.venv/bin/pip" install -q --upgrade pip
"$ROOT_DIR/backend/.venv/bin/pip" install -q -r "$ROOT_DIR/backend/requirements.txt"

echo "==> Installing frontend packages..."
(cd "$ROOT_DIR/frontend" && npm install --no-audit --no-fund)

echo "==> Checking optional macOS livestream audio router (BlackHole 2ch)..."
if system_profiler SPAudioDataType 2>/dev/null | grep -qi "BlackHole"; then
  echo "    BlackHole detected!"
else
  echo "    [Optional] BlackHole 2ch not found. For clean OBS/TikTok Live routing, run:"
  echo "      brew install blackhole-2ch"
fi

echo "==> Setup complete! Run ./start.sh to launch Vocal Studio Dashboard."
