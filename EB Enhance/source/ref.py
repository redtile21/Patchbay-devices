"""Python reference of EB Enhance's DSP, sample by sample, written to mirror enhance.nitro (gen.py).

Used by test_dsp.py to check the crossover, levels and the Match gain before a Bitwig round trip.
Signals are stereo numpy arrays of shape (n, 2).
"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from halfband import COEFS  # noqa: E402

from modes import MODES, CEIL_DB, SAT_BASE, AMOUNT_FULL, DRIVE_MAX, LIM_DB, LIM_LA, LIM_REL, LIM_MAX, PUNCH_ATT, PUNCH_LIM  # noqa: E402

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
    """Gain computer with soft knee on a stereo-linked peak level, ballistics on the gain in dB."""

    def __init__(self):
        self.gr = 0.0

    def tick(self, lvl, c, sr):
        x_db = 8.685889638 * math.log(max(1e-6, lvl))
        over = x_db - c["thr"]
        w = max(c["knee"], 0.01)
        r = c["ratio"]
        tgt = 0.0
        if 2.0 * over > w:
            tgt = (1.0 / r - 1.0) * over
        elif 2.0 * over > -w:
            k2 = over + w * 0.5
            tgt = (1.0 / r - 1.0) * k2 * k2 / (2.0 * w)
        ca = math.exp(-1.0 / (c["att"] * 0.001 * sr))
        cr = math.exp(-1.0 / (c["rel"] * 0.001 * sr))
        k = ca if tgt < self.gr else cr
        self.gr = k * self.gr + (1.0 - k) * tgt
        return self.gr


def lookahead_n(sr):
    """Limiter lookahead in samples (the gain is a box average over this many samples of a min-hold over as many)."""
    return max(1, min(LIM_MAX, int(round(LIM_LA * 0.001 * sr))))


def scaled(b, a, dv, att=0.0):
    """A band (or master) setting at Amount a (0..1) and Drive dv (0..2), as the Nitro computes it; att is the
    shortest attack (Punch)."""
    return dict(pre=dbgain(a * b["pre"]), thr=b["thr"], ratio=1.0 + a * (b["ratio"] - 1.0), knee=b["knee"],
                makeup=a * b["makeup"], post=dbgain(a * b["post"]), sg=SAT_BASE * dbgain(a * b["sat"] * dv),
                width=max(0.0, 1.0 + a * (b["width"] - 1.0)), att=max(b["att"], att), rel=b["rel"])


def process(x, sr, mode=0, amount=30.0, mix=100.0, output=0.0, drive=None, match=False, meters=False, punch=False, os4=False):
    """drive=None (the device) follows Amount; a number overrides it (the old Drive knob, 0..100). match=True is the
    old Match (kept for offline comparisons only)."""
    n = len(x)
    y = np.zeros_like(x)
    md = MODES[mode]
    a = max(0.0, min(100.0, amount)) / AMOUNT_FULL
    dv = min(DRIVE_MAX, 2.0 * a) if drive is None else max(0.0, min(100.0, drive)) * 2.0 / 80.0
    pa = PUNCH_ATT if punch else (0.0, 0.0, 0.0, 0.0)
    cfg = [scaled(b, a, dv, pa[j]) for j, b in enumerate(md["bands"])]
    mc = scaled(md["master"], a, dv, pa[3])
    cg = dbgain(a * md["clip"] * dv * (PUNCH_LIM if punch else 1.0))
    lmh = md["lmh"]
    xo = Crossover()
    bands = [Band() for _ in range(3)]
    master = Band()
    ups = [HB() for _ in range(4)]
    down = HB()
    down_dry = HB()
    # 4x: a second up/down pair per band around the saturation, and a matching pair on the dry (2x) path
    up4 = [HB() for _ in range(4)]
    dn4 = [HB() for _ in range(4)]
    c1, c2 = coefs(md["f1"], sr), coefs(md["f2"], sr)
    ceil = dbgain(CEIL_DB)
    m = mix / 100.0
    from collections import deque
    ln = lookahead_n(sr)
    lim = dbgain(CEIL_DB + LIM_DB)
    lr = math.exp(-1.0 / (LIM_REL * 0.001 * sr))
    env = 1.0
    gtb, envb = deque([1.0] * ln, maxlen=ln), deque([1.0] * ln, maxlen=ln)
    wdl, ddl = deque([np.zeros(2)] * ln, maxlen=ln), deque([np.zeros(2)] * ln, maxlen=ln)
    p_in = p_wet = 0.0
    mg = 1.0
    kp = 1.0 - math.exp(-1.0 / (0.4 * sr))
    km = 1.0 - math.exp(-1.0 / (0.2 * sr))
    grs = np.zeros((n, 5)) if meters else None
    mgs = np.zeros(n) if meters else None
    sat2 = lambda v, g: np.array([th(v[0] * g) / g, th(v[1] * g) / g])
    for i in range(n):
        v = x[i]
        lo, mi, hi = xo.tick(v, c1, c2)
        dry = lo + mi + hi
        se, so = np.zeros(2), np.zeros(2)
        for j, (b, c) in enumerate(zip((lo, mi, hi), cfg)):
            w = b * c["pre"]
            gr = bands[j].tick(max(abs(w[0]), abs(w[1])), c, sr)
            w = w * dbgain(gr + c["makeup"])
            mid_, side = 0.5 * (w[0] + w[1]), 0.5 * (w[0] - w[1]) * c["width"]
            w = np.array([mid_ + side, mid_ - side])
            e, o = ups[j].up(w)
            if os4:
                ee, eo = up4[j].up(e)
                oe, oo = up4[j].up(o)
                e = dn4[j].down(sat2(ee, c["sg"]), sat2(eo, c["sg"]))
                o = dn4[j].down(sat2(oe, c["sg"]), sat2(oo, c["sg"]))
                se = se + e * c["post"]
                so = so + o * c["post"]
            else:
                se = se + sat2(e, c["sg"]) * c["post"]
                so = so + sat2(o, c["sg"]) * c["post"]
        de, do = ups[3].up(dry)
        if os4:
            a1, a2 = up4[3].up(de)
            b1, b2 = up4[3].up(do)
            de, do = dn4[3].down(a1, a2), dn4[3].down(b1, b2)
        # LMH mix with the (equally phase-shifted) dry, master compressor on both 2x samples, clipper
        we = (se * lmh + de * (1.0 - lmh)) * mc["pre"]
        wo = (so * lmh + do * (1.0 - lmh)) * mc["pre"]
        mgr = master.tick(max(abs(we[0]), abs(we[1]), abs(wo[0]), abs(wo[1])), mc, sr)
        g = dbgain(mgr + mc["makeup"])
        wet = down.down(we * g, wo * g) * cg
        dry_d = down_dry.down(de, do)
        # Match before the limiter: matched to the input's loudness, the peaks mostly stay under the ceiling and the
        # limiter leaves the transients alone; with Match off the limiter does the loudness
        p_in += kp * (0.5 * float(v[0] * v[0] + v[1] * v[1]) - p_in)
        p_wet += kp * (0.5 * float(wet @ wet) - p_wet)
        tgt = 1.0
        if match:
            tgt = mg
            if p_in > 1e-9:
                tgt = max(dbgain(-24.0), min(dbgain(12.0), math.sqrt(p_in / max(p_wet, 1e-12))))
        mg += km * (tgt - mg)
        wet = wet * mg
        # lookahead peak limiter: the gain reaches each peak's target exactly when that sample comes out, with no clipping
        gtb.append(min(1.0, lim / max(abs(wet[0]), abs(wet[1]), 1e-9)))
        gmin = min(list(gtb)[-ln:])
        env = gmin if gmin < env else lr * env + (1.0 - lr) * gmin
        envb.append(env)
        lg = sum(list(envb)[-ln:]) / ln
        wdl.append(wet); ddl.append(dry_d)
        wet = np.clip(wdl[-ln] * lg, -ceil, ceil)
        dry_d = ddl[-ln]
        y[i] = (dry_d * (1.0 - m) + wet * m) * dbgain(output)
        if meters:
            grs[i] = [b.gr for b in bands] + [master.gr, 20.0 * math.log10(max(lg, 1e-9))]
            mgs[i] = mg
    return (y, grs, mgs) if meters else y
