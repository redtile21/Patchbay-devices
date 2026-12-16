"""EB TableShaper's own wavetables: the shaper tables the factory presets carry.

    uv run --with numpy python tables.py [OUT_DIR]     # default: ../tables

A frame is a transfer curve: point i is the output for input -1 + 2 i / 2047 (ref.py, "the curve"). Every table starts
at or near the clean line (frame 0) and grows stronger towards the last frame, so Position is the amount. The shapes
are WigTable's (patchbay-mods `wigtable/src/.../core/ShaperShape.java`): soft clip, hard clip, asymmetric saturation,
triangle fold, sine fold, rectify, Chebyshev harmonics, quantize. Each frame is sampled from its formula (not
interpolated), so the device's linear readout and ADAA2 see the exact curve.

The files are float32 .wt ("vawt", flags 0, as Bitwig and WigTable read them), 128 frames of 2048: one frame per step
of the device's Position cache (EB WaveFilter's tables.py).
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

import numpy as np

NPT = 2048
FRAMES = 128
X = -1.0 + 2.0 * np.arange(NPT) / (NPT - 1)


def soft(x, g):
    """tanh(g x) / tanh(g): the line as g -> 0, a soft clip as g grows."""
    g = max(g, 1e-4)
    return np.tanh(g * x) / np.tanh(g)


def tri_fold(v):
    """Triangle folding: v reflected back into -1..1 as often as needed."""
    return 1.0 - np.abs(np.mod(v + 1.0, 4.0) - 2.0)


def soft_to_fold(m):
    """The first half saturates (tanh, gain 0 to 5), the second folds that curve (gain 1 to 4): clean, warm, folded."""
    a = min(m / 0.5, 1.0)
    b = max(0.0, (m - 0.5) / 0.5)
    return tri_fold((1.0 + 3.0 * b) * soft(X, 5.0 * a))


def tube(m):
    """Asymmetric saturation: tanh of the input shifted by a growing bias, re-centred and scaled to full height, so
    one side flattens before the other (even harmonics)."""
    g = 0.001 + 4.0 * m
    b = 0.6 * m
    y = np.tanh(g * (X + b)) - np.tanh(g * b)
    return y / np.max(np.abs(y))


def hard(m):
    """Hard clip at t = 1 - 0.98 m, scaled back to full scale: clean to almost a square."""
    t = 1.0 - 0.98 * m
    return np.clip(X, -t, t) / t


def sine_fold(m):
    """sin(pi/2 (1 + 7 m) x): a gentle sine shaper that folds smoothly as it rises (8 half-waves at the end)."""
    return np.sin(0.5 * np.pi * (1.0 + 7.0 * m) * X)


def rectify(m):
    """The negative half turned by 1 - 2 m: the line, then half-wave (50 %), then full-wave (100 %, an octave up)."""
    return np.where(X < 0.0, (1.0 - 2.0 * m) * X, X)


def chebyshev(m):
    """Chebyshev polynomials T1 (the line) to T7, crossfaded: a full-scale sine comes out as one harmonic, 1st to 7th."""
    f = m * 6.0
    k = min(int(np.floor(f)), 5)
    w = f - k
    a = np.cos((k + 1) * np.arccos(X))
    b = np.cos((k + 2) * np.arccos(X))
    return a + w * (b - a)


def quantize(m):
    """A staircase of L levels each side of 0, from 256 (clean) down to 2: bit reduction (round(x L) / L)."""
    levels = 256.0 * (2.0 / 256.0) ** m
    return np.clip(np.round(X * levels) / levels, -1.0, 1.0)


TABLES = {
    "Soft to Fold": soft_to_fold,
    "Tube Asym": tube,
    "Hard to Square": hard,
    "Sine Fold": sine_fold,
    "Rectifier": rectify,
    "Harmonic Morph": chebyshev,
    "Bit Steps": quantize,
}


def frames(fn):
    return np.array([fn(f / (FRAMES - 1)) for f in range(FRAMES)], dtype=np.float32)


def write_wt(path: Path, data: np.ndarray):
    path.write_bytes(b"vawt" + struct.pack("<IHH", NPT, len(data), 0) + data.astype("<f4").tobytes())


def main(out_dir=None):
    out = Path(out_dir) if out_dir else Path(__file__).resolve().parent.parent / "tables"
    out.mkdir(parents=True, exist_ok=True)
    for name, fn in TABLES.items():
        data = frames(fn)
        assert np.all(np.isfinite(data)) and np.max(np.abs(data)) <= 1.0 + 1e-6, name
        write_wt(out / f"{name}.wt", data)
        print(f"{name}: frame 0 off the line by {np.max(np.abs(data[0] - X)):.4f}")


if __name__ == "__main__":
    main(*sys.argv[1:])
