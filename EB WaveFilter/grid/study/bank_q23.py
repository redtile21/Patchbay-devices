"""Shared-bank study, Q2 and Q3, on the device's own Nitro translated to C (design/nitro_c, state exported).

Q2: how long one kernel build takes (job states running, at the device's 1024 work units a sample), per kernel length M,
    and how that scales to filling a bank.
Q3: what a voice costs: steady (no rebuild) time per sample at each M, against the device with Position moving.
Times are this Mac's clang -O2 C, not Nitro: use them as ratios.

Run: uv run --with numpy python bank_q23.py
"""
from __future__ import annotations

import ctypes
import math
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
LIB = ctypes.CDLL(str(HERE / "build" / "libwf.dylib"))
F32P = ctypes.POINTER(ctypes.c_float)
SR = 48000.0
JST = ctypes.c_int.in_dll(LIB, "jst")
ENG = ctypes.c_int.in_dll(LIB, "eng")
EM = (ctypes.c_int * 2).in_dll(LIB, "em")
import sys
sys.path.insert(0, str(HERE.parents[1] / "source"))
import test_dsp as td  # noqa: E402

FRAMES = np.ascontiguousarray(td.read_wt(HERE.parents[1] / "tables" / "Flanger Sweep.wt"), dtype=np.float32)


def p32(a):
    return a.ctypes.data_as(F32P)


def knob_for_cutoff(hz):          # harness: Cutoff (harmonic 20) = 20 Hz * 1000^knob
    return math.log(hz / 20.0) / math.log(1000.0)


def call(x, params, fresh=False, warm=0):
    n = len(x)
    ol, orr = np.zeros(n, np.float32), np.zeros(n, np.float32)
    xl, xr = np.ascontiguousarray(x[:, 0], np.float32), np.ascontiguousarray(x[:, 1], np.float32)
    pa = np.ascontiguousarray(params, np.float32)
    if len(pa) < n:                                   # one row for every sample (warm-up reads row 0)
        pa = np.ascontiguousarray(np.tile(pa[:1], (n, 1)))
    LIB.run(ctypes.c_int(n), p32(xl), p32(xr), p32(pa), p32(FRAMES), ctypes.c_int(len(FRAMES)), ctypes.c_int(0),
            ctypes.c_float(SR), p32(ol), p32(orr), None, ctypes.c_int(warm), ctypes.c_int(1 if fresh else 0))


def prow(pos, cut):
    return [pos, knob_for_cutoff(cut), 1.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0]


rng = np.random.default_rng(1)
NOISE = (rng.standard_normal((SR.__int__() * 4, 2)) * 0.1).astype(np.float32)


def settle(cut, pos=0.4):
    """Fresh device, table scanned, first engine built, idle."""
    call(NOISE[:1], np.array([prow(pos, cut)]), fresh=True, warm=48000 * 4)   # the scan reads 128 x 2064 samples
    for _ in range(200):
        if JST.value == 0:
            break
        call(NOISE[:512], np.tile(prow(pos, cut), (512, 1)))


def build_samples(cut, pos=0.4):
    """Samples the job runs for one rebuild (Position nudged by one step)."""
    settle(cut, pos)
    p = np.array([prow(pos + 1.0 / 127, cut)])
    n = 0
    started = False
    for i in range(200000):
        call(NOISE[i % 48000:i % 48000 + 1], p)
        if JST.value != 0:
            started = True
            n += 1
        elif started:
            break
    return n


def ns_per_sample(cut, moving):
    settle(cut)
    n = 48000 * 2
    t = np.arange(n)
    pos = 0.4 + (0.3 * np.sin(2 * np.pi * 0.5 * t / SR) if moving else 0 * t)
    params = np.array([prow(p, cut) for p in pos], np.float32)
    blocks = []
    for b in range(0, n, 512):
        t0 = time.perf_counter()
        call(NOISE[b:b + 512], params[b:b + 512])
        blocks.append(time.perf_counter() - t0)
    blocks = np.array(blocks) / 512 * 1e9
    return float(np.mean(blocks)), float(np.max(blocks))


def main():
    print("cutoff    M    build samples (ms)   still ns/smp mean/peak-block   moving ns/smp mean/peak-block")
    for cut in (20.0, 40.0, 200.0, 1000.0, 5000.0, 20000.0):
        bs = build_samples(cut)
        m = EM[ENG.value] if ENG.value >= 0 else -1
        s = ns_per_sample(cut, False)
        mv = ns_per_sample(cut, True)
        print(f"{cut:7.0f} {m:6d}   {bs:7d} ({bs / SR * 1e3:6.1f})        {s[0]:7.0f} / {s[1]:7.0f}            "
              f"{mv[0]:7.0f} / {mv[1]:7.0f}")


if __name__ == "__main__":
    main()
