"""EB WaveFilter, prototype P1: a Python model of the whole signal path, checked before anything is built for Bitwig.

    table (.wt) -> oscillator at fs/N Hz (band-limited, frames crossfaded by Position, as Bitwig plays them)
                -> sliding DFT over one period: |X_1..64| -> smoothed band levels
    audio in    -> 64 TPT state-variable bandpasses (0 dB peak), band k at F * k^Stretch, alternating polarity
                   (or, with Invert, 64 cuts in series) -> make-up gain -> safety tanh -> out

Run:  uv run --with numpy python model.py            (all checks, about a minute)
      uv run --with numpy python model.py tables     (only the default-table survey)
"""
from __future__ import annotations

import glob
import os
import struct
import sys

import numpy as np

FS = 48000.0
N = 256                 # readout period in samples at 44.1/48 kHz (512 at 88.2/96 kHz)
K = 64                  # bands
BLOCK = 16              # coefficient refresh, samples
FACTORY = os.path.expanduser("~/Library/Application Support/Bitwig/Bitwig Studio/installed-packages/5.0/Bitwig/Essentials/Wavetables")
FLOOR = 1e-4            # below this frame energy the levels fall back to flat


# ---------------------------------------------------------------------------------------------------------- tables
def read_wt(path: str) -> np.ndarray:
    """A .wt ("vawt") file as frames x samples, float. Layout as WigTable's WtCodec."""
    b = open(path, "rb").read()
    if b[:4] != b"vawt":
        raise ValueError(f"{path}: not a vawt file")
    size, count, flags = struct.unpack_from("<IHH", b, 4)
    n = size * count
    if flags & 0x04:
        data = np.frombuffer(b, "<i2", n, 12).astype(float) / (32768.0 if flags & 0x08 else 16384.0)
    else:
        data = np.frombuffer(b, "<f4", n, 12).astype(float)
    return data.reshape(count, size)


