"""EB WaveFilter's own wavetables: the default table and the factory presets' tables.

    uv run --with numpy python tables.py [OUT_DIR]     # default: ../tables

How the device reads a frame (ref.curve_db): harmonic h's level is |X_h| * h (the frame's derivative), the loudest at
0 dB, and harmonic 20 sits at the Cutoff knob's frequency (harmonic h at h / 20 * Cutoff). A frame is therefore a
sawtooth (levels 1 / h) through the filter we want: X_h = H(h / 20) / (j h). Each frame gets the minimum phase of its
magnitude (the real cepstrum on a fine grid), so the frame looks like a filtered saw, Table Phase plays it as an
ordinary filter, and neighbouring frames (which Bitwig and the device blend in time) are in phase and don't cancel.

All responses are written in x = f / Cutoff, so the Cutoff knob is each table's corner (or its reference frequency, for
Flanger and Formant: true at Cutoff 400 Hz, where harmonic h is h * 20 Hz, 20 Hz to 20.5 kHz).

The files are float32 .wt ("vawt", flags 0, as Bitwig and WigTable read them), 128 frames of 2048: one frame per step
of the device's Position cache.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

import numpy as np

NPT = 2048
NH = NPT // 2 - 1          # harmonics 1..1023
FRAMES = 128
CORNER = 20.0              # the harmonic at the Cutoff knob's frequency
REF_HZ = 400.0             # Flanger and Formant: Cutoff at which their frequencies are as written
x = np.arange(1, NH + 1) / CORNER          # each harmonic as a multiple of Cutoff
s = 1j * x                                 # the analog frequency variable (s / w_cutoff)


def pole2(Q):
    return s * s + s / Q + 1.0


def lp2(Q=np.sqrt(0.5)):
    return 1.0 / pole2(Q)


def morph_lbh(m, Q=np.sqrt(0.5)):
    """The 2-pole state-variable morph: m 0 lowpass, 0.5 bandpass (0 dB peak), 1 highpass. The numerator blends
    1 -> s / Q -> s^2, so every step is a 12 dB/oct 2-pole filter with no notch on the way."""
    a = max(0.0, 1.0 - 2.0 * m)
    c = max(0.0, 2.0 * m - 1.0)
    b = 1.0 - a - c
    return (a + b * s / Q + c * s * s) / pole2(Q)


def notch(x0, Q, depth_db):
    """A 2-pole notch at x0 (multiple of Cutoff) whose bottom is depth_db (negative) down."""
    d = 10 ** (depth_db / 20)
    u = s / x0
    return (u * u + u * d / Q + 1.0) / (u * u + u / Q + 1.0)


def resonator(x0, bw):
    """An all-pole formant (2-pole resonator) at x0 with bandwidth bw (both multiples of Cutoff), 0 dB at DC."""
    u = s / x0
    return 1.0 / (u * u + u * (bw / x0) + 1.0)


def smooth(t):
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------------------------------------------- the tables
def lp_bp_hp(t):
    """Default: lowpass -> bandpass -> highpass, 12 dB/oct, Butterworth (Q 0.707), corner at Cutoff."""
    return morph_lbh(t)


def clean_to_driven(t):
    """A clean 12 dB lowpass turning into a driven, resonant 24 dB one: the second pole pair fades in (the slope goes
    from 12 to 24 dB/oct), the corner's resonance rises to +9 dB, and the lows thin out a little and a low-mid bump
    grows, as an overdriven ladder filter sounds (it is still a filter: add a saturator in the FX slot for real
    distortion)."""
    q = np.sqrt(0.5) + t ** 1.3 * 2.2
    h = lp2(q) * lp2(np.sqrt(0.5)) ** smooth(t)          # magnitude ** t: the second pair fades in smoothly
    bass = 1.0 - 0.35 * t * (1.0 / (1.0 + (x / 0.18) ** 2))   # up to -3.7 dB well below the corner
    body = 1.0 + 0.6 * t * np.exp(-0.5 * (np.log2(x / 0.35) / 0.6) ** 2)  # up to +4 dB around a third of Cutoff
    return h * bass * body


def neuro(t):
    """Six deep notches, spaced 1.45..2.1 apart (they spread as they rise), swept 2.5 octaves up from 0.3 x Cutoff,
    over a gentle 6 dB/oct roll-off above 8 x Cutoff: the moving-notch growl of neuro basses."""
    base = 0.3 * 2 ** (2.5 * t)
    ratio = 1.45 + 0.65 * t
    h = 1.0 / (1.0 + s / 8.0)
    for k in range(6):
        h = h * notch(base * ratio ** k, 2.2, -36.0)
    return h


def flanger(t):
    """A comb (delay with feedback, notches between the peaks), its delay falling from 2.5 to 0.4 ms at Cutoff 400 Hz
    (notch spacing 400 Hz to 2.5 kHz): Position is the flanger's sweep."""
    ms = 2.5 * (0.4 / 2.5) ** t
    tau = ms / 1000.0 * REF_HZ                 # the delay in periods of Cutoff
    z = np.exp(-2j * np.pi * x * tau)
    return (1.0 + z) / (1.0 - 0.55 * z)


