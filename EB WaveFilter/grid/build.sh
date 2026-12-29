#!/bin/sh
# Builds EB WaveFilter's Grid module (macOS, Bitwig 6.1.10) into grid/build/, as ../build.sh builds the device:
# the files here and the device's own Nitro (../source: scan, wavefilter, mix; spec.py; the default table), unchanged,
# are staged into the blueprint checkout (devices/wavefilter-grid) and built there.
#
# Usage: sh build.sh [module|p2|p3|p4|p5|p6|p7|p8|p9|p10|p11|p12a|p12b|p13|p14] [--install]
#   module (default)  EB WaveFilter Grid.bwmodule;  p2  EB WaveFilter Grid P2.bwmodule (DESIGN.md, probe P2)
#   --install         also copies it into ~/dev/_scratch/eb-test-devices (a folder in Patchbay's Device Folders)
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
SOURCE="$HERE/../source"
BP=${BLUEPRINT:-$HOME/dev/bitwig-devices-blueprint}
BITWIG=6.1.10
INPUTS="$BP/local/host-tools/macos-arm64-bitwig-$BITWIG/compiler-inputs.json"
PY="$BP/.venv/bin/python"
TESTDIR="$HOME/dev/_scratch/eb-test-devices"
VARIANT=module
INSTALL=
for a in "$@"; do
  case "$a" in
    module|p2|p3|p4|p5|p6|p7|p8|p9|p10|p11|p12a|p12b|p13|p14) VARIANT=$a ;;
    --install) INSTALL=1 ;;
    *) echo "usage: sh build.sh [module|p2|p3|p4|p5|p6|p7|p8|p9|p10|p11|p12a|p12b|p13|p14] [--install]"; exit 2 ;;
  esac
done

[ -x "$PY" ] || { echo "BUILD_FAILED: no blueprint checkout with a .venv at $BP (set BLUEPRINT)"; exit 1; }
[ -f "$INPUTS" ] || { echo "BUILD_FAILED: no compiler inputs for Bitwig $BITWIG at $INPUTS"; exit 1; }
[ -d "$BP/devices/eb-unit" ] || { echo "BUILD_FAILED: $BP/devices/eb-unit is missing (run patchbay-mods' channel-strip/build-devices.sh once)"; exit 1; }

(cd "$HERE" && "$PY" gen_grid.py >/dev/null && "$PY" help_grid.py)
case "$VARIANT" in module|p2|p4) VARIANTS= ;; *) VARIANTS=1; "$PY" "$HERE/study/gen_variants.py" >/dev/null ;; esac   # the study's filter units
(cd "$HERE" && "$PY" test_grid.py >/dev/null) || { echo "BUILD_FAILED: test_grid.py"; exit 1; }
STAGE="$BP/devices/wavefilter-grid"
rm -rf "$STAGE"
mkdir -p "$STAGE"
cp "$HERE/build.py" "$HERE/module_document.py" "$HERE/bitwig-project.json" "$HERE/backdrop.sksl" \
   "$HERE/ctl.nitro" "$HERE/down.nitro" "$HERE/up.nitro" "$HERE/help.properties" "$STAGE/"
[ -z "$VARIANTS" ] || cp "$HERE"/study/wavefilter_grid*.nitro "$STAGE/"
cp "$SOURCE/scan.nitro" "$SOURCE/wavefilter.nitro" "$SOURCE/mix.nitro" "$SOURCE/spec.py" \
   "$SOURCE/table_reference.json" "$STAGE/"                                  # the device's, unchanged
OUT="$HERE/build"
mkdir -p "$OUT"
(cd "$BP" && "$PY" devices/wavefilter-grid/build.py --compiler-inputs "$INPUTS" --variant "$VARIANT" \
  --json "$OUT/module-$VARIANT.json") > "$OUT/build.log" 2>&1 \
  || { tail -30 "$OUT/build.log"; echo "BUILD_FAILED: EB WaveFilter Grid ($VARIANT)"; exit 1; }
cat "$OUT/build.log"
FILE=$(sed -n 's/^[0-9a-f]*  //p' "$OUT/build.log" | tail -1)
# the staged build writes into the stage's own build/; keep the result here
cp "$FILE" "$OUT/"
STEM=$(basename "$FILE" .bwmodule)
if [ -f "$(dirname "$FILE")/resources/$STEM/resources.properties" ]; then
  mkdir -p "$OUT/resources/$STEM" && cp "$(dirname "$FILE")/resources/$STEM/resources.properties" "$OUT/resources/$STEM/"
fi

if [ -n "$INSTALL" ]; then
  mkdir -p "$TESTDIR"
  cp "$FILE" "$TESTDIR/"
  STEM=$(basename "$FILE" .bwmodule)
  if [ -f "$(dirname "$FILE")/resources/$STEM/resources.properties" ]; then
    mkdir -p "$TESTDIR/resources/$STEM"
    cp "$(dirname "$FILE")/resources/$STEM/resources.properties" "$TESTDIR/resources/$STEM/"
  fi
  # The Patchbay registrar copies the module into Bitwig's modules/ registry, where the resources/ sidecar beside
  # it isn't seen (F1 showed the raw keys, 2026-12-17). The Framework Device Help mod serves *.help.properties
  # from the device folders, as it does for EB WaveFilter.bwdevice: the same texts under that name.
  cp "$HERE/help.properties" "$TESTDIR/$STEM.help.properties"
  echo "installed in $TESTDIR"
fi
echo BUILD_OK
