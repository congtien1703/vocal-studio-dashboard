#!/usr/bin/env bash
set -euo pipefail

export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"
ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"

find_python() {
  for cand in \
    "${PYTHON_BIN:-}" \
    /opt/homebrew/bin/python3.12 \
    /usr/local/bin/python3.12 \
    /Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12 \
    /opt/homebrew/bin/python3.11 \
    /usr/local/bin/python3.11 \
    /opt/homebrew/bin/python3.13 \
    /usr/local/bin/python3.13 \
    "$(command -v python3 2>/dev/null || true)"; do
    if [ -n "$cand" ] && [ -x "$cand" ]; then
      echo "$cand"
      return 0
    fi
  done
  return 1
}

PYTHON_BIN="$(find_python)" || {
  echo "ERROR: Không tìm thấy Python 3. Cài bằng: brew install python@3.12"
  exit 1
}

echo "==> Arch: $(uname -m) | Python: $PYTHON_BIN ($("$PYTHON_BIN" --version))"
echo "==> Setting up Python venv (zero Node/React required)..."
"$PYTHON_BIN" -m venv "$ROOT_DIR/backend/.venv"
"$ROOT_DIR/backend/.venv/bin/pip" install -q --upgrade pip
"$ROOT_DIR/backend/.venv/bin/pip" install -q -r "$ROOT_DIR/backend/requirements.txt"

MODEL_FILE="$ROOT_DIR/backend/models/gtcrn_simple.onnx"
if [ ! -f "$MODEL_FILE" ]; then
  echo "==> Downloading neural AI voice-isolation model (GTCRN, 535 KB)..."
  mkdir -p "$ROOT_DIR/backend/models"
  curl -fSL "https://github.com/k2-fsa/sherpa-onnx/releases/download/speech-enhancement-models/gtcrn_simple.onnx" -o "$MODEL_FILE" || true
fi

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "    [Warning] Chưa cài ffmpeg. Chạy: brew install ffmpeg"
fi

if system_profiler SPAudioDataType 2>/dev/null | grep -qi "BlackHole"; then
  echo "    BlackHole 2ch detected!"
else
  echo "    [Optional] Để đẩy tiếng sạch sang OBS/TikTok Live, chạy: brew install blackhole-2ch"
fi

"$ROOT_DIR/build_mac_app.sh"
echo "==> Pre-warming Python modules for instant launch..."
(cd "$ROOT_DIR/backend" && .venv/bin/python -c "import app.main, webview, scipy.signal") >/dev/null 2>&1 || true
echo "==> Setup hoàn tất! Bấm đúp 'Vocal Studio.app' hoặc chạy ./start.sh"
