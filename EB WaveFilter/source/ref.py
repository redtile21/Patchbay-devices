"""EB WaveFilter: Python reference of the two Nitro units (scan.nitro and wavefilter.nitro).

    scan.nitro ──phase, index──► Bitwig's wavetable LFO ──table──► wavefilter.nitro ◄── audio in
               ──sync <step, m>──────────────────────────────────►    │ cache of 128 frames (2048 points each)
                                                                      │ time-warp convolution, auto gain, safety, mix
                                                                      └─► audio out, 2 display vectors

The filter is the table frame itself (engine redesign 3, after the table survey): a frame is a sawtooth through a
filter, so one cycle of its derivative is that filter's impulse response, sampled at its harmonics. Harmonic h of the
frame sits at h * F Hz (F: Frequency, Hz of harmonic 1).

Time-warp: the filter is built once as an exact period of M points (M a power of two, M >= sr / F: the kernel's DFT bin
h is the table's harmonic h, unchanged) and runs at the fast rate M * F. The input is resampled to the fast rate and the
output back (windowed sinc: 24 taps in, cut at 0.88 of the input's Nyquist so nothing near it reaches the fast rate to fold
back on the way down; 16 taps out).
Moving Frequency only changes the rate: no rebuild, the response warps smoothly. Convolution: uniformly partitioned
overlap-save, blocks of B fast samples. Moving Position, Depth, Resonance or Invert rebuilds the kernel (at most every
REBUILD samples) and crossfades old to new over FADE fast samples. When Frequency crosses into another octave, a
second engine with the next M is started, warmed up and crossfaded in (SWITCH_FADE samples).
The total delay is fixed: LATENCY samples at every Frequency.

Kernel from a frame: spectrum X_h (FFT of the 2048 points), curve C_h = X_h * j h. dB of |C_h| with the loudest at 0,
floored RANGE_DB under it; Invert flips it (quietest at 0); Depth scales it; Resonance adds contrast against the mean
over +-RES_SPAN octaves (peaks may rise up to BOOST_DB); floor FLOOR_DB. Past harmonic 1023 (fast rates above 2048 F)
the curve goes on at its last 32 harmonics' slope (falling only) and group delay.

Phase (the Phase chooser):
- Minimum (0, default): the shaped curve's minimum phase, the phase a normal filter with that curve has. It is found
  on the largest grid (M_MAX points: the curve and its extension past harmonic 1023) by the real cepstrum (log |H| ->
  inverse FFT -> fold onto n > 0 -> FFT), and every kernel takes its bins from there: the same phases at every M, so
  engines of neighbouring octaves agree and their crossfade cannot notch.
- Table (1): the frame's own phase, shifted so the impulse response starts at time 0. A table's frame is a sawtooth
  whose jump may sit anywhere in the cycle (Fat Q Lowpass: mid-cycle); unshifted, that put half a period (50 ms at
  10 Hz, 500 ms at 1 Hz) of unreported delay into the filter. The start is found from the frame's steps (onset());
  what the table has before it wraps round to the end of the period.
"""
from __future__ import annotations

import math

import numpy as np

S = 128           # cached Position steps
NPT = 2048        # points read per cycle (Bitwig's tables are 2048 per frame)
GUARD = 8         # samples skipped at the start of each window (the LFO may answer a sample late)
W = NPT + 16      # window length: the step is held this long
NH = NPT // 2 - 1  # table harmonics used: 1..1023
RANGE_DB = 110.0  # the curve is floored this far under the frame's loudest harmonic
FLOOR_DB = -96.0  # deepest filter gain
BOOST_DB = 24.0   # highest filter gain (Resonance)
RES_SPAN = 0.75   # Resonance: contrast against the mean over +- this many octaves
RES_MAX = 2.0     # Resonance 100%: contrast factor
SILENT = 1e-4     # a frame quieter than this (peak) counts as silent: the filter passes the input
CHANGE = 1e-6     # a re-read frame counts as changed if any point moved more than this
TABLE_CHANGE = 0.01   # a fresh step re-read this far off (even allowing a one-point shift): a new table, so every
                      # other step is stale until it is read again

