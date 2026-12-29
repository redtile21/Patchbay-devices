#!/bin/sh
# Translate the device's Nitro units to C and build the test library: design/nitro_c/build/libwf.dylib
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
SRC="$HERE/../../source"
COMMON="$HERE/../../../common"
B="$HERE/build"
mkdir -p "$B"
python3 "$COMMON/nitro2c.py" "$SRC/wavefilter.nitro" W "$B/w.c"
NITRO_C_EXPORT=0 python3 "$COMMON/nitro2c.py" "$SRC/scan.nitro" S "$B/s.c"
# the scan starts afresh and moves on k samples (it has no reset; the tests choose where it is when a table loads)
echo 'void scanstart(int k) { magic = 0; for (int i = 0; i < k; i++) S_process(); }' >> "$B/s.c"
NITRO_C_EXPORT=0 python3 "$COMMON/nitro2c.py" "$SRC/mix.nitro" M "$B/m.c"
clang -O2 -shared -fPIC -Wno-unused-variable -o "$B/libwf.dylib" "$B/w.c" "$B/s.c" "$B/m.c" "$HERE/harness.c"
echo "$B/libwf.dylib"
