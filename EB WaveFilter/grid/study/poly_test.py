"""Checks of the Poly engine's model (poly_ref.py) against the device's (source/ref.py): the plan's criteria.

Run: uv run --with numpy python poly_test.py [node|between|depth|sweep|notes|all]
"""
from __future__ import annotations

import math
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "source"))
import ref  # noqa: E402
import test_dsp as td  # noqa: E402
import poly_ref as pr  # noqa: E402

SR = 48000.0
D = ref.latency(SR)
TABLES = {"Fat Q Lowpass": td.USER / "Fat Q Lowpass.wt", "LP-BP-HP 12dB": HERE.parents[1] / "tables" / "LP-BP-HP 12dB.wt",
          "Flanger Sweep": HERE.parents[1] / "tables" / "Flanger Sweep.wt", "Standard Four": td.FACTORY / "Digital/Standard Four.wt"}
SMOOTH = ("Fat Q Lowpass", "LP-BP-HP 12dB")


def noise(n, seed=1, top=16000.0):
    rng = np.random.default_rng(seed)
    x = rng.standard_normal((n, 2)) * 0.1
    X = np.fft.rfft(x, axis=0)
    X[np.fft.rfftfreq(n, 1 / SR) > top] = 0
    return np.fft.irfft(X, n, axis=0)


def tones(n):
    t = np.arange(n) / SR
    s = 0.2 * (np.sin(2 * np.pi * 110 * t) + np.sin(2 * np.pi * 330 * t) + np.sin(2 * np.pi * 1210 * t))
    return np.stack([s, s], 1)


def device(frames, x, pf):
    wf = td.prefilled(frames)
    return np.array([wf.tick(x[i], 0.0, (0, 0), pf(i)) for i in range(len(x))])


def poly(frames, xs, pfs, rate=pr.WRITER_RATE):
    outs, bank, voices = pr.run(td.prefilled(frames), xs, pfs, rate)
    return outs, bank, voices


def rel_db(a, b):
    return 10 * math.log10(np.sum((a - b) ** 2) / max(np.sum(b ** 2), 1e-30) + 1e-30)


def spec_db(a, b, lo=50.0, hi=16000.0):
    """p95 of |dB difference| of the two signals' smoothed spectra (1/6 octave), lo..hi."""
    A, Bs = np.abs(np.fft.rfft(a[:, 0])) ** 2, np.abs(np.fft.rfft(b[:, 0])) ** 2
    f = np.fft.rfftfreq(len(a), 1 / SR)
    centres = lo * 2 ** (np.arange(int(math.log2(hi / lo) * 6)) / 6)
    d = []
    for c in centres:
        m = (f >= c * 2 ** (-1 / 12)) & (f < c * 2 ** (1 / 12))
        if m.any() and Bs[m].sum() > 1e-12 * Bs.sum():
            d.append(10 * math.log10(A[m].sum() / Bs[m].sum()))
    d = np.abs(np.array(d))
    return float(np.percentile(d, 95)), float(d.max())


def clicks(y, win=240):
    """Windows (5 ms) whose energy above 6 kHz is over 10x the median: (count, worst ratio)."""
    Y = np.fft.rfft(y[:, 0])
    Y[np.fft.rfftfreq(len(y), 1 / SR) < 6000] = 0
    h = np.fft.irfft(Y, len(y))
    e = np.array([np.sum(h[i:i + win] ** 2) for i in range(0, len(h) - win, win)])
    med = max(np.median(e), 1e-20)
    return int(np.sum(e > 10 * med)), float(e.max() / med)


def P(**kw):
    return td.params(**kw)


def node():
    """On a node (a cached step) Poly is Mono: same kernel, same engine."""
    print("node: Position on a node, Poly vs Mono (noise; after the bank has built it)")
    n = 24000
    x = noise(n)
    for name in TABLES:
        fr = td.read_wt(TABLES[name])
        pf = lambda i: P(position=40 / 127)
        a = device(fr, x, pf)
        (b,), bank, _ = poly(fr, [x], [pf])
        e = rel_db(b[12000:], a[12000:])
        print(f"  {name:14s} residual {e:7.1f} dB   (builds {bank.built})")
        assert e < -60, name


def between():
    """Between nodes Poly blends filters, Mono frames: smooth tables must stay within 3 dB (they do to 0.1 dB in the
    study); others are reported (the documented difference)."""
    print("between: Position halfway between two nodes, Poly vs Mono (noise), spectral |dB| p95 / max, 50 Hz-16 kHz")
    n = 36000
    x = noise(n)
    for name in TABLES:
        fr = td.read_wt(TABLES[name])
        for freq in (1 / 3, td.knob(50.0)):
            pf = lambda i: P(position=40.5 / 127, freq=freq)
            a = device(fr, x, pf)
            (b,), _, _ = poly(fr, [x], [pf])
            p95, mx = spec_db(b[12000:], a[12000:])
            print(f"  {name:14s} F {ref.freq_hz(freq):5.1f} Hz  {p95:5.2f} / {mx:5.2f} dB"
                  + ("   (smooth: must be < 3)" if name in SMOOTH else ""))
            if name in SMOOTH:
                assert mx < 3.0, name


