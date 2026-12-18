#!/bin/sh
# Builds EB TableShaper's Grid module (macOS, Bitwig 6.1.10) into grid/build/, as EB WaveFilter's grid/build.sh does:
# the files here, the device's own Nitro (../source: scan, tableshaper, mix; spec.py; the default table), unchanged,
# and EB WaveFilter Grid's converters (down.nitro, up.nitro, generated there by gen_grid.py) and backdrop are staged
# into the blueprint checkout (devices/tableshaper-grid) and built there.
#
# Usage: sh build.sh [--install]
#   --install   also copies it, its resources/ help sidecar and EB TableShaper Grid.help.properties (for the
#               Framework Device Help mod) into ~/dev/_scratch/eb-test-devices (a folder in Patchbay's Device Folders)
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
SOURCE="$HERE/../source"
WGRID="$HERE/../../EB WaveFilter/grid"
BP=${BLUEPRINT:-$HOME/dev/bitwig-devices-blueprint}
BITWIG=6.1.10
INPUTS="$BP/local/host-tools/macos-arm64-bitwig-$BITWIG/compiler-inputs.json"
PY="$BP/.venv/bin/python"
TESTDIR="$HOME/dev/_scratch/eb-test-devices"
INSTALL=
for a in "$@"; do
  case "$a" in
    module) ;;
    --install) INSTALL=1 ;;
    *) echo "usage: sh build.sh [--install]"; exit 2 ;;
  esac
done

[ -x "$PY" ] || { echo "BUILD_FAILED: no blueprint checkout with a .venv at $BP (set BLUEPRINT)"; exit 1; }
[ -f "$INPUTS" ] || { echo "BUILD_FAILED: no compiler inputs for Bitwig $BITWIG at $INPUTS"; exit 1; }
[ -d "$BP/devices/eb-unit" ] || { echo "BUILD_FAILED: $BP/devices/eb-unit is missing (run patchbay-mods' channel-strip/build-devices.sh once)"; exit 1; }

(cd "$WGRID" && "$PY" gen_grid.py >/dev/null && "$PY" test_grid.py >/dev/null) \
  || { echo "BUILD_FAILED: EB WaveFilter Grid's converters (gen_grid.py / test_grid.py)"; exit 1; }
(cd "$HERE" && "$PY" help_grid.py)
STAGE="$BP/devices/tableshaper-grid"
rm -rf "$STAGE"
mkdir -p "$STAGE"
cp "$HERE/build.py" "$HERE/module_document.py" "$HERE/bitwig-project.json" "$HERE/ctl.nitro" "$HERE/help.properties" \
   "$STAGE/"
cp "$WGRID/down.nitro" "$WGRID/up.nitro" "$WGRID/backdrop.sksl" "$STAGE/"            # shared with EB WaveFilter Grid
cp "$SOURCE/scan.nitro" "$SOURCE/tableshaper.nitro" "$SOURCE/mix.nitro" "$SOURCE/spec.py" \
   "$SOURCE/table_reference.json" "$STAGE/"                                  # the device's, unchanged
OUT="$HERE/build"
mkdir -p "$OUT"
(cd "$BP" && "$PY" devices/tableshaper-grid/build.py --compiler-inputs "$INPUTS" --json "$OUT/module.json") \
  > "$OUT/build.log" 2>&1 || { tail -30 "$OUT/build.log"; echo "BUILD_FAILED: EB TableShaper Grid"; exit 1; }
cat "$OUT/build.log"
FILE=$(sed -n 's/^[0-9a-f]*  //p' "$OUT/build.log" | tail -1)
STEM=$(basename "$FILE" .bwmodule)
SIDECAR="$(dirname "$FILE")/resources/$STEM/resources.properties"
cp "$FILE" "$OUT/"
mkdir -p "$OUT/resources/$STEM" && cp "$SIDECAR" "$OUT/resources/$STEM/"

if [ -n "$INSTALL" ]; then
  mkdir -p "$TESTDIR/resources/$STEM"
  cp "$FILE" "$TESTDIR/"
  cp "$SIDECAR" "$TESTDIR/resources/$STEM/"
  # Patchbay's registrar copies the module into Bitwig's modules/ registry, where resources/ isn't seen; the
  # Framework Device Help mod serves *.help.properties from the device folders (EB WaveFilter Grid, live test 5)
  cp "$HERE/help.properties" "$TESTDIR/$STEM.help.properties"
  echo "installed in $TESTDIR"
fi
echo BUILD_OK