B = 256           # partition (block) size, fast samples
TAPS = 16         # output resampler taps (windowed sinc at the fast rate)
HALF = TAPS // 2
TAPS_IN = 24      # input resampler taps: cutoff CUT_IN of the input's Nyquist, so nothing near 24 kHz reaches the
HALF_IN = TAPS_IN // 2   # fast rate to be folded back by the way down (-2.5 dB at 20 kHz)
CUT_IN = 0.88
PHASES = 512      # resampler table phases (linear between)
M_MIN = 64
M_MAX = 65536
RHO_MIN = 0.9     # lowest fast-rate ratio an engine may run at (while being replaced)
RHO_MAX = 2.2
RHO_LO, RHO_HI = 1.03, 1.97   # switch engines when the ratio leaves this band
REBUILD = 512     # samples between kernel rebuilds while parameters move
FADE = 2 * B      # kernel crossfade, fast samples
SWITCH_FADE = 256  # engine crossfade, samples
F_TIME = 0.004    # Frequency smoothing (on its log), seconds per one-pole (rev 12; was one of 3 ms)
F_POLES = 3       # one-poles in a row: no zipper on automation in 512-sample steps, follows to about 20 Hz
KNEE = 2.0        # safety saturator: untouched to +6 dBFS, then tanh towards +12 dBFS (EB TableShaper's; was -6 dBFS)
AG_TIME = 0.3     # auto gain: RMS followers, seconds
AG_TOP = 10 ** (24 / 20)
AG_GLIDE = 0.03   # the Auto Gain button glides over this, seconds
NB = 30           # display: values at 1/3-octave centres
FB = 20.0 * 2.0 ** ((np.arange(NB) + 0.5) / 3.0)


def latency(sr: float) -> int:
    """Fixed delay, samples: the input interpolator's look-ahead, one block at the slowest fast rate, the output
    interpolator's reach, and a sample to spare. 308 at every sample rate: an engine never runs slower than RHO_MIN
    (Engine.ratio clamps it; above 59 kHz the lowest Frequencies, where M_MAX * F < 0.9 sr, are clamped too)."""
    return HALF_IN + int(math.ceil((B + HALF) / RHO_MIN)) + 2


