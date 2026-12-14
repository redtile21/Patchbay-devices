#!/bin/sh
# Translate the device's Nitro units to C and build the test library: design/nitro_c/build/libwf.dylib
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
SRC="$HERE/../../source"
B="$HERE/build"
mkdir -p "$B"
python3 "$HERE/nitro2c.py" "$SRC/wavefilter.nitro" W "$B/w.c"
NITRO_C_EXPORT=0 python3 "$HERE/nitro2c.py" "$SRC/scan.nitro" S "$B/s.c"
NITRO_C_EXPORT=0 python3 "$HERE/nitro2c.py" "$SRC/mix.nitro" M "$B/m.c"
clang -O2 -shared -fPIC -Wno-unused-variable -o "$B/libwf.dylib" "$B/w.c" "$B/s.c" "$B/m.c" "$HERE/harness.c"
echo "$B/libwf.dylib"
