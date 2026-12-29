"""EB Sphere, reference DSP (NumPy + Numba), as the Nitro will run it. DESIGN.md, milestone 1.

Two ear models share everything else (path, distance, room):
  "classic"   head shadow from the sphere, five moving ear echoes (Brown & Duda 1998, eq. 8, table I), darker behind
  "measured"  11 bells per ear with gains by direction, fitted to a dummy head (fit_ears.py)

Coordinates in metres: x right, y front, z up; the head's centre is 0, 0, 0.
"""
import json
from pathlib import Path

import numpy as np
from numba import njit

T = json.loads((Path(__file__).parent / "ears.json").read_text())
C = 343.0
BLOCK = 32                    # coefficients are worked out every 32 samples and glide in between
CLOSEST = 0.2                 # metres: nothing gets nearer to the ears' filters than this
BASE = 2.0                    # samples of fixed delay: room for the interpolator (the device's latency)
ANG, DIST = np.array(T["angles"]), np.array(T["dist"])
SHADOW, NEAR = np.array(T["shadow"]), np.array(T["near"])
SHADOW[ANG > 150] = SHADOW[ANG == 150]                         # a perfect sphere focuses sound at 180 (the "bright
                                                               # spot": 8 dB between the ears, not 24); heads don't
BANDS, Q, GAINS = np.array(T["bands"]), np.array(T["q"]), np.array(T["gains"])
RHO = np.array([0.5, -1.0, 0.5, -0.25, 0.25])                  # Brown & Duda, table I (samples at 44.1 kHz)
PA, PB = np.array([1.0, 5, 5, 5, 5]), np.array([2.0, 4, 7, 11, 13])
PD = np.array([1.0, 0.5, 0.5, 0.5, 0.5])
WALL, REFLECT = 1.25, 0.75                                     # walls stand a little outside the source's range
BOX = np.array([1.0, 1.2, 1.2])


# --- control rate ----------------------------------------------------------------------------------------------

def geometry(p):
    """Per control block: distance, direction, angle to each ear (left, right) in degrees, and how far out of the
    head the source is (0 at the centre, 1 from CLOSEST outwards)."""
    d = np.sqrt((p ** 2).sum(1))
    u = p / np.maximum(d, 1e-6)[:, None]
    out = np.clip(d / CLOSEST, 0, 1)
    out = out * out * (3 - 2 * out)
    deg = np.degrees(np.arccos(np.clip(np.stack([-u[:, 0], u[:, 0]], 1), -1, 1)))
    return d, u, deg, out


def lookup(tab, deg):
    """Linear in angle over ANG (0..180 by 10)."""
    i = np.clip((deg / 10).astype(int), 0, len(ANG) - 2)
    w = (deg / 10 - i)[..., None]
    return tab[i] * (1 - w) + tab[i + 1] * w


def near_field(d, deg):
    """Gain dB, shelf dB, corner Hz per ear."""
    x = np.interp(np.log(np.clip(d, DIST[0], DIST[-1])), np.log(DIST), np.arange(len(DIST)))
    k = np.clip(x.astype(int), 0, len(DIST) - 2)
    w = (x - k)[:, None, None]
    i = np.clip((deg / 10).astype(int), 0, len(ANG) - 2)
    v = (deg / 10 - i)[..., None]
    k = k[:, None]
    lo = NEAR[i, k] * (1 - v) + NEAR[i + 1, k] * v
    hi = NEAR[i, k + 1] * (1 - v) + NEAR[i + 1, k + 1] * v
    return lo * (1 - w) + hi * w


def delays(deg, radius):
    """Woodworth: seconds later than at the head's centre, per ear."""
    r = np.radians(deg)
    return np.where(deg < 90, -radius * np.cos(r), radius * (r - np.pi / 2)) / C


def bank(u):
    """The measured ears' bell gains, dB: (blocks, 2 ears, bells + 1)."""
    el = np.degrees(np.arcsin(np.clip(u[:, 2], -1, 1)))
    out = []
    for side in (1, -1):                                       # the table is the left ear; mirror for the right
        az = np.degrees(np.arctan2(side * u[:, 0], u[:, 1])) % 360
        e, a = (el + 90) / 15, az / 15
        i = np.clip(e.astype(int), 0, GAINS.shape[0] - 2)
        j = a.astype(int) % 24
        we, wa = (e - i)[:, None], (a - np.floor(a))[:, None]
        jn = (j + 1) % 24
        out.append((GAINS[i, j] * (1 - wa) + GAINS[i, jn] * wa) * (1 - we)
                   + (GAINS[i + 1, j] * (1 - wa) + GAINS[i + 1, jn] * wa) * we)
    return np.stack(out, 1)


