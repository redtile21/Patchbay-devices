"""Offline checks of ref.py (the reference of scan.nitro and wavefilter.nitro).
Run: uv run --with numpy python test_dsp.py [readout|passthrough|response|morph|swap|levels|all]"""
from __future__ import annotations

import math
import struct
import sys
from pathlib import Path

import numpy as np

import ref

SR = 48000.0
FACTORY = Path.home() / "Library/Application Support/Bitwig/Bitwig Studio/installed-packages/5.0/Bitwig/Essentials/Wavetables"
FILTERS = Path.home() / "dev/WT Wavetables/Filters"
USER = FILTERS / "Classic"


def read_wt(path) -> np.ndarray:
    b = Path(path).read_bytes()
    assert b[:4] == b"vawt"
    size, count, flags = struct.unpack_from("<IHH", b, 4)
    if flags & 0x04:
        a = np.frombuffer(b, dtype="<i2", count=size * count, offset=12).astype(float)
        a /= 32768.0 if flags & 0x08 else 16384.0
    else:
        a = np.frombuffer(b, dtype="<f4", count=size * count, offset=12).astype(float)
    return a.reshape(count, size)


def frame_at(frames, index):
    f = index * (len(frames) - 1)
    i0 = int(math.floor(f))
    i1 = min(i0 + 1, len(frames) - 1)
    a = f - i0
    return (1 - a) * frames[i0] + a * frames[i1]


def db(x):
    return 20 * np.log10(np.maximum(x, 1e-12))


def params(**kw):
    p = dict(position=0.0, freq=1 / 3, depth=1.0, res=0.0, mix=1.0, output=0.0, invert=False, autogain=False, phase=0)
    p.update(kw)
    return p


def knob(F):
    """Frequency knob value for harmonic-1 Hz F."""
    return math.log(F) / math.log(1000.0)


def scan_only(frames, position, windows, latency=0, wf=None, scan=None):
    """Run only scan + LFO + readout."""
    scan = scan or ref.Scan()
    lfo = ref.Lfo(frames, latency)
    wf = wf or ref.WaveFilter(SR)
    for _ in range(windows * ref.W):
        ph, ix, sync = scan.tick(position)
        wf.read(lfo.tick(ph, ix), *sync)
    return wf, scan


def readout():
    """Each cached step must hold the frame Bitwig plays there, with either LFO latency."""
    worst = 0.0
    cases = [(FACTORY / n, lat, pos) for n in ("Analog/Saw Softening.wt", "Digital/Standard Four.wt")
             for lat in (0, 1) for pos in (0.0, 0.37, 1.0)]
    cases += [(n, 1, 0.5) for n in sorted(USER.glob("*.wt"))[:4]]
    for path, latency, pos in cases:
        frames = read_wt(path)
        wf, _ = scan_only(frames, pos, 4, latency)
        for s in np.flatnonzero(wf.valid):
            want = np.roll(frame_at(frames, s / (ref.S - 1)), latency)   # a late LFO: one point later
            worst = max(worst, np.abs(wf.cache[s] - want).max())
    print(f"readout: worst error {worst:.2e} over the cached points (latency 0 and 1, factory and user tables)")
    assert worst < 1e-6


def prefilled(frames):
    wf = ref.WaveFilter(SR)
    for s in range(ref.S):
        wf.cache[s] = frame_at(frames, s / (ref.S - 1))
        wf.valid[s] = True
        wf.version[s] = 1
    return wf


def drive(wf, x, p):
    """Run the filter over x (n x 2); p: dict or function of the sample index."""
    get = p if callable(p) else (lambda i: p)
    return np.array([wf.tick(x[i], 0.0, (0, 0), get(i)) for i in range(len(x))])


