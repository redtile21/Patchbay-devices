"""Offline checks of ref.py (the reference of tableshaper.nitro). DESIGN.md, milestone 1.
Run: uv run --with numpy python test_dsp.py [clean|tone|ends|dc|spread|alias|adaa|crackle|flat|nyquist|zipper|latency|safety|scan|swap|padded|spreadscan|bias|autogain|tables|all]"""
from __future__ import annotations

import math
import sys
import time
from pathlib import Path

import numpy as np

import gen
import ref

SR = 48000.0
SHAPERS = Path.home() / "dev/WT Wavetables/Waveshaping"    # third-party: tested here, never shipped
FAILS = []


def check(name, ok, detail=""):
    print(f"  {'pass' if ok else 'FAIL'}  {name}  {detail}")
    if not ok:
        FAILS.append(name)


def db(v):
    return 20 * math.log10(max(float(v), 1e-30))


def rms(x):
    return float(np.sqrt(np.mean(np.square(x))))


def sine(f, secs=0.25, amp=0.5, sr=SR):
    t = np.arange(int(secs * sr)) / sr
    s = amp * np.sin(2 * math.pi * f * t)
    return np.stack([s, s], axis=1)


def fold_table(frames=16):
    """A sine fold growing from the clean line (frame 0) to 8 folds: WigTable's ShaperShape "Sine Fold" family."""
    x = np.linspace(-1, 1, ref.N)
    out = [x]
    for i in range(1, frames):
        k = 1 + 7 * i / (frames - 1)
        out.append(np.sin(math.pi / 2 * k * x))
    return np.array(out)


def t_clean():
    """A clean line passes the sound unchanged at every Quality and Tone, Auto Gain off: wet equals the dry path
    through the DC blocker (the blocker alone is wet-only: 8 Hz, -35 dB of difference at 440 Hz, a phase shift)."""
    cache = ref.cache_from_frames(ref.identity_table())
    x = sine(440) + sine(3000, amp=0.2)
    for q in range(3):
        for tone in (-6.0, 0.0, 6.0):
            _, wet, dry = ref.process(cache, x, quality=q, tone=tone, autogain=False)
            ref_ = np.stack([ref.dc_block(dry[:, c], SR) for c in range(2)], axis=1)
            err = db(rms(wet[4800:] - ref_[4800:]) / rms(ref_[4800:]))
            check(f"clean {ref.QUALITY[q]}x tone {tone:+.0f}", err < -60, f"wet - dry {err:.1f} dB")


def t_tone():
    x = np.random.default_rng(1).standard_normal(48000)
    for tone in (-6.0, 3.0, 6.0):
        y = ref.untilt(ref.tilt(x, SR, tone), SR, tone)
        err = db(rms(y - x) / rms(x))
        check(f"tone {tone:+.0f} undone", err < -120, f"{err:.1f} dB")


def t_ends():
    """Input beyond ±1 holds the curve's end values (a fold ending at 0 stays at 0)."""
    frames = ref.identity_table()
    frames[0] = np.sin(math.pi * np.linspace(-1, 1, ref.N))   # ends at 0
    cache = ref.cache_from_frames(frames)
    y = ref.shape(cache, np.zeros(5), np.array([-5.0, -1.0, 0.0, 1.0, 5.0]))
    check("ends hold", np.allclose(y[[0, 1, 3, 4]], 0.0, atol=1e-9), f"{np.round(y, 6)}")
    line = ref.cache_from_frames(ref.identity_table())
    xs = np.linspace(-1, 1, 1001)
    check("clean line is exact", np.max(np.abs(ref.shape(line, np.zeros_like(xs), xs) - xs)) < 1e-12)


def t_dc():
    """A table offset at input 0 (like Duck Fat's +0.68) leaves no DC after the blocker."""
    cache = ref.cache_from_frames(np.tile(0.6 + 0.4 * np.linspace(-1, 1, ref.N), (1, 1)))
    _, wet, _ = ref.process(cache, sine(200, secs=1.0), quality=0, autogain=False)
    dc = abs(float(np.mean(wet[-4800:, 0])))
    check("dc removed", dc < 1e-3, f"last 0.1 s mean {dc:.2e}")


