"""Plays each preset (the built files once they exist) through ref.py's model, which test_nitro.py proves equal to the device.
uv run --no-project --with numpy --with numba python test_presets.py   (ends PRESET_TESTS_OK)"""
import sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "source")]
import ref
from presets import PRESETS
SR, N = 48000, 48000 * 4
KEY = {"POS_X": "lr", "POS_Y": "fb", "POS_Z": "ud", "NEAR_FAR": "nf", "ROOM": "room", "WIDTH": "width", "FADE": "fade"}
DEFAULT = {"POS_X": 0, "POS_Y": 50, "POS_Z": 0, "NEAR_FAR": 35, "ROOM": 30, "WIDTH": 30, "FADE": 50, "OUTPUT": 0, "SPEAKERS": False}
f = np.fft.rfftfreq(N, 1 / SR)
K = 10 ** (4 / 20 * (f ** 2 / (f ** 2 + 1700 ** 2))) * f ** 2 / (f ** 2 + 38 ** 2)      # about BS.1770's weighting


def loud(x):
    y = np.fft.irfft(np.fft.rfft(x, axis=0) * K[:, None], N, axis=0)[SR // 2:]
    return 10 * np.log10((y ** 2).sum(1).mean())


def material():
    t, rng = np.arange(N) / SR, np.random.default_rng(5)
    band = lambda x, lo, hi: np.fft.irfft(np.fft.rfft(x) * ((f > lo) & (f < hi)), N)
    saw = lambda f0: 2 * ((f0 * t) % 1) - 1
    voice = (band(saw(180), 150, 900) + .5 * band(saw(180), 1800, 3500) + .25 * band(rng.standard_normal(N), 4000, 12000)) * np.exp(-((t % .5) / .25))
    kick = np.sin(40 * np.exp(-(t % .5) * 30)) * np.exp(-(t % .5) * 12)
    hat = band(rng.standard_normal(N), 6000, 16000) * np.exp(-((t % .125) / .03)) * .3
    snare = band(rng.standard_normal(N), 200, 9000) * np.exp(-(((t + .5) % 1) / .08)) * .5
    pad = [band(sum(saw(q * d) for q in (220, 277.2, 329.6)), 100, 6000) for d in (1.003, .997)]
    m = {"voice": np.stack([voice, voice], 1), "drums": np.stack([kick + snare + hat, kick + snare + np.roll(hat, 900)], 1), "pad": np.stack(pad, 1)}
    return {k: v * .5 / abs(v).max() for k, v in m.items()}


def values(name):
    try:
        import make_presets as mp
        return mp.values_of(mp.decode(HERE / f"{name}.bwpreset"))
    except (ImportError, OSError, __import__("subprocess").CalledProcessError):
        return {**DEFAULT, **PRESETS[name]}


bad = []
for name in PRESETS:
    v, row = values(name), []
    for kind, x in material().items():
        y = ref.device(x, speakers=bool(v["SPEAKERS"]), sr=SR, **{k: float(v[i]) for i, k in KEY.items()}) * 10 ** (v["OUTPUT"] / 20)
        row.append((kind, loud(y) - loud(x), 20 * np.log10(abs(y).max())))
    mean = np.mean([r[1] for r in row])
    ok = (abs(mean) < 1 or name == "Init") and max(r[2] for r in row) < -.5
    bad += [] if ok else [name]
    print(f"{'pass' if ok else 'FAIL'}  {name:14s} louder by {mean:+.1f} dB  " + "  ".join(f"{k} {d:+.1f} (peak {p:.1f})" for k, d, p in row))
print("PRESET_TESTS_OK" if not bad else f"FAILED: {bad}")
sys.exit(bool(bad))
