"""EB TableShaper: Python reference of tableshaper.nitro (DESIGN.md). Written before the Nitro; the Nitro mirrors it.

    audio in ─► Tone (tilt) ─► ↑2x/4x/8x ─► Drive, + Bias ─► curve(Position), ADAA2 ─► ↓ ─► EQ ─► DC block
              ─► Tone undone ─► Auto Gain ─► safety ─► (FX slot) ─► Mix with the dry path ─► Output

- **The curve** is a table frame read as a transfer curve (patchbay-mods docs/contracts.md, "a wavetable shaper"):
  point i of N is the output for input -1 + 2 i / (N - 1). Input beyond ±1 holds the end value. Between points it is
  linear: the table is a piecewise-linear curve.
- **The cache** (as EB WaveFilter's): 128 Position steps, step s holding what Bitwig's wavetable LFO plays at table
  index s / 127 (Bitwig blends neighbouring frames). Here `cache_from_frames` builds it at once; the scan's timing
  (scan.nitro) is modelled below: Scan, Lfo, Reader, read_run.
- **Anti-aliasing**: second-order antiderivative anti-aliasing (ADAA2) on top of the oversampling (first-order after
  live test 2, second-order since: DESIGN.md, "Sounding right"). With G the curve's second integral,
  y = 2 / (u0 - u2) * ((G(u0) - G(u1)) / (u0 - u1) - (G(u1) - G(u2)) / (u1 - u2)): the curve averaged over the
  last two oversampled steps with a triangular weight. Exact: the curve is piecewise linear, so G is piecewise
  cubic; past the ends the held value integrates on. Only G is stored (64-bit); the first integral F at a point comes
  from G's differences. Near-equal inputs fall back to F, then to the curve itself (ADAA_TOL).
  On a straight line ADAA2 is the 3-point mean (u0 + u1 + u2) / 3: one oversampled sample of delay and a top-end
  dip. The dry path takes the same mean (clean tables stay exactly dry), and a short fixed FIR per Quality (EQ: 7,
  5 and 3 taps) takes the dip out of both.
- **Position** is smoothed over 10 ms and blends the two cached steps around it; Spread moves the right channel's.
- **Oversampling** with halfband.py's polyphase IIR half-bands (HIIR), cascaded for 4x and 8x. The dry path runs
  through a matching up/down pair per stage, so dry and wet stay in phase (EB Saturation, EB Enhance).
- **Tone**: a one-pole tilt around 1 kHz (EB Saturation's) before the curve, and its exact inverse after (a stable
  one-pole: see `untilt`). Both are linear, so they commute with the half-bands: with a clean curve the wet signal is
  exactly the dry one.
- **Fixed latency**: every Quality comes to about LATENCY samples (its EQ's delay plus PAD), wet and dry alike.
- **DC blocker** at 8 Hz after the curve (EB Saturation's), **Auto Gain** as EB WaveFilter's ref.py, **safety** as
  its ref.py but with the knee at +6 dBFS (KNEE).

Stereo signals are numpy arrays of shape (n, 2).
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[2] / "common")]
from halfband import COEFS, COEFS_FIRST  # noqa: E402

N = 2048            # points per frame
STEPS = 128         # cached Position steps (EB WaveFilter's cache)
POS_TIME = 0.007    # parameter smoothing: three one-poles of this, seconds
DC_HZ = 8.0         # DC blocker
TONE_HZ = 1000.0    # tilt corner
TONE_MAX = 6.0      # dB
DRIVE_MIN = -24.0   # dB: a -6 dB signal reaches 3 % along the curve (clean)
DRIVE_MAX = 24.0    # dB: a -18 dB signal reaches the end (live test 6: 0..36 was past the end for most of its travel)
KNEE = 2.0          # safety: untouched up to +6 dBFS, then tanh towards CEIL (+12 dBFS). EB WaveFilter's knee is -6 dBFS,
CEIL = 4.0          # which would colour every clean signal here (curves run to ±1), and at the base rate it aliases: a
                    # fold on a high note overshoots to about 1.5 after the filters, and a 0 dBFS knee took a C7 saw
                    # from -83 to -48 dB (DESIGN.md, "Sounding right"). It only catches runaway levels.
AG_TIME = 0.3       # auto gain: RMS followers, seconds
MIX_TIME = 0.002    # Mix and Output: three one-poles of this, seconds (EB WaveFilter's)
AG_TOP = 10 ** (24 / 20)
QUALITY = (2, 4, 8)
ADAA_TOL = 1e-4     # input differences below this: the next simpler form (no division by them)
# The dip ADAA2's 3-point mean leaves, (1 + 2 cos(w / k)) / 3 at the base rate (2x -5.9 dB at 20 kHz), taken out by a
# symmetric FIR per Quality, fitted by least squares over 0-19 kHz at 48 kHz (fit_eq): 7 taps at 2x (within 0.2 dB to
# 19 kHz), 5 at 4x (0.07 dB), 3 at 8x (0.05 dB). In normalized frequency, so the same taps serve every sample rate.
EQ = ((-0.016722547366741752, 0.0699413937267127, -0.2412010759335363, 1.3759644591471307, -0.2412010759335363, 0.0699413937267127, -0.016722547366741752),
      (0.006251251568641808, -0.039815263962289564, 1.0671280247872956, -0.039815263962289564, 0.006251251568641808),
      (-0.007598369978663458, 1.015196739957327, -0.007598369978663458))
# Fixed latency: each Quality's output is delayed by PAD samples so the total is about LATENCY at every setting
# (group_delay at 100 Hz with the steep first stage, ADAA2's mean and the EQ: 2x 8.24, 4x 8.53, 8x 8.17). Switching
# Quality never changes what the
# device reports, so Bitwig's delay compensation never re-runs.
PAD = (0, 0, 0)
LATENCY = 8


def dbgain(d):
    return 10.0 ** (d / 20.0)


# ---- tables

def read_wt(path) -> np.ndarray:
    """A Bitwig .wt ("vawt") file as frames x points (EB WaveFilter's test_dsp.read_wt)."""
    import struct
    b = Path(path).read_bytes()
    assert b[:4] == b"vawt", path
    size, count, flags = struct.unpack_from("<IHH", b, 4)
    if flags & 0x04:
        a = np.frombuffer(b, dtype="<i2", count=size * count, offset=12).astype(float)
        a /= 32768.0 if flags & 0x08 else 16384.0
    else:
        a = np.frombuffer(b, dtype="<f4", count=size * count, offset=12).astype(float)
    return a.reshape(count, size)


def frame_at(frames, index):
    """What the wavetable LFO plays at table index 0..1: the two neighbouring frames blended."""
    f = index * (len(frames) - 1)
    i0 = int(math.floor(f))
    i1 = min(i0 + 1, len(frames) - 1)
    a = f - i0
    return (1 - a) * frames[i0] + a * frames[i1]


def cache_from_frames(frames) -> np.ndarray:
    """The 128-step cache, fully read (STEPS x N)."""
    frames = np.asarray(frames, float)
    if frames.shape[1] != N:   # a table of another size: the LFO plays it over the same 0..1 phase
        src = np.linspace(0, 1, frames.shape[1])
        frames = np.array([np.interp(np.linspace(0, 1, N), src, f) for f in frames])
    return np.array([frame_at(frames, s / (STEPS - 1)) for s in range(STEPS)])


def identity_table(frames=1):
    return np.tile(np.linspace(-1.0, 1.0, N), (frames, 1))


# ---- the curve

def shape(cache, pos, x):
    """Curve lookup: cache (STEPS x N), pos (array 0..1, one per sample), x (array). Linear between cached steps and
    between points; input clamped to ±1, so the ends hold."""
    p = np.clip(pos, 0.0, 1.0) * (STEPS - 1)
    s0 = np.minimum(np.floor(p).astype(int), STEPS - 2)
    ps = p - s0
    u = (np.clip(x, -1.0, 1.0) + 1.0) * 0.5 * (N - 1)
    j0 = np.minimum(np.floor(u).astype(int), N - 2)
    us = u - j0
    a = cache[s0, j0] + us * (cache[s0, j0 + 1] - cache[s0, j0])
    b = cache[s0 + 1, j0] + us * (cache[s0 + 1, j0 + 1] - cache[s0 + 1, j0])
    return a + ps * (b - a)


def integral2(cache) -> np.ndarray:
    """The cache's running second integrals (STEPS x N, 64-bit): G[s, j] = the integral from -1 to point j of F, F
    being the integral from -1 of step s. Built point by point, as the Nitro's readout does."""
    c = np.asarray(cache, float)
    h = 2.0 / (N - 1)
    F = np.zeros_like(c)
    F[:, 1:] = np.cumsum((c[:, 1:] + c[:, :-1]) * 0.5 * h, axis=1)
    G = np.zeros_like(c)
    G[:, 1:] = np.cumsum(h * (F[:, :-1] + h * (c[:, :-1] / 3.0 + c[:, 1:] / 6.0)), axis=1)
    return G


def prims(cache, G, pos, x):
    """(f, F, G) at x, blended between steps like shape(): the curve, its integral and its second integral from -1.
    Past the ends the held value integrates on. F at point j comes from G's differences (as the Nitro: only G is
    stored)."""
    p = np.clip(pos, 0.0, 1.0) * (STEPS - 1)
    s0 = np.minimum(np.floor(p).astype(int), STEPS - 2)
    ps = p - s0
    x = np.asarray(x, float)
    c = np.clip(x, -1.0, 1.0)
    e = x - c                                   # how far past an end
    u = (c + 1.0) * 0.5 * (N - 1)
    j = np.minimum(np.floor(u).astype(int), N - 2)
    t = u - j
    h = 2.0 / (N - 1)
    out = []
    for s in (s0, s0 + 1):
        c0, c1 = cache[s, j], cache[s, j + 1]
        g0 = G[s, j]
        fj = (G[s, j + 1] - g0) / h - h * (c0 / 3.0 + c1 / 6.0)
        f = c0 + t * (c1 - c0)
        F1 = fj + h * t * (c0 + 0.5 * t * (c1 - c0))
        G1 = g0 + h * t * (fj + h * t * (c0 / 2.0 + t * (c1 - c0) / 6.0))
        out.append((f, F1 + e * f, G1 + e * F1 + 0.5 * e * e * f))
    return tuple(a + ps * (b - a) for a, b in zip(*out))


def shape_adaa2(cache, G, pos, u, prev1=0.0, prev2=0.0):
    """Second-order ADAA of the curve over the sample sequence u (prev1, prev2: the two samples before u[0])."""
    u0 = np.asarray(u, float)
    u1 = np.concatenate([[prev1], u0[:-1]])
    u2 = np.concatenate([[prev2, prev1], u0[:-2]])[:len(u0)]
    tol = ADAA_TOL

    def mean_f(a, b):                     # the curve's integral, averaged from b to a
        d = a - b
        big = np.abs(d) >= tol
        return np.where(big, (prims(cache, G, pos, a)[2] - prims(cache, G, pos, b)[2]) / np.where(big, d, 1.0),
                        prims(cache, G, pos, 0.5 * (a + b))[1])

    d02 = u0 - u2
    main = 2.0 * (mean_f(u0, u1) - mean_f(u1, u2)) / np.where(np.abs(d02) >= tol, d02, 1.0)
    xb = 0.5 * (u0 + u2)                 # u0 close to u2: around u1 and back
    dl = xb - u1
    bigl = np.abs(dl) >= tol
    dls = np.where(bigl, dl, 1.0)
    alt = np.where(bigl, 2.0 / dls * (prims(cache, G, pos, xb)[1]
                                       + (prims(cache, G, pos, u1)[2] - prims(cache, G, pos, xb)[2]) / dls),
                   prims(cache, G, pos, 0.5 * (xb + u1))[0])
    return np.where(np.abs(d02) >= tol, main, alt)


def average3(u, prev1=0.0, prev2=0.0):
    """ADAA2 on a straight line: the dry path's matching 3-point mean."""
    u0 = np.asarray(u, float)
    u1 = np.concatenate([[prev1], u0[:-1]])
    u2 = np.concatenate([[prev2, prev1], u0[:-2]])[:len(u0)]
    return (u0 + u1 + u2) / 3.0


def fit_eq(k, ntap, fmax=19000.0, sr=48000.0):
    """The EQ taps for k-times oversampling: a symmetric FIR h with h(0) = 1 that makes (1 + 2 cos(w / k)) / 3 * h(w)
    flattest (least squares, 0-fmax)."""
    f = np.linspace(0, fmax, 600)
    w = 2 * np.pi * f / sr
    d = (1 + 2 * np.cos(w / k)) / 3
    m = ntap // 2
    a = np.stack([d * 2 * (np.cos(i * w) - 1) for i in range(1, m + 1)], 1)
    c = np.linalg.lstsq(a, 1 - d, rcond=None)[0]
    return tuple(float(v) for v in [*c[::-1], 1 - 2 * c.sum(), *c])


def eq(x, q):
    """Quality q's dip correction (EQ), causal."""
    return np.convolve(x, EQ[q])[:len(x)]


# ---- filters (sample loops: these are what the Nitro does, one sample at a time)

def onepole_lp(x, a, state=0.0):
    y = np.empty_like(x)
    s = state
    for n, v in enumerate(x):
        s += a * (v - s)
        y[n] = s
    return y


def tilt_gains(tone_db):
    """Gains for Tone in dB: a number or a per-sample array."""
    t = np.clip(tone_db, -TONE_MAX, TONE_MAX)
    # lows, highs before the curve. Positive Tone cuts the highs going in and lifts them coming out: the clean sound
    # is the same, the curve's harmonics come out lifted, so turning right is brighter. (The other way round, as
    # EB Saturation's tilt, turning right was darker: live test, 2026-12-16.)
    return dbgain(t * 0.5), dbgain(-t * 0.5)


def tilt(x, sr, tone_db):
    """EB Saturation's tilt: lows by -tone/2 dB, highs by +tone/2 dB around TONE_HZ."""
    lo, hi = tilt_gains(tone_db)
    a = 1.0 - math.exp(-2 * math.pi * TONE_HZ / sr)
    lp = onepole_lp(x, a)
    return lp * lo + (x - lp) * hi


def untilt(y, sr, tone_db):
    """The exact inverse of tilt(): from y = hi x + (lo - hi) lp, lp += a (x - lp), solve for x each sample:
    x = (y - (lo - hi)(1 - a) lp) / D with D = hi + (lo - hi) a. Its pole is (1 - a) hi / D < 1: stable."""
    lo, hi = tilt_gains(tone_db)
    a = 1.0 - math.exp(-2 * math.pi * TONE_HZ / sr)
    lo, hi = np.broadcast_to(lo, y.shape), np.broadcast_to(hi, y.shape)
    d = hi + (lo - hi) * a
    x = np.empty_like(y)
    lp = 0.0
    for n, v in enumerate(y):
        xv = (v - (lo[n] - hi[n]) * (1 - a) * lp) / d[n]
        lp += a * (xv - lp)
        x[n] = xv
    return x


def dc_block(x, sr):
    a = 1.0 - math.exp(-2 * math.pi * DC_HZ / sr)
    return x - onepole_lp(x, a)


# ---- oversampling (halfband.py's chains, run over whole signals)

def _allpass(x, c):
    """One section of halfband.py's chain: t = (v - y) c + x_prev; y = t."""
    y = np.empty_like(x)
    xp = yp = 0.0
    for n, v in enumerate(x):
        t = (v - yp) * c + xp
        xp, yp = v, t
        y[n] = t
    return y


def _paths(a, b, coefs=COEFS):
    """halfband.py's chain: path a through the even coefficients, path b through the odd ones."""
    for i in range(0, len(coefs), 2):
        a = _allpass(a, coefs[i])
        b = _allpass(b, coefs[i + 1])
    return a, b


def up2(x, coefs=COEFS):
    e, o = _paths(x.copy(), x.copy(), coefs)
    y = np.empty(2 * len(x))
    y[0::2], y[1::2] = e, o
    return y


def down2(y, coefs=COEFS):
    a, b = y[0::2], y[1::2]
    s0, s1 = _paths(b.copy(), a.copy(), coefs)
    return 0.5 * (s0 + s1)


def up(x, factor):
    """factor-times oversampling: the first stage (base rate to 2x) with the steep COEFS_FIRST, the rest COEFS."""
    first = True
    while factor > 1:
        x = up2(x, COEFS_FIRST if first else COEFS)
        first = False
        factor //= 2
    return x


def down(y, factor):
    """Back to the base rate: the last stage (2x to base) with COEFS_FIRST."""
    while factor > 1:
        y = down2(y, COEFS_FIRST if factor == 2 else COEFS)
        factor //= 2
    return y


# ---- the device

def safety(v):
    a = np.abs(v)
    e = np.exp(2 * np.minimum((a - KNEE) / (CEIL - KNEE), 10.0))
    return np.where(a <= KNEE, v, np.sign(v) * (KNEE + (CEIL - KNEE) * (e - 1) / (e + 1)))


DEFAULTS = {"position": 0.0, "drive": 0.0, "bias": 0.0, "spread": 0.0, "tone": 0.0, "quality": 1,
            "autogain": True, "mix": 1.0, "output": 0.0}


def smooth(v, n, sr, start=None, time=None):
    """Parameter smoothing (Position, Spread, Drive in dB, Bias, Tone in dB): a constant or a per-sample array through
    three one-poles of POS_TIME, starting at its first value. Bitwig steps automation every 128-512 samples (EB
    WaveFilter rev 7). Unsmoothed, a Drive sweep's steps alone were at -51 dB; one 10 ms one-pole left -68 dB at
    512-sample steps, three of 7 ms leave -84 dB, as a smooth ramp (DESIGN.md, "Sounding right")."""
    v = np.broadcast_to(np.asarray(v, float), (n,)).copy()
    a = 1.0 - math.exp(-1.0 / ((time or POS_TIME) * sr))
    s0 = v[0] if start is None else start
    return onepole_lp(onepole_lp(onepole_lp(v, a, s0), a, s0), a, s0)


DRY_HOLD, DRY_WARM = 2.0, 512      # gen.py's: mix.nitro's dry path rests after DRY_HOLD s at Mix 100 %


def mix_go(mix, sr=48000.0):
    """Mix (0 to 1, per sample, at 1 for long enough before the start) as mix.nitro follows it: leaving 1 after a rest
    waits DRY_WARM samples while the dry path's filters settle. process() runs the dry path all the time."""
    out, warm, held = np.array(mix, float), 0, DRY_HOLD * sr
    for i, v in enumerate(mix):
        if v >= 1.0:
            held += 1
            warm = 0 if held > DRY_HOLD * sr else min(warm + (warm > 0), DRY_WARM)
        else:
            held = 0
            if warm < DRY_WARM:
                warm, out[i] = warm + 1, 1.0
    return out


def process(cache, x, sr=48000.0, **params):
    """Run the shaper over stereo x (n x 2). Parameters as DEFAULTS; position, spread, drive, bias and tone may be
    per-sample arrays.
    Returns (out, wet, dry): wet after safety, dry through the matching half-band pairs."""
    p = {**DEFAULTS, **params}
    k = QUALITY[p["quality"]]
    pad = PAD[p["quality"]]
    n = len(x)
    g = np.repeat(dbgain(smooth(np.clip(p["drive"], DRIVE_MIN, DRIVE_MAX), n, sr)), k)
    pos_l = smooth(p["position"], n, sr)
    pos_r = np.clip(pos_l + smooth(np.clip(p["spread"], -0.5, 0.5), n, sr), 0.0, 1.0)
    bias = np.repeat(smooth(np.clip(p["bias"], -1.0, 1.0), n, sr), k)
    tone = smooth(np.clip(p["tone"], -TONE_MAX, TONE_MAX), n, sr)
    G = integral2(cache)
    wet = np.empty_like(x)
    dry = np.empty_like(x)
    for ch, pos in ((0, pos_l), (1, pos_r)):
        v = tilt(x[:, ch], sr, tone)
        vu = up(v, k)
        s = shape_adaa2(cache, G, np.repeat(pos, k), vu * g + bias)
        w = eq(down(s, k), p["quality"])
        w = dc_block(w, sr)
        wet[:, ch] = delay(untilt(w, sr, tone), pad)
        dry[:, ch] = delay(eq(down(average3(up(x[:, ch], k)), k), p["quality"]), pad)
    if p["autogain"]:
        # input level from the input itself, LATENCY samples late as the shaped signal is (the Nitro has no
        # dry-through-pairs signal)
        a = 1.0 - math.exp(-1.0 / (AG_TIME * sr))
        pin = onepole_lp(delay(0.5 * (x ** 2).sum(axis=1), LATENCY), a)
        pout = onepole_lp(0.5 * (wet ** 2).sum(axis=1), a)
        wet = wet * np.minimum(AG_TOP, np.sqrt(pin / np.maximum(pout, 1e-12)))[:, None]
    wet = safety(wet)
    # Mix and Output (dB) through three 2 ms one-poles each, as mix.nitro
    mx = smooth(np.clip(p["mix"], 0.0, 1.0), n, sr, time=MIX_TIME)[:, None]
    og = dbgain(smooth(np.clip(p["output"], -24.0, 12.0), n, sr, time=MIX_TIME))[:, None]
    out = ((1 - mx) * dry + mx * wet) * og
    return out, wet, dry


def delay(x, d):
    return np.concatenate([np.zeros(d), x[:len(x) - d]]) if d else x


def group_delay(k, sr=48000.0, f=100.0):
    """Low-frequency group delay (samples at the base rate) of a k-times up/down pair with ADAA2's 3-point average
    between (one oversampled sample) and the EQ after, measured."""
    n = 1 << 14
    imp = np.zeros(n)
    imp[0] = 1.0
    h = eq(down(average3(up(imp, k)), k), QUALITY.index(k))
    w = 2 * math.pi * f / sr
    H = lambda ww: np.sum(h * np.exp(-1j * ww * np.arange(n)))  # noqa: E731
    dw = 1e-4
    return -(np.angle(H(w + dw)) - np.angle(H(w - dw))) / (2 * dw)


# ---- reading the table (scan.nitro, the wavetable LFO, the reader in tableshaper.nitro)
#
# As EB WaveFilter's ref.py (Scan, Lfo, WaveFilter.read/pick), with one change for a shaper: the scan plays the points
# of a window in order WITHOUT wrapping. EB WaveFilter's window plays point m % 2048 for m = 0..2063, so if the LFO
# answers a sample late (unknown in Bitwig), point 0 receives point 2047's value: harmless for a filter, but for a
# shaper the curve's -1 end would output its +1 end (every clipped sample sits there). Here the window holds point 0
# for its first GUARD samples, plays points 0..2047, then holds 2047: a late LFO shifts the curve by one point
# (an input offset of 0.001) and nothing wraps.

GUARD = 8           # samples before the first stored point (the LFO may answer a sample late)
W = N + 16          # window length, samples
CHANGE = 1e-6
SPAN = 16           # current steps further apart than this are not blended while stale ones can play (live test 6)
NEAR = 8            # a current step on one side of Position stands in alone only this close (in steps)
TABLE_CHANGE = 0.01  # a step re-read this far off (allowing a one-point shift): a new table, every other step stale


def window_point(m):
    """The point the scan plays at sample m of a window."""
    return min(max(m - GUARD, 0), N - 1)


class Scan:
    """scan.nitro: windows alternate between a step near Position and a walk step. The near windows cycle through the
    step below and above Position, then (when Spread is on) the step below and above Position + Spread, the right
    channel's. With Spread at 0 this is EB WaveFilter's cycle: below, walk, above, walk."""

    def __init__(self):
        self.m = W
        self.slot = -1
        self.near = -1
        self.step = 0
        self.walk = STEPS - 1

    def tick(self, position, spread=0.0):
        if self.m >= W:
            self.slot = (self.slot + 1) % 2
            self.m = 0
            if self.slot == 1:
                self.walk = (self.walk + 1) % STEPS
                self.step = int(f"{self.walk:07b}"[::-1], 2)     # coarse to fine (scan.nitro)
            else:
                self.near = (self.near + 1) % (4 if abs(spread) > 1e-6 else 2)
                p = position if self.near < 2 else position + spread
                s0 = min(STEPS - 1, max(0, int(math.floor(min(max(p, 0.0), 1.0) * (STEPS - 1)))))
                self.step = s0 if self.near % 2 == 0 else min(STEPS - 1, s0 + 1)
        m = self.m
        self.m += 1
        return window_point(m) / N, self.step / (STEPS - 1), (self.step, m)


class Lfo:
    """Bitwig's wavetable LFO as EB WaveFilter's probe measured it: the stored point at the phase, frames blended by
    index. latency: 0 or 1 sample (unknown in Bitwig; the reader works with either)."""

    def __init__(self, frames, latency=0):
        self.frames = np.asarray(frames, float)
        self.latency = latency
        self.prev = 0.0

    def tick(self, phase, index):
        f = index * (len(self.frames) - 1)
        i0 = int(math.floor(f))
        i1 = min(i0 + 1, len(self.frames) - 1)
        a = f - i0
        j = int(round(phase * self.frames.shape[1])) % self.frames.shape[1]
        now = (1 - a) * self.frames[i0, j] + a * self.frames[i1, j]
        if self.latency:
            out, self.prev = self.prev, now
            return out
        return now


class Reader:
    """tableshaper.nitro's readout and step choice. A pass is written into a spare buffer and swapped in only once all
    N points of one window arrived in order (writing in place changed the curve being played point by point: ADAA2
    popped, live test 2026-12-16). A pass the same as the step's, or the same a point shifted (the LFO answering late
    on one pass and not the next), is not swapped in. The Nitro also crossfades over 15 ms whenever the curve changes
    other than by Position moving across a step; the model's curve() has no time, so it has no fade."""

    def __init__(self):
        self.cache = np.zeros((STEPS, N))
        self.valid = np.zeros(STEPS)       # 0 unread, 0.6 stale (the table before a change, played until re-read), 1
        self.laststep = 0
        self.haslast = False
        self.rstep = -1
        self.rcount = 0
        self.dz = self.dn = self.dv = 0.0
        self.pold = 0.0
        self.spare = np.zeros(N)

    def tick(self, t, step, m):
        if not GUARD <= m < GUARD + N:
            return
        j = m - GUARD
        if j == 0:
            self.rstep, self.rcount = step, 0
            self.dz = self.dn = self.dv = 0.0
        if step == self.rstep and j == self.rcount:
            self.rcount += 1
        old = self.cache[step, j]
        self.dz = max(self.dz, abs(old - t))
        if j < N - 1:
            self.dn = max(self.dn, abs(self.cache[step, j + 1] - t))
        self.dv = max(self.dv, abs((self.pold if j > 0 else old) - t))
        self.pold = old
        self.spare[j] = t
        if j == N - 1 and self.rcount == N:
            commit = keep = True
            if self.valid[step] > 0.9:
                if self.dz <= CHANGE or (self.dz > TABLE_CHANGE and min(self.dn, self.dv) <= TABLE_CHANGE):
                    commit = False
                if min(self.dz, self.dn, self.dv) > TABLE_CHANGE:
                    # a new table: this pass may straddle the change (half old, half new): dropped, still stale
                    self.valid = np.minimum(self.valid, 0.6)
                    commit = keep = False
            if commit:
                self.cache[step] = self.spare
            if keep:
                self.valid[step] = 1.0
                self.laststep, self.haslast = step, True

    def pick(self, pos):
        """(step a, step b, weight of b, nothing read yet): both steps around pos if read; else the nearest read step
        below and above, blended by distance (steps of the current table first, then stale ones too); else the one
        there is; else the last step read."""
        f = min(max(pos, 0.0), 1.0) * (STEPS - 1)
        s0 = min(int(math.floor(f)), STEPS - 1)
        s1 = min(s0 + 1, STEPS - 1)
        # steps of the current table (valid 1) first; stale ones (0.6) only if those don't bracket pos
        for thr in (0.9, 0.5):
            if self.valid[s0] > thr and self.valid[s1] > thr:
                return s0, s1, f - s0, False
            lo = next((s for s in range(s0, -1, -1) if self.valid[s] > thr), -1)
            hi = next((s for s in range(s1, STEPS) if self.valid[s] > thr), STEPS)
            if lo >= 0 and hi < STEPS and hi > lo and (thr < 0.8 or hi - lo <= SPAN):
                return lo, hi, (f - lo) / (hi - lo), False
            if thr > 0.8 and lo >= 0 and s0 - lo <= NEAR:
                return lo, lo, 0.0, False
            if thr > 0.8 and hi < STEPS and hi - s1 <= NEAR:
                return hi, hi, 0.0, False
        if lo >= 0:
            return lo, lo, 0.0, False
        if hi < STEPS:
            return hi, hi, 0.0, False
        return self.laststep, self.laststep, 0.0, not self.haslast

    def curve(self, pos):
        a, b, w, none = self.pick(pos)
        if none:
            return np.linspace(-1.0, 1.0, N)       # nothing read yet: the clean line
        return (1 - w) * self.cache[a] + w * self.cache[b]


def read_run(tables, positions, latency=0, reader=None, scan=None, every=256, spread=0.0):
    """Scan, LFO and reader over len(positions) samples; tables: [(start sample, frames), ...]. Returns the reader and,
    every `every` samples, (sample, position, curve error vs the true frame there, in the table playing)."""
    scan, reader = scan or Scan(), reader or Reader()
    lfos = [(start, Lfo(fr, latency), np.asarray(fr, float)) for start, fr in tables]
    errs = []
    for n, pos in enumerate(positions):
        _, lfo, fr = [x for x in lfos if x[0] <= n][-1]
        ph, ix, (step, m) = scan.tick(pos, spread)
        reader.tick(lfo.tick(ph, ix), step, m)
        if n % every == 0:
            errs.append((n, pos, float(np.max(np.abs(reader.curve(pos) - frame_at(fr, pos))))))
    return reader, errs