def t_spread():
    cache = ref.cache_from_frames(fold_table())
    x = sine(220)
    _, wet, _ = ref.process(cache, x, position=0.5, spread=0.0, quality=0, autogain=False)
    check("spread 0: channels alike", np.max(np.abs(wet[:, 0] - wet[:, 1])) < 1e-12)
    _, wet, _ = ref.process(cache, x, position=0.5, spread=0.3, quality=0, autogain=False)
    d = db(rms(wet[:, 0] - wet[:, 1]) / rms(wet[:, 0]))
    check("spread 30%: channels differ", d > -20, f"L - R {d:.1f} dB")


def alias_db(y, f0, sr=SR):
    """Energy outside the harmonics of f0, relative to the total (Hann window)."""
    w = np.hanning(len(y))
    s = np.abs(np.fft.rfft(y * w)) ** 2
    fr = np.fft.rfftfreq(len(y), 1 / sr)
    h = np.round(fr / f0)
    on = (np.abs(fr - h * f0) < 3 * sr / len(y)) & (h >= 1)
    return 10 * math.log10(s[~on].sum() / s.sum())


def t_alias():
    """A hard sine fold at 2.1 kHz: aliasing falls with Quality (numbers recorded in DESIGN.md)."""
    cache = ref.cache_from_frames(fold_table())
    x = sine(2100, secs=0.2, amp=0.9)
    res = []
    for q in range(3):
        _, wet, _ = ref.process(cache, x, position=1.0, drive=6.0, quality=q, autogain=False)
        res.append(alias_db(wet[2400:, 0], 2100))
    print(f"        aliasing 2x {res[0]:.1f}, 4x {res[1]:.1f}, 8x {res[2]:.1f} dB")
    check("aliasing falls with Quality", res[0] > res[1] > res[2])


def saw(f0, secs=1.0, amp=0.5):
    """A band-limited saw (harmonics to 20 kHz), like a synth's."""
    t = np.arange(int(SR * secs)) / SR
    x = sum(np.sin(2 * math.pi * k * f0 * t) / k for k in range(1, int(20000 / f0) + 1))
    x = -amp * 2 / math.pi * x
    return np.stack([x, x], axis=1)


def inharmonic_db(y, f0, sr=SR):
    """Energy between the harmonics of f0 (more than 12 Hz off), relative to that on them, 20 Hz-20 kHz
    (Blackman-Harris window): the aliasing a sustained note gets."""
    n = len(y)
    a = (0.35875, 0.48829, 0.14128, 0.01168)
    k = np.arange(n) * 2 * math.pi / (n - 1)
    w = a[0] - a[1] * np.cos(k) + a[2] * np.cos(2 * k) - a[3] * np.cos(3 * k)
    s = np.abs(np.fft.rfft(y * w)) ** 2
    fr = np.fft.rfftfreq(n, 1 / sr)
    h = fr / f0
    near = np.abs(h - np.round(h)) * f0 < 12
    band = (fr > 20) & (fr < 20000)
    return 10 * math.log10(s[band & ~near].sum() / s[band & near].sum())


