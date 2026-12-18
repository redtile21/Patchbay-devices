"""Engine handover in the module's wiring (Mono into Poly's alt), one voice, Position held on a node (where Mono and
Poly sound the same) and between nodes on a smooth table: Mono, switch to Poly at 1 s, back to Mono at 3 s. Against
Mono alone: the output must not drop out or click at either switch.

Run: uv run --with numpy python handover.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import polyc  # noqa: E402
import poly_test as pt  # noqa: E402

SR = 48000
lib = polyc.build(1)
n = 5 * SR
x = pt.tones(n)[None]
for name, pos in (("Fat Q Lowpass", 40 / 127), ("Flanger Sweep", 40 / 127), ("Fat Q Lowpass", 40.5 / 127)):
    fr = pt.td.read_wt(pt.TABLES[name])
    prm = np.tile(np.array([pos, 1 / 3, 1, 0, 1, 0, 0, 1, 0, 0], np.float32), (1, n, 1))
    ref, _ = polyc.run(lib, "mono", x, prm, fr, warm=12 * SR)
    sw = prm.copy()
    sw[0, SR:3 * SR, 9] = 1
    y, _ = polyc.run(lib, "both", x, sw, fr, warm=0)
    w = 480
    lv = [10 * np.log10(np.mean(y[0, i:i + w, 0] ** 2) / np.mean(ref[0, i:i + w, 0] ** 2)) for i in range(SR // 2, n - w, w)]
    res = [pt.rel_db(y[0, i:i + w], ref[0, i:i + w]) for i in range(SR // 2, n - w, w)]
    ca, cb = pt.hf_db(ref[0, SR // 2:], ref[0, SR // 2:]), pt.hf_db(y[0, SR // 2:], ref[0, SR // 2:])
    print(f"{name:14s} pos {pos * 127:5.1f}: level vs Mono alone min {min(lv):+.1f} dB max {max(lv):+.1f} dB; "
          f"worst 10 ms residual {max(res):.1f} dB; >6 kHz worst window Mono {ca:.1f}, switching {cb:.1f}")
