"""Runs EB TableShaper's own Nitro (translated to C by nitro2c.py, built by build.sh) against ref.py.
Run: sh build.sh && uv run --with numpy python test_nitro.py [ref|steps|clean|switch|late|swap|jitter|loadclick|stress|scope|mixsteps|rest|finite|autogain|loadlevel|all]"""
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
OUR = Path(__file__).resolve().parents[2] / "tables"     # our own tables (source/tables.py)
FAILS = []
SCAN = 128 * 2 * 2064      # one whole walk of scan.nitro, samples
KEYS = ("position", "drive", "bias", "spread", "tone", "mix", "output", "autogain", "quality")


def p32(a):
    return a.ctypes.data_as(F32P)


def check(name, ok, detail=""):
    print(f"  {'pass' if ok else 'FAIL'}  {name}  {detail}")
    if not ok:
        FAILS.append(name)


def device(frames, x, params, frames2=None, swap=None, warm=12000, lat=0, sr=SR, fresh=True, start=0):
    """x: n x 2; params: dict (constant) or n x 9 array. Returns (out, wet), each n x 2.
    start: how many samples the scan is into its walk (0 to SCAN) when the warm-up begins."""
    n = len(x)
    if fresh:
        LIB.scanstart(ctypes.c_int(start))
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


def t_rates():
    """The Nitro against ref.process at other sample rates, where every time constant (smoothing, DC blocker, Tone, Auto Gain)
    has other coefficients; and the level Auto Gain holds is the same at each."""
    fr = td.fold_table()
    cache = ref.cache_from_frames(fr)
    for sr in (44100.0, 96000.0, 192000.0):
        t = np.arange(int(2.0 * sr)) / sr
        s = sum(np.sin(2 * np.pi * f * t) for f in (110.0, 164.8, 1277.2)) * 0.2
        x = np.stack([s, np.roll(s, 37)], 1)
        worst, at = -999.0, None
        for c in (dict(position=0.4, drive=12.0, quality=0, autogain=False), dict(position=0.7, drive=6.0, tone=6.0, bias=0.3, quality=1, autogain=False),
                  dict(position=0.4, drive=18.0, spread=0.3, tone=-6.0, quality=2, autogain=True)):
            xs = x if c["autogain"] else x[:int(0.4 * sr)]                 # Auto Gain settles over 0.3 s, the rest at once
            wet, want = device(fr, xs, c, sr=sr)[1], model(cache, xs, sr=sr, **c)[1]
            k = int((1.7 if c["autogain"] else 0.2) * sr)
            e = err_db(wet[k:], want[k:])
            if e > worst:
                worst, at = e, c
        lv = td.db(td.rms(wet[k:]) / td.rms(x[k:]))
        check(f"{sr / 1000:g} kHz: 3 settings", worst < -70, f"worst {worst:.1f} dB vs ref.py at {at}")
        check(f"{sr / 1000:g} kHz: Auto Gain holds the level", abs(lv) < 1.0, f"{lv:+.2f} dB")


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



def hf_bursts(y, sr=SR):
    """Energy above 10 kHz in 2 ms blocks (a click is short and broadband)."""
    Y = np.fft.rfft(y)
    Y[np.fft.rfftfreq(len(y), 1 / sr) < 10000] = 0
    h = np.fft.irfft(Y, len(y))
    return np.array([np.mean(h[s:s + 96] ** 2) for s in range(0, len(h) - 96, 96)]) + 1e-20


def t_jitter():
    """The LFO late on some passes and not others, at random (Bitwig's may vary): a step re-read a point shifted is
    not swapped in, so a staircase never jumps by a point. Music fading out through Bit Steps (the steep curve whose
    tail popped in the live test, 2026-12-16): no worse than an LFO always a sample late."""
    if not OUR.exists():
        print("  skip  jitter")
        return
    n = int(4 * SR)
    env = np.exp(-np.arange(n) / SR * 3.0)
    x = np.concatenate([music(2.0)] * 2)[:n]
    x = x / np.max(np.abs(x)) * 0.5 * env[:, None]
    for name, pos, q in (("Bit Steps", 0.75, 2), ("Soft to Fold", 0.7, 1)):
        fr = ref.read_wt(OUR / f"{name}.wt")
        want, _, _ = model(ref.cache_from_frames(fr), x, warm=12 * 48000, position=pos, quality=q)
        out, _ = device(fr, x, {"position": pos, "quality": q}, warm=12 * 48000, lat=2)
        late_out, _ = device(fr, x, {"position": pos, "quality": q}, warm=12 * 48000, lat=1)
        e2 = np.max(np.abs(out[:, 0] - want[:, 0]))
        e1 = np.max(np.abs(late_out[:, 0] - want[:, 0]))
        check(f"{name}: LFO late at random", e2 <= 1.25 * e1 + 1e-6,
              f"worst error {td.db(e2):.1f} dB (always late {td.db(e1):.1f} dB)")