def t_adaa():
    """ADAA2's parts: the stored second integral gives the curve, its integral and its second integral exactly (past the
    ends too), and on a straight line ADAA2 is the 3-point average."""
    rng = np.random.default_rng(3)
    cache = ref.cache_from_frames(np.stack([np.sin(7 * np.linspace(-1, 1, ref.N)) * 0.9,
                                            rng.uniform(-1, 1, ref.N)]))
    G = ref.integral2(cache)
    x = rng.uniform(-2.5, 2.5, 300)
    pos = rng.uniform(0, 1, len(x))
    f, F, GG = ref.prims(cache, G, pos, x)
    worst = [0.0, 0.0, 0.0]
    for i in range(len(x)):
        bp = np.linspace(-1.0, 1.0, ref.N)              # the curve's breakpoints: trapezoids are exact between them
        t = np.unique(np.concatenate([bp[(bp > min(x[i], -1.0)) & (bp < x[i])], [-1.0, x[i]]]))
        if x[i] < -1:
            t = np.array([-1.0, x[i]])
        fv = ref.shape(cache, np.full(len(t), pos[i]), t)
        Fv = np.concatenate([[0.0], np.cumsum(0.5 * (fv[1:] + fv[:-1]) * np.diff(t))])
        # F is quadratic between breakpoints: Simpson on each interval is exact for G
        tm = 0.5 * (t[1:] + t[:-1])
        fm = ref.shape(cache, np.full(len(tm), pos[i]), tm)
        Fm = Fv[:-1] + (fv[:-1] + fm) * 0.25 * np.diff(t)  # F at the midpoints (f linear: trapezoid exact)
        Gv = np.sum(np.diff(t) / 6 * (Fv[:-1] + 4 * Fm + Fv[1:]))
        for k, (a, b) in enumerate(((f[i], fv[-1]), (F[i], Fv[-1]), (GG[i], Gv))):
            worst[k] = max(worst[k], abs(a - b))
    check("adaa2: curve, integral, second integral exact", max(worst) < 1e-6,
          "worst " + ", ".join(f"{w:.1e}" for w in worst))
    line = ref.cache_from_frames(ref.identity_table())
    v = rng.uniform(-0.95, 0.95, 1000)
    a = ref.shape_adaa2(line, ref.integral2(line), np.zeros(len(v)), v)
    check("adaa2 on the clean line: the 3-point average", np.max(np.abs(a - ref.average3(v))) < 1e-9,
          f"{np.max(np.abs(a - ref.average3(v))):.1e}")
    smooth_c = ref.cache_from_frames(np.sin(3 * ref.identity_table()))
    near = 0.3 + rng.uniform(-3e-5, 3e-5, 200)          # differences under ADAA_TOL: the fallbacks
    a = ref.shape_adaa2(smooth_c, ref.integral2(smooth_c), np.zeros(len(near)), near, prev1=0.3, prev2=0.3)
    b = ref.shape(smooth_c, np.zeros(len(near)), ref.average3(near, 0.3, 0.3))
    check("adaa2 fallbacks: the curve at the mean, for near-equal inputs", np.max(np.abs(a - b)) < 1e-4,
          f"{np.max(np.abs(a - b)):.1e}")


def t_crackle():
    """Live test 2's crackle: a saw folded hard is grainy from aliasing. ADAA2 takes it far under the plain
    oversampling's, high notes too (numbers in DESIGN.md)."""
    fold = SHAPERS / "Folding/Foldback.wt"
    cache = ref.cache_from_frames(ref.read_wt(fold) if fold.exists() else fold_table())
    for f0, secs, want in ((130.813, 1.0, (-70, -88, -90)), (2093.0, 1.0, (-55, -78, -86))):
        x = saw(f0, secs=secs)
        for q in range(3):
            k = ref.QUALITY[q]
            u = ref.up(x[:, 0], k) * ref.dbgain(24.0)
            plain = ref.down(ref.shape(cache, np.ones(len(u)), u), k)
            _, wet, _ = ref.process(cache, x, position=1.0, drive=24.0, quality=q, autogain=False)
            a, b = inharmonic_db(plain[6000:], f0), inharmonic_db(wet[6000:, 0], f0)
            check(f"crackle {f0:.0f} Hz {k}x: ADAA2 under {want[q]} dB", b < want[q], f"plain {a:.1f} dB, ADAA2 {b:.1f} dB")


def t_nyquist():
    """A synth saw whose harmonics reach 23.9 kHz (live test 3: Vital's C7 reaches 23 kHz). The steep first half-band
    keeps their images out of the curve."""
    import halfband
    check("halfband designer reproduces COEFS", max(abs(a - b) for a, b in zip(halfband.design(8, 0.04), halfband.COEFS)) < 1e-11)
    fold = SHAPERS / "Folding/Foldback.wt"
    cache = ref.cache_from_frames(ref.read_wt(fold) if fold.exists() else fold_table())
    t = np.arange(int(SR)) / SR
    x = -0.25 * 2 / math.pi * sum(np.sin(2 * math.pi * k * 2093.0 * t) / k for k in range(1, int(23900 / 2093.0) + 1))
    x = np.stack([x, x], 1)
    for q, want in ((1, -72), (2, -90)):
        _, wet, _ = ref.process(cache, x, position=1.0, drive=24.0, quality=q, autogain=False)
        e = inharmonic_db(wet[6000:, 0], 2093.0)
        check(f"C7 saw to 23.9 kHz, Foldback +24 dB, {ref.QUALITY[q]}x: under {want} dB", e < want,
              f"{e:.1f} dB (first stage as the others: 4x -58, 8x -57)")


