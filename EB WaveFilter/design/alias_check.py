"""How much does reading a raw (not band-limited) frame at N points per cycle disturb harmonics 1..64?
The wavetable LFO plays the table as stored; at phase k/N with N dividing the cycle size it returns stored samples."""
import numpy as np, sys
sys.path.insert(0, '.')
from model import read_wt
from pathlib import Path
ROOT = Path.home() / "Library/Application Support/Bitwig/Bitwig Studio/installed-packages/5.0/Bitwig/Essentials/Wavetables"
worst = {}
for N in (256, 512, 1024):
    errs = []
    for f in sorted(ROOT.rglob("*.wt")):
        frames = read_wt(f)
        size = frames.shape[1]
        if size % N: continue
        for fr in frames:
            true = np.abs(np.fft.rfft(fr))[1:65]
            got = np.abs(np.fft.rfft(fr[::size // N]))[1:65] * (size // N)
            top = true.max()
            if top <= 0: continue
            # error in dB at harmonics within 40 dB of the frame's loudest
            m = true > top * 0.01
            e = np.abs(20 * np.log10(np.maximum(got[m], 1e-9) / true[m]))
            errs.append((e.max(), f.relative_to(ROOT).as_posix()))
    errs.sort()
    a = np.array([x[0] for x in errs])
    print(f"N={N}: {len(a)} frames; harmonic error median {np.median(a):.2f} dB, 90% {np.percentile(a,90):.2f} dB, "
          f"99% {np.percentile(a,99):.2f} dB, worst {a[-1]:.1f} dB ({errs[-1][1]})")