def elevation(u):
    """Degrees around the ear axis, faded out straight to the side."""
    phi = np.degrees(np.arctan2(u[:, 2], np.maximum(np.abs(u[:, 1]), 1e-6)))
    side = np.clip(np.sqrt(np.maximum(1 - u[:, 0] ** 2, 0)) / 0.3, 0, 1)      # straight to the side "elevation" has no
    return phi * side * side * (3 - 2 * side)                                 # meaning: fade it, or it jumps there


def echoes(ux, phi, sr):
    """The classic ears' echo delays in samples: (blocks, 5). Eq. 8 in interaural coordinates; behind the head it
    mirrors the front (their measurements stop at the ears), and the shelf in `controls` tells the two apart."""
    lat = np.arcsin(np.clip(ux, -1, 1))
    return (PA * np.cos(lat / 2)[:, None] * np.sin(np.radians(PD * (90 - phi)[:, None])) + PB) * sr / 44100


def controls(p, ears, sr, fade, side=None):
    """side: the sine of the angle to the side, when it isn't p's own (the points Width spreads)."""
    d, u, deg, out = geometry(p)
    ux = u[:, 0] if side is None else side
    if side is not None:
        deg = np.degrees(np.arccos(np.clip(np.stack([-ux, ux], 1), -1, 1)))
    o = out[:, None]
    near = near_field(d, deg)
    radius = T["radius"] * ITD_SCALE if ears == "measured" else 0.0875
    dist = np.maximum(d, CLOSEST)
    level = dist ** (-fade)                                    # 1 at 1 m; fade 1 is 6 dB per doubling
    c = {"delay": BASE + (delays(deg, radius) + radius / C) * o * sr,
         "gain": level[:, None] * 10 ** (near[..., 0] * o / 20),
         "near_g": 10 ** (near[..., 1] * o / 20), "near_f": near[..., 2],
         "air_g": np.repeat((10 ** (-0.35 * np.maximum(dist - 1, 0) / 20))[:, None], 2, 1)}
    if ears == "measured":
        g = bank(u) * o[..., None]
        c["bells"] = g[..., :-1]
        c["gain"] = c["gain"] * 10 ** (g[..., -1] / 20)
        c["shade_g"], c["shade_f"] = np.ones_like(deg), np.full_like(deg, 1000.0)
        c["back"] = np.ones(len(d))
        c["echo"], c["echo_amt"] = np.zeros((len(d), 5)), np.zeros(len(d))
    else:
        s = lookup(SHADOW, deg)
        c["bells"] = np.repeat(CLASSIC_EQ * o[..., None], 2, 1)
        # the echoes add 4.2 dB of power up high in every direction: take it back (their "monaural compensation")
        c["shade_g"], c["shade_f"] = 10 ** ((s[..., 0] - 4.2) * o / 20), s[..., 1]
        c["back"] = 10 ** (-7.0 * np.clip(-u[:, 1], 0, 1) * out / 20)
        c["echo"], c["echo_amt"] = echoes(ux, elevation(u), sr), out
    return c


# The bells delay the lows a little themselves: this much of the fitted delay makes the total match the dummy head.
ITD_SCALE = 0.91
# Fixed tone, the same in every direction: makes the classic ears as neutral on average as the measured ones.
CLASSIC_EQ = np.array([0.1, 0.9, 0.7, -1.9, -2.7, -2.1, -1.3, -3.1, 1.1, 0.9, -0.3])


# --- audio rate ------------------------------------------------------------------------------------------------

@njit(cache=True)
def hermite(x, pos):
    i = int(np.floor(pos))
    f = pos - i
    n = len(x)
    a = x[i - 1] if 0 <= i - 1 < n else 0.0
    b = x[i] if 0 <= i < n else 0.0
    c = x[i + 1] if 0 <= i + 1 < n else 0.0
    d = x[i + 2] if 0 <= i + 2 < n else 0.0
    c1 = 0.5 * (c - a)
    c2 = a - 2.5 * b + 2 * c - 0.5 * d
    c3 = 0.5 * (d - a) + 1.5 * (b - c)
    return ((c3 * f + c2) * f + c1) * f + b