VOWELS = {   # formant Hz and bandwidths (Peterson & Barney averages, adult male), F4 at 3.3 kHz
    "A": ((730, 1090, 2440, 3300), (90, 110, 160, 250)),
    "E": ((530, 1840, 2480, 3300), (70, 100, 150, 250)),
    "I": ((270, 2290, 3010, 3300), (60, 100, 150, 250)),
    "O": ((570, 840, 2410, 3300), (80, 90, 160, 250)),
    "U": ((300, 870, 2240, 3300), (60, 80, 150, 250)),
}
ORDER = "AEIOU"


def formant(t):
    """Vowels A -> E -> I -> O -> U at Cutoff 400 Hz: four formants in cascade (a vocal tract), formant frequencies
    and bandwidths glided on a log scale, each vowel held a little at its own place, with a lift above the
    first formant (12 dB/oct above 600 Hz) so the upper formants stay audible."""
    p = t * (len(ORDER) - 1)
    i = min(int(p), len(ORDER) - 2)
    f = p - i
    f = smooth(min(max((f - 0.15) / 0.7, 0.0), 1.0))     # hold 15% at each end of a glide
    (fa, ba), (fb, bb) = VOWELS[ORDER[i]], VOWELS[ORDER[i + 1]]
    h = np.ones_like(s)
    for k in range(4):
        F = np.exp((1 - f) * np.log(fa[k]) + f * np.log(fb[k])) / REF_HZ
        B = np.exp((1 - f) * np.log(ba[k]) + f * np.log(bb[k])) / REF_HZ
        h = h * resonator(F, B)
    return h * (1.0 + s / (600.0 / REF_HZ)) ** 2


TABLES = {
    "LP-BP-HP 12dB": lp_bp_hp,
    "Clean to Driven LP": clean_to_driven,
    "Neuro Notches": neuro,
    "Flanger Sweep": flanger,
    "Formant AEIOU": formant,
}


# ---------------------------------------------------------------------------------------------------- frames
def min_phase(mag, n=1 << 16):
    """mag at harmonics 1..NH -> the same magnitudes with their minimum phase, via the real cepstrum on an n-point
    grid (the response held flat below harmonic 1 and continued at its last slope above NH)."""
    g = np.arange(n // 2 + 1) * (NPT / n)        # grid bins in harmonics
    lm = np.log(np.maximum(mag, 1e-12))
    lh = np.log(np.arange(1, NH + 1))
    slope = np.polyfit(lh[-32:], lm[-32:], 1)[0]
    L = np.interp(np.log(np.maximum(g, 1.0)), lh, lm)
    top = g > NH
    L[top] = lm[-1] + slope * (np.log(g[top]) - lh[-1])
    c = np.fft.irfft(L, n)
    w = np.zeros(n)
    w[0] = 1.0
    w[1:n // 2] = 2.0
    w[n // 2] = 1.0
    H = np.exp(np.fft.rfft(c * w))
    step = n // NPT
    return H[np.arange(1, NH + 1) * step]


def frame(h):
    """A filter's response at harmonics 1..NH -> one frame: a sawtooth through it, minimum phase."""
    mag = np.abs(h)
    C = min_phase(mag / mag.max())               # what the device will see: |X_h| h with its phase
    X = np.zeros(NPT // 2 + 1, complex)
    X[1:NH + 1] = C / (1j * np.arange(1, NH + 1))
    return np.fft.irfft(X, NPT) * (NPT / 2)


def table(fn):
    frames = np.array([frame(fn(i / (FRAMES - 1))) for i in range(FRAMES)])
    return (frames / np.abs(frames).max() * 0.9).astype("<f4")


def write_wt(path, frames):
    path.write_bytes(b"vawt" + struct.pack("<IHH", NPT, len(frames), 0) + frames.tobytes())


def main(out=None):
    out = Path(out) if out else Path(__file__).resolve().parent.parent / "tables"
    out.mkdir(parents=True, exist_ok=True)
    for name, fn in TABLES.items():
        write_wt(out / f"{name}.wt", table(fn))
        print("wrote", out / f"{name}.wt")


if __name__ == "__main__":
    main(*sys.argv[1:])
