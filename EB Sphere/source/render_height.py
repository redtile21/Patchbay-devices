"""Listening files for the height cue: today's ears, with the height cue, and with a stronger one; loudness matched.
Run: uv run --no-project --with numpy --with numba python render_height.py <out folder>"""
import html
import sys
from pathlib import Path

import numpy as np

import ref
from render import SR, bursts, drums, loudness, pluck, polar, save, voice

LABEL = {"X": ("with height cue", 1.0), "Y": ("as in the device today", 0.0), "Z": ("stronger height cue", 1.6)}
SECS = 12


def wave_(n, lo, hi, turns=2):
    return lo + (hi - lo) * (0.5 - 0.5 * np.cos(np.linspace(0, 2 * np.pi * turns, n)))


def rise(az):
    return lambda n, z: polar(np.full(n, az), wave_(n, -45, 75), np.full(n, 1.3))


def steps(n, z):
    k = (np.arange(n) / SR // 2).astype(int) % 3
    return polar(np.full(n, 0.0), np.array([-45.0, 0.0, 60.0])[k], np.full(n, 1.3))


def knob(n, z):
    """The device at its defaults, Down/Up swept from end to end; z is how far up 100 reaches."""
    return 0.4 * 50 ** 0.35 * np.stack([np.zeros(n), np.full(n, 0.5 * 1.2), z * wave_(n, -1, 1)], 1)


SCENES = [
    ("1 Down and up, noise", "Straight ahead: starts low, rises almost overhead, sinks again. Twice.", bursts, rise(0.0)),
    ("2 Down and up, voice", "The same path with a voice.", voice, rise(0.0)),
    ("3 Down and up, drums", "The same path with drums, to your front right.", drums, rise(40.0)),
    ("4 Three heights, noise", "Jumps every 2 seconds: low, level, high, low, level, high.", bursts, steps),
    ("5 The Down-Up knob, plucks", "The device's knob from -100 to 100 and back, twice. X and Z also reach higher than today.", pluck, knob),
]

if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, what, source, path in SCENES:
        x = source(SECS)
        n = len(x)
        x = x * np.minimum(1, np.minimum(np.arange(n), n - np.arange(n)) / (0.02 * SR))
        y = {}
        for k, (_, strength) in LABEL.items():
            p = ref.blocks(path(n, 1.2 if strength else 0.6), n, SR)
            y[k] = ref.place(ref.height(x, p, SR, strength), p, "classic", SR)
        gain = {k: 10 ** ((-20 - loudness(v)) / 20) for k, v in y.items()}
        trim = min(1, 0.89 / max(np.abs(v * gain[k]).max() for k, v in y.items()))
        for k, v in y.items():
            assert np.isfinite(v).all()
            save(out / f"{name} - {k}.wav", v * gain[k] * trim)
        print(f"{name:30s}", " ".join(f"{k} {loudness(v * gain[k] * trim):.2f} dB" for k, v in y.items()), f"trim {20 * np.log10(trim):.1f} dB")
        rows.append((name, what))
    (out / "key.txt").write_text("\n".join(f"{k} = {v[0]}" for k, v in LABEL.items()) + "\n")
    items = "\n".join(f'<li data-name="{html.escape(a)}"><h2>{html.escape(a)}</h2><p>{html.escape(b)}</p></li>' for a, b in rows)
    (out / "index.html").write_text((Path(__file__).parent / "player_height.html").read_text().replace("<!-- SCENES -->", items))
