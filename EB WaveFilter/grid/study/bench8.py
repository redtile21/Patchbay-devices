"""Eight voices of the Grid module's filter as C (polyc.py): Mono (P6, per voice) against Poly (shared bank).
CPU per 512-sample block, all voices (this Mac's clang -O2, not Nitro: compare the two, and the shape over time),
and each Poly voice against Mono where they must agree (Position held on a node).

Run: uv run --with numpy python bench8.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import polyc  # noqa: E402
import poly_test as pt  # noqa: E402

SR = 48000.0
V = 8
DEADLINE = 512 / SR   # (bench8 sums 16 timing blocks of 32)


def scenario(kind, n):
    """params V x n x 10. Cutoff knob per voice: a chord, keytracked (a fifth apart, about 0.06 of the knob)."""
    t = np.arange(n) / SR
    p = np.zeros((V, n, 10), np.float32)
    for v in range(V):
        base = 0.30 + 0.06 * v
        if kind == "position LFO":
            pos = 0.5 + 0.45 * np.sin(2 * np.pi * 0.7 * t + v * 0.8)
            fq = np.full(n, base)
        elif kind == "cutoff LFO":
            pos = np.full(n, (20 + 10 * v) / 127)
            fq = base + 0.15 * np.sin(2 * np.pi * 0.5 * t + v * 0.4)
        elif kind == "both, notes":
            pos = 0.5 + 0.45 * np.sin(2 * np.pi * 2.0 * t + v * 0.8)
            fq = base + 0.15 * np.sin(2 * np.pi * 0.5 * t + v * 0.4)
        else:   # held on nodes
            pos = np.full(n, (20 + 10 * v) / 127)
            fq = np.full(n, base)
        p[v, :, 0] = pos
        p[v, :, 1] = fq
        p[v, :, 2] = 1.0
        p[v, :, 4] = 1.0
        p[v, :, 7] = 1.0
    return p


def main():
    lib = polyc.build(V)
    n = int(SR * 6)
    fr = pt.td.read_wt(pt.TABLES["Flanger Sweep"])
    x = np.stack([pt.noise(n, seed=v + 1) for v in range(V)])
    print(f"{V} voices, Flanger Sweep, 6 s after 12 s warm-up; ms per 512-sample block (deadline {DEADLINE * 1e3:.2f}), "
          "all voices; the first 2 s (bank filling) and the rest")
    for kind in ("held", "position LFO", "cutoff LFO", "both, notes"):
        p = scenario(kind, n)
        res = {}
        for unit in ("mono", "poly"):
            q = p.copy()
            q[..., 9] = 0 if unit == "mono" else 1
            y, blocks = polyc.run(lib, unit, x, q, fr, warm=int(SR * 12))
            ms = blocks * 1e3
            early, late = ms[: int(2 * SR / 512)], ms[int(2 * SR / 512):]
            res[unit] = y
            print(f"  {kind:13s} {unit}: first 2 s mean {early.mean():5.2f} max {early.max():5.2f};  "
                  f"then mean {late.mean():5.2f} p99 {np.percentile(late, 99):5.2f} max {late.max():5.2f}")
        if kind == "held":
            r = [pt.rel_db(res["poly"][v, 24000:], res["mono"][v, 24000:]) for v in range(V)]
            print(f"    held on nodes, Poly vs Mono per voice: worst {max(r):.1f} dB")


if __name__ == "__main__":
    main()
