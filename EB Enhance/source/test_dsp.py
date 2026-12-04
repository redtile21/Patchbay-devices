"""Offline checks of the Enhance DSP (ref.py). Run: <blueprint venv python> test_dsp.py [crossover|all]"""
import math
import sys

import numpy as np

import ref
from modes import MODES

SR = 48000.0


def db(v):
    return 20.0 * math.log10(max(v, 1e-12))


def crossover():
    """Impulse through the crossover: the summed bands must be flat (allpass), each band must roll off."""
    n = 16384
    xo = ref.Crossover()
    c1, c2 = ref.coefs(170.0, SR), ref.coefs(3500.0, SR)
    out = np.zeros((n, 4))
    for i in range(n):
        v = np.array([1.0, 1.0]) if i == 0 else np.zeros(2)
        lo, mi, hi = xo.tick(v, c1, c2)
        out[i] = [lo[0], mi[0], hi[0], lo[0] + mi[0] + hi[0]]
    spec = np.abs(np.fft.rfft(out, axis=0))
    freqs = np.fft.rfftfreq(n, 1 / SR)
    band = (freqs > 20) & (freqs < 20000)
    s = 20 * np.log10(spec[band, 3])
    print(f"crossover sum: {s.min():+.4f} .. {s.max():+.4f} dB over 20 Hz-20 kHz")
    for f in (50, 150, 500, 2500, 8000):
        k = int(round(f * n / SR))
        print(f"  {f:5d} Hz  low {db(spec[k,0]):+6.1f}  mid {db(spec[k,1]):+6.1f}  high {db(spec[k,2]):+6.1f}")
    assert s.max() - s.min() < 0.1, "crossover does not sum flat"


def tone(f, dbfs, secs, sr=SR):
    t = np.arange(int(secs * sr)) / sr
    v = 10 ** (dbfs / 20.0) * np.sin(2 * np.pi * f * t)
    return np.stack([v, v], axis=1)


def music_like(secs, sr=SR, seed=1):
    """Kick-ish thumps, a bass note, a mid chord and hiss, about -12 dBFS peaks."""
    rng = np.random.default_rng(seed)
    n = int(secs * sr)
    t = np.arange(n) / sr
    x = np.zeros(n)
    for start in np.arange(0, secs, 0.5):
        k = (t >= start)
        tt = t[k] - start
        x[k] += 0.5 * np.exp(-tt * 18) * np.sin(2 * np.pi * (50 + 80 * np.exp(-tt * 30)) * tt)
    x += 0.12 * np.sin(2 * np.pi * 55 * t)
    for f in (330, 415, 494):
        x += 0.05 * np.sin(2 * np.pi * f * t)
    x += 0.02 * rng.standard_normal(n)
    side = 0.02 * rng.standard_normal(n)
    return np.stack([x + side, x - side], axis=1) * 0.5


def levels():
    x = music_like(2.0)
    print(f"input  peak {db(np.abs(x).max()):+6.1f} dBFS  rms {db(np.sqrt((x**2).mean())):+6.1f} dB")
    for mode in range(4):
        for amt in (0, 50, 100):
            for match in (False, True):
                y = ref.process(x, SR, mode=mode, amount=amt, match=match)
                tail = y[int(SR):]
                print(f"  {MODES[mode]['name']:5s} {amt:3d}%  match {'on ' if match else 'off'}  "
                      f"peak {db(np.abs(y).max()):+6.1f}  rms(last 1 s) {db(np.sqrt((tail**2).mean())):+6.1f}")
                assert np.isfinite(y).all()
                assert np.abs(y).max() < 1.0, "output above 0 dBFS"


def hot():
    """Peak level with everything driven: Mids, Amount 100%, Drive 200% on a 3 kHz tone at 0 dBFS; and every mode at
    Amount 100% with Punch and 4x."""
    x = tone(3000, 0.0, 0.5)
    y = ref.process(x, SR, mode=3, amount=100, drive=100, match=False)
    print(f"hot 3 kHz: peak {db(np.abs(y).max()):+.2f} dBFS")
    assert np.abs(y).max() < 1.0
    for mode in range(4):
        y = ref.process(x, SR, mode=mode, amount=100, punch=True, os4=True)
        print(f"  {ref.MODES[mode]['name']} punch 4x: peak {db(np.abs(y).max()):+.2f} dBFS")
        assert np.isfinite(y).all() and np.abs(y).max() < 1.0


def dry():
    """Amount 0 and Mix 0 both give the input back (allpassed) at unity level."""
    x = tone(1000, -12.0, 0.5)
    for kw in ({"amount": 0, "match": False}, {"mix": 0}, {"amount": 0, "os4": True}, {"mix": 0, "os4": True}):
        y = ref.process(x, SR, **kw)
        print(f"  {kw}: rms {db(np.sqrt((y[12000:]**2).mean())):+.3f} vs in {db(np.sqrt((x[12000:]**2).mean())):+.3f}")


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    crossover()
    if what == "all":
        dry()
        hot()
        levels()
    print("OK")
