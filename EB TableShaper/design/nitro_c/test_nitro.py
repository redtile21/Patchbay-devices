"""Runs EB TableShaper's own Nitro (translated to C by nitro2c.py, built by build.sh) against ref.py.
Run: sh build.sh && uv run --with numpy python test_nitro.py [ref|steps|clean|switch|late|swap|stress|all]"""
from __future__ import annotations

import ctypes
import math
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "source"))
sys.path.insert(0, str(HERE))
import ref  # noqa: E402
import test_dsp as td  # noqa: E402

SR = 48000.0
LIB = ctypes.CDLL(str(HERE / "build" / "libts.dylib"))
F32P = ctypes.POINTER(ctypes.c_float)
SHAPERS = td.SHAPERS
FAILS = []
KEYS = ("position", "drive", "bias", "spread", "tone", "mix", "output", "autogain", "quality")


def p32(a):
    return a.ctypes.data_as(F32P)


def check(name, ok, detail=""):
    print(f"  {'pass' if ok else 'FAIL'}  {name}  {detail}")
    if not ok:
        FAILS.append(name)


def device(frames, x, params, frames2=None, swap=None, warm=12000, lat=0, sr=SR, fresh=True):
    """x: n x 2; params: dict (constant) or n x 9 array. Returns (out, wet), each n x 2."""
    n = len(x)
    if isinstance(params, dict):
        p = {**ref.DEFAULTS, **params}
        row = [float(p[k]) for k in KEYS]
        params = np.tile(np.array(row, dtype=np.float32), (n, 1))
    params = np.ascontiguousarray(params, dtype=np.float32)
    fr = np.ascontiguousarray(frames, dtype=np.float32)
    fr2 = np.ascontiguousarray(frames if frames2 is None else frames2, dtype=np.float32)
    xl = np.ascontiguousarray(x[:, 0], dtype=np.float32)
    xr = np.ascontiguousarray(x[:, 1], dtype=np.float32)
    o = [np.zeros(n, np.float32) for _ in range(4)]
    LIB.run(ctypes.c_int(n), p32(xl), p32(xr), p32(params), p32(fr), ctypes.c_int(len(fr)), p32(fr2),
            ctypes.c_int(len(fr2)), ctypes.c_int(n + 1 if swap is None else swap), ctypes.c_int(lat),
            ctypes.c_float(sr), *(p32(a) for a in o), ctypes.c_int(warm), ctypes.c_int(1 if fresh else 0))
    return np.stack(o[:2], 1).astype(float), np.stack(o[2:], 1).astype(float)


def model(cache, x, warm=12000, **params):
    """ref.process with the device's warm-up: the same silence first (Auto Gain and the DC blocker start alike)."""
    xx = np.concatenate([np.zeros((warm, 2)), x])
    out, wet, dry = ref.process(cache, xx, **params)
    return out[warm:], wet[warm:], dry[warm:]


def err_db(a, b):
    return td.db(td.rms(a - b) / max(td.rms(b), 1e-30))


def tables():
    names = ["Distortion/Simple Sym.wt", "Distortion/Saturate Asym.wt", "Folding/Foldback.wt", "Creative/Duck Fat.wt"]
    if SHAPERS.exists():
        return [(nm, ref.read_wt(SHAPERS / nm)) for nm in names]
    return [("sine fold", td.fold_table())]


def music(secs=1.0, seed=3):
    """A chord of saws through a gentle lowpass, with some noise: a busy, loud signal (peak about 0.8)."""
    t = np.arange(int(secs * SR)) / SR
    s = sum(((f * t) % 1.0) * 2 - 1 for f in (110.0, 164.8, 220.0, 277.2)) * 0.18
    s = ref.onepole_lp(s, 0.3) + np.random.default_rng(seed).standard_normal(len(t)) * 0.02
    return np.stack([s, np.roll(s, 37)], 1)