def t_loadclick():
    """A table loaded while music plays and Position sweeps (the live test's pops, 2026-12-16): the change is
    crossfaded, every step swapped in whole and the pass that straddles the change dropped, so the high-frequency
    bursts stay within 3 dB of the louder of the two tables' own (the new one within ref.NEAR steps of Position),
    wherever the scan is when the table loads (12 places; rev 2: up to +7.8 dB, over 6 at half of them)."""
    if not OUR.exists():
        print("  skip  load click")
        return
    n = int(3 * SR)
    x = np.concatenate([music(2.0)] * 2)[:n] * 0.5
    p = np.tile(np.array([0.5, 6, 0, 0, 0, 1, 0, 1, 1], np.float32), (n, 1))
    p[:, 0] = 0.3 + 0.3 * np.sin(2 * np.pi * 0.5 * np.arange(n) / SR)
    for first, second in (("Tube Asym", "Sine Fold"), ("Soft to Fold", "Bit Steps"), ("Bit Steps", "Harmonic Morph")):
        a, b = ref.read_wt(OUR / f"{first}.wt"), ref.read_wt(OUR / f"{second}.wt")
        ea = hf_bursts(device(a, x, p, warm=12 * 48000)[0][:, 0])
        # the new table as it is, and 8 steps either side (a near step read where Position was stands in alone for
        # up to 0.1 s while Position moves: ref.NEAR)
        eb = hf_bursts(device(b, x, p, warm=12 * 48000)[0][:, 0])
        for off in (-ref.NEAR / 127, ref.NEAR / 127):
            q = p.copy()
            q[:, 0] = np.clip(q[:, 0] + off, 0, 1)
            eb = np.maximum(eb, hf_bursts(device(b, x, q, warm=12 * 48000)[0][:, 0]))
        k = int(SR) // 96
        own = max(ea[k - 5:k + 50].max(), eb[k - 5:k + 50].max())
        worst = max(10 * np.log10(hf_bursts(device(a, x, p, frames2=b, swap=int(SR), warm=12 * 48000, start=s)[0][:, 0])
                                  [k - 5:k + 50].max() / own) for s in scan_starts(12))
        check(f"{first} -> {second}: load while playing", worst < 3.0, f"burst {worst:+.1f} dB vs the tables' own")


def scan_starts(count):
    return [int(s) for s in np.random.default_rng(1).integers(0, SCAN, count)]


