"""The current units against the units before it (same arithmetic): 8 voices, the Cutoff sweeps of cutoff_rt.py,
output residual and the worst buffer. Old units: paths given on the command line (mono, poly).
Run: uv run --with numpy python spread_check.py OLD_MONO.nitro OLD_POLY.nitro"""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import polyc, poly_test as pt
SR = 48000.0; V = 8
new = polyc.build(V)
old = polyc.build(V, {"mono": sys.argv[1], "poly": sys.argv[2]}, tag="old")
n = int(SR * 8)
fr = pt.td.read_wt(pt.TABLES["Fat Q Lowpass"])
x = np.stack([pt.noise(n, seed=v + 1) for v in range(V)])
t = np.arange(n) / SR
units = sys.argv[3].split(",") if len(sys.argv) > 3 else ["mono", "poly"]
for kind, fq, pos in (("Cutoff sweep 0.25 Hz", 0.5 + 0.48 * np.sin(2 * np.pi * 0.25 * t), np.full(n, 40 / 127)),
                      ("Cutoff + Position LFO", 0.3 + 0.28 * np.sin(2 * np.pi * 0.5 * t), 0.5 + 0.45 * np.sin(2 * np.pi * 0.7 * t))):
    p = np.zeros((V, n, 10), np.float32)
    for v in range(V):
        p[v, :, 0] = pos; p[v, :, 1] = fq; p[v, :, 2] = 1; p[v, :, 4] = 1; p[v, :, 7] = 1
    for unit in units:
        q = p.copy(); q[..., 9] = 0 if unit == "mono" else 1
        res = {}
        for name, lib in (("before", old), ("now", new)):
            y, b = polyc.run(lib, unit, x, q, fr, warm=int(SR * 12))
            row = []
            for buf in (64, 128, 512):
                k = buf // polyc.TB
                s = b[: len(b) // k * k].reshape(-1, k).sum(1) * 1e3
                row.append(f"{buf}: {100 * s.max() / (buf / SR * 1e3):4.0f}%")
            res[name] = y
            print(f"  {kind:22s} {unit} {name:7s} worst buffer, % of deadline  " + "  ".join(row) + f"  mean {100 * b.mean() / (polyc.TB / SR):.0f}%")
        print(f"    residual now vs before: {max(pt.rel_db(res['now'][v], res['before'][v]) for v in range(V)):.1f} dB")
        w = int(SR / 4)     # spectra per 0.25 s window: the largest p95 difference over windows and voices
        sp = max(pt.spec_db(res['now'][v, i:i + w], res['before'][v, i:i + w])[0]
                 for v in range(V) for i in range(0, n - w, w))
        print(f"    spectrum per 0.25 s, worst p95 |dB| over windows and voices: {sp:.2f} dB")
