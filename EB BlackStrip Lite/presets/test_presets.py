"""Plays each built preset through the device's own code (source/test_dsp.py) on material made for it, peaking at -6 dBFS.
Run: uv run -q --with numpy python test_presets.py [preset ...]   (ends PRESET_TESTS_OK; needs clang and the built presets)"""
import sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "source")]
import make_presets as mp
from test_dsp import ALL, SR, SPEC, check, db, fails, music, run  # noqa: F401

PORT = {d[1]: d[7] for d in SPEC["decimals"]} | {c[1]: c[5] for c in SPEC["choices"]} | {t[1]: t[4] for t in SPEC["toggles"]}
N = 8 * SR
t = np.arange(N) / SR
rng = np.random.default_rng(5)


def saw(f, top=16000):
    ph = 2 * np.pi * np.cumsum(np.broadcast_to(f, N)) / SR
    return sum(np.sin(k * ph) / k for k in range(1, int(top / np.max(f)) + 1))


def notes(fs, step):
    return np.asarray(fs, float)[(t / step).astype(int) % len(fs)]


def env(step, a, d):
    k = t % step
    return np.minimum(k / a, 1) * np.exp(-k / d)


def band(x, f0, bw):
    F = np.fft.rfft(x); f = np.fft.rfftfreq(N, 1 / SR)
    return np.fft.irfft(F / (1 + ((f - f0) / bw) ** 2), N)


def material():
    st = lambda m, s=0.: np.stack([m + s, m - s], 1)
    noise = rng.standard_normal(N)
    v = saw(notes((196, 220, 247, 220), .7) * (1 + .006 * np.sin(2 * np.pi * 5.5 * t)), 9000)
    level = 10 ** (np.repeat(rng.uniform(-14, 0, 12), N // 12) / 20)          # an uneven singer
    vocal = (band(v, 600, 90) + .6 * band(v, 1200, 120) + .35 * band(v, 2800, 200)) * np.minimum(1, 8 * env(.7, .03, .5)) * level
    vocal += .15 * band(noise, 7000, 1500) * ((t % 1.4) < .09)
    bass = saw(notes((41.2, 41.2, 55, 49), .5), 1500) * env(.25, .004, .25)
    lead = saw(notes((440, 523, 659, 587), .25)) * env(.25, .005, .4)
    lead2 = saw(notes((440, 523, 659, 587), .25) * 1.004) * env(.25, .005, .4)
    ch = (220, 261.6, 329.6, 392)
    pl, pr = (band(sum(saw(f * d, 8000) for f in ch), 300, 900) for d in (1.003, .997))
    sw = .75 + .25 * np.sin(2 * np.pi * t / 4)
    gt = np.zeros(N)
    for i in range(16):
        for j, f in enumerate((110, 164.8, 220, 277.2, 329.6)):
            s = i * SR // 2 + j * 500; p = round(SR / f); b = rng.uniform(-1, 1, p); m = SR; y = np.zeros(m); y[:p] = b
            for q in range(p, m, p - 1):                      # Karplus-Strong, a period at a time
                e = min(q + p - 1, m); y[q:e] = .498 * (y[q - p:e - p] + y[q - p + 1:e - p + 1])
            gt[s:s + m] += y[:max(0, N - s)]
    dr = music(8, peak=1.)
    norm = lambda x: x * .5 / np.abs(x).max()
    out = {"Vocal": st(vocal), "Drums": dr, "Bass": st(bass), "Leads": st((lead + lead2) / 2, (lead - lead2) / 4),
           "Pads": np.stack([pl * sw, pr * sw], 1), "Guitar": st(gt)}
    out = {k: norm(x) for k, x in out.items()}
    out["Bus"] = norm(out["Drums"] + .6 * out["Bass"] + .5 * out["Vocal"] + .3 * out["Leads"] + .3 * out["Pads"] + .3 * out["Guitar"])
    out["Default"] = out["Bus"]
    return out


def settings(name):
    kw = {}
    for i, v in mp.values_of(mp.decode(HERE / f"{name}.bwpreset")).items():
        kw[PORT[i]] = float(np.exp(v)) if PORT[i].endswith("_hz") else float(v)
    return kw


if __name__ == "__main__":
    mat = material()
    for name in sys.argv[1:] or mp.PRESETS:
        x, kw = mat[name], settings(name)
        run(x); before = run.lufs[-1, 1]
        y = run(x, **kw); after = run.lufs[-1, 1]
        gr, clip = run.disp[SR:, 2] * 40, run.disp[SR:, 3] * 40
        print(f"{name}: INT {before:.1f} -> {after:.1f} LUFS, peak {db(np.abs(x).max()):.1f} -> {db(np.abs(y).max()):.1f} dB, "
              f"reduction typical {np.median(gr):.1f}, most {gr.max():.1f}, clip most {clip.max():.1f} dB")
        if name == "Default":
            check("neutral", np.abs(y[6:] - x[:-6].astype(np.float32)).max() < 1e-6)
            continue
        check(f"loudness change {after - before:+.2f} LU", abs(after - before) < .75)
        check("the compressor works, gently", 1.5 < gr.max() < 9)
        y = run(np.clip(x * 2.5, -1.2, 1.2), **kw)
        check(f"8 dB hotter: peak {db(np.abs(y).max()):.2f} dBFS", db(np.abs(y).max()) <= -.0999)
    print("PRESET_TESTS_OK" if not fails else f"PRESET_TESTS_FAILED: {fails}")
    sys.exit(bool(fails))
