"""Runs the device's own Nitro (translated to C by nitro2c.py, built by build.sh) and checks it.
Run: uv run --with numpy python test_nitro.py [pass|sweep|jump|ref|steps|finite|autogain|loadclick|loadlevel|all]"""
from __future__ import annotations

import ctypes
import math
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "source"))
import ref  # noqa: E402
import test_dsp as td  # noqa: E402

SR = 48000.0
D = 308
LIB = ctypes.CDLL(str(HERE / "build" / "libwf.dylib"))
F32P = ctypes.POINTER(ctypes.c_float)


def p32(a):
    return a.ctypes.data_as(F32P)


def device(frames, x, params, warm=12000, lat=0, sr=SR, fresh=True):
    """x: n x 2; params: n x 9 array or a dict. Returns (out n x 2, display n x 8)."""
    n = len(x)
    if isinstance(params, dict):
        row = [params["position"], params["freq"], params["depth"], params["res"], params["mix"], params["output"],
               float(params["invert"]), float(params["autogain"]), float(params.get("phase", 0))]
        params = np.tile(np.array(row, dtype=np.float32), (n, 1))
    params = np.ascontiguousarray(params, dtype=np.float32)
    fr = np.ascontiguousarray(frames, dtype=np.float32)
    xl = np.ascontiguousarray(x[:, 0], dtype=np.float32)
    xr = np.ascontiguousarray(x[:, 1], dtype=np.float32)
    ol = np.zeros(n, np.float32)
    orr = np.zeros(n, np.float32)
    disp = np.zeros((n, 8), np.float32)
    LIB.run(ctypes.c_int(n), p32(xl), p32(xr), p32(params), p32(fr), ctypes.c_int(len(fr)), ctypes.c_int(lat),
            ctypes.c_float(sr), p32(ol), p32(orr), p32(disp), ctypes.c_int(warm), ctypes.c_int(1 if fresh else 0))
    return np.stack([ol, orr], 1).astype(float), disp


def noise(n, seed=1, top=16000.0):
    rng = np.random.default_rng(seed)
    x = rng.standard_normal((n, 2)) * 0.1
    X = np.fft.rfft(x, axis=0)
    f = np.fft.rfftfreq(n, 1 / SR)
    X[f > top] = 0
    return np.fft.irfft(X, n, axis=0)


def saw_frames(count=2):
    """Band-limited sawtooth (harmonics 1..1023 at 1/h, sine phase): a flat curve with zero phase, so the filter is a
    pure delay."""
    n = np.arange(2048)
    h = np.arange(1, 1024)[:, None]
    saw = (np.sin(2 * np.pi * h * n / 2048) / h).sum(0) * 0.5
    return np.tile(saw, (count, 1))


def resid_db(y, x, lo=4000):
    e = y[lo:] - x[lo:]
    return 10 * math.log10(np.sum(e ** 2) / np.sum(x[lo:] ** 2) + 1e-30)


def delayed(x, d=D):
    out = np.zeros_like(x)
    out[d:] = x[:-d]
    return out


def test_pass():
    """A sawtooth table is a flat filter at every setting: the output is the input 308 samples late. Both a sawtooth
    with its jump at the start and one with it mid-cycle (as real tables have it), in both Phase modes."""
    x = noise(48000)
    worst = -999
    for label, fr in (("jump at 0  ", saw_frames()), ("jump mid   ", td.saw_mid(2))):
        for ph in (0, 1):
            for F in (1.0, 1.5, 3.0, 10.0, 47.0, 300.0, 1000.0):
                y, _ = device(fr, x, td.params(freq=td.knob(F), phase=ph))
                r = resid_db(y, delayed(x))
                worst = max(worst, r)
                print(f"  pass {label} {'Min  ' if ph == 0 else 'Table'} F {F:7.1f} Hz: residual {r:6.1f} dB")
    assert worst < -60, worst
    print("pass: OK")


