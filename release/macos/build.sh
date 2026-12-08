#!/bin/bash
# Build Swift Click for Apple Silicon: tests, .app bundle, ad-hoc signature, .dmg.
# Without an Apple Developer ID the app is signed ad hoc: the first launch needs
# System Settings → Privacy & Security → Open Anyway (see docs/maintainers/MACOS.md).
set -euo pipefail
cd "$(dirname "$0")/../.."
if [[ "$(uname -s)" != "Darwin" || "$(uname -m)" != "arm64" ]]; then
  echo "Run this script on a Mac with Apple Silicon (arm64)."
  exit 1
fi
PYTHON=${PYTHON:-.venv/bin/python}
if [[ ! -x "$PYTHON" ]]; then
  echo "Create .venv first: python3.12 -m venv .venv"
  exit 1
fi
"$PYTHON" -m pip install -r requirements/macos.lock.txt
rm -rf dist/notices
"$PYTHON" release/notices.py --lock requirements/macos.lock.txt
QT_QPA_PLATFORM=offscreen "$PYTHON" -m unittest discover -s tests -t . -v
"$PYTHON" -m PyInstaller --noconfirm release/SwiftClick.spec

VERSION=$(tr -d '[:space:]' < VERSION)
APP="dist/Swift Click.app"
DMG="dist/SwiftClick-$VERSION-macOS-arm64.dmg"
# Third-party licenses (Qt/PySide6 LGPL, pyobjc, bleak…), opened from Settings → Credits.
rm -rf "$APP/Contents/Resources/notices"
cp -R dist/notices "$APP/Contents/Resources/notices"
test -f "$APP/Contents/Resources/notices/DEPENDANCES.md"
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP"
lipo -archs "$APP/Contents/MacOS/SwiftClick" | grep -qx arm64

STAGE=$(mktemp -d)
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
rm -f "$DMG"
hdiutil create -volname "Swift Click $VERSION" -srcfolder "$STAGE" -format UDZO -ov "$DMG"
rm -rf "$STAGE"
(cd dist && shasum -a 256 "$(basename "$DMG")" > "SwiftClick-$VERSION-macOS-SHA256SUMS.txt")
echo "Built $DMG"
