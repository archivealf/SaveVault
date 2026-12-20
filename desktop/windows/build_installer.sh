#!/bin/bash
# Builds Save Garage's Windows installer (NSIS) from an app folder that build.sh made, on Linux (or macOS, or Windows
# with bash):
#   ./build_installer.sh                   the newest build/<version>/Save Garage (else build/Save Garage)
#   ./build_installer.sh "<app folder>"    writes SaveGarage-<version>-windows-x64-setup.exe next to that folder
# build.sh runs it after each build. The art is drawn first from the app folder's own ui/ (installer/
# make_installer_art.py, into build/installer-art), then installer/SaveGarage.nsi is compiled with LZMA, solid.
#
# Needs Python 3 with Pillow and fontTools (with brotli), and NSIS 3: the makensis electron-builder keeps in
# ~/.cache/electron-builder (nsis-3.*, and nsis-resources-* for the WinShell plugin), or NSIS_DIR and
# NSIS_RESOURCES_DIR pointing at others. Nothing is downloaded. The setup isn't signed (see ../README.md).
set -euo pipefail
cd "$(dirname "$0")"
HERE="$PWD"

APPDIR="${1:-}"
if [ -z "$APPDIR" ]; then
  APPDIR=$(ls -d build/[0-9]*/"Save Garage" 2>/dev/null | sort -V | tail -1)
  [ -n "$APPDIR" ] || APPDIR="build/Save Garage"
fi
APPDIR="$(realpath "$APPDIR")"
if [ ! -f "$APPDIR/Save Garage.exe" ] || [ ! -f "$APPDIR/app/build.json" ]; then
  echo "no app folder at $APPDIR (build one with ./build.sh)"; exit 1
fi
VERSION=$(python3 -c "import json, sys; print(json.load(open(sys.argv[1]))['version'])" "$APPDIR/app/build.json")
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "unexpected version '$VERSION' in app/build.json"; exit 1; }
OUT="$(dirname "$APPDIR")/SaveGarage-$VERSION-windows-x64-setup.exe"

CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/electron-builder"
# (folders only: electron-builder keeps a .state file next to each)
NSIS_DIR="${NSIS_DIR:-$(ls -d "$CACHE"/nsis-3*/nsis-3*/ 2>/dev/null | sort -V | tail -1)}"
NSIS_RES="${NSIS_RESOURCES_DIR:-$(ls -d "$CACHE"/nsis-resources-*/nsis-resources-*/ 2>/dev/null | sort -V | tail -1)}"
NSIS_DIR="${NSIS_DIR%/}" NSIS_RES="${NSIS_RES%/}"
case "$(uname -s)" in
  Linux) MAKENSIS="$NSIS_DIR/linux/makensis";;
  Darwin) MAKENSIS="$NSIS_DIR/mac/makensis";;
  *) MAKENSIS="$NSIS_DIR/Bin/makensis.exe";;
esac
[ -n "$NSIS_DIR" ] && [ -x "$MAKENSIS" ] || { echo "no makensis (looked in $CACHE): set NSIS_DIR to an NSIS 3 folder"; exit 1; }
PLUGINS="$NSIS_RES/plugins/x86-unicode"
[ -f "$PLUGINS/WinShell.dll" ] || { echo "no WinShell plugin in '$NSIS_RES': set NSIS_RESOURCES_DIR"; exit 1; }

echo "== the installer's art (from $APPDIR/app/ui)"
ART="$HERE/build/installer-art"
rm -rf "$ART"
nice -n 10 python3 installer/make_installer_art.py --app "$APPDIR/app" --icon src/SaveGarage.Desktop/Assets/icon-256.png --out "$ART"

echo "== the installer (makensis $(NSISDIR="$NSIS_DIR" "$MAKENSIS" -VERSION), LZMA solid)"
# what the installed folder takes, in KB, for the welcome page and the free-space check (the NSIS stubs here leave
# out the section instructions, so the setup can't ask for its section's size)
PAYLOAD_KB=$(python3 -c "import os, sys; print(sum((os.path.getsize(os.path.join(d, f)) + 1023) // 1024
  for d, _, fs in os.walk(sys.argv[1]) for f in fs))" "$APPDIR")
# the longest install folder path the setup accepts: every file in the app folder (and Python's __pycache__ files
# and the updater's .update\previous copies, about 32 characters more) must stay within Windows' MAX_PATH (260)
MAX_DIR=$(python3 -c "import os, sys; print(259 - 1 - 32 - max(len(os.path.relpath(os.path.join(d, f), sys.argv[1]))
  for d, _, fs in os.walk(sys.argv[1]) for f in fs))" "$APPDIR")
rm -f "$OUT"
NSISDIR="$NSIS_DIR" nice -n 10 "$MAKENSIS" -V2 -INPUTCHARSET UTF8 \
  -DVERSION="$VERSION" -DSOURCE_DIR="$APPDIR" -DART_DIR="$ART" -DPAYLOAD_KB="$PAYLOAD_KB" -DMAX_DIR="$MAX_DIR" \
  -DICON="$HERE/src/SaveGarage.Desktop/Assets/app.ico" -DPLUGIN_DIR="$PLUGINS" -DOUT_FILE="$OUT" \
  installer/SaveGarage.nsi
python3 tools/peinfo.py "$OUT" | head -2
ls -la "$OUT"
(cd "$(dirname "$OUT")" && sha256sum "$(basename "$OUT")")
