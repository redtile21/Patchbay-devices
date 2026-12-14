"""Render the Python reference (source/ref.py) over a saw playing a C major scale while Frequency sweeps 0 -> 100 %
(20 Hz -> 20 kHz on the display), like the live bounces. Writes 24-bit WAVs to build/renders/.
Run: uv run --with numpy python design/render_audio.py [table ...]   (table paths relative to ~/dev/WT Wavetables/Filters)"""
from __future__ import annotations

import math
import struct
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "source"))
import ref  # noqa: E402
from test_dsp import read_wt, frame_at  # noqa: E402

SR = 48000
FILTERS = Path.home() / "dev/WT Wavetables/Filters"
OUT = HERE.parent / "build" / "renders"


def saw_scale(seconds: float) -> np.ndarray:
    """Band-limited saw (PolyBLEP), C4 major scale up and down, one note per half second."""
    notes = [60, 62, 64, 65, 67, 69, 71, 72, 71, 69, 67, 65, 64, 62, 60, 60, 60, 60]
    n = int(seconds * SR)
    y = np.zeros(n)
    ph = 0.0
    for i in range(n):
        f = 440 * 2 ** ((notes[min(i // (SR // 2), len(notes) - 1)] - 69) / 12)
        dt = f / SR
        ph += dt
        if ph >= 1:
            ph -= 1
        v = 2 * ph - 1
        if ph < dt:
            t = ph / dt
            v -= t + t - t * t - 1
        elif ph > 1 - dt:
            t = (ph - 1) / dt
            v -= t * t + t + t + 1
        y[i] = 0.25 * v
    return np.stack([y, y], 1)


def write_wav(path: Path, x: np.ndarray):
    x = np.clip(x, -1, 1)
    pcm = (x * 8388607).astype("<i4")
    data = b"".join(int(v).to_bytes(4, "little", signed=True)[:3] for v in pcm.reshape(-1))
    with open(path, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVE")
        f.write(b"fmt " + struct.pack("<IHHIIHH", 16, 1, 2, SR, SR * 6, 6, 24))
        f.write(b"data" + struct.pack("<I", len(data)) + data)


def render(table: str, seconds: float = 8.7, position: float = 0.0, res: float = 0.0):
    frames = read_wt(FILTERS / f"{table}.wt")
    wf = ref.WaveFilter(SR)
    for s in range(ref.S):                       # cache filled as the scan would leave it
        wf.cache[s] = frame_at(frames, s / (ref.S - 1))
        wf.valid[s] = True
        wf.version[s] = 1
    x = saw_scale(seconds)
    n = len(x)
    y = np.zeros_like(x)
    for i in range(n):
        p = dict(position=position, freq=min(i / (n - 1), 1.0), depth=1.0, res=res, mix=1.0, output=0.0,
                 invert=False, autogain=False)
        y[i] = wf.tick(x[i], 0.0, (0, 0), p)
    name = f"{Path(table).name} pos {position:.2f} res {res:.2f}.wav"
    write_wav(OUT / name, y)
    return OUT / name


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    tables = sys.argv[1:] or ["Classic/Fat Q Lowpass", "Combs/Mega Comb", "Formants/Bright Vowels"]
    for t in tables:
        print(render(t))
