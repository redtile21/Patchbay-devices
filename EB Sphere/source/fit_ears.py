"""Fits the tables ref.py uses (writes ears.json). DESIGN.md, milestone 1.

sphere:   exact rigid-sphere solution (Duda & Martens 1998) -> first-order shelf per ear angle (head shadow, far
          field) and gain + shelf per angle and distance (near field; the filter structure of Spagnol et al. 2012).
measured: SADIE II subject D1 (KU100 dummy head), University of York, Apache License 2.0 -> gains of a fixed bank
          of bells per direction, plus a head radius for the time difference.

Run: uv run --no-project --with numpy --with scipy --with h5py python fit_ears.py <D1_48K_24bit_256tap_FIR_SOFA.sofa>
"""
import json
import sys
from pathlib import Path

import h5py
import numpy as np
from scipy.optimize import least_squares
from scipy.special import eval_legendre, spherical_jn, spherical_yn

C, A = 343.0, 0.0875
ANGLES = np.arange(0, 181, 10.0)
DIST = np.array([0.2, 0.25, 0.32, 0.4, 0.55, 0.8, 1.2, 2.0, 4.0, 10.0])       # metres
BANDS = np.array([250, 700, 1250, 2000, 3000, 4200, 5600, 7200, 9000, 11200, 14000.0])
Q = np.array([0.7, 1.0, 1.4, 1.8, 2.2, 2.6, 3.0, 3.2, 3.4, 3.4, 2.6])
AZ, EL = np.arange(0, 360, 15.0), np.arange(-90, 91, 15.0)


def db(v):
    return 20 * np.log10(np.maximum(np.abs(v), 1e-9))


def sphere(rho, mu, deg, n=70):
    """Pressure at the ear over free-field pressure at the head's centre."""
    m = np.arange(n)
    with np.errstate(all="ignore"):
        h = spherical_jn(m, mu * rho) + 1j * spherical_yn(m, mu * rho)
        d = spherical_jn(m, mu, True) + 1j * spherical_yn(m, mu, True)
        t = (2 * m + 1) * eval_legendre(m, np.cos(np.radians(deg))) * h / d
    return -rho / mu * np.exp(-1j * mu * rho) * t[np.isfinite(t)].sum()


def shelf_db(p, f):
    """1 at DC, gain p[0] dB at the top, corner exp(p[1]) Hz."""
    g, w = 10 ** (p[0] / 20), np.exp(p[1])
    return db((w + 1j * f * g) / (w + 1j * f))


def fit_shelf(f, y, start):
    r = least_squares(lambda p: shelf_db(p, f) - y, start, bounds=([-30, np.log(150)], [12, np.log(16000)]))
    return r.x, float(np.sqrt(np.mean(r.fun ** 2)))


def fit_sphere():
    f = np.geomspace(120, 14000, 40)
    mu = 2 * np.pi * f * A / C
    far = np.array([[db(sphere(1e3, m, t)) for m in mu] for t in ANGLES])
    dc = [db(sphere(1e3, 0.02, t, 6)) for t in ANGLES]
    shadow, near, e1, e2 = [], [], [], []
    for i, t in enumerate(ANGLES):
        p, e = fit_shelf(f, far[i] - dc[i], [6 - t / 12, np.log(1200)])
        shadow.append([p[0], np.exp(p[1])])
        e1.append(e)
        row = []
        for d in DIST:
            g0 = db(sphere(d / A, 0.02, t, 25)) - dc[i]
            y = np.array([db(sphere(d / A, m, t)) for m in mu]) - far[i] - g0
            p, e = fit_shelf(f, y, [y[-1], np.log(2000)])
            row.append([g0, p[0], np.exp(p[1])])
            e2.append(e)
        near.append(row)
    print("sphere shelf rms dB: far", np.round(e1, 1), " near max %.2f" % max(e2))
    return shadow, near


def bell_db(f, f0, q, gain, sr=48000.0):
    """Magnitude of the trapezoidal SVF bell (Simper), as ref.py runs it."""
    a = 10 ** (gain / 40)
    g = np.tan(np.pi * f0 / sr)
    s = 1j * np.tan(np.pi * f / sr) / g
    k = 1 / (q * a)
    return db(1 + k * (a * a - 1) * s / (s * s + k * s + 1))