@njit(cache=True)
def shelf(x, g, w, s):
    """First-order shelf, 1 at DC and g at the top; w = tan(pi f / sr). Returns output, state."""
    k = w / (1 + w)
    v = (x - s) * k
    lp = v + s
    return lp + g * (x - lp), lp + v


@njit(cache=True)
def ear(x, delay, gain, near_g, near_w, shade_g, shade_w, back, back_w, air_g, air_w, echo, amt, rho, bells, gb, qb):
    n, nb = len(x), bells.shape[1]
    out = np.zeros(n)
    s1 = s2 = s3 = s4 = 0.0
    z1, z2 = np.zeros(nb), np.zeros(nb)
    for i in range(n):
        b = i // BLOCK
        t = (i - b * BLOCK) / BLOCK
        u = 1 - t
        at = i - (delay[b] * u + delay[b + 1] * t)
        y = hermite(x, at)
        a = amt[b] * u + amt[b + 1] * t
        if a > 0:
            for k in range(5):
                y += a * rho[k] * hermite(x, at - (echo[b, k] * u + echo[b + 1, k] * t))
        y, s1 = shelf(y, shade_g[b] * u + shade_g[b + 1] * t, shade_w[b] * u + shade_w[b + 1] * t, s1)
        y, s2 = shelf(y, near_g[b] * u + near_g[b + 1] * t, near_w[b] * u + near_w[b + 1] * t, s2)
        y, s3 = shelf(y, back[b] * u + back[b + 1] * t, back_w, s3)
        y, s4 = shelf(y, air_g[b] * u + air_g[b + 1] * t, air_w, s4)
        for k in range(nb):
            aa = bells[b, k] * u + bells[b + 1, k] * t             # 10^(dB/40)
            kk = 1 / (qb[k] * aa)
            v3 = y - z2[k]
            a1 = 1 / (1 + gb[k] * (gb[k] + kk))
            v1 = a1 * z1[k] + gb[k] * a1 * v3
            v2 = z2[k] + gb[k] * v1
            z1[k], z2[k] = 2 * v1 - z1[k], 2 * v2 - z2[k]
            y += kk * (aa * aa - 1) * v1
        out[i] = y * (gain[b] * u + gain[b + 1] * t)
    return out