def t_ref():
    """The Nitro's wet output vs ref.process with real tables, settled: every Quality, then Bias, Spread, Tone and
    Auto Gain. Auto Gain cases are compared over the last 0.5 s of 2 s: its 0.3 s followers start from a different
    warm-up in the device (the table is read during the silence) and take about 1.5 s to agree to -90 dB."""
    x = music(2.0)
    cases = [dict(position=0.0, drive=0.0), dict(position=0.4, drive=12.0), dict(position=1.0, drive=24.0)]
    cases = [dict(c, quality=q, autogain=False) for c in cases for q in range(3)]
    cases += [dict(position=0.4, drive=12.0, bias=0.3, quality=1, autogain=False),
              dict(position=0.3, drive=12.0, spread=0.4, quality=1, autogain=False),
              dict(position=0.4, drive=12.0, tone=6.0, quality=2, autogain=False),
              dict(position=0.4, drive=18.0, tone=-6.0, bias=-0.5, spread=-0.3, quality=0, autogain=True)]
    for name, fr in tables():
        cache = ref.cache_from_frames(fr)
        worst, at = 0.0, None
        for c in cases:
            _, wet = device(fr, x, c)
            _, want, _ = model(cache, x, **c)
            k = 72000 if c.get("autogain") else 24000
            e = err_db(wet[k:], want[k:])
            if at is None or e > worst:
                worst, at = e, c
        check(f"{name}: {len(cases)} settings", worst < -70, f"worst {worst:.1f} dB vs ref.py at {at}")


def t_clean():
    """A clean table, Mix 50%, each Quality: the output is the input through the pairs (no comb), vs ref.process."""
    x = music()
    fr = ref.identity_table(2)
    for q in range(3):
        out, _ = device(fr, x, {"mix": 0.5, "quality": q, "autogain": False})
        want, _, _ = ref.process(ref.cache_from_frames(fr), x, mix=0.5, quality=q, autogain=False)
        e = err_db(out[24000:], want[24000:])
        lvl = td.db(td.rms(out[24000:]) / td.rms(x[24000:]))
        check(f"clean {2 << q}x, Mix 50%", e < -70 and abs(lvl) < 0.1, f"vs ref.py {e:.1f} dB, level {lvl:+.3f} dB")


def t_switch():
    """Quality switched while playing (4x, 8x, 2x, 4x) on a fold, Mix 50%: the output must be the crossfade (XF samples)
    of steady runs at the old and the new Quality. What's left is the switch's own transient (the new path starts
    from cleared filters): it must stay far below the signal."""
    import gen
    fr = ref.read_wt(SHAPERS / "Folding/Foldback.wt") if SHAPERS.exists() else td.fold_table()
    x = music(2.0)
    n = len(x)
    base = {"position": 0.4, "drive": 12.0, "mix": 0.5}
    steady = [device(fr, x, dict(base, quality=q))[0] for q in range(3)]
    params = np.tile(np.array([float({**ref.DEFAULTS, **base}[k]) for k in KEYS], np.float32), (n, 1))
    params[:, 8] = 1
    want = steady[1].copy()
    cur = 1
    for at, q in ((24000, 2), (48000, 0), (72000, 1)):
        params[at:, 8] = q
        w = np.minimum(np.arange(n - at) + 1, gen.XF)[:, None] / gen.XF
        want[at:] = steady[cur][at:] + w * (steady[q][at:] - steady[cur][at:])
        cur = q
    out, _ = device(fr, x, params)
    e = float(np.max(np.abs(out - want)))
    check("switching Quality: only the crossfade", e < 0.01, f"largest extra difference {e:.5f} (signal peak "
          f"{np.max(np.abs(want)):.2f})")


def t_late():
    """The LFO a sample late: the curve shifts by one point, nothing else."""
    x = music()
    for name, fr in tables()[:3]:
        _, w0 = device(fr, x, {"position": 0.4, "drive": 12.0}, lat=0)
        _, w1 = device(fr, x, {"position": 0.4, "drive": 12.0}, lat=1)
        e = err_db(w1[24000:], w0[24000:])
        check(f"{name}: LFO late", e < -30, f"vs on time {e:.1f} dB")