def depth():
    """Depth 1 -> 0.4 at 0.3 s: how long until Poly matches Mono again, and no clicks."""
    print("depth: Depth 1 -> 0.4 at 0.3 s (one voice, tones): Poly vs Mono residual by 20 ms window; clicks (>6 kHz)")
    n = 48000
    x = tones(n)
    for name in ("Fat Q Lowpass", "Flanger Sweep"):
        fr = td.read_wt(TABLES[name])
        pf = lambda i: P(position=40 / 127, depth=1.0 if i < 14400 else 0.4)
        a = device(fr, x, pf)
        (b,), bank, _ = poly(fr, [x], [pf])
        w = 960
        res = [rel_db(b[i:i + w], a[i:i + w]) for i in range(14400, n - w, w)]
        settle = next((k for k, r in enumerate(res) if all(rr < -50 for rr in res[k:])), None)
        ca, cb = clicks(a[4800:]), clicks(b[4800:])
        print(f"  {name:14s} matches Mono again after {settle * 20 if settle is not None else 'never'} ms; "
              f"clicks Mono {ca[0]} (x{ca[1]:.0f}), Poly {cb[0]} (x{cb[1]:.0f})")
        assert settle is not None and settle * 20 <= 300
        assert cb[0] <= ca[0]


def hf_db(y, ref_sig, win=4800):
    """Energy above 6 kHz per 0.1 s window, dB re the window's signal: the worst window."""
    def hp(v):
        Y = np.fft.rfft(v[:, 0])
        Y[np.fft.rfftfreq(len(v), 1 / SR) < 6000] = 0
        return np.fft.irfft(Y, len(v))
    h = hp(y)
    return max(10 * math.log10(np.sum(h[i:i + win] ** 2) / np.sum(ref_sig[i:i + win, 0] ** 2) + 1e-30)
               for i in range(0, len(h) - win, win))


def sweep():
    """Position LFO, full range, slow and fast (tones). Steady state (bank full, after 1.6 s): Poly's energy above
    6 kHz (clicks, zipper) within 6 dB of Mono's, worst 0.1 s window. The fill phase (the first 1.6 s, nodes still
    arriving) is reported. Cost: kernel products per block (1 per path, 2 while a path fades)."""
    print("sweep: Position sine LFO over the whole table (tones); >6 kHz energy re signal, worst 0.1 s window")
    n = 120000
    st = 76800
    x = tones(n)
    for name in ("Fat Q Lowpass", "Flanger Sweep"):
        fr = td.read_wt(TABLES[name])
        for hz in (0.5, 4.0):
            pf = lambda i, hz=hz: P(position=0.5 + 0.5 * math.sin(2 * math.pi * hz * i / SR))
            a = device(fr, x, pf)
            (b,), bank, voices = poly(fr, [x], [pf])
            e = voices[0].eng
            ha, hb = hf_db(a[st:], a[st:]), hf_db(b[st:], a[st:])
            hfill = hf_db(b[4800:st], a[4800:st])
            p95, mx = spec_db(b[st:], a[st:])
            print(f"  {name:14s} {hz:3.1f} Hz  steady: Mono {ha:6.1f} dB, Poly {hb:6.1f} dB;  filling: Poly {hfill:6.1f} dB;  "
                  f"products/block {e.macs / max(e.blocks, 1):.2f};  spectrum vs Mono p95 {p95:.2f} dB;  "
                  f"bank {bank.built} builds, {bank.floats() / 1e6:.1f} M floats")
            assert hb <= ha + 6.0, name


def notes():
    """A second voice starts at 0.1 s at another Position (same octave), before the bank has its nodes: no gap (it
    plays the nearest built node meanwhile); time until it matches Mono."""
    print("notes: voice 2 starts at 0.1 s, 60 nodes away from voice 1 (tones)")
    n = 36000
    for name in ("Fat Q Lowpass", "Flanger Sweep"):
        fr = td.read_wt(TABLES[name])
        x1 = tones(n)
        x2 = tones(n)
        x2[:4800] = 0
        p2d = lambda i: P(position=80 / 127)
        p1 = lambda i: P(position=20 / 127)
        p2 = lambda i: P(position=(20 if i < 4800 else 80) / 127)   # a reused voice: its last note sat at 20
        (_, b2), bank, _ = poly(fr, [x1, x2], [p1, p2])
        a2 = device(fr, x2, p2d)                       # Mono's reference: the new note's filter
        st = 4800 + D
        w = 480
        res = [rel_db(b2[i:i + w], a2[i:i + w]) for i in range(st, n - w, w)]
        first = np.sqrt(np.mean(b2[st:st + w] ** 2)) / np.sqrt(np.mean(a2[st:st + w] ** 2))
        settle = next((k for k, r in enumerate(res) if all(rr < -50 for rr in res[k:])), None)
        print(f"  {name:14s} (bank built node 80: {(80, 8192) in bank.k}) first 10 ms level {20 * math.log10(max(first, 1e-9)):+.1f} dB vs Mono; "
              f"matches Mono after {settle * 10 if settle is not None else 'never'} ms")
        assert first > 0.5


TESTS = {"node": node, "between": between, "depth": depth, "sweep": sweep, "notes": notes}

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    for k, f in TESTS.items():
        if which in ("all", k):
            t = time.time()
            f()
            print(f"  ({time.time() - t:.0f} s)")
    print("POLY_TEST_OK")