def smooth(f, mag2, grid, octs):
    """Power average over a band octs wide."""
    out = np.empty((mag2.shape[0], len(grid)))
    for i, g in enumerate(grid):
        w = np.exp(-0.5 * (np.log2(np.maximum(f, 1) / g) / (octs / 2)) ** 2)
        out[:, i] = mag2 @ w / w.sum()
    return 10 * np.log10(out)


def fit_measured(path):
    h = h5py.File(path)
    ir, pos, sr = h["Data.IR"][:], h["SourcePosition"][:], float(h["Data.SamplingRate"][0])
    az, el = np.radians(pos[:, 0]), np.radians(pos[:, 1])
    xyz = np.stack([-np.sin(az) * np.cos(el), np.cos(az) * np.cos(el), np.sin(el)], 1)      # right, front, up
    # time difference: cross-correlation of the ears below 3 kHz, 16x interpolated
    n, up = 1024, 16
    fq = np.fft.rfftfreq(n, 1 / sr)
    s = np.fft.rfft(ir, n) * (fq < 3000)
    x = np.fft.irfft(s[:, 0] * np.conj(s[:, 1]), n * up)
    lag = np.argmax(x, 1)
    lag = np.where(lag > n * up / 2, lag - n * up, lag) / (sr * up)       # left later than right: positive
    lat = np.arcsin(np.clip(xyz[:, 0], -1, 1))
    model = (np.sin(lat) + lat) / C
    ok = np.abs(lag) < 0.0011
    radius = float((lag[ok] @ model[ok]) / (model[ok] @ model[ok]))
    print("time difference: radius %.4f m, residual rms %.0f us, outliers %d" %
          (radius, 1e6 * np.std(lag[ok] - radius * model[ok]), (~ok).sum()))
    # left ear, with the right ear mirrored in
    f = np.fft.rfftfreq(n, 1 / sr)
    grid = np.geomspace(150, 15500, 80)
    left, right = (smooth(f, np.abs(np.fft.rfft(ir[:, e], n)) ** 2, grid, 1 / 6) for e in (0, 1))
    ref = np.median(left[:, grid < 300])
    left, right = left - ref, right - ref
    mirror = xyz * [-1, 1, 1]

    def target(v):
        def at(p, m):
            dot = p @ v
            i = np.argsort(-dot)[:6]
            w = 1 / (np.arccos(np.clip(dot[i], -1, 1)) + np.radians(1.5)) ** 2
            return w @ m[i] / w.sum()
        return (at(xyz, left) + at(mirror, right)) / 2

    gains = np.zeros((len(EL), len(AZ), len(BANDS) + 1))
    err, raw = [], []
    unit = np.stack([bell_db(grid, b, q, 6.0) / 6 for b, q in zip(BANDS, Q)] + [np.ones_like(grid)], 1)
    for i, e in enumerate(np.radians(EL)):
        for j, a in enumerate(np.radians(AZ)):                      # azimuth clockwise from the front
            t = target(np.array([np.sin(a) * np.cos(e), np.cos(a) * np.cos(e), np.sin(e)]))
            g = np.zeros(len(BANDS) + 1)
            lam = 0.35
            for _ in range(8):
                y = sum(bell_db(grid, b, q, v) for b, q, v in zip(BANDS, Q, g)) + g[-1]
                step = np.linalg.solve(unit.T @ unit + lam * np.eye(len(g)), unit.T @ (t - y) - lam * g)
                g = np.clip(g + 0.8 * step, -20, 15)
            y = sum(bell_db(grid, b, q, v) for b, q, v in zip(BANDS, Q, g)) + g[-1]
            gains[i, j] = g
            err.append(np.sqrt(np.mean((y - t) ** 2)))
            raw.append(np.sqrt(np.mean((t - t.mean()) ** 2)))
    print("measured: rms before %.1f dB, after the bank mean %.2f, worst %.1f dB" % (np.mean(raw), np.mean(err), max(err)))
    return radius, gains


if __name__ == "__main__":
    shadow, near = fit_sphere()
    radius, gains = fit_measured(sys.argv[1])
    out = {"credit": "measured ears: SADIE II D1 (KU100), University of York, Apache License 2.0; modified (fitted)",
           "angles": ANGLES.tolist(), "dist": DIST.tolist(), "shadow": shadow, "near": near, "radius": radius,
           "bands": BANDS.tolist(), "q": Q.tolist(), "az": AZ.tolist(), "el": EL.tolist(), "gains": gains.tolist()}
    (Path(__file__).parent / "ears.json").write_text(
        json.dumps(out, default=float, separators=(",", ":")).replace("],[", "],\n["))