def band_limited(frames: np.ndarray, n: int) -> np.ndarray:
    """Each frame resampled to n samples keeping only the harmonics below Nyquist at f0 = fs/n (what a
    mip-mapped oscillator plays at that pitch)."""
    spec = np.fft.rfft(frames, axis=1)
    keep = min(spec.shape[1], n // 2)
    out = np.zeros((frames.shape[0], n // 2 + 1), complex)
    out[:, 1:keep] = spec[:, 1:keep]          # no DC, nothing at Nyquist
    return np.fft.irfft(out, n, axis=1) * (n / frames.shape[1])


def harmonics(frames: np.ndarray) -> np.ndarray:
    """|X_1..K| per frame, scaled so a full-scale sine is 1."""
    spec = np.abs(np.fft.rfft(frames, axis=1)) * 2 / frames.shape[1]
    out = np.zeros((frames.shape[0], K))
    m = min(K, spec.shape[1] - 1)
    out[:, :m] = spec[:, 1:m + 1]
    return out


def oscillator(cycles: np.ndarray, position: np.ndarray) -> np.ndarray:
    """The oscillator's output at f0 = fs/N: one band-limited cycle per frame, neighbouring frames crossfaded
    in the time domain by Position (0..1), like Bitwig's index interpolation."""
    count = cycles.shape[0]
    idx = np.clip(position, 0, 1) * (count - 1)
    i0 = np.minimum(np.floor(idx).astype(int), count - 1)
    i1 = np.minimum(i0 + 1, count - 1)
    t = idx - i0
    ph = np.arange(len(position)) % N
    return (1 - t) * cycles[i0, ph] + t * cycles[i1, ph]


# ---------------------------------------------------------------------------------------------------------- readout
class Reader:
    """Sliding DFT over exactly one period N: X_k <- (X_k + x[n] - x[n-N]) * e^(j 2 pi k / N), k = 1..K."""

    def __init__(self):
        self.buf = np.zeros(N)
        self.pos = 0
        self.X = np.zeros(K, complex)
        self.rot = np.exp(2j * np.pi * np.arange(1, K + 1) / N)
        self.count = 0

    def push(self, x: float) -> None:
        old = self.buf[self.pos]
        self.buf[self.pos] = x
        self.pos = (self.pos + 1) % N
        self.X = (self.X + (x - old)) * self.rot
        self.count += 1
        if self.count % 4096 == 0:      # in Nitro too: recompute exactly now and then against float drift
            seq = np.roll(self.buf, -self.pos)
            self.X = np.fft.fft(seq)[1:K + 1]

    def levels(self) -> np.ndarray:
        return np.abs(self.X) * 2 / N


# ---------------------------------------------------------------------------------------------------------- bank
def resonance_to_width(reso: float) -> float:
    """Band width as a fraction of the local band spacing: 0.5 at 0 %, 1/75 at 100 %, logarithmic."""
    return 0.5 * (1 / 37.5) ** reso


def centres(freq: float, stretch: float) -> np.ndarray:
    return freq * np.arange(1, K + 1) ** stretch


def band_gains(raw: np.ndarray, depth: float) -> np.ndarray:
    peak = raw.max()
    if peak < FLOOR:
        return np.ones(K)
    return (raw / peak) ** depth


class Bank:
    """64 TPT state-variable filters (Simper), normalised bandpass k*v1 (0 dB at the centre)."""

    def __init__(self):
        self.ic1 = np.zeros(K)
        self.ic2 = np.zeros(K)
        self.sign = (-1.0) ** np.arange(1, K + 1)

    def coefficients(self, freq, stretch, reso):
        fc = centres(freq, stretch)
        spacing = np.gradient(fc)
        on = fc < 0.45 * FS
        fc = np.minimum(fc, 0.45 * FS)
        q = fc / (resonance_to_width(reso) * spacing)
        w = np.pi * fc / FS
        g = np.sin(w) / np.cos(w)               # tan without runtime tan (Nitro)
        kk = 1 / q
        a1 = 1 / (1 + g * (g + kk))
        return g, kk, a1, on, spacing

    def run(self, x, gains_fn, freq, stretch, reso, invert=False):
        y = np.zeros(len(x))
        g = kk = a1 = on = None
        gains = None
        for n in range(len(x)):
            if n % BLOCK == 0:
                g, kk, a1, on, _ = self.coefficients(freq(n), stretch, reso)
                gains = gains_fn(n) * on
            if invert:
                s = x[n]
                for b in range(K):          # in series: each band cuts its own level from what passes
                    v3 = s - self.ic2[b]
                    v1 = a1[b] * (self.ic1[b] + g[b] * v3)
                    v2 = self.ic2[b] + g[b] * v1
                    self.ic1[b] = 2 * v1 - self.ic1[b]
                    self.ic2[b] = 2 * v2 - self.ic2[b]
                    s = s - gains[b] * kk[b] * v1
                y[n] = s
            else:
                v3 = x[n] - self.ic2
                v1 = a1 * (self.ic1 + g * v3)
                v2 = self.ic2 + g * v1
                self.ic1 = 2 * v1 - self.ic1
                self.ic2 = 2 * v2 - self.ic2
                y[n] = np.sum(self.sign * gains * kk * v1)
        return y


def makeup(gains, freq, stretch, reso):
    """Make-up gain so white noise keeps its loudness: the bank's noise power gain is about
    sum g_k^2 * (pi/2) * B_k / (fs/2). Only half of the loss (in dB) is made up, at most +18 dB, so a
    tone sitting on one band at high Resonance isn't pushed into the safety saturator by much."""
    fc = centres(freq, stretch)
    on = fc < 0.45 * FS
    bw = resonance_to_width(reso) * np.gradient(fc)
    power = np.sum((gains * on) ** 2 * (np.pi / 2) * bw / (FS / 2))
    return float(np.clip(power ** -0.25, 1.0, 8.0))


def auto_gain(x, y, time=0.3, limit_db=24.0):
    """Level match: the output is scaled by the ratio of the input's to the output's RMS, both followed with a
    0.3 s time constant, at most +24 dB. Full make-up for broadband input, none for a tone that sits on a band."""
    c = 1 - np.exp(-1 / (time * FS))
    pin = pout = 1e-9
    g = np.empty(len(y))
    top = 10 ** (limit_db / 20)
    for n in range(len(y)):
        pin += c * (x[n] * x[n] - pin)
        pout += c * (y[n] * y[n] - pout)
        g[n] = min(top, np.sqrt(pin / max(pout, 1e-12)))
    return y * g


def safety(x):
    """Exact tanh soft limit above about -6 dBFS (transparent below)."""
    knee = 0.5
    a = np.abs(x)
    over = a > knee
    out = x.copy()
    e = np.exp(2 * np.clip((a[over] - knee) / (1 - knee), -10, 10))
    out[over] = np.sign(x[over]) * (knee + (1 - knee) * (e - 1) / (e + 1))
    return out


# ---------------------------------------------------------------------------------------------------------- checks
def db(x):
    return 20 * np.log10(np.maximum(x, 1e-9))


def check_readout(frames):
    cycles = band_limited(frames, N)
    want = harmonics(cycles)
    r = Reader()
    worst = 0.0
    for i in range(frames.shape[0]):
        pos = i / max(1, frames.shape[0] - 1)
        sig = oscillator(cycles, np.full(N * 3, pos))
        for s in sig:
            r.push(s)
        got = r.levels()
        sel = want[i] > 1e-3
        worst = max(worst, np.max(np.abs(db(got[sel]) - db(want[i][sel]))) if sel.any() else 0)
    # lag: step Position from the first to the last frame, samples until every level is within 0.5 dB
    r = Reader()
    for s in oscillator(cycles, np.zeros(N * 2)):
        r.push(s)
    sig = oscillator(cycles, np.ones(N * 3))
    target = want[-1]
    sel = target > 1e-3
    lag = None
    for n, s in enumerate(sig):
        r.push(s)
        if lag is None and np.all(np.abs(db(r.levels()[sel]) - db(target[sel])) < 0.5):
            lag = n + 1
    return worst, lag


def response_at_harmonics(gains, freq, stretch, reso, invert):
    """Magnitude of the bank at each band centre, from a long impulse response."""
    bank = Bank()
    n = 1 << 15
    x = np.zeros(n)
    x[0] = 1.0
    h = bank.run(x, lambda _: gains, lambda _: freq, stretch, reso, invert)
    spec = np.fft.rfft(h)
    f = np.fft.rfftfreq(n, 1 / FS)
    fc = centres(freq, stretch)
    return np.array([np.abs(spec[np.argmin(np.abs(f - c))]) for c in fc]), fc


def check_accuracy(frames):
    gains = band_gains(harmonics(band_limited(frames, N))[frames.shape[0] // 2], 1.0)
    rows = []
    for reso in (0.0, 0.5, 1.0):
        for invert in (False, True):
            got, fc = response_at_harmonics(gains, 200.0, 1.0, reso, invert)
            sel = (fc < 0.45 * FS) & (gains > 0.05)
            want = (1 - gains) if invert else gains
            sel &= want > 0.05
            err = np.max(np.abs(db(got[sel]) - db(want[sel])))
            rows.append((reso, invert, err))
    return rows


def check_levels(frames):
    rng = np.random.default_rng(1)
    noise = rng.standard_normal(int(FS * 0.5)) * 0.25          # -12 dBFS RMS
    gains = band_gains(harmonics(band_limited(frames, N))[0], 1.0)
    rows = []
    for reso in (0.0, 0.5, 1.0):
        for freq in (55.0, 440.0):
            m = makeup(gains, freq, 1.0, reso)
            y = Bank().run(noise, lambda _: gains, lambda _: freq, 1.0, reso) * m
            rows.append(("noise", reso, freq, m, db(np.sqrt(np.mean(y[4800:] ** 2))) - db(0.25), db(np.max(np.abs(safety(y))))))
    # worst case for peaks: a full-scale sine exactly on band 1 at 100 % Resonance
    for reso in (0.5, 1.0):
        freq = 220.0
        m = makeup(gains, freq, 1.0, reso)
        t = np.arange(int(FS * 0.5)) / FS
        tone = np.sin(2 * np.pi * freq * t)
        y = Bank().run(tone, lambda _: gains, lambda _: freq, 1.0, reso) * m
        rows.append(("sine on band 1", reso, freq, m, db(np.max(np.abs(y))), db(np.max(np.abs(safety(y))))))
    return rows


def check_auto_gain(frames):
    rng = np.random.default_rng(1)
    noise = rng.standard_normal(int(FS * 1.0)) * 0.25
    gains = band_gains(harmonics(band_limited(frames, N))[0], 1.0)
    t = np.arange(int(FS * 1.0)) / FS
    rows = []
    for name, x, freq in (("noise", noise, 55.0), ("noise", noise, 440.0), ("sine on band 1", np.sin(2 * np.pi * 220 * t), 220.0)):
        for reso in (0.0, 0.5, 1.0):
            y = safety(auto_gain(x, Bank().run(x, lambda _: gains, lambda _: freq, 1.0, reso)))
            half = len(x) // 2
            rows.append((name, reso, freq, db(np.sqrt(np.mean(y[half:] ** 2))) - db(np.sqrt(np.mean(x[half:] ** 2))),
                         db(np.max(np.abs(y)))))
    return rows


def check_morph(frames):
    """Position swept 0 -> 1 in 0.5 s: the largest change of any band level between two coefficient blocks."""
    cycles = band_limited(frames, N)
    n = int(FS * 0.5)
    pos = np.linspace(0, 1, n)
    osc = oscillator(cycles, np.concatenate([np.zeros(N), pos]))
    r = Reader()
    smooth = np.zeros(K)
    coef = 1 - np.exp(-BLOCK / (0.003 * FS))                  # 3 ms smoothing per block
    last, worst = None, 0.0
    for i, s in enumerate(osc):
        r.push(s)
        if i >= N and (i - N) % BLOCK == 0:
            smooth += coef * (band_gains(r.levels(), 1.0) - smooth)
            if last is not None:
                strong = np.maximum(smooth, last) > 0.1
                if strong.any():
                    worst = max(worst, np.max(np.abs(db(smooth[strong]) - db(last[strong]))))
            last = smooth.copy()
    return worst


def morph_dips(frames):
    """How much harmonic level is lost halfway between neighbouring frames (time-domain crossfade) compared
    with the average of the two frames' levels, in dB, worst harmonic among the strong ones."""
    h = harmonics(band_limited(frames, N))
    mid = harmonics(band_limited(0.5 * (frames[:-1] + frames[1:]), N)) if len(frames) > 1 else h
    worst = 0.0
    for i in range(len(frames) - 1):
        avg = 0.5 * (h[i] + h[i + 1])
        sel = avg > 0.1 * avg.max()
        if sel.any():
            worst = max(worst, np.max(db(avg[sel]) - db(mid[i][sel])))
    return worst


def survey():
    rows = []
    for path in sorted(glob.glob(os.path.join(FACTORY, "**", "*.wt"), recursive=True)):
        try:
            frames = read_wt(path)
        except Exception:
            continue
        if frames.shape[0] < 8:
            continue
        g = np.array([band_gains(x, 1.0) for x in harmonics(band_limited(frames, N))])
        variety = np.mean(np.abs(db(g[0] + 1e-3) - db(g[-1] + 1e-3)))      # how far the shape travels
        steps = np.mean(np.abs(np.diff(db(g + 1e-3), axis=0)))               # how evenly (small = smooth)
        rows.append((morph_dips(frames), variety, steps, frames.shape, os.path.relpath(path, FACTORY)))
    good = [r for r in rows if r[0] < 3.0]
    good.sort(key=lambda r: -(r[1] / (1 + 4 * r[2])))
    print(f"\nDefault-table survey: {len(rows)} factory tables with 8+ frames, {len(good)} morph with < 3 dB dips")
    print("  dips   travel  step   frames x size  table")
    for r in good[:12]:
        print(f"  {r[0]:4.1f}  {r[1]:6.1f}  {r[2]:5.2f}   {r[3][0]:4d} x {r[3][1]:4d}  {r[4]}")
    return good


def main():
    if sys.argv[1:] == ["tables"]:
        survey()
        return
    std = read_wt(os.path.join(FACTORY, "Digital", "Standard Four.wt"))
    print(f"Standard Four: {std.shape[0]} frames x {std.shape[1]}")
    worst, lag = check_readout(std)
    print(f"Readout: sliding DFT vs exact harmonics, worst {worst:.3f} dB; settles {lag} samples "
          f"({1000 * lag / FS:.1f} ms) after a jump from the first to the last frame")
    print("Bank accuracy at the band centres (Standard Four, middle frame, F = 200 Hz), worst error:")
    for reso, inv, err in check_accuracy(std):
        print(f"  Resonance {reso:4.0%}  {'Invert' if inv else 'Peaks '}  {err:5.2f} dB")
    print("Levels (make-up gain applied, then the safety tanh):")
    for name, reso, freq, m, lvl, pk in check_levels(std):
        print(f"  {name:15} Resonance {reso:4.0%} F {freq:5.0f} Hz  make-up {db(m):+5.1f} dB  "
              f"{'RMS change' if name == 'noise' else 'peak'} {lvl:+6.1f} dB  peak after safety {pk:+5.1f} dBFS")
    print("Auto gain instead (level match, 0.3 s, at most +24 dB), then the safety tanh; second half of 1 s:")
    for name, reso, freq, lvl, pk in check_auto_gain(std):
        print(f"  {name:15} Resonance {reso:4.0%} F {freq:5.0f} Hz  RMS change {lvl:+6.1f} dB  peak {pk:+5.1f} dBFS")
    print(f"Morph: Position 0 -> 100% in 0.5 s, largest band-level step between 16-sample blocks: "
          f"{check_morph(std):.2f} dB")
    ops = K * 2 * 12 + K * 8 + (K * 20) / BLOCK
    print(f"Cost: about {ops:.0f} operations per sample (stereo bank {K * 2 * 12}, readout {K * 8}, "
          f"coefficients {K * 20 / BLOCK:.0f}), {ops * FS / 1e6:.0f} M/s at 48 kHz")
    survey()


if __name__ == "__main__":
    main()
