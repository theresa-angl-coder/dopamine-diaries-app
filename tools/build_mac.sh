#!/bin/bash
# Baut "Dopamine Diaries.app" und „Dopamine Diaries Mac (Apple-Chip).dmg“ (ohne Signatur).
#   tools/build_mac.sh          → Apple-Chip (arm64), build/dist/,       ab macOS 11
#   tools/build_mac.sh intel    → Intel-Macs (x86_64), build/dist-intel/, ab macOS 10.15, „Dopamine Diaries Mac (Intel).dmg“
# Braucht Python >= 3.10 (pyobjc für Fenster und Touch ID). Bau-Umgebungen anlegen mit
#   uv venv --python 3.12 .venv-build && uv pip install --python .venv-build/bin/python -r requirements-build.txt
#   uv venv --python cpython-3.12-macos-x86_64 .venv-build-intel \
#     && uv pip install --python .venv-build-intel/bin/python -r requirements-build.txt
# Die Intel-Version wird auf dem Apple-Chip-Mac über Rosetta gebaut (softwareupdate --install-rosetta).
set -euo pipefail
cd "$(dirname "$0")/.."
NAME="Dopamine Diaries"
if [ "${1:-}" = "intel" ]; then
  export DD_ARCH=x86_64
  PY="${PYTHON:-.venv-build-intel/bin/python}"
  DIST=build/dist-intel; WORK=build/work-intel; DMG="$NAME Mac (Intel).dmg"
else
  export DD_ARCH=arm64
  PY="${PYTHON:-.venv-build/bin/python}"
  DIST=build/dist; WORK=build/work; DMG="$NAME Mac (Apple-Chip).dmg"
fi
PY=(arch "-$DD_ARCH" "$PY")
if [ "$DD_ARCH" = x86_64 ] && [ "$(uname -m)" = arm64 ]; then
  # Unter Rosetta laden Apples Entwicklerwerkzeuge (lipo, otool …) ihre nur-arm64-Bibliothek nicht:
  # PyInstaller ruft sie daher über kleine Umleitungen auf, die sie nativ starten.
  SHIMS=build/arm64-tools; rm -rf "$SHIMS"; mkdir -p "$SHIMS"
  for t in lipo otool install_name_tool codesign xcrun; do
    printf '#!/bin/sh\nexec arch -arm64e /usr/bin/%s "$@"\n' "$t" > "$SHIMS/$t"; chmod +x "$SHIMS/$t"
  done
  export PATH="$PWD/$SHIMS:$PATH"
fi
"${PY[@]}" -c 'import os, platform, sys; m = platform.machine(); a = os.environ["DD_ARCH"]; \
assert sys.version_info >= (3, 10), "Python >= 3.10 nötig"; assert m == a, "Python ist " + m + ", gebraucht " + a'
mkdir -p build

# Icon: static/icon-512.png -> build/icon.icns
ICONSET=build/icon.iconset
rm -rf "$ICONSET"; mkdir -p "$ICONSET"
for s in 16 32 128 256 512; do
  sips -z $s $s static/icon-512.png --out "$ICONSET/icon_${s}x${s}.png" >/dev/null
  d=$((s * 2)); [ $d -le 512 ] && sips -z $d $d static/icon-512.png --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null
done
cp static/icon-512.png "$ICONSET/icon_512x512@2x.png"   # 1024er-Stufe: hochskaliert aus 512 genügt
iconutil -c icns "$ICONSET" -o build/icon.icns

rm -rf "$DIST" "$WORK"
"${PY[@]}" -m PyInstaller --noconfirm --clean --distpath "$DIST" --workpath "$WORK" tools/dopamine_diaries.spec

# DMG mit Verknüpfung zum Programme-Ordner
STAGE="build/dmg-$DD_ARCH"
rm -rf "$STAGE"; mkdir -p "$STAGE"
cp -R "$DIST/$NAME.app" "$STAGE/"
ln -s /Applications "$STAGE/Programme"
rm -f "$DIST/$DMG"
hdiutil create -volname "$NAME" -srcfolder "$STAGE" -ov -format UDZO "$DIST/$DMG" >/dev/null
rm -rf "$STAGE"
echo "Fertig ($DD_ARCH): $DIST/$NAME.app und $DIST/$DMG"
