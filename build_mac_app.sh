#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
APP_BUNDLE="$ROOT_DIR/Vocal Studio.app"
ICNS_SRC="$ROOT_DIR/resources/AppIcon.icns"

if [ ! -f "$ICNS_SRC" ] && [ -x "$ROOT_DIR/backend/.venv/bin/python" ]; then
  echo "==> Generating macOS AppIcon.icns..."
  "$ROOT_DIR/backend/.venv/bin/python" "$ROOT_DIR/scripts/generate_icon.py"
fi

echo "==> Creating portable native macOS app bundle: $APP_BUNDLE"
rm -rf "$APP_BUNDLE"
mkdir -p "$APP_BUNDLE/Contents/MacOS" "$APP_BUNDLE/Contents/Resources"

if [ -f "$ICNS_SRC" ]; then
  cp "$ICNS_SRC" "$APP_BUNDLE/Contents/Resources/AppIcon.icns"
fi

cat > "$APP_BUNDLE/Contents/Info.plist" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key>
  <string>Vocal Studio</string>
  <key>CFBundleDisplayName</key>
  <string>Vocal Studio Console</string>
  <key>CFBundleIdentifier</key>
  <string>com.local.vocalstudio</string>
  <key>CFBundleVersion</key>
  <string>2.0.0</string>
  <key>CFBundleShortVersionString</key>
  <string>2.0.0</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>CFBundleExecutable</key>
  <string>VocalStudio</string>
  <key>CFBundleIconFile</key>
  <string>AppIcon</string>
  <key>LSApplicationCategoryType</key>
  <string>public.app-category.music</string>
  <key>LSMinimumSystemVersion</key>
  <string>12.0</string>
  <key>NSHighResolutionCapable</key>
  <true/>
  <key>NSMicrophoneUsageDescription</key>
  <string>Vocal Studio cần quyền Micro để thu giọng nói, lọc tạp âm và xử lý Auto-Tune thời gian thực.</string>
</dict>
</plist>
EOF

cat > "$APP_BUNDLE/Contents/MacOS/VocalStudio" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"

APP_DIR="$(cd "$(dirname "$0")/../../.." && pwd)"
VENV_PY="$APP_DIR/backend/.venv/bin/python"
LOG_FILE="$HOME/Library/Logs/VocalStudio.log"

show_err() {
  osascript -e "display alert \"Vocal Studio Console\" message \"$1\" as critical" 2>/dev/null || true
}

# Auto-setup if copied to a new Mac (Apple Silicon or Intel)
if [ ! -x "$VENV_PY" ]; then
  if ! "$APP_DIR/setup.sh" >>"$LOG_FILE" 2>&1; then
    show_err "Không thể tự cài môi trường Python. Mở Terminal chạy: cd '$APP_DIR' && ./setup.sh (xem log tại ~/Library/Logs/VocalStudio.log)"
    exit 1
  fi
fi

cd "$APP_DIR/backend"
exec "$VENV_PY" "$APP_DIR/backend/native_app.py" >>"$LOG_FILE" 2>&1
EOF

chmod +x "$APP_BUNDLE/Contents/MacOS/VocalStudio"
# Refresh Finder icon cache for the .app bundle
touch "$APP_BUNDLE"
echo "==> Done! Portable across Intel & Apple Silicon Macs with custom AppIcon.icns."