def t_loadlevel():
    """Auto Gain across a table load while music plays, Position still: the output stays at the input's level (50 ms
    windows, over the 0.6 s after the load), wherever the scan is. Rev 2 kept the old table's gain (+9.2 to -11.6 dB),
    and a jump in the curve's DC offset thumped through the DC blocker."""
    n = int(1.7 * SR)
    x = music(2.0)[:n] * 0.5
    ones = np.ones(2400) / 2400

    def level(y):
        return np.sqrt(np.convolve(y * y, ones, "same")[::240])[202:325]
    pairs = (("Tube Asym", "Sine Fold"), ("Sine Fold", "Tube Asym"), ("Bit Steps", "Harmonic Morph"))
    for first, second in pairs:
        a, b = ref.read_wt(OUR / f"{first}.wt"), ref.read_wt(OUR / f"{second}.wt")
        hi, lo = -99.0, 99.0
        for drive in (0.0, 12.0):
            for s in scan_starts(6):
                y, _ = device(a, x, _row(n, position=0.35, drive=drive), frames2=b, swap=int(SR), warm=12 * 48000, start=s)
                e = 20 * np.log10(level(y[:, 0]) / level(x[:, 0]))
                hi, lo = max(hi, e.max()), min(lo, e.min())
        check(f"{first} -> {second}: level after a load", hi < 2.0 and lo > -2.0, f"{lo:+.1f} to {hi:+.1f} dB of the input's")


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
            cols = {"position": td.stepped(0.1, 0.9, n), "drive": td.stepped(-24.0, 24.0, n),
                    "bias": td.stepped(-0.4, 0.4, n), "spread": td.stepped(0.0, 0.3, n), "tone": td.stepped(-6.0, 6.0, n)}
            p = {**ref.DEFAULTS, "quality": q, "autogain": False}
            arr = np.stack([cols[k] if k in cols else np.full(n, float(p[k])) for k in KEYS], 1)
            out, _ = device(fr, x, arr, warm=12 * 48000)     # the whole cache read first (about 11 s)
            want, _, _ = ref.process(ref.cache_from_frames(fr), x, **{**p, **cols})
            worst.append(err_db(out[12000:], want[12000:]))   # after the DC blocker settles (Bias in the warm-up)
        check(f"{nm}: stepped automation, each Quality", max(worst[-3:]) < -80,
              ", ".join(f"{k}x {e:.1f} dB" for k, e in zip(ref.QUALITY, worst[-3:])))


def enc(v):
    """tile.nitro's 8-bit code: (v + 1.1) / 2.2 * 255."""
    return np.floor(np.clip((np.asarray(v, float) + 1.1) * 115.9090909090909, 0, 255) + 0.5)


def scope_decode():
    """The eight tiles' outputs after the last run: curve codes (8 x 17), scope codes (8 x 13), marker codes (8 x 3)."""
    raw = np.zeros(96, np.float32)
    LIB.scope(p32(raw))
    tiles = []
    for t in range(8):
        codes = []
        for v in raw[12 * t:12 * t + 12]:
            f = int(round(float(v) * 2 ** 24))
            codes += [f >> 16, (f >> 8) & 255, f & 255]
        tiles.append(codes)
    a = np.array(tiles, float)
    return a[:, :17], a[:, 17:30], a[:, 30:33]


def scope_want(cache, x, wet, warm, pos, drive, bias, sr=SR):
    """tableshaper.nitro's display and the tiles' blend, step by step (float32 where it compares), on the device's own
    input and output: the curve at Position, the marker, the scope as shown."""
    f = np.float32
    xl = np.concatenate([np.zeros(warm), x[:, 0]]).astype(f)
    xa = np.concatenate([np.zeros(warm), np.max(np.abs(x), 1)]).astype(f)
    so = np.concatenate([np.zeros(warm), wet[:, 0]]).astype(f)
    dpr = f(math.exp(-1.0 / (0.3 * sr)))
    dpk, st, sci, scc, scd, wait, since, arm, per, cpk, dsc = f(0), 0, 0, 0, 4, 0, 0, 0, f(480), f(0), f(1)
    cap = np.zeros(97, f)
    shown = np.zeros(97, f)
    for n in range(len(xl)):
        dpk = max(xa[n], f(dpk * dpr))
        since += 1
        if xl[n] < f(-0.05) * dpk:
            arm = 1
        rise = 0
        if arm and xl[n] >= 0:
            rise, arm = 1, 0
            if 16 <= since <= 4800:
                per = f(per + f(0.5) * (f(since) - per))
            since = 0
        if st == 0:
            wait += 1
            if dpk >= f(0.001) and ((rise and wait > 0.15 * sr) or wait > 0.3 * sr):
                st, sci, scc, cpk = 1, 0, 0, f(0)
                scd = int(np.floor(min(64.0, max(1.0, float(f(2) * per / f(96) + f(0.5))))))
        if st == 1:
            if scc == 0:
                cap[sci] = so[n]
                cpk = max(cpk, abs(so[n]))
                sci += 1
            scc = (scc + 1) % scd
            if sci >= 97:
                st, wait = 0, 0
                if cpk >= f(0.001):
                    st, sci = 2, 0
                    dsc = max(cpk, f(0.7) * dsc)
        elif st == 2:
            shown[sci] = f(shown[sci] + f(0.4) * (f(cap[sci] / dsc) - shown[sci]))
            sci += 1
            if sci >= 97:
                st = 0
    curve = ref.shape(cache, np.full(129, pos), np.linspace(-1, 1, 129))
    reach = float(dpk) * ref.dbgain(drive)
    mx, mlo = np.clip(bias + reach, -1, 1), np.clip(bias - reach, -1, 1)
    my = ref.shape(cache, np.array([pos]), np.array([mx]))[0]
    return (np.array([enc(curve[16 * t:16 * t + 17]) for t in range(8)]),
            np.array([enc(shown[12 * t:12 * t + 13]) for t in range(8)]), enc([mx, my, mlo]))