def test_sweep():
    """The same, with every knob moving: Frequency sweeping across octaves both ways, Position, Depth, Resonance,
    Invert. Exercises engine switches, kernel rebuilds and crossfades."""
    fr = td.saw_mid(8)
    n = 48000 * 6
    x = noise(n, 2)
    t = np.arange(n) / SR
    pr = np.zeros((n, 9), np.float32)
    pr[:, 0] = 0.5 + 0.5 * np.sin(2 * np.pi * 0.7 * t)
    pr[:, 1] = 0.5 + 0.5 * np.sin(2 * np.pi * 0.25 * t)    # 1 Hz .. 1 kHz and back, slowly
    pr[:, 2] = 1.0 + 0.9 * np.sin(2 * np.pi * 1.3 * t)
    pr[:, 3] = 0.5 + 0.5 * np.sin(2 * np.pi * 0.9 * t)
    pr[:, 4] = 1.0
    pr[:, 6] = (np.sin(2 * np.pi * 0.4 * t) > 0)
    pr[:, 8] = (np.sin(2 * np.pi * 0.3 * t + 1.0) > 0)    # Phase flips too
    t0 = time.time()
    y, _ = device(fr, x, pr)
    el = time.time() - t0
    r = resid_db(y, delayed(x))
    seg = [resid_db(y[i:i + 24000], delayed(x)[i:i + 24000], 0) for i in range(4000, n - 24000, 24000)]
    print(f"  sweep: residual {r:6.1f} dB overall, worst half second {max(seg):6.1f} dB; {el:.1f} s to run {n / SR:.0f} s")
    assert max(seg) < -50, seg
    print("sweep: OK")


def test_ref():
    """Real filter tables at fixed settings against ref.py (after both have settled)."""
    cases = [("Classic", "Fat Q Lowpass", 10.0, 0.0, 0.0, 0), ("Classic", "Fat Q Lowpass", 10.0, 0.0, 0.0, 1),
             ("Classic", "Fat Q Highpass", 300.0, 0.5, 0.0, 0), ("Classic", "Fat Q Highpass", 300.0, 0.5, 0.0, 1),
             ("Combs", None, 30.0, 0.3, 0.5, 0), ("Formants", None, 3.0, 0.6, 0.0, 1),
             ("Classic", "Fat Q Lowpass", 1.2, 0.0, 1.0, 0), ("Classic", "Tilt", 1.0, 0.0, 0.0, 0)]
    n = 30000
    x = noise(n, 3)
    for folder, name, F, pos, res, ph in cases:
        files = sorted((td.FILTERS / folder).glob("*.wt"))
        f = next((p for p in files if name and name in p.stem), files[0])
        fr = td.read_wt(f)
        p = td.params(freq=td.knob(F), position=pos, res=res, phase=ph)
        y, disp = device(fr, x, p, warm=20000)
        t0 = time.time()
        yr, _ = ref.run(fr, x, p, warm=20000)
        r = resid_db(y, yr, 6000)
        lvl = 10 * math.log10(np.mean(yr[6000:] ** 2) / np.mean(x ** 2))
        print(f"  ref {f.stem[:24]:24s} F {F:6.1f} pos {pos:.1f} res {res:.1f} {'Min  ' if ph == 0 else 'Table'}: device vs ref {r:6.1f} dB "
              f"(filter level {lvl:5.1f} dB; ref took {time.time() - t0:.0f} s)")
        assert r < -50, r
    print("ref: OK")


def test_jump():
    """Fast Frequency moves across several octaves at once (a 4096 engine handing over to 1024): each engine's
    convolution history must stay its own. A flat table can't show this (only its newest partition is nonzero), so
    this uses a resonant lowpass on a band-limited sawtooth (harmonics below 8 kHz) and measures what the output has
    above 12 kHz. Rev 5 put the two engines' histories in the same place when their sizes were two octaves apart:
    -41 dB on the triangle and -50 dB on the jumps, with clicks.
    The triangle (6 octaves in 0.125 s) is fast enough that the engine itself puts its resonance's glide above 12 kHz:
    ref.py, which hands over at once, has -57 dB there. So the device must stay within 3 dB of ref.py on it."""
    fr = td.read_wt(td.FILTERS / "Sweeping/Screaming LP.wt")
    n = 48000 * 2
    t = np.arange(n) / SR
    x = np.zeros(n)
    for h in range(1, int(8000 / 110)):
        x += np.sin(2 * np.pi * 110 * h * t) / h
    x = np.stack([x, x], 1) * 0.2

    def hf(y):
        y = y[24000:, 0]
        Y = np.abs(np.fft.rfft(y * np.hanning(len(y)))) ** 2
        f = np.fft.rfftfreq(len(y), 1 / SR)
        return 10 * math.log10(Y[f > 12000].sum() / Y[(f > 20) & (f < 8000)].sum() + 1e-30)

    cases = (("triangle 6 octaves, 0.25 s", 0.2 + 0.6 * np.abs(2 * ((t / 0.25) % 1) - 1), True),
             ("jumps of 6 octaves, 0.5 s", np.where((t / 0.5) % 1 < 0.5, 0.25, 0.75), False))
    base = dict(position=0.5, depth=1.0, res=0.0, mix=1.0, output=0.0, invert=False, autogain=False, phase=0)
    for name, fc, vs_ref in cases:
        pr = np.zeros((n, 9), np.float32)
        pr[:, 0] = 0.5
        pr[:, 1] = fc
        pr[:, 2] = 1.0
        pr[:, 4] = 1.0
        y, _ = device(fr, x, pr)
        got = hf(y)
        if vs_ref:
            yr, _ = ref.run(fr, x, lambda i: dict(base, freq=float(fc[i])), warm=12000)
            want = hf(yr)
            print(f"  jump: {name}: above 12 kHz {got:6.1f} dB (ref.py {want:6.1f} dB)")
            assert got < want + 3, (got, want)
        else:
            print(f"  jump: {name}: above 12 kHz {got:6.1f} dB")
            assert got < -70, got
    print("jump: OK")

