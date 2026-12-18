#!/bin/sh
# Builds the P1 probe modules (build_probe.py) into grid/probe/build/, as EB WaveFilter's build.sh builds the device:
# the sources are staged into the blueprint checkout (devices/eb-grid-probe) and built there.
#
# Usage: sh build_probe.sh [--install]
#   --install  also copies the modules into ~/dev/_scratch/eb-test-devices (a folder in Patchbay's Device Folders)
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
GRID="$HERE/.."
SOURCE="$GRID/../source"
BP=${BLUEPRINT:-$HOME/dev/bitwig-devices-blueprint}
BITWIG=6.1.10
INPUTS="$BP/local/host-tools/macos-arm64-bitwig-$BITWIG/compiler-inputs.json"
PY="$BP/.venv/bin/python"
TESTDIR="$HOME/dev/_scratch/eb-test-devices"

[ -x "$PY" ] || { echo "BUILD_FAILED: no blueprint checkout with a .venv at $BP (set BLUEPRINT)"; exit 1; }
[ -f "$INPUTS" ] || { echo "BUILD_FAILED: no compiler inputs for Bitwig $BITWIG at $INPUTS"; exit 1; }
[ -d "$BP/devices/eb-unit" ] || { echo "BUILD_FAILED: $BP/devices/eb-unit is missing (run patchbay-mods' channel-strip/build-devices.sh once)"; exit 1; }

(cd "$GRID" && "$PY" gen_grid.py "$HERE" >/dev/null)
STAGE="$BP/devices/eb-grid-probe"
rm -rf "$STAGE"
mkdir -p "$STAGE"
cp "$HERE/build_probe.py" "$HERE/backdrop.sksl" "$HERE/bitwig-project.json" "$HERE/probe.nitro" "$HERE/down.nitro" "$HERE/up.nitro" "$STAGE/"
cp "$SOURCE/scan.nitro" "$SOURCE/table_reference.json" "$STAGE/"     # EB WaveFilter's, unchanged
OUT="$HERE/build"
mkdir -p "$OUT"
(cd "$BP" && "$PY" devices/eb-grid-probe/build_probe.py --compiler-inputs "$INPUTS" --out-dir "$OUT") > "$OUT/build.log" 2>&1 \
  || { tail -30 "$OUT/build.log"; echo "BUILD_FAILED: EB Grid Probe"; exit 1; }
cat "$OUT/build.log"

if [ "${1:-}" = "--install" ]; then
  mkdir -p "$TESTDIR"
  cp "$OUT"/*.bwmodule "$TESTDIR/"
  echo "installed in $TESTDIR"
fi
echo BUILD_OK