def t_scope():
    """The display through the eight tile units, as the device wires them, against a step-by-step copy run on the
    device's own input and output: the curve at Position, the level marker (the input's peak times Drive plus Bias,
    on the curve) and the output scope (a capture from a rising zero crossing at most every 0.15 s, blended 40 % into
    what is shown). After silence the scope keeps its last picture."""
    warm = 12 * 48000
    nm, fr = tables()[2]
    cache = ref.cache_from_frames(fr)
    n = int(0.5 * SR)
    tt = np.arange(n) / SR
    sine = np.stack([0.5 * np.sin(2 * np.pi * 220 * tt)] * 2, 1)
    cases = [("sine 220 Hz, Drive 12 dB", sine, 12.0, 0.0), ("music, Drive 6 dB, Bias 0.2", music(0.5), 6.0, 0.2),
             ("music then 2.5 s of silence", np.concatenate([music(0.5), np.zeros((120000, 2))]), 0.0, 0.0)]
    for name, x, drive, bias in cases:
        _, wet = device(fr, x, {**ref.DEFAULTS, "position": 0.6, "drive": drive, "bias": bias}, warm=warm)
        gc, gs, gm = scope_decode()
        wc, ws, wm = scope_want(cache, x, wet, warm, 0.6, drive, bias)
        oc, os_ = np.abs(gc - wc), np.abs(gs - ws)
        om = np.abs(gm - wm[None, :])
        ok = oc.max() <= 1 and np.mean(os_ <= 1) > 0.98 and os_.max() <= 3 and om.max() <= 1
        if name.endswith("silence"):
            ok = ok and np.max(np.abs(gs - enc(0.0))) > 30
        check(f"{nm}: display, {name}", ok, f"curve worst {oc.max():.0f} codes, scope {np.mean(os_ <= 1) * 100:.0f} % "
              f"within a code (worst {os_.max():.0f}), marker {gm[0].astype(int).tolist()} want {wm.astype(int).tolist()}")


def _row(n, **kw):
    p = {**ref.DEFAULTS, **kw}
    return np.tile(np.array([float(p[k]) for k in KEYS], np.float32), (n, 1))


