"""Shared-bank study, Q1: does blending two cached kernels' outputs sound like the device's frame blend?

The device (ref.WaveFilter.frame) blends the two cached Position steps' frames, then builds one kernel from the blend.
A shared bank would build one kernel per step and blend the outputs (= blend the kernels: the convolution is linear).
This compares the two filters' magnitude at the table's harmonics 1..1023, where the frame defines the response.

Run: uv run --with numpy python bank_q1.py [--quick]
"""
from __future__ import annotations

import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

SRC = Path(__file__).resolve().parents[2] / "source"
sys.path.insert(0, str(SRC))
import ref  # noqa: E402
import test_dsp as td  # noqa: E402

M = 2048          # kernel length: bins 1..1023 are harmonics 1..1023 (the same bins at every M, phase 0)
FLOOR = -60.0     # compare only where the device's filter is above this (dB under its loudest)
SETTINGS = {
    "plain":   dict(depth=1.0, res=0.0, invert=False, phase=0),
    "res100":  dict(depth=1.0, res=1.0, invert=False, phase=0),
    "deep":    dict(depth=2.0, res=0.5, invert=False, phase=0),
    "invert":  dict(depth=1.0, res=0.0, invert=True, phase=0),
    "tablePh": dict(depth=1.0, res=0.0, invert=False, phase=1),
}


def tables():
    out = sorted((SRC.parent / "tables").glob("*.wt"))
    out += sorted(td.FILTERS.rglob("*.wt"))
    out += [td.FACTORY / "Analog/Saw Softening.wt", td.FACTORY / "Digital/Standard Four.wt"]
    return [p for p in out if p.exists()]


def response(frame, s):
    g, _ = ref.kernel(frame, M, s["depth"], s["res"], s["invert"], s["phase"])
    return np.fft.rfft(g)[1:ref.NH + 1]


def db(h):
    return 20 * np.log10(np.maximum(np.abs(h), 1e-12))


def one(args):
    path, sname, dens, quick = args
    s = SETTINGS[sname]
    frames = td.read_wt(path)
    step = [td.frame_at(frames, k / (ref.S - 1)) for k in range(ref.S)]
    cache = {}

    def fr(u):                      # the device's frame at step position u (0..127): its blend of two steps
        k = min(int(np.floor(u)), ref.S - 2)
        a = u - k
        return (1 - a) * step[k] + a * step[k + 1]

    def K(j):                       # bank node j sits at step position j / dens
        if j not in cache:
            cache[j] = response(fr(j / dens), s)
        return cache[j]

    errs, fills = [], 0
    for k in range(0, ref.S - 1, 8 if quick else 4):
        j = k * dens
        for a in (0.25, 0.5, 0.75):
            exact = response(fr((j + a) / dens), s)
            bank = (1 - a) * K(j) + a * K(j + 1)
            de, dbk = db(exact), db(bank)
            de, dbk = de - de.max(), dbk - de.max()
            m = de > FLOOR
            errs.append(np.abs(dbk[m] - de[m]))
            fills += int(np.sum((de < FLOOR - 10) & (dbk > de + 10)))
    e = np.concatenate(errs) if errs else np.zeros(1)
    return path.name, sname, dens, float(np.percentile(e, 50)), float(np.percentile(e, 95)), \
        float(np.percentile(e, 99.9)), float(e.max()), fills


def main():
    quick = "--quick" in sys.argv
    jobs = [(p, s, st, quick) for p in tables() for s in SETTINGS for st in (1, 2, 4)]
    with ProcessPoolExecutor() as ex:
        rows = list(ex.map(one, jobs, chunksize=4))
    print(f"{len(tables())} tables; dB error where the device's filter is above {FLOOR:.0f} dB; "
          "density 1 = a node per cached step (128), 2 = 255 nodes, 4 = 509 nodes")
    for st in (1, 2, 4):
        for s in SETTINGS:
            r = [x for x in rows if x[1] == s and x[2] == st]
            p95 = np.array([x[4] for x in r])
            mx = np.array([x[6] for x in r])
            worst = max(r, key=lambda x: x[6])
            print(f"dens {st} {s:8s} median p95 {np.median(p95):5.2f}  worst p95 {p95.max():5.2f}  "
                  f"median max {np.median(mx):5.2f}  worst max {mx.max():6.2f} ({worst[0]})  "
                  f"tables max>3dB {int((mx > 3).sum())}/{len(r)}  notch fills {sum(x[7] for x in r)}")
    out = Path(__file__).with_suffix(".tsv")
    out.write_text("table\tsetting\tdensity\tp50\tp95\tp99.9\tmax\tfills\n" +
                   "".join("\t".join(str(v) for v in x) + "\n" for x in rows))
    print("per table:", out)


if __name__ == "__main__":
    main()
