#!/bin/sh
# Builds EB BlackStrip Lite (macOS, Bitwig 6.1.10) into build/EB BlackStrip Lite.bwdevice.
#
# The build tools are in a checkout of polarity/bitwig-devices-blueprint ($BLUEPRINT). The device also uses the EB unit
# framework (devices/eb-unit, eb-gain, common), which patchbay-mods' channel-strip/build-devices.sh puts into that
# checkout. This script copies source/ into the checkout as devices/blackstrip-lite (not "eb-*", so the channel strip's
# build doesn't see it), regenerates the Nitro code (gen.py) and builds there. Edit the sources here, not in the checkout.
#
# Usage: sh build.sh [--install]
#   --install  also copies the device into ~/dev/_scratch/eb-test-devices, one of Patchbay's Device Folders (restart Bitwig).
# A release copies build/EB BlackStrip Lite.bwdevice into ../Bitwig-6.1.10/ (that's what the Launcher offers).
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
BP=${BLUEPRINT:-$HOME/dev/bitwig-devices-blueprint}
BITWIG=6.1.10
NAME="EB BlackStrip Lite"
INPUTS="$BP/local/host-tools/macos-arm64-bitwig-$BITWIG/compiler-inputs.json"
PY="$BP/.venv/bin/python"
TESTDIR="$HOME/dev/_scratch/eb-test-devices"

[ -x "$PY" ] || { echo "BUILD_FAILED: no blueprint checkout with a .venv at $BP (set BLUEPRINT)"; exit 1; }
[ -f "$INPUTS" ] || { echo "BUILD_FAILED: no compiler inputs for Bitwig $BITWIG at $INPUTS"; exit 1; }
for d in eb-unit eb-gain common; do
  [ -d "$BP/devices/$d" ] || { echo "BUILD_FAILED: $BP/devices/$d is missing (run patchbay-mods' channel-strip/build-devices.sh once)"; exit 1; }
done

python3 "$HERE/source/gen.py"
python3 "$HERE/source/make_project.py"
STAGE="$BP/devices/blackstrip-lite"
rm -rf "$STAGE"
mkdir -p "$STAGE"
(cd "$HERE/source" && find . -type f ! -name '*.pyc' ! -path '*/__pycache__/*' -exec cp {} "$STAGE/" \;)
mkdir -p "$HERE/build"
OUT="$HERE/build/$NAME.bwdevice"
(cd "$BP" && "$PY" devices/blackstrip-lite/build.py --compiler-inputs "$INPUTS" \
  --project-file "$STAGE/bitwig-project.macos-$BITWIG.json" --out "$OUT") > "$HERE/build/build.log" 2>&1 \
  || { tail -20 "$HERE/build/build.log"; echo "BUILD_FAILED: $NAME"; exit 1; }
echo "built $OUT"

if [ "${1:-}" = "--install" ]; then
  [ -d "$TESTDIR" ] || { echo "INSTALL_FAILED: no test device folder at $TESTDIR"; exit 1; }
  cp "$OUT" "$HERE/build/$NAME.help.properties" "$TESTDIR/"   # the help is read by the Framework Device Help mod
  echo "installed in $TESTDIR (restart Bitwig)"
fi
echo BUILD_OK
