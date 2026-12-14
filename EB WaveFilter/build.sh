#!/bin/sh
# Builds EB WaveFilter (macOS, Bitwig 6.1.10) into build/EB WaveFilter.bwdevice.
#
# Like EB Enhance's build.sh: the build tools are in a checkout of polarity/bitwig-devices-blueprint ($BLUEPRINT)
# with the EB unit framework (devices/eb-unit, eb-gain, common). source/ is copied into the checkout as
# devices/wavefilter and built there. Edit the sources here, not in the checkout.
#
# Usage: sh build.sh [--install]
#   --install  also copies the device into ~/dev/_scratch/eb-test-devices, a folder in BML's Device Folders, for
#              testing (restart Bitwig, or insert a fresh copy). A release copies build/EB WaveFilter.bwdevice into
#              ../Bitwig-6.1.10/ instead.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
BP=${BLUEPRINT:-$HOME/dev/bitwig-devices-blueprint}
BITWIG=6.1.10
NAME="EB WaveFilter"
INPUTS="$BP/local/host-tools/macos-arm64-bitwig-$BITWIG/compiler-inputs.json"
PY="$BP/.venv/bin/python"
TESTDIR="$HOME/dev/_scratch/eb-test-devices"

[ -x "$PY" ] || { echo "BUILD_FAILED: no blueprint checkout with a .venv at $BP (set BLUEPRINT)"; exit 1; }
[ -f "$INPUTS" ] || { echo "BUILD_FAILED: no compiler inputs for Bitwig $BITWIG at $INPUTS"; exit 1; }
for d in eb-unit eb-gain common; do
  [ -d "$BP/devices/$d" ] || { echo "BUILD_FAILED: $BP/devices/$d is missing (run patchbay-mods' channel-strip/build-devices.sh once)"; exit 1; }
done

python3 "$HERE/source/make_project.py"
STAGE="$BP/devices/wavefilter"
rm -rf "$STAGE"
mkdir -p "$STAGE"
(cd "$HERE/source" && find . -maxdepth 1 -type f ! -name '*.pyc' -exec cp {} "$STAGE/" \;)
cp "$HERE/tables/LP-BP-HP 12dB.wt" "$STAGE/"    # the default table, embedded in the device (tables.py makes it)
mkdir -p "$HERE/build"
OUT="$HERE/build/$NAME.bwdevice"
(cd "$BP" && "$PY" devices/wavefilter/build.py --compiler-inputs "$INPUTS" \
  --project-file "$STAGE/bitwig-project.json" --out "$OUT" --json "$HERE/build/device.json" --embed-tables) > "$HERE/build/build.log" 2>&1 \
  || { tail -30 "$HERE/build/build.log"; echo "BUILD_FAILED: $NAME"; exit 1; }
echo "built $OUT"

if [ "${1:-}" = "--install" ]; then
  mkdir -p "$TESTDIR"
  cp "$OUT" "$TESTDIR/"
  cp "$HERE/build/$NAME.help.properties" "$TESTDIR/"   # F1 help, read by the Framework Device Help mod
  echo "installed in $TESTDIR (restart Bitwig, or insert a fresh copy)"
fi
echo BUILD_OK
