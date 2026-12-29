#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
APP_BUNDLE="$ROOT_DIR/Vocal Studio.app"

if [ ! -d "$APP_BUNDLE" ]; then
  "$ROOT_DIR/build_mac_app.sh"
fi

echo "==> Launching Native macOS App: Vocal Studio.app"
open "$APP_BUNDLE"
