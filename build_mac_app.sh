#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
APP_BUNDLE="$ROOT_DIR/Vocal Studio.app"

echo "==> Building production frontend..."
(cd "$ROOT_DIR/frontend" && npm run build)

echo "==> Creating native macOS app bundle: $APP_BUNDLE"
rm -rf "$APP_BUNDLE"
mkdir -p "$APP_BUNDLE/Contents/MacOS" "$APP_BUNDLE/Contents/Resources"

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
  <string>1.0.0</string>
  <key>CFBundleShortVersionString</key>
  <string>1.0.0</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>CFBundleExecutable</key>
  <string>VocalStudio</string>
  <key>LSMinimumSystemVersion</key>
  <string>12.0</string>
  <key>NSHighResolutionCapable</key>
  <true/>
  <key>NSMicrophoneUsageDescription</key>
  <string>Vocal Studio cần quyền Micro để thu giọng hát, lọc tạp âm và xử lý Auto-Tune thời gian thực.</string>
</dict>
</plist>
EOF

cat > "$APP_BUNDLE/Contents/MacOS/VocalStudio" <<EOF
#!/usr/bin/env bash
export PATH="/usr/local/bin:/opt/homebrew/bin:\$PATH"
cd "$ROOT_DIR/backend"
exec "$ROOT_DIR/backend/.venv/bin/python" "$ROOT_DIR/backend/native_app.py"
EOF

chmod +x "$APP_BUNDLE/Contents/MacOS/VocalStudio"
echo "==> Done! Double-click 'Vocal Studio.app' or run: open \"$APP_BUNDLE\""