def blocks(path, n, sr):
    """The path (n x 3 metres) at control rate, after the 20 ms glide every position knob has."""
    t = np.minimum(np.arange(n // BLOCK + 2) * BLOCK, n - 1)
    p = path[t].copy()
    k = 1 - np.exp(-BLOCK / (0.02 * sr))
    for _ in range(2):                                             # two one-poles: no corner in the movement
        for i in range(1, len(p)):
            p[i] = p[i - 1] + k * (p[i] - p[i - 1])
    return p


def warp(f, sr):
    return np.tan(np.pi * np.minimum(f, 0.45 * sr) / sr)


def place(x, p, ears, sr, fade=0.5):
    """Mono x at the control-rate positions p -> stereo."""
    c = controls(p, ears, sr, fade)
    out = [ear(x, c["delay"][:, e], c["gain"][:, e], c["near_g"][:, e], warp(c["near_f"][:, e], sr),
               c["shade_g"][:, e], warp(c["shade_f"][:, e], sr), c["back"], float(warp(2500.0, sr)),
               c["air_g"][:, e], float(warp(6000.0, sr)), c["echo"], c["echo_amt"], RHO,
               10 ** (c["bells"][:, e] / 40), warp(BANDS, sr), Q) for e in (0, 1)]
    return np.stack(out, 1)


# Height cue on top of the classic ears, after the measured dummy head (SADIE II D1): "up" lifts 7-8 kHz and cuts either
# side, "down" dulls the top. The classic echoes alone cut 8 kHz going up. dB straight up / straight down, by sin(elevation).
HEIGHT_F, HEIGHT_Q = np.array([4500.0, 8000.0, 11000.0]), np.array([1.2, 1.8, 1.6])
HEIGHT = 1.6                                                # picked by ear 2026-12-24 (1 = as measured)
HEIGHT_UP, HEIGHT_DOWN = np.array([-2.5, 12.0, -11.0]), np.array([-5.0, 0.0, -6.0])


def height(x, p, sr, strength=HEIGHT):
    """The height cue, the same for both ears: mono x, control-rate positions p -> mono."""
    _, u, _, o = geometry(p)
    g = (np.maximum(u[:, 2:3], 0) * HEIGHT_UP + np.maximum(-u[:, 2:3], 0) * HEIGHT_DOWN) * o[:, None] * strength
    one, none = np.ones(len(p)), np.zeros((len(p), 5))
    return ear(x, one * 0, one, one, one * 0.1, one, one * 0.1, one, 0.1, one, 0.1, none, one * 0, RHO,
               10 ** (g / 40), warp(HEIGHT_F, sr), HEIGHT_Q)


@njit(cache=True)
def tail(x, lens, g, damp, sr):
    """Eight-line feedback delay network, Householder mixing; stereo from alternating signs."""
    n, m = len(x), int(lens.max()) + 2
    buf, lp, w = np.zeros((8, m)), np.zeros(8), 0
    out = np.zeros((n, 2))
    for i in range(n):
        s = 0.0
        v = np.zeros(8)
        for k in range(8):
            lp[k] += damp * (buf[k, (w - lens[k]) % m] - lp[k])
            v[k] = lp[k] * g[k]
            s += v[k]
        for k in range(8):
            buf[k, w] = x[i] + v[k] - 0.25 * s
            out[i, k & 1] += v[k] * (1 if (k >> 1) & 1 else -1) * 0.5
        w = (w + 1) % m
    return out


def room(x, p, half, sr, fade=0.5):
    """Six wall reflections (mirror images) and a tail, for a room of half width `half` metres."""
    wall = BOX * half * WALL
    d0 = np.maximum(np.sqrt((p ** 2).sum(1)), CLOSEST)
    wet = np.zeros((len(x), 2))
    ones, none = np.ones(len(p)), np.zeros((len(p), 5))
    for axis in range(3):
        for side in (-1, 1):
            q = p.copy()
            q[:, axis] = 2 * side * wall[axis] - q[:, axis]
            d, _, deg, _ = geometry(q)
            s = lookup(SHADOW, deg)
            g = REFLECT * d ** (-fade) * (d0 / d) ** (1 - fade)     # true level relative to the direct sound
            lag = BASE + ((d - d0) / C)[:, None] * sr + (delays(deg, 0.0875) + 0.0875 / C) * sr
            for e in (0, 1):
                wet[:, e] += ear(x, lag[:, e], g, ones, ones * 0.1, 10 ** (s[:, e, 0] / 20), warp(s[:, e, 1], sr),
                                 ones, 0.1, ones * 0.5, float(warp(5000.0, sr)), none, none[:, 0], RHO,
                                 np.ones((len(p), 1)), np.full(1, 0.1), np.ones(1))
    size = np.clip(half / 3, 0.3, 4)
    lens = np.array([1031, 1187, 1373, 1549, 1753, 1931, 2137, 2311]) * size * sr / 48000
    rt = 0.25 + 0.35 * half ** 0.6
    g = 10 ** (-3 * lens / sr / rt)
    late = tail(x, lens.astype(np.int64), g, 0.45, sr)
    return wet, late * 0.35 * half ** (-fade)


# --- the device, as sphere.nitro runs it ---------------------------------------------

UP_F, UP_Q, UP_DB, DOWN_DB, FAR_DB = 8000.0, 1.2, 5.0, -4.0, -6.0         # Speakers mode's tone hints
TOP_F = 2500.0


def glide(values, n, sr):
    """Knobs (numbers or one per sample) -> per control block, after two 20 ms one-poles. Block b's knobs are reached at
    the start of block b + 1."""
    m = n // BLOCK + 2
    at = np.minimum(np.arange(m) * BLOCK, n - 1)
    k = 1 - np.exp(-BLOCK / (0.02 * sr))
    v = np.stack([np.broadcast_to(np.asarray(q, float), n)[at] for q in values], 1)
    out, a, b = np.empty((m + 1, v.shape[1])), v[0].copy(), v[0].copy()
    out[0] = v[0]
    for i in range(m):
        a = a + k * (v[i] - a)
        b = b + k * (a - b)
        out[i + 1] = b
    return out


def half_width(nf):
    return 0.4 * 50 ** (nf / 100)


def knobs_to_path(lr, fb, ud, nf, n, sr):
    """-100..100, Near/Far 0..100 -> metres per control block."""
    k = glide((lr, fb, ud, nf), n, sr)
    return k[:, :3] / 100 * BOX * half_width(k[:, 3])[:, None]


def mono_chain(x, back, air, sr):
    """What both ears share: darker behind, air."""
    n1, one = np.zeros((len(back), 5)), np.ones(len(back))
    return ear(x, one * 0, one, one, one * 0.1, one, one * 0.1, back, float(warp(TOP_F, sr)), air, float(warp(6000.0, sr)),
               n1, n1[:, 0], RHO, np.ones((len(back), 1)), np.full(1, 0.1), np.ones(1))


# The room (milestone 4). Six mirror images and a tail. Positions are latched every XF blocks and the taps crossfade to
# the new ones, so a moving or resized room never bends pitch.
SPREAD = np.radians(45)                                        # Width 100: left and right 45 degrees either side
LEAN = 0.8                                                     # how far the tail leans to the sound's side (1: all the way)
WET_E, WET_L = 0.75, 0.87                                       # power of reflections and tail against the direct sound, for
                                                               # `steady`: pink noise measures 1.0 and 1.16; a bit less,
                                                               # as bright sounds make a quieter tail
WETTER = 0.3                                                   # reflections and tail gain this power of the half-width:
                                                               # without it Near/Far would keep one dry/wet ratio
LINES = np.array([1031, 1187, 1373, 1549, 1753, 1931, 2137, 2311])       # samples at 48 kHz, before scaling
DIFF, DIFF_G = np.array([113, 337, 571]), 0.6                  # allpasses in front of the tail
LATE, EARLY_MAX = 5.5, 65000
FUSE = 0.045                                                   # s: echoes never come later than this, or they are heard one by
                                                               # one (live test 2026-12-24: "more like a short delay")
PRE = 0.012                                                    # s: the tail's delay never gets longer than this
HI = 0.45                                                      # the highs' decay time, as a share of the lows'


def soft(t, limit):
    return t / (1 + t / limit)


def room_gains(room):
    """Room 0..1 -> reflections, tail. The tail comes in late, so that the low half leaves drums clear (tuned on a drum
    loop, live test 2026-12-24)."""
    return room ** 0.9, 2 * room ** 2.2


def steady(d, half, room):
    """One gain over everything, so that Room changes the balance and not the loudness."""
    ge, gl = room_gains(room)
    return 1 / np.sqrt(1 + (np.maximum(d, CLOSEST) / half) ** 2 * half ** (2 * WETTER) * (WET_E * ge ** 2 + WET_L * gl ** 2))


def spread(ux, wide):
    """Sines of the side angles of the left and the right point: left always stays to the left, also behind you, and next
    to an ear both move inwards. (Turning them around the head instead, they cancelled at the side and overhead.)"""
    a = wide * SPREAD
    lat = np.arcsin(np.clip(ux, -1, 1))
    lat = np.clip(lat, a - np.pi / 2, np.pi / 2 - a)
    return np.sin(lat - a), np.sin(lat + a)

def xf_blocks(sr):
    return int(np.floor(32 * sr / 48000 + 0.5))


def whole(v):
    return np.floor(v + 0.5).astype(np.int64)


def room_targets(p, half, fade, room, speakers, sr):
    """Per latch: reflections' lags, gains and head shadows (latch, 6 images, 2 ears); the tail's lags and gains."""
    d0 = np.maximum(np.sqrt((p ** 2).sum(1)), CLOSEST)
    base = d0 ** (1 - fade) * half ** WETTER
    lag, gain = np.zeros((len(p), 6, 2), np.int64), np.zeros((len(p), 6, 2))
    sg, sw = np.ones((len(p), 6, 2)), np.full((len(p), 6, 2), 0.1)
    for axis in range(3):
        for n, side in enumerate((-1, 1)):
            q, im = p.copy(), axis * 2 + n
            q[:, axis] = 2 * side * BOX[axis] * half * WALL - q[:, axis]
            d, u, deg, _ = geometry(q)
            g = REFLECT / d * base
            extra = soft((d - d0) / C, FUSE) * sr
            if speakers:
                lag[:, im] = np.minimum(whole(BASE + extra), EARLY_MAX)[:, None]
                gain[:, im] = g[:, None] * np.sqrt(np.stack([1 - u[:, 0], 1 + u[:, 0]], 1))
            else:
                t = lookup(SHADOW, deg)
                lag[:, im] = np.minimum(whole(BASE + extra[:, None] + (delays(deg, 0.0875) + 0.0875 / C) * sr), EARLY_MAX)
                gain[:, im] = g[:, None]
                sg[:, im], sw[:, im] = 10 ** (t[..., 0] / 20), warp(t[..., 1], sr)
    size = np.clip(0.75 * half ** 0.4, 0.6, 1.8)
    lens = whole(LINES * size[:, None] * sr / 48000)
    rt = 0.7 * half ** 0.55 * (0.7 + 0.7 * room)
    norm = np.sqrt(size * 0.0345 / rt)                         # the tail's energy, whatever its length
    return {"lag": lag, "gain": gain, "sg": sg, "sw": sw, "lens": lens, "g": 10 ** (-3 * lens / sr / rt[:, None]), "gh": 10 ** (-3 * lens / sr / rt[:, None] / HI),
            "pre": whole(soft(half / C, PRE) * sr) + 2, "late": LATE / half * base * norm}


@njit(cache=True)
def room_run(x, xs, nx, lag, gain, sg, sw, lens, g, gh, pre, late, damp, diff):
    """x: mono, xs: left-right difference, already dulled. Latch j fades from row j to row j + 1 over nx samples."""
    n = len(x)
    m = lens.max() + 2
    buf, lp, st = np.zeros((8, m)), np.zeros(8), np.zeros((6, 2))
    ap = np.zeros((6, diff.max() + 1))
    out, tail = np.zeros((n, 2)), np.zeros((n, 2))
    v = np.zeros(8)
    for i in range(n):
        j = i // nx
        f = (i - j * nx) / nx
        for im in range(6):
            for e in range(2):
                a, b = i - lag[j, im, e], i - lag[j + 1, im, e]
                t = (1 - f) * gain[j, im, e] * (x[a] if a >= 0 else 0.0) + f * gain[j + 1, im, e] * (x[b] if b >= 0 else 0.0)
                y, st[im, e] = shelf(t, sg[j, im, e] * (1 - f) + sg[j + 1, im, e] * f,
                                     sw[j, im, e] * (1 - f) + sw[j + 1, im, e] * f, st[im, e])
                out[i, e] += y
        a, b = i - pre[j], i - pre[j + 1]
        z = (1 - f) * (x[a] if a >= 0 else 0.0) + f * (x[b] if b >= 0 else 0.0)
        zs = xs[i]
        for k in range(3):
            at = i % diff[k]
            w = z + DIFF_G * ap[k, at]
            z = ap[k, at] - DIFF_G * w
            ap[k, at] = w
            w = zs + DIFF_G * ap[3 + k, at]
            zs = ap[3 + k, at] - DIFF_G * w
            ap[3 + k, at] = w
        s = 0.0
        for k in range(8):
            a, b = (1 - f) * buf[k, (i - lens[j, k]) % m], f * buf[k, (i - lens[j + 1, k]) % m]
            r, h = g[j, k] * a + g[j + 1, k] * b, gh[j, k] * a + gh[j + 1, k] * b
            lp[k] += damp * (r - h - lp[k])                    # the lows' extra over the highs, low-passed
            v[k] = h + lp[k]
            s += v[k]
        lv = late[j] * (1 - f) + late[j + 1] * f
        for k in range(8):
            buf[k, i % m] = z + (-zs if k & 1 else zs) + v[k] - 0.25 * s
            tail[i, k & 1] += lv * v[k] * (0.5 if (k >> 1) & 1 else -0.5)
    return out, tail


def room_sound(x, xs, p, half, fade, room, speakers, sr):
    """Reflections and tail, before room_gains. x: mono, xs: difference (already times Width)."""
    xb = xf_blocks(sr)
    rows = np.minimum(np.concatenate([[0], np.arange(0, len(p) + xb, xb) + 1]), len(p) - 1)
    t = room_targets(p[rows], half[rows], fade[rows], room[rows], speakers, sr)
    dull, ones = 0.5 * 10 ** (-0.35 * half / 20), np.ones(len(p))
    return room_run(mono_chain(x, ones, dull, sr), mono_chain(xs, ones, dull, sr), xb * BLOCK, t["lag"], t["gain"], t["sg"], t["sw"],
                    t["lens"], t["g"], t["gh"], t["pre"], t["late"], 1 - np.exp(-2 * np.pi * 2500 / sr), whole(DIFF * sr / 48000))


def device(x, lr=0, fb=50, ud=0, nf=35, speakers=False, sr=48000, fade=50, room=0, width=0):
    """Stereo in, stereo out; knobs as on the panel. The mono part is one point; Width moves only the difference between
    left and right apart, so a mono input keeps its tone (two points would comb it)."""
    n = len(x)
    k = glide((lr, fb, ud, nf, fade, room, width), n, sr)
    half, fade, wide = half_width(k[:, 3]), k[:, 4] / 100, k[:, 6] / 100
    p = k[:, :3] / 100 * BOX * half[:, None]
    c = controls(p, "classic", sr, fade)
    d, u, _, o = geometry(p)
    one, none = np.ones(len(p)), np.zeros((len(p), 5))
    mid, side = x.mean(1), (x[:, 0] - x[:, 1]) / 2
    t = np.arange(n) / BLOCK
    out = np.zeros((n, 2))
    pan = k[:, 0] / 100
    level = np.maximum(d, CLOSEST) ** (-fade)
    up, down = 10 ** (UP_DB * np.maximum(u[:, 2], 0) * o / 40), 10 ** (DOWN_DB * np.maximum(-u[:, 2], 0) * o / 20)
    for part, sig in enumerate((mid, side)):
        if not sig.any():
            continue
        y = mono_chain(sig, c["back"], c["air_g"][:, 0], sr)
        if speakers:
            y = ear(y, one * BASE, one, one, one * 0.1, down, float(warp(TOP_F, sr)) * one, one, 0.1, one, 0.1, none, one * 0,
                    RHO, up[:, None], warp(np.array([UP_F]), sr), np.array([UP_Q]))
            if part:
                y = y * np.interp(t, np.arange(len(p)), level * wide * (1 - np.abs(pan)))
                out += np.stack([y, -y], 1)
                continue
            a = (pan + 1) * np.pi / 4
            for e, (g, far) in enumerate(((np.cos(a), np.maximum(pan, 0)), (np.sin(a), np.maximum(-pan, 0)))):
                out[:, e] += ear(y, one * 0, np.sqrt(2) * level * g, one, one * 0.1, 10 ** (FAR_DB * far / 20),
                                 float(warp(TOP_F, sr)) * one, one, 0.1, one, 0.1, none, one * 0, RHO, one[:, None],
                                 np.full(1, 0.1), np.ones(1))
            continue
        amt = np.interp(t, np.arange(len(p)), o)
        eq = ear(y, one * 0, one, one, one * 0.1, one, one * 0.1, one, 0.1, one, 0.1, none, one * 0, RHO,
                 np.tile(10 ** (CLASSIC_EQ / 40), (len(p), 1)), warp(BANDS, sr), Q)
        y = height(y + amt * (eq - y), p, sr)
        points = ((None, 1.0),) if part == 0 else zip(spread(u[:, 0], wide), (0.5, -0.5))
        if part:                                               # inside the head: plain left and right
            v = ear(y, one * BASE, level * wide * (1 - o), one, one * 0.1, one, one * 0.1, one, 0.1, one, 0.1, none, one * 0,
                    RHO, one[:, None], np.full(1, 0.1), np.ones(1))
            out += np.stack([v, -v], 1)
        for sine, share in points:
            cq = controls(p, "classic", sr, fade, sine)
            for e in (0, 1):
                out[:, e] += share * ear(y, cq["delay"][:, e], cq["gain"][:, e], cq["near_g"][:, e], warp(cq["near_f"][:, e], sr),
                                         cq["shade_g"][:, e], warp(cq["shade_f"][:, e], sr), one, 0.1, one, 0.1, cq["echo"],
                                         cq["echo_amt"], RHO, np.ones((len(p), 1)), np.full(1, 0.1), np.ones(1))
    if np.any(np.asarray(room) > 0):
        wide_t = np.interp(t, np.arange(len(p)), wide)
        ge, gl = room_gains(k[:, 5] / 100)
        lean = LEAN * (pan if speakers else u[:, 0] * o)
        e, l = room_sound(mid, side * wide_t, p, half, fade, k[:, 5] / 100, speakers, sr)
        for j, sign in ((0, -1), (1, 1)):
            out[:, j] += e[:, j] * np.interp(t, np.arange(len(p)), ge) + l[:, j] * np.interp(t, np.arange(len(p)), gl) * \
                np.interp(t, np.arange(len(p)), np.sqrt(1 + sign * lean))
        out *= np.interp(t, np.arange(len(p)), steady(d, half, k[:, 5] / 100))[:, None]
    return out
