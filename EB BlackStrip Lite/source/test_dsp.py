"""Runs EB BlackStrip Lite's own Nitro code offline, as C.
Run: uv run -q --with numpy python test_dsp.py [test ...]   (ends TESTS_OK; needs clang)"""
import ctypes, math, re, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
from spec import LATENCY, SPEC

HERE = Path(__file__).resolve().parent
SR = 48000
CEIL = 10 ** (-0.1 / 20)
DECS = [(d[7], d[4]) for d in SPEC["decimals"]]
PORTS = DECS + [(c[5], c[3]) for c in SPEC["choices"]] + [(t[4], int(t[2])) for t in SPEC["toggles"]]
NAMES = [p[0] for p in PORTS]
fails = []


def to_c(src):
    """As EB Enhance's test_dsp.py: clang's vector types do f32<2> arithmetic as Nitro does."""
    s = re.sub(r"//[^\n]*", "", src)
    s = s[s.index("{", s.index("component")) + 1:s.rindex("}")]
    s = re.sub(r"audio_inport in;", "static f2 in;", s)
    s = re.sub(r"audio_outport out;", "static f2 out;", s)
    s = re.sub(r"(audio_inport|audio_outport|value_inport) ", "static ", s)
    s = s.replace("EC.samplerate", "SRATE")
    s = re.sub(r"f32<(2?)>\[(\d+)\] (\w+);", r"static f2 \3[\2];", s)
    s = re.sub(r"(f32|i32|f64)\[(\d+)\] (\w+);", r"static \1 \3[\2];", s)
    s = re.sub(r"f32<2?>", "f2", s).replace("f32<4>", "f4")
    while "cast(" in s:
        i = s.index("cast(")
        j, d = i + 5, 1
        while d:
            d += {"(": 1, ")": -1}.get(s[j], 0)
            j += 1
        e, t = s[i + 5:j - 1].rsplit(",", 1)
        s = f"{s[:i]}(({t.strip()})({e})){s[j:]}"
    s = re.sub(r"(disp_[ab]) = <(.*)>;", r"\1 = (f4){\2};", s)
    s = re.sub(r"<(?=[^\s=])(.*?)(?<=\S)>", r"((f2){\1})", s)
    s = re.sub(r"(?<![\w.])(\d+\.\d+)", r"\1f", s).replace("bool ", "int ")
    s = re.sub(r"\breset\s*\{", "void reset_(void) {", s)
    s = re.sub(r"\bprocess\s*\{", "void process_(void) {", s)
    out, depth = [], 0
    for ln in s.split("\n"):
        if depth == 0 and re.match(r"\s*(f32|i32|f64|f2|f4|int) \w+( = .*)?;", ln):
            ln = "static " + ln.strip()
        depth += ln.count("{") - ln.count("}")
        out.append(ln)
    sets = " ".join(f"{n} = c[{i}];" for i, n in enumerate(NAMES))
    return ("#include <tgmath.h>\n#include <time.h>\ntypedef float f32; typedef int i32; typedef double f64;\n"
            "typedef float f2 __attribute__((ext_vector_type(2))); typedef float f4 __attribute__((ext_vector_type(4)));\n"
            "static float SRATE;\n" + "\n".join(out) + """
double run(int n, const float *x, const float *c, float sr, float *y, float *d) {
    SRATE = sr; struct timespec a, b; clock_gettime(CLOCK_MONOTONIC, &a);
    for (int i = 0; i < n; i++, c += %d) {
        in = (f2){x[2*i], x[2*i+1]}; %s
        process_(); y[2*i] = out[0]; y[2*i+1] = out[1];
        for (int k = 0; k < 4; k++) { d[8*i+k] = display[k]; d[8*i+4+k] = display2[k]; } }
    clock_gettime(CLOCK_MONOTONIC, &b); return (b.tv_sec - a.tv_sec) + 1e-9 * (b.tv_nsec - a.tv_nsec); }
""" % (len(NAMES), sets))


TMP = Path(tempfile.mkdtemp())
(TMP / "lite.c").write_text(to_c((HERE / "lite.nitro").read_text()))
subprocess.run(["clang", "-O2", "-shared", "-fPIC", "-w", "-o", str(TMP / "lite.dylib"), str(TMP / "lite.c")], check=True)
count = 0