def test_steps():
    """Output automated in 512-sample steps of 0.5 dB (-24 -> 0 dB): mix.nitro's smoothing (rev 12) turns each step
    into a glide. Unsmoothed, the level jumped by the whole step in one sample."""
    n = 48 * 512 + 4000
    x = np.full((n, 2), 0.1)
    pr = np.tile(np.array([0.0, 0.5, 1.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0], np.float32), (n, 1))
    pr[:, 5] = np.minimum(-24.0 + 0.5 * (np.arange(n) // 512), 0.0)
    y, _ = device(saw_frames(), x, pr)
    lvl = y[2000:, 0]
    step = lvl.max() * (1 - 10 ** (-0.5 / 20))
    worst = np.abs(np.diff(lvl)).max()
    print(f"  steps: Output in 0.5 dB steps every 512 samples: largest change in one sample {worst / step:.3f} of a step")
    assert worst < 0.05 * step
    print("steps: OK")


def _level(y, a, b):
    return 10 * math.log10(np.mean(y[int(a * SR):int(b * SR)] ** 2) + 1e-30)


def _const(n, **kw):
    p = td.params(**kw)
    return np.tile(np.array([p["position"], p["freq"], p["depth"], p["res"], p["mix"], p["output"], float(p["invert"]),
                             float(p["autogain"]), float(p["phase"])], np.float32), (n, 1))


OUR = HERE.parent.parent / "tables"


def test_finite():
    """One NaN or infinite input sample: silence for that sample, and the device plays on as if nothing happened. 0.9.1's
    Auto Gain followers kept the NaN and stayed at the top of their range: about 20 dB too loud for good."""
    n = 48000 * 3
    s = 0.5 * np.sin(2 * np.pi * 220 * np.arange(n) / SR)
    x = np.stack([s, s], 1)
    pr = _const(n, freq=td.knob(50.0), autogain=True)
    clean, _ = device(saw_frames(), x, pr)
    for bad in (np.nan, np.inf, -np.inf):
        z = x.copy()
        z[24000, 0] = bad
        y, _ = device(saw_frames(), z, pr)
        d = _level(y, 2, 3) - _level(clean, 2, 3)
        print(f"  finite: one {bad} sample: level afterwards {d:+.3f} dB, all finite: {bool(np.isfinite(y).all())}")
        assert np.isfinite(y).all() and abs(d) < 0.05
    print("finite: OK")


def test_autogain():
    """Auto Gain on a lowpass at 200 Hz (about 18 dB of make-up). Its button glides: no jump. And switched on again
    after Cutoff moved while it was off, it has the right level at once (0.9.1: 12 dB off)."""
    fr = td.read_wt(OUR / "LP-BP-HP 12dB.wt")
    n = 48000 * 3
    s = 0.3 * np.sin(2 * np.pi * 1000 * np.arange(n) / SR)
    x = np.stack([s, s], 1)
    pr = _const(n, freq=td.knob(10.0), autogain=True)
    steady, _ = device(fr, x, pr)
    top = np.abs(np.diff(steady[72000:, 0])).max()
    for ph in range(0, 48, 6):
        q = pr.copy()
        q[96000 + ph:, 7] = 0
        y, _ = device(fr, x, q)
        assert np.abs(np.diff(y[95000:, 0])).max() < 1.1 * top, ph
    x = noise(n)
    p = _const(n, freq=td.knob(50.0), autogain=True)
    p[24000:, 7] = 0
    p[24000:, 1] = td.knob(2.0)
    p[96000:, 7] = 1
    y, _ = device(fr, x, p)
    want, _ = device(fr, x, _const(n, freq=td.knob(2.0), autogain=True))
    d = _level(y, 2.04, 2.1) - _level(want, 2.04, 2.1)
    print(f"  autogain: no jump on the button; back on after a Cutoff move: {d:+.2f} dB from the right level")
    assert abs(d) < 0.5
    print("autogain: OK")


SCAN = 128 * 2 * 2064      # one whole walk of scan.nitro, samples


def _music(n):
    """A chord of saws with a little noise."""
    t = np.arange(n) / SR
    s = sum(((f * t) % 1.0) * 2 - 1 for f in (110.0, 164.8, 220.0, 277.2)) * 0.1
    s = s + np.random.default_rng(3).standard_normal(n) * 0.01
    return np.stack([s, np.roll(s, 37)], 1)


def _load(first, second, x, p, start):
    """Table `first` for 1 s (after 12 s of silence that reads it whole), then `second`; the scan `start` samples in."""
    a, b = (td.read_wt(OUR / f"{q}.wt") for q in (first, second))
    k = int(SR)
    LIB.scanstart(ctypes.c_int(start))
    y1, _ = device(a, x[:k], p[:k], warm=12 * k)
    y2, _ = device(b, x[k:], p[k:], warm=0, fresh=False)
    return np.concatenate([y1, y2])[:, 0]


def test_loadclick():
    """A table loaded while music plays, at 8 scan positions: the pass that straddles the change (half old, half new) is
    dropped. Rev 14 built a filter from it: a click of -21 dBFS above 5 kHz, where the tables have -80."""
    x = _music(int(1.7 * SR))
    p = _const(len(x), position=0.35, freq=0.45, autogain=False)
    worst = -999.0
    for s in np.random.default_rng(1).integers(0, SCAN, 8):
        y = _load("Clean to Driven LP", "Formant AEIOU", x, p, int(s))
        Y = np.fft.rfft(y)
        Y[np.fft.rfftfreq(len(y), 1 / SR) < 5000] = 0
        worst = max(worst, np.abs(np.fft.irfft(Y, len(y)))[int(SR):-2000].max())
    worst = 20 * math.log10(worst)
    print(f"  loadclick: Clean to Driven LP -> Formant AEIOU: {worst:.1f} dBFS above 5 kHz at most")
    assert worst < -55
    print("loadclick: OK")


def test_loadlevel():
    """The same with Auto Gain on: the output stays at the input's level (50 ms windows, 0.7 s after the load), with
    Position still and sweeping. Rev 14 kept the old table's gain: up to 21 dB too quiet, 12 dB too loud."""
    x = _music(int(1.8 * SR))
    ones = np.ones(2400) / 2400

    def level(y):
        return np.sqrt(np.convolve(y * y, ones, "same")[::240])[205:345]
    want = level(delayed(x)[:, 0])
    sweep = 0.3 + 0.3 * np.sin(np.pi * np.arange(len(x)) / SR)
    for first, second in (("Clean to Driven LP", "Formant AEIOU"), ("Formant AEIOU", "Flanger Sweep"),
                          ("Neuro Notches", "LP-BP-HP 12dB")):
        for name, pos, lim in (("still", 0.35, 2.0), ("sweeping", sweep, 3.5)):
            p = _const(len(x), position=0.35, freq=0.45, autogain=True)
            p[:, 0] = pos
            e = np.concatenate([20 * np.log10(level(_load(first, second, x, p, int(s))) / want)
                                for s in np.random.default_rng(1).integers(0, SCAN, 6)])
            print(f"  loadlevel: {first} -> {second}, Position {name}: {e.min():+.1f} to {e.max():+.1f} dB of the input's")
            assert e.min() > -lim and e.max() < lim
    print("loadlevel: OK")


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    for name in ("pass", "sweep", "jump", "ref", "steps", "finite", "autogain", "loadclick", "loadlevel"):
        if which in (name, "all"):
            globals()["test_" + name]()
