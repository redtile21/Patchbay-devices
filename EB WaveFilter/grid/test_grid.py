"""Checks the Grid converters (ref_grid.py, the model of down.nitro / up.nitro) at 48 kHz.

    python test_grid.py      (the blueprint's .venv has numpy)   -> TEST_GRID_OK

Measured 2026-12-16: passband 0.00 dB to 23 kHz both ways; down's aliases from 24.5-90 kHz at or below -99 dB; up's
images at or below -95 dB; the round trip (up then down) is allpass, ~6.3 samples late at 1 kHz.
"""
from __future__ import annotations

import sys

import numpy as np

import ref_grid as r

FS = 48000.0
GRID = 4 * FS
N, SKIP = 24000, 3000


def db(x):
    return 20 * np.log10(max(x, 1e-12))


def folded(f):
    return abs(((f + FS / 2) % FS) - FS / 2)


def main() -> int:
    failures = []

    def check(ok, text):
        print(("ok    " if ok else "FAIL  ") + text)
        if not ok:
            failures.append(text)

    t4 = np.arange(4 * N) / GRID
    for f in (100, 1000, 10000, 20000, 23000):
        lv = db(r.tone_level(r.down(np.sin(2 * np.pi * f * t4)), f, FS, SKIP))
        check(abs(lv) < 0.01, f"down passes {f} Hz at {lv:+.3f} dB")
    for f in (24500, 26000, 30000, 40000, 60000, 90000):
        lv = db(r.tone_level(r.down(np.sin(2 * np.pi * f * t4)), folded(f), FS, SKIP))
        check(lv < -95, f"down rejects {f} Hz (alias at {folded(f):.0f} Hz): {lv:.1f} dB")

    t1 = np.arange(N) / FS
    for f in (100, 1000, 10000, 20000, 23000):
        y = r.up(np.sin(2 * np.pi * f * t1))
        lv = db(r.tone_level(y, f, GRID, 4 * SKIP))
        images = [k * FS + s * f for k in (1, 2, 3) for s in (-1, 1) if 0 < k * FS + s * f < GRID / 2]
        worst = max(db(r.tone_level(y, fi, GRID, 4 * SKIP)) for fi in images)
        check(abs(lv) < 0.01 and worst < -90, f"up passes {f} Hz at {lv:+.3f} dB, worst image {worst:.1f} dB")

    x = np.sin(2 * np.pi * 1000 * t1)
    y = r.down(r.up(x))
    lv = db(r.tone_level(y, 1000, FS, SKIP))
    phase = r.tone_phase(y, 1000, FS, SKIP) - r.tone_phase(x, 1000, FS, SKIP)
    delay = ((-phase) % (2 * np.pi)) / (2 * np.pi * 1000) * FS
    check(abs(lv) < 0.01 and 5 < delay < 8, f"round trip at 1 kHz: {lv:+.3f} dB, {delay:.2f} samples late")

    bad = r.down(np.array([np.nan, np.inf, -np.inf, 1e9] * 8))
    check(bool(np.all(np.isfinite(bad))), "down turns NaN and infinity into finite samples")

    print("TEST_GRID_FAILED" if failures else "TEST_GRID_OK")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
