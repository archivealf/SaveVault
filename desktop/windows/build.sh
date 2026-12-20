#!/bin/bash
# Builds Save Garage for Windows, the desktop app, on Linux (or macOS or Windows with bash) with the .NET 10 SDK:
#   build/Save Garage/                                   the app folder: Save Garage.exe, WebView2Loader.dll, app\
#   build/SaveGarage-<engine>-windows-x64-desktop.zip    that folder zipped (unzip anywhere, double-click Save Garage.exe)
#   build/SaveGarage-<engine>-windows-x64-setup.exe      the installer (build_installer.sh: NSIS, from electron-builder's
#                                                        cache; installs per user, no administrator rights)
#
#   ./build.sh                          engine from the newest Windows release zip in ../../save-garage/build_out/release
#   ./build.sh --zip FILE               engine from that release zip
#   ./build.sh --source DIR [--patch FILE] [--cache DIR]
#                                       engine built from a save-garage folder (offline, from the cached embeddable Python
#                                       and wheels in its build_out/cache, or --cache), with an engine patch applied to
#                                       the copy (e.g. ../engine-desktop-shell.patch)
#   ./build.sh --shell-only             just the program (build/shell/Save Garage.exe)
#   --out DIR                           put the app folder, the zip and the setup in DIR instead of build/
#   --no-installer                      skip the setup
#
# NuGet packages go to .nuget/packages in this folder (only from nuget.org, see nuget.config); telemetry is off.
# The save-garage folder is only read.
set -euo pipefail
cd "$(dirname "$0")"
HERE="$PWD"
# The save-garage engine source. In the public repo this tree lives at <repo>/desktop/windows, so the engine source is
# the repo root, $HERE/../.. . In the owner's out-of-repo layout it is a sibling save-garage/ folder next to desktop/.
# Prefer whichever actually holds engine/app.py, so both layouts keep working.
if [ -f "$HERE/../../engine/app.py" ]; then
  SG="$(realpath -m "$HERE/../..")"
else
  SG="$(realpath -m "$HERE/../../save-garage")"
fi
MODE=zip SRC="" ZIP="" PATCH="" CACHE="" OUT=build INSTALLER=1
while [ $# -gt 0 ]; do
  case "$1" in
    --zip) ZIP="$2"; MODE=zip; shift 2;;
    --source) SRC="$2"; MODE=source; shift 2;;
    --patch) PATCH="$2"; shift 2;;
    --cache) CACHE="$2"; shift 2;;
    --out) OUT="$2"; shift 2;;
    --shell-only) MODE=shell; shift;;
    --no-installer) INSTALLER=0; shift;;
    -h|--help) sed -n '2,19p' "$0"; exit 0;;
    *) echo "unknown option $1"; exit 1;;
  esac
done
export DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1 DOTNET_SKIP_FIRST_TIME_EXPERIENCE=1
export DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE=1 DOTNET_GENERATE_ASPNET_CERTIFICATE=false
export NUGET_PACKAGES="$HERE/.nuget/packages"

# the icon is save-garage's own (assets/icon.ico: 16 to 256 px; icon-256.png for the start-up screen)
if [ -f "$SG/assets/icon.ico" ]; then
  cp "$SG/assets/icon.ico" src/SaveGarage.Desktop/Assets/app.ico
  cp "$SG/assets/icon-256.png" src/SaveGarage.Desktop/Assets/icon-256.png
fi

echo "== the program (dotnet publish win-x64, self-contained, single file)"
rm -rf build/shell
nice -n 10 dotnet publish src/SaveGarage.Desktop -c Release -o build/shell --nologo -v quiet -p:ContinuousIntegrationBuild=true
python3 tools/peinfo.py "build/shell/Save Garage.exe" | head -3
[ "$MODE" = shell ] && exit 0

echo "== the app folder"
if [ "$MODE" = source ]; then
  ARGS=(--source "$SRC")
  [ -n "$PATCH" ] && ARGS+=(--patch "$PATCH")
  [ -n "$CACHE" ] && ARGS+=(--cache "$CACHE")
else
  [ -n "$ZIP" ] || ZIP=$(ls -t "$SG"/build_out/release/SaveGarage-*-windows-x64.zip 2>/dev/null | head -1)
  [ -n "$ZIP" ] || { echo "no Windows release zip found: build one with save-garage/scripts/package_release.sh, or use --source"; exit 1; }
  ARGS=(--zip "$ZIP")
fi
mkdir -p "$OUT"
python3 tools/assemble.py --shell build/shell --out "$OUT/Save Garage" "${ARGS[@]}"
# Official builds carry the key-relay token (savegarage.dev failover), like scripts/package_release.sh does for the
# web zip (GitHub issue #60: the installer was missing it). A --zip build inherits it from the zip; a --source build
# has none in the source tree, so copy it from the build host here. No token file -> none shipped, relayworker stays off.
if [ ! -f "$OUT/Save Garage/app/relay.token" ] && [ -f "$HOME/.config/savegarage-relay/token.hex" ]; then
  cp "$HOME/.config/savegarage-relay/token.hex" "$OUT/Save Garage/app/relay.token"
  echo "== added relay.token to the app (savegarage.dev relay failover)"
fi

VERSION=$(python3 -c "import json, sys; print(json.load(open(sys.argv[1]))['version'])" "$OUT/Save Garage/app/build.json")
OUTZIP="$OUT/SaveGarage-$VERSION-windows-x64-desktop.zip"
python3 - "$OUT" "Save Garage" "$OUTZIP" <<'PY'
import os, sys, zipfile
parent, folder, archive = sys.argv[1:]
with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for root, dirs, files in os.walk(os.path.join(parent, folder)):
        dirs.sort()
        for name in sorted(files):
            path = os.path.join(root, name)
            z.write(path, os.path.relpath(path, parent))
PY
ls -la "$OUT/Save Garage" "$OUTZIP"
du -sh "$OUT/Save Garage"

if [ "$INSTALLER" = 1 ]; then
  echo "== the installer"
  ./build_installer.sh "$OUT/Save Garage"
fi
