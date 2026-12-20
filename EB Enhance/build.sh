#!/bin/sh
# Builds EB Enhance (macOS, Bitwig 6.1.10) into build/EB Enhance.bwdevice.
#
# The build tools are in a checkout of polarity/bitwig-devices-blueprint ($BLUEPRINT). The device also uses the EB unit
# framework (devices/eb-unit, eb-gain, common), which patchbay-mods' channel-strip/build-devices.sh puts into that
# checkout. This script copies source/ into the checkout as devices/enhance (not "eb-*", so the channel strip's
# build doesn't see it), regenerates the Nitro code from modes.py and builds there. Edit the sources here, not in the checkout.
#
# Usage: sh build.sh [--install]
#   --install  also copies the device into Patchbay Launcher's device folder for testing (restart Bitwig to load it).
#              The Launcher's next sync of redtile21/Patchbay-devices may remove it again.
# A release copies build/EB Enhance.bwdevice into ../Bitwig-6.1.10/ (that's what the Launcher offers).
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
BP=${BLUEPRINT:-$HOME/dev/bitwig-devices-blueprint}
BITWIG=6.1.10
NAME="EB Enhance"
INPUTS="$BP/local/host-tools/macos-arm64-bitwig-$BITWIG/compiler-inputs.json"
PY="$BP/.venv/bin/python"
LAUNCHER="$HOME/Library/Application Support/PatchbayLauncher/devices/redtile21_Patchbay-devices/Bitwig-$BITWIG"

[ -x "$PY" ] || { echo "BUILD_FAILED: no blueprint checkout with a .venv at $BP (set BLUEPRINT)"; exit 1; }
[ -f "$INPUTS" ] || { echo "BUILD_FAILED: no compiler inputs for Bitwig $BITWIG at $INPUTS"; exit 1; }
for d in eb-unit eb-gain common; do
  [ -d "$BP/devices/$d" ] || { echo "BUILD_FAILED: $BP/devices/$d is missing (run patchbay-mods' channel-strip/build-devices.sh once)"; exit 1; }
done

python3 "$HERE/source/gen.py"
python3 "$HERE/source/make_project.py"
STAGE="$BP/devices/enhance"
rm -rf "$STAGE"
mkdir -p "$STAGE"
(cd "$HERE/source" && find . -type f ! -name '*.pyc' ! -path '*/__pycache__/*' -exec cp {} "$STAGE/" \;)
mkdir -p "$HERE/build"
OUT="$HERE/build/$NAME.bwdevice"
(cd "$BP" && "$PY" devices/enhance/build.py --compiler-inputs "$INPUTS" \
  --project-file "$STAGE/bitwig-project.macos-$BITWIG.json" --out "$OUT") > "$HERE/build/build.log" 2>&1 \
  || { tail -20 "$HERE/build/build.log"; echo "BUILD_FAILED: $NAME"; exit 1; }
echo "built $OUT"

if [ "${1:-}" = "--install" ]; then
  [ -d "$LAUNCHER" ] || { echo "INSTALL_FAILED: no Launcher device folder at $LAUNCHER"; exit 1; }
  cp "$OUT" "$HERE/build/$NAME.help.properties" "$LAUNCHER/"   # the help is read by the Framework Device Help mod
  echo "installed in $LAUNCHER (restart Bitwig)"
fi
echo BUILD_OK