def t_mixsteps():
    """Mix and Output automated in 512-sample steps: smoothed as ref.py. Three 2 ms one-poles (EB WaveFilter's, so an
    LFO on Output still follows to about 40 Hz) leave -61 dB of noise on an Output sweep; 0.1.0, unsmoothed, -47 dB."""
    n = int(2 * SR)
    t = np.arange(n) / SR
    fr = ref.read_wt(OUR / "Soft to Fold.wt")
    s = 0.5 * np.sin(2 * np.pi * 1000 * t)
    x = np.stack([s, s], 1)
    for name, col, a, b, base in (("Output", 6, 0.0, -12.0, {}), ("Mix", 5, 1.0, 0.0, {"position": 0.7, "drive": 6.0})):
        p = _row(n, autogain=False, **base)
        ramp = np.interp(t, [0.5, 1.5], [a, b])
        p[:, col] = ramp[(np.arange(n) // 512) * 512]
        out, _ = device(fr, x, p, warm=12 * 48000)
        kw = {**base, name.lower(): p[:, col].astype(float)}
        if name == "Mix":
            kw["mix"] = ref.mix_go(kw["mix"])
        want, _, _ = ref.process(ref.cache_from_frames(fr), x, autogain=False, **kw)
        e = err_db(out[12000:], want[12000:])
        check(f"{name} in 512-sample steps, vs ref.py", e < -70, f"{e:.1f} dB")
        if name == "Output":
            Z = np.abs(np.fft.rfft(out[24000:72000, 0] * np.hanning(48000))) ** 2
            m = np.ones(len(Z), bool)
            m[:20] = m[940:1061] = False
            r = 10 * math.log10(Z[m].sum() / Z.sum())
            check("Output steps: noise beside a 1 kHz sine", r < -58, f"{r:.1f} dB")


def t_rest():
    """The dry path rests after 2 s at Mix 100 %: Mix leaving it (512 samples late) matches ref.py, which never rests, at
    every Quality; Mix switched on and off 100 % in rhythm isn't late."""
    n = int(1.0 * SR)
    fr = ref.read_wt(OUR / "Soft to Fold.wt")
    x = music(1.0)[:n]
    leaves = np.where(np.arange(n) < n // 2, 1.0, 0.3)
    gated = np.where((np.arange(n) // 4800) % 2 == 0, 0.3, 1.0)
    for q in (0, 1, 2):
        for name, mix, warm, model_mix in (("leaves 100 %", leaves, 12 * 48000, ref.mix_go(leaves)), ("gated", gated, 12 * 48000, gated)):
            p = _row(n, autogain=False, position=0.7, drive=6.0, quality=q)
            p[:, 5] = mix
            out, _ = device(fr, x, p, warm=warm)
            want, _, _ = ref.process(ref.cache_from_frames(fr), x, autogain=False, position=0.7, drive=6.0, quality=q, mix=model_mix)
            e = err_db(out[12000:], want[12000:])
            check(f"{2 << q}x, Mix {name}, vs ref.py", e < -70, f"{e:.1f} dB")


def t_finite():
    """One NaN or infinite input sample becomes silence and leaves nothing behind (0.1.0: an infinite one silenced its
    channel, and the mixer kept it over a reset)."""
    n = int(3 * SR)
    fr = ref.identity_table(2)
    s = 0.5 * np.sin(2 * np.pi * 220 * np.arange(n) / SR)
    x = np.stack([s, s], 1)
    clean, _ = device(fr, x, _row(n))
    for bad in (np.nan, np.inf, -np.inf):
        z = x.copy()
        z[24000, 0] = bad
        y, _ = device(fr, z, _row(n))
        ok = bool(np.isfinite(y).all())
        d = td.db(td.rms(y[-24000:]) / td.rms(clean[-24000:])) if ok else math.nan
        check(f"one {bad} sample", ok and abs(d) < 0.05, f"level afterwards {d:+.3f} dB")


def t_autogain():
    """The Auto Gain button glides (no jump), and music starting after silence starts at the right level (0.1.0: 3.8 dB
    too loud over the first 32 samples)."""
    n = int(2 * SR)
    fr = ref.read_wt(OUR / "Soft to Fold.wt")
    s = 0.5 * np.sin(2 * np.pi * 50 * np.arange(n) / SR)
    x = np.stack([s, s], 1)
    base = dict(position=0.7, drive=-12.0)
    p = _row(n, **base)
    # the louder of the two settings' own steepest step
    steady = max(np.abs(np.diff(device(fr, x, _row(n, autogain=a, **base))[0][72000:, 0])).max() for a in (True, False))
    worst = 0.0
    for ph in range(0, 960, 120):
        q = p.copy()
        q[72000 + ph:, 7] = 0
        worst = max(worst, np.abs(np.diff(device(fr, x, q)[0][71000:, 0])).max())
    check("Auto Gain button: no jump", worst < 1.2 * steady, f"largest step {worst / steady:.2f} of the steady signal's")
    m = music(2.0)
    m[:48000] = 0
    on, off = (device(fr, m, _row(n, autogain=a))[0] for a in (True, False))
    d = td.db(td.rms(on[48008:48040]) / td.rms(off[48008:48040]))
    check("music after silence: first 32 samples", abs(d) < 1.5, f"{d:+.2f} dB")


TESTS = {"ref": t_ref, "rates": t_rates, "steps": t_steps, "clean": t_clean, "switch": t_switch, "late": t_late, "swap": t_swap, "jitter": t_jitter, "loadclick": t_loadclick, "stress": t_stress, "scope": t_scope,
         "mixsteps": t_mixsteps, "rest": t_rest, "finite": t_finite, "autogain": t_autogain, "loadlevel": t_loadlevel}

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
