"""The Grid converters (down.nitro, up.nitro) in Python, sample for sample as gen_grid.py writes them.

One channel; the Nitro runs the same arithmetic on both lanes of an f32<2>. test_grid.py checks the responses.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common"))
import halfband as hb  # noqa: E402


class Chain:
    """halfband._chain: alternating allpass sections over the pair (a, b), state x, y per coefficient."""

    def __init__(self, coefs):
        self.c = list(coefs)
        self.x = [0.0] * len(self.c)
        self.y = [0.0] * len(self.c)

    def run(self, a, b):
        c, x, y = self.c, self.x, self.y
        for i in range(0, len(c), 2):
            t = (a - y[i]) * c[i] + x[i]
            x[i], y[i], a = a, t, t
            t = (b - y[i + 1]) * c[i + 1] + x[i + 1]
            x[i + 1], y[i + 1], b = b, t, t
        return a, b


def _down(chain, a, b):
    s0, s1 = chain.run(b, a)       # halfband.down: s0 = b, s1 = a
    return 0.5 * (s0 + s1)


def _up(chain, v):
    return chain.run(v, v)         # halfband.up: e = o = v; returns (earlier, later)


def down(grid: np.ndarray) -> np.ndarray:
    """4x-rate samples (length a multiple of 4, earliest first) -> project-rate samples."""
    sa, sb = Chain(hb.COEFS), Chain(hb.COEFS_FIRST)
    g = np.clip(np.nan_to_num(grid.astype(float)), -100.0, 100.0)
    out = np.empty(len(g) // 4)
    for n in range(len(out)):
        x0, x1, x2, x3 = g[4 * n:4 * n + 4]
        out[n] = _down(sb, _down(sa, x0, x1), _down(sa, x2, x3))
    return out


def up(base: np.ndarray) -> np.ndarray:
    """Project-rate samples -> 4x-rate samples (4 per input, earliest first)."""
    ub, ua = Chain(hb.COEFS_FIRST), Chain(hb.COEFS)
    out = np.empty(4 * len(base))
    for n, w in enumerate(np.clip(np.nan_to_num(base.astype(float)), -1e4, 1e4)):
        e, o = _up(ub, w)
        out[4 * n:4 * n + 2] = _up(ua, e)
        out[4 * n + 2:4 * n + 4] = _up(ua, o)
    return out


def tone_level(signal: np.ndarray, freq: float, rate: float, skip: int) -> float:
    """Amplitude of the sine at freq in signal[skip:] (least squares), as a linear gain."""
    s = signal[skip:]
    t = np.arange(len(s)) / rate
    basis = np.stack([np.sin(2 * np.pi * freq * t), np.cos(2 * np.pi * freq * t)], axis=1)
    coef, *_ = np.linalg.lstsq(basis, s, rcond=None)
    return float(np.hypot(*coef))


def tone_phase(signal: np.ndarray, freq: float, rate: float, skip: int) -> float:
    s = signal[skip:]
    t = (np.arange(len(s)) + skip) / rate
    basis = np.stack([np.sin(2 * np.pi * freq * t), np.cos(2 * np.pi * freq * t)], axis=1)
    (a, b), *_ = np.linalg.lstsq(basis, s, rcond=None)
    return float(np.arctan2(b, a))
