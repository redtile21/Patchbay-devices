"""Prototype of the curve-following filter (redesign after the first live test, 2026-12-13).

The table's frames are sawtooths through a filter: the filter curve is |X_h| * h (harmonic h relative to a sawtooth).
Read it at NP points spaced evenly in log2(h) from harmonic 1 to HMAX; harmonic h sits at F * h^S Hz.
A 30-band cascade (1/3 octave, 20 Hz - 20 kHz; shelves at both ends, bells between) follows the curve; band gains come
from the targets at the band centres through the inverse of the bands' interaction matrix (as an accurate graphic EQ).
Run: ~/dev/bitwig-devices-blueprint/.venv/bin/python curve_eq.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "source"))
from test_dsp import FACTORY, USER, read_wt  # noqa: E402

NP = 48
HMAX = 1000.0
NB = 30
FB = 20.0 * 2.0 ** ((np.arange(NB) + 0.5) / 3.0)
SHELF_Q = 0.7071
FLOOR_DB = -48.0


def points(frame):
    """dB of the frame's curve (relative to a sawtooth) at NP points, log-spaced harmonics 1..HMAX."""
    m = np.abs(np.fft.rfft(frame))[: 1025] * np.arange(1025)
    db = 20 * np.log10(np.maximum(m, 1e-9) * (2.0 / len(frame)))
    h = HMAX ** (np.arange(NP) / (NP - 1))
    lo = np.floor(h).astype(int)
    w = np.where(lo == h, 0.0, np.log(h / lo) / np.log((lo + 1) / lo))
    return (1 - w) * db[lo] + w * db[lo + 1]


def targets(pts, F, S, depth=1.0, invert=False):
    """Target dB at the band centres."""
    p = np.log2(np.maximum(FB / F, 1e-9)) / S / (math.log2(HMAX) / (NP - 1))
    p = np.clip(p, 0, NP - 1)
    i0 = np.minimum(np.floor(p).astype(int), NP - 2)
    a = p - i0
    t = (1 - a) * pts[i0] + a * pts[i0 + 1]
    rel = (-pts if invert else pts)
    t = (-t if invert else t) - rel.max()
    return np.maximum(depth * t, FLOOR_DB)


def mag_db(f, fc, gdb, kind, q, sr):
    """dB response of one band (digital SVF = prewarped analog prototype)."""
    W = np.tan(np.pi * np.minimum(f, 0.4999 * sr) / sr) / math.tan(math.pi * fc / sr)
    A = 10 ** (gdb / 40)
    if kind == 0:
        num = (1 - W * W) ** 2 + (W * A / q) ** 2
        den = (1 - W * W) ** 2 + (W / (A * q)) ** 2
        return 10 * np.log10(num / den)
    r = math.sqrt(A) / SHELF_Q
    lo_n = (A - W * W) ** 2 + (W * r) ** 2
    lo_d = (1 - A * W * W) ** 2 + (W * r) ** 2
    if kind == 1:
        return 10 * np.log10(A * A * lo_n / lo_d)
    return 10 * np.log10(A * A * lo_d / lo_n)


KIND = np.array([1] + [0] * (NB - 2) + [2])


def response(f, gains, q, sr):
    return sum(mag_db(f, FB[j], gains[j], KIND[j], q, sr) for j in range(NB))


def inverse(q, gp, sr):
    M = np.array([[mag_db(np.array([FB[i]]), FB[j], gp, KIND[j], q, sr)[0] / gp for j in range(NB)] for i in range(NB)])
    return np.linalg.inv(M)


def curve_at(f, pts, F, S, depth=1.0, invert=False):
    """The ideal (continuous) target at frequencies f."""
    p = np.log2(np.maximum(f / F, 1e-9)) / S / (math.log2(HMAX) / (NP - 1))
    p = np.clip(p, 0, NP - 1)
    i0 = np.minimum(np.floor(p).astype(int), NP - 2)
    a = p - i0
    t = (1 - a) * pts[i0] + a * pts[i0 + 1]
    rel = (-pts if invert else pts)
    t = (-t if invert else t) - rel.max()
    return np.maximum(depth * t, FLOOR_DB)


def main():
    sr = 48000.0
    tables = [USER / n for n in ("Fat Q Lowpass.wt", "Peakdrop.wt", "Tilt.wt")] + \
             sorted((Path.home() / "dev/WT Wavetables/Filters/Classic").glob("*.wt"))[:8] + \
             [FACTORY / "Analog/Saw Softening.wt", FACTORY / "Digital/Standard Four.wt"]
    curves = []
    for t in tables:
        fr = np.asarray(read_wt(t))
        for i in (0, len(fr) // 3, 2 * len(fr) // 3, len(fr) - 1):
            curves.append((t.stem, i, points(fr[i])))
    f = 20 * 1000 ** np.linspace(0, 1, 400)
    band = (f > 25) & (f < 16000)
    for q in (1.4, 2.0, 2.5, 3.0):
        for gp in (6.0, 12.0, 18.0):
            Mi = inverse(q, gp, sr)
            errs, gmax = [], 0
            for _, _, pts in curves:
                for F, S, inv in ((20, 1, False), (60, 1, False), (8, 1.4, False), (20, 1, True)):
                    T = targets(pts, F, S, invert=inv)
                    G = np.clip(Mi @ T, -72, 36)
                    gmax = max(gmax, np.abs(G).max())
                    e = response(f, G, q, sr) - curve_at(f, pts, F, S, invert=inv)
                    errs.append(np.percentile(np.abs(e[band]), 90))
            print(f"Q {q:3.1f} Gp {gp:4.1f}: 90th-pct error median {np.median(errs):4.2f} dB, worst {max(errs):5.2f} dB,"
                  f" largest band gain {gmax:5.1f} dB")


if __name__ == "__main__":
    main()