def passthrough():
    """A silent table passes the input: the output must be the input delayed by exactly LATENCY samples, at fixed
    Frequencies and while Frequency sweeps through engine switches (each octave)."""
    D = ref.latency(SR)
    rng = np.random.default_rng(1)
    n = 9000
    x = rng.standard_normal((n, 2)) * 0.1
    X = np.fft.rfft(x, axis=0)
    X[np.fft.rfftfreq(n, 1 / SR) > 16000] = 0                   # band-limited to 16 kHz (the top octave rolls off)
    x = np.fft.irfft(X, n, axis=0)
    t = np.arange(n) / SR
    tone = 0.3 * np.stack([np.sin(2 * np.pi * 440 * t), np.sin(2 * np.pi * 3100 * t)], 1)
    res = []
    for label, sig, p in (("F 1 Hz", x, params(freq=0.0)), ("F 10 Hz", x, params()), ("F 700 Hz", x, params(freq=knob(700))),
                          ("sweep 3 -> 300 Hz in 0.19 s", tone, lambda i: params(freq=knob(3.0 * 100 ** min(i / n, 1.0))))):
        wf = ref.WaveFilter(SR)
        y = drive(wf, sig, p)
        a, b = y[D + 600:], sig[600:n - D]
        e = db(np.sqrt(np.mean((a - b) ** 2))) - db(np.sqrt(np.mean(b ** 2)))
        res.append((label, e))
    print("passthrough: output vs input delayed " + str(D) + " samples: " + ", ".join(f"{l} {e:.1f} dB" for l, e in res))
    assert all(e < -50 for _, e in res)


PRE = 48


def measured(wf, F, n_extra=0):
    """Impulse response through the whole engine at constant F, from PRE samples before the delayed impulse on: the
    resamplers' symmetric ringing starts before the reported delay, and a response that starts at once (minimum
    phase) needs it measured."""
    D = ref.latency(SR) - PRE
    n = D + int(SR / F) + 3 * ref.B + 200 + n_extra
    x = np.zeros((n, 2))
    x[0] = 1e-3            # small: the safety saturator must stay out of it
    y = drive(wf, x, params_cur)
    return y[D:, 0] * 1e3


def at(ir, f):
    k = np.arange(len(ir))
    return np.abs(np.exp(-2j * np.pi * np.outer(f, k) / SR) @ ir)


def response():
    """The engine's response at the table's harmonics h * F must be the shaped curve (16 kHz and below)."""
    global params_cur
    rows = []
    for name in ("Classic/Fat Q Lowpass", "Classic/Fat Q Highpass", "Combs/Mega Comb", "Formants/Bright Vowels",
                 "Sweeping/Steps Odd", "Classic/Tilt"):
        frames = read_wt(FILTERS / f"{name}.wt")
        for F, kw in ((10.0, dict()), (2.0, dict()), (37.0, dict(res=0.5)), (180.0, dict(invert=True)), (900.0, dict(depth=0.5))):
            params_cur = params(position=0.5, freq=knob(F), **kw)
            wf = prefilled(frames)
            ir = measured(wf, F)
            p = params_cur
            want = ref.shape(ref.curve_db(wf.frame(0.5))[0], p["depth"], p["res"], p["invert"])   # the cached blend
            h = np.arange(1, ref.NH + 1)
            sel = (h * F <= 16000)
            got = db(at(ir, h[sel] * F))
            w = want[sel]
            m = w > -50
            e = np.abs(got - w)[m]
            rows.append((name, F, kw, np.median(e), e.max()))
    for r in rows:
        print(f"response: {r[0]:24s} F {r[1]:5.0f} {str(r[2]):18s} median {r[3]:.2f} dB, worst {r[4]:.2f} dB")
    print("response: harmonics up to 16 kHz whose target is above -50 dB")
    assert max(r[3] for r in rows) < 0.5


def morph():
    """Position jump: after one rebuild and its crossfade, the response is the new frame's."""
    global params_cur
    frames = read_wt(USER / "Fat Q Lowpass.wt")
    wf = prefilled(frames)
    params_cur = params(position=0.0)
    drive(wf, np.zeros((2000, 2)), params_cur)
    params_cur = params(position=1.0)
    drive(wf, np.zeros((ref.REBUILD + 3 * ref.B, 2)), params_cur)
    ir = measured(wf, 10.0)
    want = ref.shape(ref.curve_db(frames[-1])[0], 1.0, 0.0, False)
    h = np.arange(1, 1000)
    e = np.abs(db(at(ir, h * 10.0)) - want[:999])
    m = want[:999] > -60
    print(f"morph: after a jump 0 -> 1 the response is the last frame's: median {np.median(e[m]):.2f} dB, worst {e[m].max():.2f} dB")
    assert np.median(e[m]) < 0.5