def t_flat():
    """The dry path (and so a clean table) is flat: ADAA2's dip taken out by the EQ."""
    imp = np.zeros(1 << 14)
    imp[0] = 1.0
    for q, k in enumerate(ref.QUALITY):
        for sr in (44100.0, 48000.0, 96000.0):
            h = ref.eq(ref.down(ref.average3(ref.up(imp, k)), k), q)
            H = np.abs(np.fft.rfft(h))
            fr = np.fft.rfftfreq(len(h), 1 / sr)
            band = (fr > 20) & (fr < min(18000.0, 0.4 * sr))
            r = 20 * np.log10(H[band])
            check(f"flat {k}x at {sr / 1000:g} kHz, 20 Hz-{min(18, 0.4 * sr / 1000):g} kHz", np.max(np.abs(r)) < 0.3,
                  f"{r.min():+.3f}..{r.max():+.3f} dB")


def stepped(a, b, n, block=512):
    """A parameter swept from a to b the way Bitwig sends automation: held for a block, then a step."""
    ramp = np.linspace(a, b, n)
    return ramp[(np.arange(n) // block) * block]


def t_zipper():
    """Drive automation in 512-sample steps: smoothed, its steps stay well under the signal (DESIGN.md, live test 2)."""
    fold = SHAPERS / "Folding/Foldback.wt"
    cache = ref.cache_from_frames(ref.read_wt(fold) if fold.exists() else fold_table())
    n = int(4 * SR)
    x = saw(130.813, secs=4.0)
    res = {}
    for name, d in (("stepped", stepped(0.0, 24.0, n)), ("ramp", np.linspace(0.0, 24.0, n))):
        _, wet, _ = ref.process(cache, x, position=1.0, drive=d, quality=1, autogain=False)
        res[name] = inharmonic_db(wet[int(SR):int(3 * SR), 0], 130.813)
    check("drive in 512-sample steps: smoothed to near a ramp", res["stepped"] < res["ramp"] + 3,
          f"inharmonic {res['stepped']:.1f} dB (a smooth ramp {res['ramp']:.1f} dB; unsmoothed steps were -51 dB)")


def t_latency():
    """The pairs' low-frequency delay: the device reports the 8x one and pads 2x and 4x to it (DESIGN.md, risk 4)."""
    d = [ref.group_delay(k) for k in ref.QUALITY]
    print(f"        delay at 100 Hz: 2x {d[0]:.2f}, 4x {d[1]:.2f}, 8x {d[2]:.2f} samples")
    check("EQ taps as fitted (ref.fit_eq), and the same in gen.py",
          all(np.allclose(t, ref.fit_eq(k, len(t)), atol=1e-12) for k, t in zip(ref.QUALITY, ref.EQ))
          and tuple(map(tuple, gen.EQ)) == tuple(map(tuple, ref.EQ)))


def t_safety():
    v = np.linspace(-10, 10, 20001)
    y = ref.safety(v)
    inside = np.abs(v) <= ref.KNEE
    check("safety: untouched to +6 dBFS", np.array_equal(y[inside], v[inside]))
    check("safety: below its ceiling, rising", np.max(np.abs(y)) <= ref.CEIL and np.all(np.diff(y) >= 0))
    d = np.diff(y) / np.diff(v)
    check("safety: smooth at the knee", abs(d[np.searchsorted(v, ref.KNEE)] - 1.0) < 1e-3)


def t_scan():
    """The table read through scan, LFO and reader: right with an LFO on time or a sample late, ends intact."""
    fr = ref.read_wt(SHAPERS / "Distortion/Simple Sym.wt") if SHAPERS.exists() else fold_table()
    for lat in (0, 1):
        r, e = ref.read_run([(0, fr)], np.full(12000, 0.3), latency=lat)
        err = e[-1][2]
        check(f"read, LFO {lat} sample(s) late", err < 3e-3, f"curve error {err:.5f}")
        truth = ref.frame_at(fr, 0.3)
        c = r.curve(0.3)
        check(f"ends intact, LFO {lat} late", abs(c[0] - truth[0]) < 1e-3 and abs(c[-1] - truth[-1]) < 0.02,
              f"-1 end {c[0]:+.4f} (true {truth[0]:+.4f}), +1 end {c[-1]:+.4f} (true {truth[-1]:+.4f})")


def t_swap():
    """A new table (DESIGN.md, risk 1): Position still, then swept right after the change."""
    if not SHAPERS.exists():
        print("  skip  swap (no ~/dev/WT Wavetables/Waveshaping)")
        return
    sr = int(SR)
    a = ref.read_wt(SHAPERS / "Distortion/Simple Sym.wt")
    b = ref.read_wt(SHAPERS / "Folding/Foldback.wt")
    _, e = ref.read_run([(0, a), (sr, b)], np.full(2 * sr, 0.4))
    # 0.3 s: the pass that straddles the change is dropped (one window more than before, live test 6)
    late = [x for n, _, x in e if n >= sr + int(0.3 * sr)]
    check("still: new table exact within 0.3 s", max(late) < 1e-3, f"worst after 0.3 s {max(late):.5f}")
    pos = np.concatenate([np.full(sr, 0.4), np.linspace(0, 1, 3 * sr)])
    _, e = ref.read_run([(0, a), (sr, b)], pos)
    sw = np.array([x for n, _, x in e if n >= sr + sr // 2])
    print(f"        swept 0-100% in 3 s right after the change: curve error median {np.median(sw):.3f}, "
          f"max {sw.max():.3f} (of ±1)")
    check("swept after a change: within 0.15", sw.max() < 0.15)
    pos = np.concatenate([np.full(12 * sr, 0.4), np.linspace(0, 1, 3 * sr)])
    _, e = ref.read_run([(0, a)], pos)
    sw = np.array([x for n, _, x in e if n >= 12 * sr])
    check("swept, cache full: within 0.002", sw.max() < 2e-3, f"max {sw.max():.5f}")


def t_padded():
    """Every Quality padded to about LATENCY samples: what the device reports is close at every setting."""
    tot = [ref.group_delay(k) + d for k, d in zip(ref.QUALITY, ref.PAD)]
    print("        padded delay at 100 Hz: " + ", ".join(f"{k}x {t:.2f}" for k, t in zip(ref.QUALITY, tot)))
    check("padded: within 0.7 of LATENCY", all(abs(t - ref.LATENCY) < 0.7 for t in tot))


def t_spreadscan():
    """With Spread on, the scan keeps the right channel's steps fresh too (after a table change)."""
    fr = ref.read_wt(SHAPERS / "Distortion/Simple Sym.wt") if SHAPERS.exists() else fold_table()
    other = fold_table()
    sr = int(SR)
    r, _ = ref.read_run([(0, other), (sr, fr)], np.full(sr + sr // 2, 0.2), spread=0.45)
    for p in (0.2, 0.65):
        e = float(np.max(np.abs(r.curve(p) - ref.frame_at(fr, p))))
        check(f"spread scan: position {p} fresh 0.5 s after a change", e < 1e-3, f"curve error {e:.5f}")


def t_bias():
    """Bias on a symmetric curve adds even harmonics; the blocker takes away its offset."""
    cache = ref.cache_from_frames(np.tanh(3 * ref.identity_table()))
    x = sine(1000, secs=0.5)
    for b, want in ((0.0, False), (0.4, True)):
        _, wet, _ = ref.process(cache, x, bias=b, quality=1, autogain=False)
        y = wet[12000:, 0]
        spec = np.abs(np.fft.rfft(y * np.hanning(len(y))))
        f = np.fft.rfftfreq(len(y), 1 / SR)
        h2 = db(spec[np.argmin(abs(f - 2000))] / spec[np.argmin(abs(f - 1000))])
        check(f"bias {b}: {'even harmonics' if want else 'odd only'}", (h2 > -40) == want, f"2nd harmonic {h2:.1f} dB")
        check(f"bias {b}: no offset", abs(float(np.mean(y))) < 1e-3, f"mean {np.mean(y):+.1e}")


def t_autogain():
    """Auto Gain holds the level: a hard fold at +24 dB drive comes out about as loud as it went in."""
    for name, table, drv in (("fold", fold_table(), 24.0), ("clean", ref.identity_table(), 0.0)):
        cache = ref.cache_from_frames(table)
        x = sine(220, secs=1.5, amp=0.3)
        _, wet, _ = ref.process(cache, x, position=1.0, drive=drv, quality=0, autogain=True)
        lv = db(rms(wet[48000:]) / rms(x[48000:]))
        check(f"autogain {name}", abs(lv) < 1.0, f"level {lv:+.2f} dB")


def t_tables():
    """Every table in ~/dev/WT Wavetables/Waveshaping, swept with Drive: finite, within the safety's ceiling."""
    files = sorted(SHAPERS.rglob("*.wt")) if SHAPERS.exists() else []
    if not files:
        print("  skip  tables (no ~/dev/WT Wavetables/Waveshaping)")
        return
    x = sine(110, secs=0.1, amp=0.8)
    pos = np.linspace(0, 1, len(x))
    bad = []
    for f in files:
        cache = ref.cache_from_frames(ref.read_wt(f))
        out, _, _ = ref.process(cache, x, position=pos, drive=12.0, bias=0.2, quality=0)
        if not np.all(np.isfinite(out)) or np.max(np.abs(out)) > ref.CEIL + 1e-9:
            bad.append(f.name)
    check(f"{len(files)} real tables", not bad, ", ".join(bad))


def t_presets():
    """Each factory preset (presets/preset_list.py) with its own table (tables/, made by tables.py) at its own
    settings: a band-limited saw at C3 and C6 stays clean (inharmonic under -80 dB), finite, near the input's level."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "presets"))
    from preset_list import PRESETS, MODEL, QUALITY
    tables = Path(__file__).resolve().parent.parent / "tables"
    for name, p in PRESETS.items():
        cache = ref.cache_from_frames(ref.read_wt(tables / f"{p['table']}.wt"))
        kw = {MODEL[k][0]: v * MODEL[k][1] for k, v in p.items() if k in MODEL}
        q = QUALITY.index(p.get("QUALITY", "4x"))
        worst, levels, finite = -999.0, [], True
        for f0 in (130.813, 1046.5):
            x = saw(f0, 1.5)
            out, _, _ = ref.process(cache, x, quality=q, **kw)
            y = out[24000:, 0]
            finite = finite and bool(np.all(np.isfinite(out)))
            worst = max(worst, inharmonic_db(y, f0))
            levels.append(20 * math.log10(np.sqrt(np.mean(y ** 2)) / np.sqrt(np.mean(x[24000:, 0] ** 2))))
        check(f"preset {name} ({p['table']}, {QUALITY[q]})", finite and worst < -80 and max(abs(v) for v in levels) < 4,
              f"inharmonic worst {worst:.1f} dB, level {', '.join(f'{v:+.1f}' for v in levels)} dB")


TESTS = {"clean": t_clean, "tone": t_tone, "ends": t_ends, "dc": t_dc, "spread": t_spread, "alias": t_alias, "adaa": t_adaa, "crackle": t_crackle, "flat": t_flat, "nyquist": t_nyquist, "zipper": t_zipper,
         "latency": t_latency, "safety": t_safety, "scan": t_scan, "swap": t_swap, "padded": t_padded, "spreadscan": t_spreadscan, "bias": t_bias, "autogain": t_autogain, "tables": t_tables, "presets": t_presets}

if __name__ == "__main__":
    which = sys.argv[1:] or ["all"]
    for name, fn in TESTS.items():
        if "all" in which or name in which:
            t = time.time()
            print(f"{name}:")
            fn()
            print(f"        ({time.time() - t:.1f} s)")
    print("FAILED: " + ", ".join(FAILS) if FAILS else "ALL PASS")
    sys.exit(1 if FAILS else 0)
