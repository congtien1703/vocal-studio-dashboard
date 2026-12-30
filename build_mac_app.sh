#!/usr/bin/env bash
set -euo pipefail

export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"
ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
APP_BUNDLE="$ROOT_DIR/Vocal Studio.app"
ICNS_SRC="$ROOT_DIR/resources/AppIcon.icns"
ENTITLEMENTS="$ROOT_DIR/resources/entitlements.plist"
VENV_PY="$ROOT_DIR/backend/.venv/bin/python"

if [ ! -x "$VENV_PY" ]; then
  echo "ERROR: Missing $VENV_PY. Run ./setup.sh first."
  exit 1
fi

if [ ! -f "$ICNS_SRC" ]; then
  echo "==> Generating macOS AppIcon.icns..."
  "$VENV_PY" "$ROOT_DIR/scripts/generate_icon.py"
fi

echo "==> Creating signed native macOS Mach-O app bundle: $APP_BUNDLE"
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
  <string>2.1.0</string>
  <key>CFBundleShortVersionString</key>
  <string>2.1.0</string>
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

# Resolve Python C-API embed flags & libpython rpath for the host Mac (Intel or Apple Silicon)
PY_CFG="$("$VENV_PY" -c 'import sys, sysconfig, pathlib
p = pathlib.Path(sys.base_prefix) / "bin" / f"python{sys.version_info.major}.{sys.version_info.minor}-config"
print(p if p.exists() else "")
')"
PY_LIBDIR="$("$VENV_PY" -c 'import sysconfig; print(sysconfig.get_config_var("LIBDIR") or "")')"
ARCH="$(uname -m)"

if [ -n "$PY_CFG" ] && [ -x "$PY_CFG" ] && command -v clang >/dev/null 2>&1; then
  CFLAGS="$("$PY_CFG" --includes)"
  LDFLAGS="$("$PY_CFG" --ldflags --embed)"
  echo "==> Compiling native $ARCH Mach-O launcher (embedding Python for TCC mic permission)..."
  # shellcheck disable=SC2086
  clang -O2 -arch "$ARCH" -DDEFAULT_PROJECT_DIR="\"$ROOT_DIR\"" $CFLAGS "$ROOT_DIR/scripts/launcher.c" \
    $LDFLAGS -Wl,-rpath,"$PY_LIBDIR" \
    -o "$APP_BUNDLE/Contents/MacOS/VocalStudio"
else
  echo "ERROR: clang or python-config not found; cannot build signed Mach-O launcher."
  exit 1
fi

chmod +x "$APP_BUNDLE/Contents/MacOS/VocalStudio"

echo "==> Ad-hoc signing Vocal Studio.app with microphone entitlement..."
codesign --force --sign - --entitlements "$ENTITLEMENTS" "$APP_BUNDLE"
codesign --verify --verbose=2 "$APP_BUNDLE"

touch "$APP_BUNDLE"
if [ -d "/Applications/Vocal Studio.app" ]; then
  echo "==> Syncing updated bundle to /Applications/Vocal Studio.app..."
  ditto "$APP_BUNDLE" "/Applications/Vocal Studio.app"
  codesign --verify --verbose=2 "/Applications/Vocal Studio.app"
  touch "/Applications/Vocal Studio.app"
fi
echo "==> Done! Vocal Studio.app is signed with com.apple.security.device.audio-input."
