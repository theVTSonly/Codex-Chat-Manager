#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BUILD_ROOT="$PROJECT_ROOT/build/appimage"
APP_DIR="$BUILD_ROOT/CodexChatManager.AppDir"
PYINSTALLER_DIST="$BUILD_ROOT/pyinstaller"
OUTPUT_DIR="$PROJECT_ROOT/dist"
APPIMAGETOOL="${APPIMAGETOOL:-$BUILD_ROOT/appimagetool-x86_64.AppImage}"

mkdir -p "$BUILD_ROOT" "$OUTPUT_DIR"
python3 -m PyInstaller \
  --noconfirm \
  --clean \
  --onedir \
  --name codex-chat-manager \
  --distpath "$PYINSTALLER_DIST" \
  --workpath "$BUILD_ROOT/work" \
  --specpath "$BUILD_ROOT" \
  "$PROJECT_ROOT/codex_chat_manager.py"

rm -rf "$APP_DIR"
mkdir -p "$APP_DIR/usr/bin"
cp -a "$PYINSTALLER_DIST/codex-chat-manager/." "$APP_DIR/usr/bin/"
cp "$PROJECT_ROOT/packaging/appimage/AppRun" "$APP_DIR/AppRun"
DESKTOP_ID="io.github.thevtsonly.CodexChatManager.desktop"
cp "$PROJECT_ROOT/packaging/appimage/codex-chat-manager.desktop" "$APP_DIR/$DESKTOP_ID"
cp "$PROJECT_ROOT/packaging/appimage/codex-chat-manager.svg" "$APP_DIR/codex-chat-manager.svg"
python3 "$PROJECT_ROOT/packaging/appimage/create_icon.py"
cp "$PROJECT_ROOT/packaging/appimage/codex-chat-manager.png" "$APP_DIR/codex-chat-manager.png"
mkdir -p "$APP_DIR/usr/share/metainfo"
mkdir -p "$APP_DIR/usr/share/applications"
cp "$PROJECT_ROOT/packaging/appimage/codex-chat-manager.desktop" "$APP_DIR/usr/share/applications/$DESKTOP_ID"
cp "$PROJECT_ROOT/packaging/appimage/codex-chat-manager.appdata.xml" "$APP_DIR/usr/share/metainfo/io.github.thevtsonly.CodexChatManager.appdata.xml"
chmod +x "$APP_DIR/AppRun"

if [ ! -x "$APPIMAGETOOL" ]; then
  curl --fail --location --output "$APPIMAGETOOL" \
    https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
  chmod +x "$APPIMAGETOOL"
fi

OUTPUT="$OUTPUT_DIR/CodexChatManager-x86_64.AppImage"
rm -f "$OUTPUT"
ARCH=x86_64 "$APPIMAGETOOL" --appimage-extract-and-run "$APP_DIR" "$OUTPUT"
chmod +x "$OUTPUT"
printf 'Built %s\n' "$OUTPUT"
