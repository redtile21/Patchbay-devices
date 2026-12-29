#!/bin/sh
# Builds the EB Sphere drag probe (macOS, Bitwig 6.1.10) into build/EB Sphere Drag Probe.bwdevice. Test device, never
# released: it is not copied into ../../Bitwig-6.1.10/.
#
# Like EB Enhance's build.sh: the sources are copied into the blueprint checkout ($BLUEPRINT) as devices/sphere-drag-probe
# and built there with the EB unit framework (devices/eb-unit, eb-gain, common).
# Usage: sh build.sh [--install]   (--install copies it into ~/dev/_scratch/eb-test-devices, a folder listed in
#   BML's Device Folders for testing; restart Bitwig)
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
BP=${BLUEPRINT:-$HOME/dev/bitwig-devices-blueprint}
BITWIG=6.1.10
NAME="EB Sphere Drag Probe"
INPUTS="$BP/local/host-tools/macos-arm64-bitwig-$BITWIG/compiler-inputs.json"
PY="$BP/.venv/bin/python"
TESTDIR="$HOME/dev/_scratch/eb-test-devices"

[ -x "$PY" ] || { echo "BUILD_FAILED: no blueprint checkout with a .venv at $BP (set BLUEPRINT)"; exit 1; }
[ -f "$INPUTS" ] || { echo "BUILD_FAILED: no compiler inputs for Bitwig $BITWIG at $INPUTS"; exit 1; }
for d in eb-unit eb-gain common; do
  [ -d "$BP/devices/$d" ] || { echo "BUILD_FAILED: $BP/devices/$d is missing (run patchbay-mods' channel-strip/build-devices.sh once)"; exit 1; }
done

python3 "$HERE/make_project.py"
STAGE="$BP/devices/sphere-drag-probe"
rm -rf "$STAGE"
mkdir -p "$STAGE"
(cd "$HERE" && find . -maxdepth 1 -type f ! -name '*.pyc' ! -name 'build.sh' -exec cp {} "$STAGE/" \;)
mkdir -p "$HERE/build"
OUT="$HERE/build/$NAME.bwdevice"
(cd "$BP" && "$PY" devices/sphere-drag-probe/build.py --compiler-inputs "$INPUTS" \
  --project-file "$STAGE/bitwig-project.json" --out "$OUT" --json "$HERE/build/device.json") > "$HERE/build/build.log" 2>&1 \
  || { tail -30 "$HERE/build/build.log"; echo "BUILD_FAILED: $NAME"; exit 1; }
echo "built $OUT"

if [ "${1:-}" = "--install" ]; then
  mkdir -p "$TESTDIR"
  cp "$OUT" "$TESTDIR/"
  echo "installed in $TESTDIR (add it in BML's Device Folders once, then restart Bitwig)"
fi
echo BUILD_OK