def run(x, sr=SR, **kw):
    """A fresh device on stereo x. Controls: numbers or one value per sample; *_hz in Hz."""
    global count
    count += 1
    assert set(kw) <= set(NAMES), kw
    lib = TMP / f"l{count}.dylib"
    lib.write_bytes((TMP / "lite.dylib").read_bytes())
    fn = ctypes.CDLL(str(lib)).run
    fn.restype = ctypes.c_double
    fp = np.ctypeslib.ndpointer(np.float32, flags="C")
    fn.argtypes = [ctypes.c_int, fp, fp, ctypes.c_float, fp, fp]
    n = len(x)
    vals = [(np.log(kw[k]) if k.endswith("_hz") else kw[k]) if k in kw else d for k, d in PORTS]
    c = np.stack([np.broadcast_to(np.asarray(v, np.float32), n) for v in vals], 1)
    y, d = np.zeros((n, 2), np.float32), np.zeros((n, 8), np.float32)
    run.secs = fn(n, np.ascontiguousarray(x, np.float32), np.ascontiguousarray(c, np.float32), sr, y, d)
    b = d[:, 4:].astype(float)       # unpack display2 as panel.sksl does
    pk, ho = np.round(b[:, 0] * 1048576), np.round(b[:, 2] * 65536)
    lu = lambda f: np.where(f > .0005, f * 80 - 70, -np.inf)
    run.peaks = np.stack([pk // 1024, pk % 1024], 1) * .1 - 60
    run.held = np.stack([ho // 256, ho % 256], 1) * .1
    run.lufs = np.stack([lu(b[:, 1]), lu(b[:, 3] - np.floor(b[:, 3] + .0005))], 1)
    run.disp = d
    lib.unlink()
    return y.astype(float)


def st(v): return np.stack([v, v], 1)
def sine(f, dbfs, secs, sr=SR): return st(10 ** (dbfs / 20) * np.sin(2 * np.pi * f * np.arange(int(secs * sr)) / sr))
def db(v): return 20 * math.log10(max(float(v), 1e-12))
def rms(v): return db(np.sqrt(np.mean(np.square(v))))


def music(secs, sr=SR, seed=1, peak=0.5):
    rng = np.random.default_rng(seed)
    n = int(secs * sr); t = np.arange(n) / sr; k = t % 0.5; h = (t + 0.25) % 0.25
    x = 0.6 * np.exp(-k * 18) * np.sin(2 * np.pi * (50 * k + 2.7 * (1 - np.exp(-k * 30)))) + 0.15 * np.exp(-h * 60) * rng.standard_normal(n)
    side = 0.01 * rng.standard_normal(n)
    for i, f in enumerate((330, 415, 494, 1320, 2640, 5280)):
        x += 0.05 / (1 + i / 3) * np.sin(2 * np.pi * f * t); side += 0.02 * np.sin(2 * np.pi * f * 1.003 * t + i)
    s = np.stack([x + side, x - side], 1)
    return s * peak / np.abs(s).max()


def check(what, ok, note=""):
    print(f"  {'ok  ' if ok else 'FAIL'} {what} {note}")
    if not ok: fails.append(what)


ALL = dict(gain_db=2, mono_hz=120, hp_hz=30, lp_hz=16000, low_gain=3, lm_gain=-3, hm_gain=2, high_gain=3,
           threshold=-20, makeup=6, character=2, amount=50, drive=6, clip_on=1)


def t_neutral():
    x = music(2)
    y = run(x)
    e = np.abs(y[LATENCY:] - x[:-LATENCY].astype(np.float32)).max()
    check("a new device only delays", e == 0, f"largest difference {e}")


def response(sr=SR, **kw):
    x = np.zeros((65536, 2)); x[30000] = 0.001
    n = 30000
    y = run(x, sr, **kw)[:, 0] / 0.001
    return np.fft.rfftfreq(len(x), 1 / sr), np.fft.rfft(np.roll(y, -n)), y


def t_latency():
    for sr in (44100, 48000, 96000, 192000):
        for nm, kw in (("clip", dict(clip_on=1)), ("tube", dict(character=1, amount=1)), ("comp", dict(threshold=-18))):
            f, H, y = response(sr, **kw)
            gd = -np.gradient(np.unwrap(np.angle(H)), f[1]) / (2 * np.pi) * sr
            g = gd[(f > 1000) & (f < 5000)].mean()
            check(f"{sr} {nm}: {g:.2f} samples", abs(g - LATENCY) < 0.6)
    for sr in (44100, 48000, 96000):
        f, H, y = response(sr, clip_on=1)
        m = 20 * np.log10(np.abs(H))
        for hz, most in ((100, .25), (5000, .25), (10000, .25), (15000, .25), (16000, .25), (18000, 1.0)):
            v = m[np.argmin(abs(f - hz))]
            check(f"{sr}: clip stage at {hz}: {v:+.2f} dB", abs(v) < most)


def t_eq():
    at = lambda f, H, hz: 20 * np.log10(abs(H[np.argmin(abs(f - hz))]))
    for p, hz in (("lm", 500), ("hm", 2500)):
        for g in (2, 6, -15):
            f, H, _ = response(**{f"{p}_gain": g, f"{p}_hz": hz})
            m = 20 * np.log10(np.abs(H)); half = f[(m / g > .5)]
            check(f"{p} {g:+} dB: {at(f, H, hz):+.2f} dB, {np.log2(half[-1] / half[0]):.2f} oct", abs(at(f, H, hz) - g) < .05)
    f, H, _ = response(low_gain=9, low_hz=100); m = 20 * np.log10(np.abs(H))
    check(f"low shelf: 10 Hz {at(f, H, 10):+.2f}, 100 Hz {at(f, H, 100):+.2f}, 5 kHz {at(f, H, 5000):+.2f}, top {m[1:].max():.2f}", abs(at(f, H, 100) - 4.5) < .1 and m[1:].max() < 9.05)
    f, H, _ = response(high_gain=-9, high_hz=8000)
    check(f"high shelf: 100 Hz {at(f, H, 100):+.2f}, 8 kHz {at(f, H, 8000):+.2f}, 22 kHz {at(f, H, 22000):+.2f}", abs(at(f, H, 8000) + 4.5) < .1)
    f, H, _ = response(hp_hz=100); check(f"HP 100: {at(f, H, 100):+.2f}, at 50 {at(f, H, 50):+.2f}", abs(at(f, H, 100) + 3.01) < .1)
    f, H, _ = response(lp_hz=5000); check(f"LP 5k: {at(f, H, 5000):+.2f}, at 10k {at(f, H, 10000):+.2f}", abs(at(f, H, 5000) + 3.01) < .1)


def t_analogue():
    """The bells, high shelf and low-pass against the analogue curves they copy, up to 20 kHz (where those are above -24 dB)."""
    def curve(kind, f0, g, f):
        w, A = 1j * f / f0, 10 ** (g / 40)
        if kind == "bell": q = .5 + .06 * abs(g); return (w * w + w * A / q + 1) / (w * w + w / (A * q) + 1)
        if kind == "high": return A * (A * w * w + A ** .5 / .71 * w + 1) / (w * w + A ** .5 / .71 * w + A)
        return 1 / (w * w + 2 ** .5 * w + 1)
    for sr in (44100, 48000, 96000):
        for kind, f0s, gs, lim in (("bell", (600, 2500, 8000), (-15, -6, 3, 6, 15), 1.9), ("high", (1500, 8000, 16000), (-15, -6, 3, 6, 15), 2.2), ("lp", (1000, 5000, 12000, 18000), (0,), 1.4)):
            worst = (0,); every = []
            for f0 in f0s:
                for g in gs:
                    kw = dict(hm_gain=g, hm_hz=f0) if kind == "bell" else dict(high_gain=g, high_hz=f0) if kind == "high" else dict(lp_hz=f0)
                    f, H, _ = response(sr, **kw); k = (f > 20) & (f < 20000); want = 20 * np.log10(np.abs(curve(kind, f0, g, f[k])))
                    e = np.where(want > -24, np.abs(20 * np.log10(np.abs(H[k])) - want), 0).max(); every.append(e); worst = max(worst, (e, f0, g))
            check(f"{sr} {kind}: worst {worst[0]:.2f} dB (at {worst[1]} Hz, {worst[2]:+} dB), typical {np.median(every):.2f}", worst[0] < lim)


def t_lowdist():
    """Bass through the compressor and limiter: the gain must not follow the wave."""
    for hz in (45, 50, 100, 1000):
        for nm, kw in (("comp 0.1/50 ms", dict(attack=.1, release=50)), ("limit, release 20", dict(limit_on=1, release=20))):
            S = np.abs(np.fft.rfft(run(sine(hz, 0, 3), threshold=-18, **kw)[-SR:, 0])); r = S.copy(); r[hz] = 0; r[0] = 0
            v = 20 * np.log10(np.sqrt((r ** 2).sum()) / S[hz]); check(f"{hz} Hz {nm}: {v:.0f} dB", v < -80)
    b = sine(1000, -40, 1); b[SR // 2:] *= 100
    for a in (1, 10, 100):
        run(b, threshold=-18, attack=a, release=2000); gr = run.disp[:, 2] * 40
        t = (np.argmax(gr[SR // 2:] > .63 * 13.5)) / 48; check(f"attack {a} ms: 63 % of the reduction after {t:.1f} ms", .5 * a < t < 1.6 * a + 1)
    x = sine(1000, 0, 2); x[SR:] *= .01
    y = run(x, threshold=-18, release=100)[SR:]; lv = [db(np.abs(y[int(m * 48):int(m * 48) + 96]).max() / .01) for m in (5, 60, 115, 400)]
    check(f"release 100 ms: gain at 5, 60, 115, 400 ms {[round(v, 1) for v in lv]} dB", -14 < lv[0] < -11 and -6.5 < lv[2] < -3.5 and lv[3] > -.5)


def t_character():
    t = np.arange(2 * SR) / SR
    for c, nm in ((1, "tube"), (2, "tape")):
        for f in (587, 2349):
            w = sum(np.sin(2 * np.pi * f * k * t) / k for k in range(1, int(20000 / f) + 1)); w = st(w / np.abs(w).max())
            S = np.abs(np.fft.rfft(run(w, character=c, amount=100, gain_db=12)[SR:, 0])); h = np.zeros(len(S), bool); h[::f] = True; k = (np.arange(len(S)) < 18000) & ~h
            k[:20] = False; v = 20 * np.log10(np.sqrt((S[k] ** 2).sum() / (S[h] ** 2).sum())); check(f"{nm} at 100 %, +12 dB saw {f} Hz: aliasing {v:.0f} dB", v < -45)
        v = rms(run(sine(1000, -40, 1), character=c, amount=100)[SR // 2:]) - rms(sine(1000, -40, 1)); check(f"{nm}: quiet sound keeps its level, {v:+.2f} dB", abs(v) < .1)


def t_meters():
    x = sine(1000, -6, 3); x[SR:] *= .1
    run(x, gain_db=3); a, b = run.peaks.T
    check(f"peak readouts: in {a[SR - 1]:.2f}, out {b[SR - 1]:.2f} dB", abs(a[SR - 1] + 6) < .05 and abs(b[SR - 1] + 3) < .05)
    check(f"held 1 s later {a[2 * SR]:.2f}, let go by 1.7 s {a[int(2.7 * SR)]:.2f}", abs(a[2 * SR] + 6) < .05 and abs(a[int(2.7 * SR)] + 26) < .1)
    run(sine(1000, 0, 1), threshold=-18, attack=1); d = run.disp[-1] * 40; check(f"reduction: bar {d[2]:.1f}, held {run.held[-1, 0]:.1f} dB (curve 13.5), clip {d[3]:.1f}", abs(d[2] - 13.5) < .2 and abs(run.held[-1, 0] - 13.5) < .3 and d[3] < .1)
    run(sine(1000, 0, 1), clip_on=1, drive=6, hardness=100); d = run.disp[-1] * 40; check(f"clip: bar {d[3]:.1f}, held {run.held[-1, 1]:.1f} dB (6.1 driven over)", abs(d[3] - 6.1) < .5 and d[2] < .05)
    run(sine(1000, -20, 1), clip_on=1); d = run.disp[-1] * 40; check(f"nothing clipped: clip meter {d[3]:.2f}", d[3] < .02)
    run(np.zeros((SR, 2))); d = run.disp[-1]; check("silence: every meter at rest", (d[:7] == 0).all() and d[7] == 3)


def t_loudness():
    """Against BS.1770's reference: a 997 Hz sine at 0 dBFS in one channel reads -3.01 LUFS, so -23.0 dBFS in both reads -23.0."""
    for sr in (44100, 48000, 96000, 192000):
        run(sine(997, -23, 5, sr), sr); check(f"{sr}: -23 dBFS stereo sine: S {run.lufs[-1, 0]:.2f}, INT {run.lufs[-1, 1]:.2f}", np.abs(run.lufs[-1] + 23).max() < .1)
    # EBU Tech 3341 cases 3 and 5: the relative gate drops the quiet parts, and keeps the ones less than 10 LU down
    j = lambda *a: np.concatenate([sine(1000, l, s) for l, s in a])
    for nm, sig in (("3", ((-36, 10), (-23, 60), (-36, 10))), ("4", ((-72, 10), (-36, 10), (-23, 60), (-36, 10), (-72, 10))), ("5", ((-26, 20), (-20, 20.1), (-26, 20)))):
        run(j(*sig)); check(f"EBU 3341 case {nm}: INT {run.lufs[-1, 1]:.2f} (-23.0 +- 0.1)", abs(run.lufs[-1, 1] + 23) <= .1)
    x = sine(1000, -10, 12); run(x, output_db=-6, lufs_on=np.where((np.arange(len(x)) > 6 * SR) & (np.arange(len(x)) < 7 * SR), 0., 1.))
    check(f"after Output: {run.lufs[5 * SR, 1]:.1f}; off: {run.lufs[int(6.5 * SR), 1]}; back on {run.lufs[int(7.2 * SR), 1]}, then {run.lufs[-1, 1]:.1f}", abs(run.lufs[-1, 1] + 16) < .15 and np.isinf(run.lufs[int(6.5 * SR)]).all() and np.isinf(run.lufs[int(7.2 * SR), 1]))


def t_mono():
    s = sine(40, -12, 1); s[:, 1] *= -1
    y = run(s, mono_hz=200)[SR // 2:]; check(f"40 Hz side with Mono 200: {rms(y) - rms(s):.1f} dB", rms(y) - rms(s) < -25)
    s = sine(2000, -12, 1); s[:, 1] *= -1
    y = run(s, mono_hz=200)[SR // 2:]; check(f"2 kHz side: {rms(y) - rms(s):.2f} dB", abs(rms(y) - rms(s)) < .1)


def t_comp():
    for lv in (-30, -10, 0):
        s = sine(1000, lv, 2)
        y = run(s, threshold=-18, ratio=4, attack=0.1, release=1000)[SR:]
        want = lv if lv < -21 else -18 + (lv + 18) / 4
        check(f"4:1 at -18, {lv} dB in: {db(np.abs(y).max()):.2f} (curve {want:.2f})", abs(db(np.abs(y).max()) - want) < .4)
    x = music(4, peak=1.0)
    for thr in (-3, -12):
        y = run(x, limit_on=1, threshold=thr)
        check(f"Limit {thr}: peak {db(np.abs(y).max()):.3f}", db(np.abs(y).max()) < thr + .02)


def t_ceiling():
    x = music(4, peak=1.0)
    for nm, kw in (("all", dict(ALL, drive=24, makeup=24)), ("clip", dict(clip_on=1, drive=12)), ("clip hard", dict(clip_on=1, drive=6, hardness=100)),
                   ("limit+makeup", dict(limit_on=1, threshold=-12, makeup=24)), ("comp+tape", dict(threshold=-18, makeup=24, character=2, amount=100)),
                   ("limit to ceiling", dict(limit_on=1, threshold=-12, makeup=11.9))):
        for sr in (44100, 48000, 96000):
            y = run(x, sr, **kw)
            check(f"{nm} at {sr}: peak {db(np.abs(y).max()):.4f} dBFS", db(np.abs(y).max()) <= -0.0999)


def t_delta():
    x = music(3, peak=1.0); kw = dict(clip_on=1, drive=3, output_db=0)
    a, d = run(x, **kw), run(x, delta=1, **kw)
    sm = 10 ** (3 / 20) * x
    ref = np.zeros_like(x); ref[LATENCY:] = sm[:-LATENCY]
    print(f"  output {rms(a):.1f} dB, delta {rms(d):.1f} dB")
    q = run(x * .3, clip_on=1, drive=3, delta=1)
    check(f"nothing clipped: delta {db(np.abs(q[2000:]).max()):.0f} dB", np.abs(q[2000:]).max() < 1e-5)
    e = a + d - ref
    lo = np.abs(np.fft.rfft(e[4800:, 0] * np.hanning(len(e) - 4800))); r = np.abs(np.fft.rfft(ref[4800:, 0] * np.hanning(len(e) - 4800)))
    n = int(2000 * (len(e) - 4800) / SR)
    v = db(np.sqrt((lo[:n] ** 2).sum() / (r[:n] ** 2).sum())); check(f"output + delta = driven input, below 2 kHz: {v:.0f} dB", v < -25)


def t_alias():
    N = 48000
    for nm, kw in (("clip 6 dB", dict(clip_on=1, drive=6)), ("tube", dict(character=1, amount=100)), ("tape+clip 6", dict(character=2, amount=50, clip_on=1, drive=6))):
        r = []
        for f in (1001, 3001, 7001):
            S = np.abs(np.fft.rfft(run(sine(f, 0, 2), **kw)[N:, 0])); h = np.zeros(len(S), bool); h[::f] = True
            k = (np.arange(len(S)) < 18000) & ~h; r.append(20 * np.log10(np.sqrt((S[k] ** 2).sum()) / S[f]))
        print(f"  {nm}: aliasing at 1, 3, 7 kHz {[round(v) for v in r]} dB")
        check(f"{nm}: all below -45 dB", max(r) < -45)


def t_saws():
    """Held bright saws in the clipper: aliasing, and the level against a plain clip (which aliases at -24 to -42 dB).
    97, 149 and 151 Hz are awkward on purpose: their period is nearly a whole number of samples (at 44.1 or 48 kHz), so the
    trim breathes slowly. That lands within 10 Hz of a harmonic and is a level wobble, checked apart from real aliasing."""
    for sr in (44100, 48000, 96000):
        t = np.arange(3 * sr) / sr
        for f in (41, 97, 149, 151, 587, 1175):
            saw = sum(np.sin(2 * np.pi * f * k * t) / k for k in range(1, int(min(20000, sr * .45) / f) + 1)); saw = st(saw / np.abs(saw).max())
            for d in (6, 12):
                y = run(saw, sr, clip_on=1, drive=d)[2 * sr:]; S = np.abs(np.fft.rfft(y[:, 0])); h = np.zeros(len(S), bool); h[::f] = True
                k = (np.arange(len(S)) < 18000) & ~h; off = np.abs((np.arange(len(S)) + f // 2) % f - f // 2)
                v, wob = (20 * np.log10(np.sqrt((S[k & m] ** 2).sum() / (S[h] ** 2).sum())) for m in (off > 10, off <= 10))
                lv = rms(y) - rms(np.clip(saw * 10 ** (d / 20), -CEIL, CEIL)[2 * sr:])
                check(f"{sr}, {f} Hz, drive {d}: aliasing {v:.0f} dB, wobble {wob:.0f} dB, level {lv:+.2f} dB", v < -46 and wob < -38 and lv > -2)


def t_trim():
    """The ceiling's slow gain must not duck music, and must let go after a loud part."""
    for d in (3, 6, 12):
        x = music(4, peak=1.0); v = rms(run(x, clip_on=1, drive=d)) - rms(np.clip(x * 10 ** (d / 20), -CEIL, CEIL))
        check(f"music, drive {d}: {v:+.2f} dB against a plain clip", v > -0.7)
    t = np.arange(4 * SR) / SR      # a saw: a clipped sine barely passes the ceiling, so it wouldn't move the trim
    x = st(sum(np.sin(2 * np.pi * 587 * k * t) / k for k in range(1, 35))); x /= np.abs(x).max(); x[2 * SR:] *= 0.1
    q = run(x, clip_on=1, drive=12); r = lambda a: rms(q[int(a * SR):int((a + .05) * SR)]) - rms(q[int(3.9 * SR):int(3.95 * SR)])
    check(f"quiet part after a loud saw: {r(2.05):+.2f} dB at 50 ms, {r(2.5):+.2f} at 0.5 s, {r(3.2):+.2f} at 1.2 s", -3 < r(2.05) < -.3 and r(3.2) > -.6)


def t_clicks():
    """Jumps on a low sine: energy above 3 kHz around the jump, against the signal."""
    n = 2 * SR; x = sine(110, -12, 2); j = np.arange(n) >= SR
    sw = lambda a, b: np.where(j, float(b), float(a))
    back = {}
    cases = dict(gain=dict(gain_db=sw(0, 6)), mono=dict(mono_hz=sw(20, 300)), hp_wake=dict(hp_hz=sw(10, 60)), hp_sleep=dict(hp_hz=sw(60, 10)),
                 lp_wake=dict(lp_hz=sw(20000, 2000)), low=dict(low_gain=sw(0, 6)), low_sleep=dict(low_gain=sw(6, 0)), mid=dict(lm_gain=sw(0, -9)), high=dict(high_gain=sw(9, 0)),
                 comp_wake=dict(threshold=sw(0, -24)), comp_rest=dict(threshold=sw(-24, 0)), limit_on=dict(limit_on=sw(0, 1), threshold=-24), limit_off=dict(limit_on=sw(1, 0), threshold=-24), clip_on=dict(clip_on=sw(0, 1)), clip_off=dict(clip_on=sw(1, 0)),
                 tube_on=dict(character=sw(0, 1)), tube_off=dict(character=sw(1, 0)), tube_tape=dict(character=sw(1, 2)), drive=dict(clip_on=1, drive=sw(0, 6)), output=dict(output_db=sw(0, -12)))
    for nm, kw in cases.items():
        y = run(x, **kw)[:, 0]
        F = np.fft.rfft(y[SR - 2048:SR + 6144] * np.hanning(8192)); f = np.fft.rfftfreq(8192, 1 / SR)
        v = 20 * np.log10(np.sqrt((abs(F[f > 3000]) ** 2).sum() / (abs(F) ** 2).sum()))
        check(f"{nm}: {v:.0f} dB above 3 kHz", v < -50)


def t_robust():
    x = music(2); x[20000] = np.nan; x[30000] = np.inf
    y = run(x, **ALL); check("NaN and infinity recover", np.isfinite(y).all() and rms(y[-SR // 2:]) > -40)
    rng = np.random.default_rng(3); n = 4 * SR; kw = {}
    for d in SPEC["decimals"]:
        v = np.repeat(rng.uniform(d[2], d[3], n // 2400), 2400); kw[d[7]] = np.exp(v) if d[7].endswith("_hz") else v
    kw["output_db"] = 0
    for c in ("limit_on", "clip_on", "delta"): kw[c] = np.repeat(rng.integers(0, 2, n // 4800), 4800)
    kw["character"] = np.repeat(rng.integers(0, 3, n // 4800), 4800)
    for sr in (44100, 192000):
        y = run(music(4), sr, **kw); check(f"random jumps at {sr}: peak {db(np.abs(y).max()):.1f} dB", np.isfinite(y).all() and np.abs(y).max() < 1000)
    y = run(np.r_[music(1), np.zeros((SR * 2, 2))], **ALL); check(f"silence after music: {db(np.abs(y[-1000:]).max()):.0f} dB", np.abs(y[-1000:]).max() < 1e-4)


def t_speed():
    x = music(20)
    eq = {k: ALL[k] for k in ("mono_hz", "hp_hz", "lp_hz", "low_gain", "lm_gain", "hm_gain", "high_gain")}
    for nm, kw in (("neutral, LUFS off", dict(lufs_on=0)), ("neutral", {}), ("EQ, filters, mono", eq), ("+ comp", dict(eq, threshold=-18)), ("clip only", dict(clip_on=1, drive=6)), ("tape only", dict(character=2)), ("all on", ALL)):
        s = min((run(x, **kw), run.secs)[1] for _ in range(3))
        print(f"  {nm}: {s / len(x) * 1e9:.1f} ns a sample, {s / 20 * 100:.3f} % of a core at 48 kHz (C build, not Bitwig)")


if __name__ == "__main__":
    tests = {k[2:]: v for k, v in list(globals().items()) if k.startswith("t_")}
    for k in sys.argv[1:] or tests:
        print(k); tests[k]()
    print("TESTS_OK" if not fails else f"TESTS_FAILED: {len(fails)}: {fails}")
    sys.exit(bool(fails))
