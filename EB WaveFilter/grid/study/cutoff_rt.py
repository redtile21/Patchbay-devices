"""Live (real-time) cost of Cutoff automation, 8 voices: the worst single audio buffer, not the mean.
Timing in 32-sample blocks, summed into buffers of 64/128/256/512. Bounce = no deadline; live = every buffer must
finish in time. Run: uv run --with numpy python cutoff_rt.py"""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import polyc, poly_test as pt
SR = 48000.0; V = 8
lib = polyc.build(V)
n = int(SR * 8)
fr = pt.td.read_wt(pt.TABLES["Fat Q Lowpass"])
x = np.stack([pt.noise(n, seed=v + 1) for v in range(V)])
t = np.arange(n) / SR
for kind, fq in (("sweep 0.25 Hz full range", 0.5 + 0.48 * np.sin(2 * np.pi * 0.25 * t)),
                 ("sweep 2 Hz full range", 0.5 + 0.48 * np.sin(2 * np.pi * 2 * t)),
                 ("held", np.full(n, 0.5))):
    p = np.zeros((V, n, 10), np.float32)
    for v in range(V):
        p[v, :, 0] = 40 / 127; p[v, :, 1] = fq; p[v, :, 2] = 1; p[v, :, 4] = 1; p[v, :, 7] = 1
    for unit, mode in (("mono", 0), ("poly", 1)):
        q = p.copy(); q[..., 9] = mode
        _, b = polyc.run(lib, unit, x, q, fr, warm=int(SR * 12))
        out = [f"{kind:25s} {unit}:"]
        for buf in (64, 128, 256, 512):
            k = buf // polyc.TB
            s = b[: len(b) // k * k].reshape(-1, k).sum(1) * 1e3
            out.append(f"buf {buf}: max {s.max():5.2f} ms ({100 * s.max() / (buf / SR * 1e3):4.0f}% of deadline)")
        i = int(np.argmax(b)); out.append(f"worst 32 at {i * polyc.TB / SR:.3f} s")
        print("  ".join(out))
