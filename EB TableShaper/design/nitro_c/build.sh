#!/bin/sh
# Translate EB TableShaper's Nitro units to C (common/nitro2c.py) and build the test library:
# design/nitro_c/build/libts.dylib. Runs gen.py first, as build.sh does.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
SRC="$HERE/../../source"
COMMON="$HERE/../../../common"
B="$HERE/build"
mkdir -p "$B"
python3 "$SRC/gen.py"
python3 "$COMMON/check_calls.py" "$SRC/tableshaper.nitro" "$SRC/scan.nitro" "$SRC/mix.nitro" "$SRC"/tile?.nitro
python3 "$COMMON/check_locals.py" "$SRC/tableshaper.nitro" "$SRC/scan.nitro" "$SRC/mix.nitro" "$SRC"/tile?.nitro
for t in 0 1 2 3 4 5 6 7; do python3 "$COMMON/nitro2c.py" "$SRC/tile$t.nitro" X$t "$B/x$t.c"; done
python3 "$COMMON/nitro2c.py" "$SRC/tableshaper.nitro" T "$B/t.c"
python3 "$COMMON/nitro2c.py" "$SRC/scan.nitro" S "$B/s.c"
# the scan starts afresh and moves on k samples (it has no reset; the tests choose where it is when a table loads)
echo 'void scanstart(int k) { magic = 0; for (int i = 0; i < k; i++) S_process(); }' >> "$B/s.c"
python3 "$COMMON/nitro2c.py" "$SRC/mix.nitro" M "$B/m.c"
clang -O2 -shared -fPIC ${SANITIZE:-} -Wno-unused-variable -o "$B/libts.dylib" "$B/t.c" "$B/s.c" "$B/m.c" "$B"/x?.c "$HERE/harness.c"
echo "$B/libts.dylib"