def swap():
    """A new table: the steps around the current Position must hold it within six windows (the first
    pass after the change is dropped: it may straddle it), and get rebuilt."""
    a = read_wt(FACTORY / "Digital/Standard Four.wt")
    b = read_wt(USER / "Tilt.wt")
    wf, scan = scan_only(a, 0.6, 8, 1)
    v0 = wf.version.copy()
    wf, scan = scan_only(b, 0.6, 6, 1, wf, scan)
    f = 0.6 * (ref.S - 1)
    s0, s1 = int(f), int(f) + 1
    e = max(np.abs(wf.cache[s] - np.roll(frame_at(b, s / (ref.S - 1)), 1)).max() for s in (s0, s1))
    changed = (wf.version[s0] > v0[s0]) and (wf.version[s1] > v0[s1])
    print(f"swap: 6 windows ({6 * ref.W / SR * 1000:.0f} ms) after a table change, steps {s0} and {s1} hold the new "
          f"table (error {e:.1e}, marked changed: {changed}); full refresh takes {2 * ref.S * ref.W / SR:.1f} s")
    assert e < 1e-6 and changed


def stale():
    """After a table change, no step may still give the old table: away from Position the nearest step already read
    stands in until the scan reaches it. The same, with the same table re-read (LFO one point late): nothing is
    marked stale."""
    a = read_wt(FACTORY / "Digital/Standard Four.wt")
    b = read_wt(USER / "Tilt.wt")
    full = 2 * ref.S + 4
    wf, scan = scan_only(a, 0.6, full, 0)
    assert wf.valid.all()
    wf, scan = scan_only(b, 0.6, 4, 0, wf, scan)
    fresh = np.flatnonzero(wf.valid)
    worst = 0.0
    for pos in np.linspace(0, 1, 41):
        sa, sb, w, _ = wf.pick(pos)
        want = (1 - w) * frame_at(b, sa / (ref.S - 1)) + w * frame_at(b, sb / (ref.S - 1))
        worst = max(worst, np.abs(wf.frame(pos) - want).max())
    print(f"stale: 4 windows after a table change, {len(fresh)} steps read ({list(fresh)}); every Position gives a "
          f"frame of the new table (worst error {worst:.1e})")
    assert worst < 1e-6
    wf2, scan2 = scan_only(a, 0.6, full, 0)
    v = wf2.vcount
    wf2, scan2 = scan_only(a, 0.6, full, 1, wf2, scan2)
    print(f"stale: the same table, LFO one point late: all steps still read ({wf2.valid.all()}), "
          f"none newly read ({wf2.vcount - v})")
    assert wf2.valid.all() and wf2.vcount == v


def saw_mid(n_frames=4):
    """A band-limited sawtooth (harmonics 1/h) with its jump mid-cycle, as real tables have it (Fat Q Lowpass: at point
    ~1025): a flat filter, whose table phase is a delay of half a period."""
    t = np.arange(ref.NPT) / ref.NPT
    h = np.arange(1, ref.NH + 1)
    f = (np.sin(2 * np.pi * np.outer(t - 0.5, h)) / h).sum(1)
    return np.tile(f, (n_frames, 1))


def flat():
    """A flat table with its jump mid-cycle passes the input delayed by exactly LATENCY samples, in both Phase modes
    (Table shifts the response to start at 0; Minimum of a flat curve is no phase at all)."""
    D = ref.latency(SR)
    rng = np.random.default_rng(2)
    n = 9000
    x = rng.standard_normal((n, 2)) * 0.1
    X = np.fft.rfft(x, axis=0)
    X[np.fft.rfftfreq(n, 1 / SR) > 16000] = 0
    x = np.fft.irfft(X, n, axis=0)
    res = []
    for ph in (0, 1):
        for F in (1.0, 10.0, 300.0):
            y = drive(prefilled(saw_mid()), x, params(freq=knob(F), phase=ph))
            a, b = y[D + 600:], x[600:n - D]
            res.append((ph, F, db(np.sqrt(np.mean((a - b) ** 2))) - db(np.sqrt(np.mean(b ** 2)))))
    print("flat: mid-cycle saw vs input delayed " + str(D) + ": " + ", ".join(
        f"{'Min' if ph == 0 else 'Table'} F {F:g} {e:.1f} dB" for ph, F, e in res))
    assert all(e < -50 for *_, e in res)