# ------------------------------------------------------------------------------------------------------- scan unit
class Scan:
    """scan.nitro: which step and point to read now. Outputs phase (0..1), index (0..1) and sync (step, m)."""

    def __init__(self):
        self.m = 0
        self.slot = 0
        self.step = 0
        self.walk = S - 1
        self.started = False

    def tick(self, position: float):
        if not self.started or self.m >= W:
            if self.started:
                self.slot += 1
            self.started = True
            self.m = 0
            if self.slot % 2 == 0:
                s0 = min(S - 1, max(0, int(math.floor(position * (S - 1)))))
                s1 = min(S - 1, s0 + 1)
                self.step = s0 if (self.slot // 2) % 2 == 0 else s1
            else:
                self.walk = (self.walk + 1) % S
                self.step = self.walk
        m = self.m
        self.m += 1
        return (m % NPT) / NPT, self.step / (S - 1), (self.step, m)


class Lfo:
    """Bitwig's wavetable LFO as the probe measured it: the stored point at the phase, frames crossfaded by index.
    latency: 0 or 1 sample (unknown in Bitwig; the reader is built to work with either)."""

    def __init__(self, frames: np.ndarray, latency: int = 0):
        self.frames = frames
        self.latency = latency
        self.prev = 0.0

    def tick(self, phase: float, index: float) -> float:
        f = index * (len(self.frames) - 1)
        i0 = int(math.floor(f))
        i1 = min(i0 + 1, len(self.frames) - 1)
        a = f - i0
        p = phase * self.frames.shape[1]
        j0 = int(math.floor(p)) % self.frames.shape[1]
        j1 = (j0 + 1) % self.frames.shape[1]
        b = p - math.floor(p)
        v0 = (1 - b) * self.frames[i0, j0] + b * self.frames[i0, j1]
        v1 = (1 - b) * self.frames[i1, j0] + b * self.frames[i1, j1]
        now = (1 - a) * v0 + a * v1
        if self.latency:
            out, self.prev = self.prev, now
            return out
        return now


# --------------------------------------------------------------------------------------------------- filter unit
def freq_hz(x: float) -> float:
    """Frequency knob (0..1) -> Hz of harmonic 1: 1 Hz to 1 kHz, log."""
    return math.exp(min(max(x, 0.0), 1.0) * math.log(1000.0))


def level_for(F: float, sr: float) -> int:
    """Kernel length M for harmonic-1 frequency F: the smallest power of two with M * F >= sr."""
    m = M_MIN
    while m < M_MAX and m * F < sr:
        m *= 2
    return m


def _sinc_table(taps: int, beta: float, cut: float) -> np.ndarray:
    """Windowed-sinc taps, PHASES + 1 rows: row r is for fraction r / PHASES; tap j reads offset j - taps / 2 + 1."""
    half = taps // 2
    t = np.zeros((PHASES + 1, taps))
    for r in range(PHASES + 1):
        a = r / PHASES
        d = np.arange(taps) - (half - 1) - a
        w = np.kaiser(taps + 1, beta)  # symmetric window over -half..half
        win = np.interp(d, np.arange(-half, half + 1), w)
        t[r] = cut * np.sinc(cut * d) * win
        t[r] /= t[r].sum()
    return t


SINC = _sinc_table(TAPS, 7.0, 1.0)
SINC_IN = _sinc_table(TAPS_IN, 8.0, CUT_IN)


def interp(ring: np.ndarray, pos: float, table=SINC) -> float:
    """Value of a ring buffer (indexed by absolute sample index mod its length) at fractional index pos."""
    half = table.shape[1] // 2
    i0 = int(math.floor(pos))
    a = (pos - i0) * PHASES
    r = int(a)
    f = a - r
    taps = (1 - f) * table[r] + f * table[min(r + 1, PHASES)]
    idx = (np.arange(i0 - half + 1, i0 + half + 1)) % len(ring)
    return float(taps @ ring[idx])


def curve_db(frame: np.ndarray):
    """Harmonics 1..NH of a frame: (dB of |X_h| h with the loudest at 0, floored; unit phasors of X_h j). None if
    the frame is silent."""
    if np.abs(frame).max() < SILENT:
        return None
    X = np.fft.rfft(frame) * (2.0 / NPT)
    h = np.arange(1, NH + 1)
    C = X[1:NH + 1] * 1j * h
    mag = np.abs(C)
    db = 20 * np.log10(np.maximum(mag, 1e-30))
    db = np.maximum(db - db.max(), -RANGE_DB)
    ph = np.where(mag > 0, C / np.maximum(mag, 1e-30), 1.0)
    return db, ph


def shape(db: np.ndarray, depth: float, res: float, invert: bool) -> np.ndarray:
    """Curve dB (loudest 0) -> filter dB: Invert, Depth, Resonance (contrast), floor and ceiling."""
    t = (db.min() - db) if invert else db
    t = depth * t
    if res > 0:
        lh = np.log2(np.arange(1, len(t) + 1))
        c = np.concatenate([[0.0], np.cumsum(t)])
        lo = np.searchsorted(lh, lh - RES_SPAN, side="left")
        hi = np.searchsorted(lh, lh + RES_SPAN, side="right")
        mean = (c[hi] - c[lo]) / (hi - lo)
        t = t + RES_MAX * res * (t - mean)
    return np.clip(t, FLOOR_DB, BOOST_DB)


ONSET_BIG = 0.3      # Table phase: steps above this share of the biggest are part of the response, whatever their sign
ONSET_LOW = 0.01     # then the response's rise: steps of the peak's sign down to this share
ONSET_BACK = 64      # at most this many points before the peak


def onset(frame: np.ndarray) -> float:
    """Where a frame's impulse response starts, in points, from its steps d[n] = f[n] - f[n - 1] (a step sits between
    two points: half a point earlier). From the biggest step walk back over steps above ONSET_BIG of it, then over the
    rise: steps of the same sign as the one before, above ONSET_LOW. A clean jump rings with alternating signs and
    stays put; its peak is then refined between points (a parabola through |d|), which makes a band-limited sawtooth
    exact. A causal filter's rise (Fat Q Lowpass: ~20 points) is walked back over, so it does not wrap round."""
    d = frame - np.roll(frame, 1)
    a = np.abs(d)
    p = int(np.argmax(a))
    s = p
    while p - s < ONSET_BACK and a[(s - 1) % NPT] > ONSET_BIG * a[p]:
        s -= 1
    while p - s < ONSET_BACK and a[(s - 1) % NPT] > ONSET_LOW * a[p] and d[(s - 1) % NPT] * d[s % NPT] > 0:
        s -= 1
    off = 0.0
    if s == p:
        am, ap = a[(p - 1) % NPT], a[(p + 1) % NPT]
        den = am - 2 * a[p] + ap
        off = 0.5 * (am - ap) / den if den < 0 else 0.0
    return s + off - 0.5


def minimum_phase(H: np.ndarray, M: int) -> np.ndarray:
    """|H| (bins 0..M/2) with its minimum phase, by the real cepstrum at size M."""
    L = np.log(np.maximum(np.abs(H), 1e-30))
    c = np.fft.irfft(L, M)
    w = np.zeros(M)
    w[0] = 1.0
    w[1:M // 2] = 2.0
    w[M // 2] = 1.0
    return np.exp(np.fft.rfft(c * w))


def kernel(frame, M: int, depth: float, res: float, invert: bool, phase: int = 0):
    """The filter at kernel length M: (impulse response, M points; filter dB at harmonics 1..NH or None).
    phase: 0 minimum, 1 the table's (aligned to start at 0)."""
    cd = curve_db(frame) if frame is not None else None
    if cd is None:
        return np.fft.irfft(np.ones(M // 2 + 1, complex), M), None
    db0, ph = cd
    if phase == 1:
        hh = np.arange(1, NH + 1)
        ph = ph * np.exp(2j * np.pi * hh * onset(frame) / NPT)
    db = shape(db0, depth, res, invert)
    # magnitude in dB at bins 1..G/2 - 1 (G: the grid; past harmonic NH the last 32 harmonics' slope, falling only)
    G = M_MAX if phase == 0 else M
    k = np.arange(NH - 31, NH + 1)
    lk = np.log2(k)
    sl = min(float(np.polyfit(lk, db[k - 1], 1)[0]), 0.0)
    bins = np.arange(1, G // 2)
    e_db = np.where(bins <= NH, db[np.minimum(bins, NH) - 1],
                    np.maximum(db[-1] + sl * np.log2(np.maximum(bins, NH) / NH), FLOOR_DB))
    A = np.concatenate([[10 ** (db[0] / 20)], 10 ** (e_db / 20)])        # bins 0..G/2 - 1
    if phase == 0:
        # the minimum phase on the full grid G = M_MAX: the same phases at every M
        mp = minimum_phase(np.concatenate([A, [A[-1]]]), G)
        H = mp[:M // 2 + 1].copy()
    else:
        H = np.zeros(M // 2 + 1, complex)
        H[0] = A[0]
        n = min(NH, M // 2 - 1)
        H[1:n + 1] = A[1:n + 1] * ph[:n]
        if M // 2 - 1 > NH:
            d = np.angle(ph[k[1:] - 1] / ph[k[:-1] - 1])     # wrapped phase steps
            gd = float(d.mean())
            ext = np.arange(NH + 1, M // 2)
            H[ext] = A[ext] * ph[-1] * np.exp(1j * gd * (ext - NH))
    H[0] = abs(H[1]) if phase == 1 else abs(H[0])
    # the Nyquist bin continues the last one (its magnitude, real): a zero there ripples every frequency between the
    # harmonics (-38 dB at M = 64)
    last = H[M // 2 - 1]
    H[M // 2] = abs(last) if last.real >= 0 else -abs(last)
    return np.fft.irfft(H, M), db


def partitions(g: np.ndarray) -> np.ndarray:
    """Kernel spectra for overlap-save: partition p is rfft of [g[pB:(p+1)B], B zeros]."""
    P = len(g) // B if len(g) >= B else 1
    gp = np.zeros((P, 2 * B))
    for p in range(P):
        seg = g[p * B:(p + 1) * B]
        gp[p, :len(seg)] = seg
    return np.fft.rfft(gp, axis=1)


class Engine:
    """One fast rate level: kernel length M, the convolution and the fast clock."""

    def __init__(self, M: int, sr: float, K: np.ndarray, xring: np.ndarray, n: int, F: float):
        self.M = M
        self.sr = sr
        self.P = len(K)
        self.Kold = K
        self.Knew = K
        self.fstart = -1           # fast index where the kernel crossfade starts (-1: none)
        self.fdl = np.zeros((2, self.P, B + 1), complex)
        self.head = 0
        self.prev = np.zeros((2, B))
        self.cur = np.zeros((2, B))
        self.fill = 0
        self.zr = np.zeros((2, 1 << 14))   # convolution output, by fast index
        self.kpos = np.zeros(1 << 12)      # fast position of each output sample time, by output index
        self.rho = self.ratio(F)
        # fast clock: fast sample k is the input at output time t_next (generated once t_next <= n - HALF)
        self.k = 0
        self.t_next = float(n - HALF_IN)
        self.step_prev = 1.0 / self.rho
        self.prefill(xring)

    def ratio(self, F: float) -> float:
        return min(max(self.M * F / self.sr, RHO_MIN), RHO_MAX)

    def prefill(self, xring):
        """Fill the convolution's history with the last P blocks of input (so a new engine starts warm)."""
        need = self.P * B
        t0 = self.t_next - need / self.rho
        blocks = np.zeros((2, need + B))
        for i in range(need + B):
            tt = t0 - B / self.rho + i / self.rho
            for ch in range(2):
                blocks[ch, i] = interp(xring[ch], tt, SINC_IN)
        for ch in range(2):
            for p in range(self.P):
                seg = blocks[ch, p * B:(p + 2) * B]
                self.fdl[ch, (self.P - 1 - p) % self.P] = np.fft.rfft(seg)
            self.prev[ch] = blocks[ch, need:need + B]
        self.head = 0
        self.k = 0

    def set_kernel(self, K: np.ndarray):
        self.Kold = self.Knew if self.fstart < 0 else self.Knew
        self.Knew = K
        self.fstart = self.k - self.fill   # start of the block being filled

    def fading(self) -> bool:
        return self.fstart >= 0

    def advance(self, n: int, xring, F: float):
        """Generate fast samples up to output time n - HALF_IN and run full blocks. Each output time crossed between two
        fast samples gets its fast position (linear between them), so the way back retraces the way in exactly."""
        self.rho = self.ratio(F)
        step = 1.0 / self.rho
        while self.t_next <= n - HALF_IN:
            for ch in range(2):
                self.cur[ch, self.fill] = interp(xring[ch], self.t_next, SINC_IN)
            t_prev = self.t_next - self.step_prev
            tau = math.floor(t_prev) + 1
            while tau <= self.t_next:
                self.kpos[tau % len(self.kpos)] = self.k - 1 + (tau - t_prev) / self.step_prev
                tau += 1
            self.fill += 1
            self.k += 1
            self.t_next += step
            self.step_prev = step
            if self.fill == B:
                self.block()

    def block(self):
        kb = self.k - B                     # fast index of this block's first sample
        self.head = (self.head - 1) % self.P
        for ch in range(2):
            self.fdl[ch, self.head] = np.fft.rfft(np.concatenate([self.prev[ch], self.cur[ch]]))
            self.prev[ch] = self.cur[ch].copy()
        order = (self.head + np.arange(self.P)) % self.P
        for ch in range(2):
            X = self.fdl[ch, order]
            ynew = np.fft.irfft((X * self.Knew).sum(0))[B:]
            if self.fstart >= 0:
                yold = np.fft.irfft((X * self.Kold).sum(0))[B:]
                w = np.clip((kb + np.arange(B) - self.fstart) / FADE, 0.0, 1.0)
                y = (1 - w) * yold + w * ynew
            else:
                y = ynew
            idx = (kb + np.arange(B)) % self.zr.shape[1]
            self.zr[ch, idx] = y
        if self.fstart >= 0 and kb + B - self.fstart >= FADE:
            self.fstart = -1
            self.Kold = self.Knew
        self.fill = 0

    def out(self, n: int, D: int):
        """Output at time n - D (both channels)."""
        kp = self.kpos[(n - D) % len(self.kpos)]
        return np.array([interp(self.zr[ch], kp) for ch in range(2)])


class WaveFilter:
    """wavefilter.nitro."""

    def __init__(self, sr: float = 48000.0):
        self.sr = sr
        self.D = latency(sr)
        self.cache = np.zeros((S, NPT))
        self.valid = np.zeros(S, dtype=bool)     # read since the last table change
        self.stale = np.zeros(S, dtype=bool)     # holds the table before the change
        self.picked = 0                          # the last pick: 0 both steps, 1 new steps standing in, 2 the old table
        self.version = np.zeros(S, dtype=int)
        self.buf = np.zeros(NPT)
        self.last = None                    # the last frame read (used until any step is)
        self.vcount = 0                     # steps read so far newly read (a kernel built from a fallback step is rebuilt
                                            # on each)
        self.xring = np.zeros((2, 1 << 17))
        self.dry = np.zeros((2, 1 << 12))
        self.n = 0
        self.logF = None
        self.eng = None                     # the engine playing
        self.nxt = None                     # an engine being started (warm-up, then crossfade)
        self.nxt_at = 0
        self.built = None                   # parameters of the last kernel build
        self.since = REBUILD
        self.db = None                      # filter dB at harmonics of the last build (display)
        self.F = 10.0
        self.pin = 1e-9
        self.pout = 1e-9
        self.agon = None                    # Auto Gain's share, 0 to 1
        self.agc = 1 - math.exp(-1 / (AG_TIME * sr))
        self.fa = 1 - math.exp(-1 / (F_TIME * sr))
        self.ma = 1 - math.exp(-1 / (0.002 * sr))   # Mix and Output smoothing
        self.mo = None

    # -- readout --
    def read(self, t: float, step: int, m: int):
        if GUARD <= m < GUARD + NPT:
            self.buf[m % NPT] = t     # the point the scan asked for (a late LFO shifts it by one: a tiny delay)
            if m == GUARD + NPT - 1:
                old = self.cache[step]
                d = min(np.abs(old - self.buf).max(), np.abs(np.roll(old, -1) - self.buf).max(),
                        np.abs(np.roll(old, 1) - self.buf).max())
                table = self.valid[step] and d > TABLE_CHANGE
                if table:
                    # this pass may straddle the change (half old, half new: a click): dropped, everything stale
                    self.stale |= self.valid
                    self.valid[:] = False
                    return
                if not self.valid[step]:
                    self.vcount += 1
                if not self.valid[step] or np.abs(old - self.buf).max() > CHANGE:
                    self.version[step] += 1
                self.cache[step] = self.buf
                self.stale[step] = False
                self.valid[step] = True
                self.last = self.buf.copy()

    def steps(self, position: float):
        f = min(max(position, 0.0), 1.0) * (S - 1)
        s0 = int(math.floor(f))
        return s0, min(s0 + 1, S - 1), f - s0

    def pick(self, position: float):
        """The cached steps to blend: (step a, step b, weight of b, fallback). Both steps around Position if read;
        otherwise (after a table change, until the scan reaches Position's steps) the nearest read step below and the
        nearest above, blended by distance, or the one there is; None if no step is read. Right after a change (under
        three steps read, none within 8 of Position) the old table's steps play on, unless new ones already have.
        The Nitro also moves Auto Gain's output level when a table comes in (jst 16-18); this model doesn't."""
        s0, s1, a = self.steps(position)
        if self.valid[s0] and self.valid[s1]:
            self.picked = 0
            return s0, s1, a, False
        f = min(max(position, 0.0), 1.0) * (S - 1)
        lo = next((s for s in range(s0, -1, -1) if self.valid[s]), None)
        hi = next((s for s in range(s1, S) if self.valid[s]), None)
        n = int(self.valid.sum())
        close = (lo is not None and s0 - lo <= 8) or (hi is not None and hi - s1 <= 8)
        old = all(self.stale[s] or self.valid[s] for s in (s0, s1))
        if old and not close and (n == 0 or (n < 3 and self.picked != 1)):
            self.picked = 2
            return s0, s1, a, True
        self.picked = 1
        if lo is not None and hi is not None and hi > lo:
            return lo, hi, (f - lo) / (hi - lo), True
        if lo is not None:
            return lo, lo, 0.0, True
        if hi is not None:
            return hi, hi, 0.0, True
        return None

    def frame(self, position: float):
        pk = self.pick(position)
        if pk is None:
            return self.last
        sa, sb, a, _ = pk
        return (1 - a) * self.cache[sa] + a * self.cache[sb]

    def wanted(self, p):
        s0, s1, _ = self.steps(p["position"])
        return (round(p["position"], 6), round(min(max(p["depth"], 0.0), 2.0), 6), round(min(max(p["res"], 0.0), 1.0), 6),
                bool(p["invert"]), int(p.get("phase", 0)), int(self.version[s0]), int(self.version[s1]), self.last is None,
                self.vcount if not (self.valid[s0] and self.valid[s1]) else -1)

    def build(self, M, p):
        g, db = kernel(self.frame(p["position"]), M, min(max(p["depth"], 0.0), 2.0), min(max(p["res"], 0.0), 1.0),
                       p["invert"], int(p.get("phase", 0)))
        self.db = db
        self.built = self.wanted(p)
        return partitions(g)

    # -- per sample --
    def tick(self, x, t, sync, p):
        """x: stereo input; t: the LFO's output; sync: (step, m) from the scan; p: parameter dict."""
        self.read(t, *sync)
        n = self.n
        x = np.asarray(x, dtype=float)
        self.xring[:, n % self.xring.shape[1]] = x
        self.dry[:, n % self.dry.shape[1]] = x
        lf = math.log(freq_hz(p["freq"]))
        if self.logF is None:
            self.lfs = [lf] * F_POLES
        else:
            v = lf
            for i in range(F_POLES):
                self.lfs[i] += self.fa * (v - self.lfs[i])
                v = self.lfs[i]
        self.logF = self.lfs[-1]
        F = math.exp(self.logF)
        self.F = F
        if self.eng is None:
            M = level_for(F, self.sr)
            self.eng = Engine(M, self.sr, self.build(M, p), self.xring, n, F)
        # a different octave: start the next engine (one at a time)
        if self.nxt is None:
            r = self.eng.M * F / self.sr
            if (r < RHO_LO and self.eng.M < M_MAX) or (r > RHO_HI and self.eng.M > M_MIN):
                M = level_for(F, self.sr)
                if M != self.eng.M:
                    self.nxt = Engine(M, self.sr, self.build(M, p), self.xring, n, F)
                    self.nxt_at = n + self.D
        # kernel rebuilds while parameters move
        self.since += 1
        if self.nxt is None and self.since >= REBUILD and not self.eng.fading() and self.wanted(p) != self.built:
            self.eng.set_kernel(self.build(self.eng.M, p))
            self.since = 0
        self.eng.advance(n, self.xring, F)
        wet = self.eng.out(n, self.D)
        if self.nxt is not None:
            self.nxt.advance(n, self.xring, F)
            if n >= self.nxt_at:
                w = min((n - self.nxt_at + 1) / SWITCH_FADE, 1.0)
                wet = (1 - w) * wet + w * self.nxt.out(n, self.D)
                if w >= 1.0:
                    self.eng, self.nxt = self.nxt, None
        self.n += 1
        dry = self.dry[:, (n - self.D) % self.dry.shape[1]]
        # the followers run whether Auto Gain is on or not; the button glides
        self.pin += self.agc * (0.5 * (dry[0] * dry[0] + dry[1] * dry[1]) - self.pin)
        self.pout += self.agc * (0.5 * (wet[0] * wet[0] + wet[1] * wet[1]) - self.pout)
        want = 1.0 if p["autogain"] else 0.0
        if self.agon is None:
            self.agon = want
        d = 1.0 / (AG_GLIDE * self.sr)
        self.agon = min(1.0, self.agon + d) if want else max(0.0, self.agon - d)
        if self.agon > 0.0:
            wet = wet * (1.0 + self.agon * (min(AG_TOP, math.sqrt(self.pin / max(self.pout, 1e-12))) - 1.0))
        wet = np.array([safety(v) for v in wet])
        # Mix and Output (dB) through three 2 ms one-poles each, as mix.nitro (rev 12)
        wm, wo = min(max(p["mix"], 0.0), 1.0), min(max(p["output"], -24.0), 12.0)
        if self.mo is None:
            self.mo = [[wm] * 3, [wo] * 3]
        for ch, v in zip(self.mo, (wm, wo)):
            for i in range(3):
                ch[i] += self.ma * (v - ch[i])
                v = ch[i]
        mx, og = self.mo[0][2], self.mo[1][2]
        out = (1 - mx) * dry + mx * wet
        return out * 10 ** (og / 20)


def safety(v: float) -> float:
    """Catches only runaway levels: v up to KNEE (+6 dBFS) unchanged, above it KNEE + KNEE tanh((|v| - KNEE) / KNEE),
    which leaves the knee at slope 1 and stays under 2 KNEE (+12 dBFS)."""
    a = abs(v)
    if a <= KNEE:
        return v
    e = math.exp(min((a - KNEE) * (2.0 / KNEE), 20.0))
    return math.copysign(KNEE + KNEE * (e - 1) / (e + 1), v)




def run(frames, x, params, latency_=0, sr=48000.0, warm=0, wf=None):
    """Run scan + LFO + filter over stereo input x (n x 2). params: dict, or a function of the sample index.
    warm: samples of silence run first (to fill the cache)."""
    scan, lfo = Scan(), Lfo(frames, latency_)
    wf = wf or WaveFilter(sr)
    get = params if callable(params) else (lambda n: params)
    out = np.zeros_like(x)
    for n in range(-warm, len(x)):
        p = get(max(n, 0))
        ph, ix, sync = scan.tick(p["position"])
        t = lfo.tick(ph, ix)
        xin = x[n] if n >= 0 else np.zeros(2)
        y = wf.tick(xin, t, sync, p)
        if n >= 0:
            out[n] = y
    return out, wf