def t_swap():
    """A new table at 0.5 s, Position still: within 0.25 s the output is the new table's."""
    if not SHAPERS.exists():
        print("  skip  swap")
        return
    a, b = ref.read_wt(SHAPERS / "Distortion/Simple Sym.wt"), ref.read_wt(SHAPERS / "Folding/Foldback.wt")
    x = music(1.5)
    _, wet = device(a, x, {"position": 0.4, "drive": 12.0, "autogain": False}, frames2=b, swap=24000)
    _, want, _ = ref.process(ref.cache_from_frames(b), x, position=0.4, drive=12.0, quality=1, autogain=False)
    e = err_db(wet[48000:], want[48000:])
    check("swap: new table after 0.5 s", e < -60, f"vs ref.py (new table) {e:.1f} dB")


def t_stress():
    """Every knob moving for 4 s on folds (Quality changing every 0.5 s), a table change half way: finite, under the safety's ceiling. And the time
    the C build takes per second of audio (a hint of the CPU cost, not Bitwig's)."""
    if not SHAPERS.exists():
        print("  skip  stress")
        return
    a, b = ref.read_wt(SHAPERS / "Folding/Prime Fold.wt"), ref.read_wt(SHAPERS / "Noisy/Chaostairs.wt")
    n = int(4 * SR)
    x = music(4.0) * 1.2
    t = np.arange(n) / SR
    params = np.zeros((n, 9), np.float32)
    params[:, 0] = 0.5 + 0.5 * np.sin(2 * math.pi * 0.7 * t)
    params[:, 1] = 18 + 18 * np.sin(2 * math.pi * 1.3 * t)
    params[:, 5] = 0.5 + 0.5 * np.sin(2 * math.pi * 0.4 * t)
    params[:, 2] = 0.6 * np.sin(2 * math.pi * 0.9 * t)
    params[:, 3] = 0.5 * np.sin(2 * math.pi * 0.3 * t)
    params[:, 4] = 6 * np.sin(2 * math.pi * 0.5 * t)
    params[:, 7] = 1.0
    params[:, 8] = (np.arange(n) // 24000) % 3
    t0 = time.time()
    out, wet = device(a, x, params, frames2=b, swap=n // 2)
    dt = time.time() - t0
    check("stress: finite", bool(np.all(np.isfinite(out))))
    check("stress: under the ceiling", float(np.max(np.abs(wet))) <= ref.CEIL + 1e-6, f"peak {np.max(np.abs(wet)):.3f}")
    print(f"        C build: {dt / 4 * 1000:.0f} ms per second of audio")


def t_steps():
    """Automation as Bitwig sends it (512-sample steps) on Position, Drive, Bias, Spread and Tone: the device's smoothing
    is ref.py's. The cache is read in full first (a 12 s silent warm-up), as after a while in Bitwig."""
    n = int(1.5 * SR)
    x = music(1.5)
    worst = []
    for nm, fr in tables()[:3]:
        for q in range(3):
            cols = {"position": td.stepped(0.1, 0.9, n), "drive": td.stepped(0.0, 30.0, n),
                    "bias": td.stepped(-0.4, 0.4, n), "spread": td.stepped(0.0, 0.3, n), "tone": td.stepped(-6.0, 6.0, n)}
            p = {**ref.DEFAULTS, "quality": q, "autogain": False}
            arr = np.stack([cols[k] if k in cols else np.full(n, float(p[k])) for k in KEYS], 1)
            out, _ = device(fr, x, arr, warm=12 * 48000)     # the whole cache read first (about 11 s)
            want, _, _ = ref.process(ref.cache_from_frames(fr), x, **{**p, **cols})
            worst.append(err_db(out[12000:], want[12000:]))   # after the DC blocker settles (Bias in the warm-up)
        check(f"{nm}: stepped automation, each Quality", max(worst[-3:]) < -80,
              ", ".join(f"{k}x {e:.1f} dB" for k, e in zip(ref.QUALITY, worst[-3:])))


TESTS = {"ref": t_ref, "steps": t_steps, "clean": t_clean, "switch": t_switch, "late": t_late, "swap": t_swap, "stress": t_stress}

if __name__ == "__main__":
    which = sys.argv[1:] or ["all"]
    for name, fn in TESTS.items():
        if "all" in which or name in which:
            t = time.time()
            print(f"{name}:")
            fn()
            print(f"        ({time.time() - t:.1f} s)")
    print("FAILED: " + ", ".join(FAILS) if FAILS else "ALL PASS")
    sys.exit(1 if FAILS else 0)
