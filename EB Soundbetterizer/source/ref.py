"""Python reference of EB Soundbetterizer's DSP, sample by sample, written to mirror soundbetterizer.nitro (gen.py).

Used by test_dsp.py to check the crossover, levels and the Match gain before a Bitwig round trip.
Signals are stereo numpy arrays of shape (n, 2).
"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from halfband import COEFS  # noqa: E402

from modes import MODES, F1, F2, CEIL_DB, SAT_BASE  # noqa: E402

K = math.sqrt(2.0)


def dbgain(d):
    return math.exp(d * 0.11512925464970229)


def th(v):
    e = math.exp(2.0 * max(-10.0, min(10.0, v)))
    return (e - 1.0) / (e + 1.0)


def sclip(v, k, lim):
    m = abs(v)
    if m <= k:
        return v
    return math.copysign(k + (lim - k) * th((m - k) / (lim - k)), v)


class SVF:
    """Simper / Zavalza TPT state-variable filter, stereo (numpy pair)."""

    def __init__(self):
        self.s1 = np.zeros(2)
        self.s2 = np.zeros(2)

    def tick(self, x, a1, a2, a3):
        v3 = x - self.s2
        v1 = a1 * self.s1 + a2 * v3
        v2 = self.s2 + a2 * self.s1 + a3 * v3
        self.s1 = 2.0 * v1 - self.s1
        self.s2 = 2.0 * v2 - self.s2
        return v1, v2   # band, low; high = x - K * v1 - v2


def coefs(f, sr):
    w = math.pi * f / sr
    g = math.sin(w) / math.cos(w)
    a1 = 1.0 / (1.0 + g * (g + K))
    a2 = g * a1
    return a1, a2, g * a2


class HB:
    """halfband.py chain (one per up or down use), stereo."""

    def __init__(self):
        self.x = [np.zeros(2) for _ in COEFS]
        self.y = [np.zeros(2) for _ in COEFS]

    def chain(self, a, b):
        for i in range(0, len(COEFS), 2):
            for k in (i, i + 1):
                var = a if k == i else b
                t = (var - self.y[k]) * COEFS[k] + self.x[k]
                self.x[k] = var
                self.y[k] = t
                if k == i:
                    a = t
                else:
                    b = t
        return a, b

    def up(self, v):
        return self.chain(v.copy(), v.copy())

    def down(self, a, b):
        s0, s1 = self.chain(b, a)
        return 0.5 * (s0 + s1)


class Crossover:
    def __init__(self):
        self.f = [SVF() for _ in range(7)]

    def tick(self, x, c1, c2):
        f = self.f
        b, l = f[0].tick(x, *c1)
        h = x - K * b - l
        _, low = f[1].tick(l, *c1)
        b, l2 = f[2].tick(h, *c1)
        rest = h - K * b - l2
        b, l = f[3].tick(rest, *c2)
        h = rest - K * b - l
        _, mid = f[4].tick(l, *c2)
        b, l2 = f[5].tick(h, *c2)
        high = h - K * b - l2
        b, _ = f[6].tick(low, *c2)
        low = low - 2.0 * K * b      # allpass at F2 keeps the low band in phase with mid + high
        return low, mid, high


class Band:
    def __init__(self):
        self.gr = 0.0

    def tick(self, v, thr, ratio, att, rel, makeup, sr):
        lvl = max(abs(v[0]), abs(v[1]))
        x_db = 8.685889638 * math.log(max(1e-6, lvl))
        over = x_db - thr
        w = 6.0
        tgt = 0.0
        if 2.0 * over > w:
            tgt = (1.0 / ratio - 1.0) * over
        elif 2.0 * over > -w:
            k2 = over + w * 0.5
            tgt = (1.0 / ratio - 1.0) * k2 * k2 / (2.0 * w)
        ca = math.exp(-1.0 / (att * 0.001 * sr))
        cr = math.exp(-1.0 / (rel * 0.001 * sr))
        c = ca if tgt < self.gr else cr
        self.gr = c * self.gr + (1.0 - c) * tgt
        return v * dbgain(self.gr + makeup)


def settings(mode, amount, drive):
    """Per-band (thr, ratio, att, rel, makeup+eq, sat gain) plus width and clip gain, as the Nitro computes them."""
    a = max(0.0, min(1.0, amount / 100.0))
    dv = max(0.0, min(2.0, drive / 100.0))
    m = MODES[mode]
    bands = []
    for depth, ratio, att, rel, sat, eq in m["bands"]:
        r = 1.0 + a * (ratio - 1.0)
        mk = a * depth * (1.0 - 1.0 / r) * 0.5 + a * eq
        bands.append((-a * depth, r, att, rel, mk, SAT_BASE * dbgain(a * sat * dv)))
    return bands, a * m["width"], dbgain(a * m["clip"] * dv)


def process(x, sr, mode=0, amount=50.0, mix=100.0, output=0.0, drive=100.0, match=True, meters=False):
    n = len(x)
    y = np.zeros_like(x)
    xo = Crossover()
    bands = [Band() for _ in range(3)]
    ups = [HB() for _ in range(4)]
    down = HB()
    down_dry = HB()
    c1, c2 = coefs(F1, sr), coefs(F2, sr)
    cfg, width, cg = settings(mode, amount, drive)
    ceil = dbgain(CEIL_DB)
    m = mix / 100.0
    p_in = p_wet = 0.0
    mg = 1.0
    kp = 1.0 - math.exp(-1.0 / (0.4 * sr))
    km = 1.0 - math.exp(-1.0 / (0.2 * sr))
    grs = np.zeros((n, 3)) if meters else None
    mgs = np.zeros(n) if meters else None
    for i in range(n):
        v = x[i]
        lo, mi, hi = xo.tick(v, c1, c2)
        dry = lo + mi + hi
        outs = []
        for j, (b, s) in enumerate(zip((lo, mi, hi), cfg)):
            thr, r, att, rel, mk, sg = s
            w = bands[j].tick(b, thr, r, att, rel, mk, sr)
            if j == 2:
                mid_, side = 0.5 * (w[0] + w[1]), 0.5 * (w[0] - w[1]) * (1.0 + width)
                w = np.array([mid_ + side, mid_ - side])
            e, o = ups[j].up(w)
            e = np.array([th(e[0] * sg) / sg, th(e[1] * sg) / sg])
            o = np.array([th(o[0] * sg) / sg, th(o[1] * sg) / sg])
            outs.append((e, o))
        we = sum(p[0] for p in outs) * cg
        wo = sum(p[1] for p in outs) * cg
        we = np.array([sclip(we[0], 0.6 * ceil, ceil), sclip(we[1], 0.6 * ceil, ceil)])
        wo = np.array([sclip(wo[0], 0.6 * ceil, ceil), sclip(wo[1], 0.6 * ceil, ceil)])
        wet = down.down(we, wo)
        # the half-band filter overshoots clipped peaks: a last soft ceiling at the base rate
        wet = np.array([sclip(wet[0], 0.85 * ceil, ceil), sclip(wet[1], 0.85 * ceil, ceil)])
        de, do = ups[3].up(dry)
        dry_d = down_dry.down(de, do)
        p_in += kp * (0.5 * float(v[0] * v[0] + v[1] * v[1]) - p_in)
        p_wet += kp * (0.5 * float(wet @ wet) - p_wet)
        tgt = 1.0
        if match:
            tgt = mg
            if p_in > 1e-9:
                tgt = max(dbgain(-24.0), min(dbgain(12.0), math.sqrt(p_in / max(p_wet, 1e-12))))
        mg += km * (tgt - mg)
        y[i] = (dry_d * (1.0 - m) + wet * mg * m) * dbgain(output)
        if meters:
            grs[i] = [b.gr for b in bands]
            mgs[i] = mg
    return (y, grs, mgs) if meters else y