def onset():
    """The response starts at the reported delay: Fat Q Lowpass and Highpass, both Phase modes, the peak within 3% of
    the period after it (not half a period; a low curve's own rise takes a few ms); with Minimum also the energy past half the period under -20 dB (Table keeps whatever
    the table has there)."""
    global params_cur
    rows = []
    for name in ("Classic/Fat Q Lowpass", "Classic/Fat Q Highpass"):
        frames = read_wt(FILTERS / f"{name}.wt")
        for ph in (0, 1):
            for F in (2.0, 10.0, 100.0):
                params_cur = params(position=0.5, freq=knob(F), phase=ph)
                ir = measured(prefilled(frames), F)[PRE:]
                peak = np.argmax(np.abs(ir)) / SR * 1000
                share = peak / (1000 / F)
                late = db(np.sqrt(np.sum(ir[int(SR / F / 2):] ** 2) / np.sum(ir ** 2)))
                rows.append((name, ph, F, peak, late, share))
    for r in rows:
        print(f"onset: {r[0]:22s} {'Min  ' if r[1] == 0 else 'Table'} F {r[2]:5g}: peak {r[3]:.2f} ms ({100 * r[5]:.1f}% of the period) after the delay, "
              f"energy past half a period {r[4]:.1f} dB")
    assert all(r[5] < 0.03 and (r[1] == 1 or r[4] < -20) for r in rows)


def levels():
    """Output levels with auto gain: noise keeps its loudness, a sine in the passband stays out of the saturator."""
    rng = np.random.default_rng(3)
    n = int(0.5 * SR)
    for name, pos in (("Fat Q Lowpass", 0.0), ("Peakdrop", 0.5)):
        frames = read_wt(USER / f"{name}.wt")
        x = 0.25 * rng.standard_normal((n, 2))
        y = drive(prefilled(frames), x, params(position=pos, autogain=True))
        tail = slice(n // 2, n)
        ch = db(np.sqrt(np.mean(y[tail] ** 2))) - db(np.sqrt(np.mean(x[tail] ** 2)))
        t = np.arange(n) / SR
        s = 0.5 * np.sin(2 * np.pi * 300.0 * t)
        ys = drive(prefilled(frames), np.stack([s, s], 1), params(position=pos, autogain=True))
        print(f"levels {name} {pos}: noise {ch:+.1f} dB, a 300 Hz sine at -6 dBFS peaks at "
              f"{db(np.abs(ys[tail]).max()):+.1f} dBFS")


def headroom():
    """The safety saturator leaves everything up to +6 dBFS alone (rev 12; it was -6 dBFS, colouring loud clean
    signals): a flat table passes a 0 dBFS and a +5.5 dBFS sine as the input delayed, and only runaway levels bend."""
    D = ref.latency(SR)
    n = 9000
    t = np.arange(n) / SR
    res = []
    for lvl in (0.0, 5.5):
        a = 10 ** (lvl / 20)
        s = a * np.sin(2 * np.pi * 220.0 * t)
        x = np.stack([s, s], 1)
        y = drive(prefilled(saw_mid()), x, params(freq=knob(10.0)))
        u, v = y[D + 600:], x[600:n - D]
        res.append((lvl, db(np.sqrt(np.mean((u - v) ** 2))) - db(np.sqrt(np.mean(v ** 2)))))
    knee = [ref.safety(v) for v in (1.99, 2.0, 2.01, 3.0, 8.0, 100.0)]
    print("headroom: flat table, sine vs input delayed: " + ", ".join(f"{l:+.1f} dBFS {e:.1f} dB" for l, e in res)
          + "; safety(1.99, 2, 2.01, 3, 8, 100) = " + ", ".join(f"{k:.4f}" for k in knee))
    assert all(e < -50 for _, e in res)
    assert knee[0] == 1.99 and abs(knee[2] - 2.01) < 1e-4 and knee[5] < 4.0 and knee[3] < 3.0


params_cur = None

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    for name in ("readout", "swap", "stale", "passthrough", "flat", "onset", "morph", "response", "levels", "headroom"):
        if which in (name, "all"):
            globals()[name]()
