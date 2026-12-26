"""Runs EB Enhance's own Nitro code offline, as C, next to the released 0.9's.
Run: uv run -q --with numpy python test_dsp.py [test ...]   (about half a minute; ends TESTS_OK; needs clang and git)"""
import ctypes
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

import modes

HERE = Path(__file__).resolve().parent
OLD = "dfda960e7cf995af82680f1fda29644d4f065296"   # the last commit with 0.9's enhance.nitro
SR = 48000
SMOOTH, TONE, HEAVY, MIDS = range(4)
CEIL = 10 ** (modes.CEIL_DB / 20)
fails = []


# ---- the Nitro code as C: clang's vector types do f32<2> arithmetic as Nitro does

def to_c(src):
    s = re.sub(r"//[^\n]*", "", src)
    s = s[s.index("{", s.index("component")) + 1:s.rindex("}")]
    s = re.sub(r"audio_inport in;", "static f2 in;", s)
    s = re.sub(r"audio_outport out;", "static f2 out;", s)
    s = re.sub(r"(audio_inport|audio_outport|value_inport) ", "static ", s)
    s = re.sub(r"EC\.samplerate", "SRATE", s)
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
    s = re.sub(r"(display2?|disp_[ab]) = <(.*)>;", r"\1 = (f4){\2};", s)
    s = re.sub(r"<(?=[^\s=])(.*?)(?<=\S)>", r"((f2){\1})", s)      # comparisons have spaces, vectors don't
    s = re.sub(r"(?<![\w.])(\d+\.\d+)", r"\1f", s)
    s = s.replace("bool ", "int ")
    s = re.sub(r"\breset\s*\{", "void reset_(void) {", s)
    s = re.sub(r"\bprocess\s*\{", "void process_(void) {", s)
    out, depth = [], 0
    for ln in s.split("\n"):          # state (depth 0) is static
        if depth == 0 and re.match(r"\s*(f32|i32|f64|f2|f4|int) \w+( = .*)?;", ln):
            ln = "static " + ln.strip()
        depth += ln.count("{") - ln.count("}")
        out.append(ln)
    return ("#include <tgmath.h>\n#include <time.h>\ntypedef float f32; typedef int i32; typedef double f64;\n"
            "typedef float f2 __attribute__((ext_vector_type(2))); typedef float f4 __attribute__((ext_vector_type(4)));\n"
            "static float SRATE;\n" + "\n".join(out) + """
double run(int n, const float *x, const float *c, float sr, float *y, float *d) {
    SRATE = sr; struct timespec a, b; clock_gettime(CLOCK_MONOTONIC, &a);
    for (int i = 0; i < n; i++, c += 7) {
        in = (f2){x[2*i], x[2*i+1]}; amount = c[0]; mix = c[1]; output = c[2]; mode = c[3]; punch = c[4]; os4 = c[5]; level_match = c[6];
        process_(); y[2*i] = out[0]; y[2*i+1] = out[1];
        for (int k = 0; k < 4; k++) { d[8*i+k] = display[k]; d[8*i+4+k] = display2[k]; } }
    clock_gettime(CLOCK_MONOTONIC, &b); return (b.tv_sec - a.tv_sec) + 1e-9 * (b.tv_nsec - a.tv_nsec); }
""")


TMP = Path(tempfile.mkdtemp())


def build(name, src):
    if "level_match" not in src:        # versions before 1.1
        src = src.replace("    value_inport bool os4;\n", "    value_inport bool os4;\n    value_inport bool level_match;\n")
    (TMP / f"{name}.nitro").write_text(src)
    (TMP / f"{name}.c").write_text(to_c(src))
    subprocess.run(["clang", "-O2", "-shared", "-fPIC", "-w", "-o", str(TMP / f"{name}.dylib"), str(TMP / f"{name}.c")], check=True)


count = 0


def run(which, x, sr=SR, amount=30., mix=100., output=0., mode=0, punch=0, os4=0, match=0):
    """A fresh copy of the device on stereo x; every control is a number or one value per sample. -> audio, displays"""
    global count
    count += 1
    lib = TMP / f"{which}{count}.dylib"          # a new file: its own state
    lib.write_bytes((TMP / f"{which}.dylib").read_bytes())
    fn = ctypes.CDLL(str(lib)).run
    fn.restype = ctypes.c_double
    fp = np.ctypeslib.ndpointer(np.float32, flags="C")
    fn.argtypes = [ctypes.c_int, fp, fp, ctypes.c_float, fp, fp]
    n = len(x)
    c = np.stack([np.broadcast_to(np.asarray(v, np.float32), n) for v in (amount, mix, output, mode, punch, os4, match)], 1)
    y, d = np.zeros((n, 2), np.float32), np.zeros((n, 8), np.float32)
    run.secs = fn(n, np.ascontiguousarray(x, np.float32), np.ascontiguousarray(c, np.float32), sr, y, d)
    lib.unlink()
    return y.astype(float), d


# ---- signals

def st(v):
    return np.stack([v, v], 1)


def sine(f, dbfs, secs, sr=SR):
    return st(10 ** (dbfs / 20) * np.sin(2 * np.pi * f * np.arange(int(secs * sr)) / sr))


def music(secs, sr=SR, seed=1, peak=0.5):
    """Kicks, hats, a bass, a chord and noise, not quite mono; peaks at -6 dBFS."""
    rng = np.random.default_rng(seed)
    n = int(secs * sr)
    t = np.arange(n) / sr
    k = t % 0.5
    x = 0.6 * np.exp(-k * 18) * np.sin(2 * np.pi * (50 * k + 2.7 * (1 - np.exp(-k * 30))))
    h = (t + 0.25) % 0.25
    x += 0.15 * np.exp(-h * 60) * rng.standard_normal(n)
    x += 0.12 * np.sin(2 * np.pi * 55 * t)
    side = 0.01 * rng.standard_normal(n)
    for i, f in enumerate((330, 415, 494, 1320, 2640, 5280)):
        x += 0.05 / (1 + i / 3) * np.sin(2 * np.pi * f * t)
        side += 0.02 * np.sin(2 * np.pi * f * 1.003 * t + i)
    s = np.stack([x + side, x - side], 1)
    return s * peak / np.abs(s).max()


def db(v):
    return 20 * math.log10(max(float(v), 1e-12))


def rms(v):
    return db(np.sqrt(np.mean(np.square(v))))


def spec(v):
    return np.abs(np.fft.rfft(v * np.blackman(len(v)))) / len(v)


def check(what, ok, note=""):
    print(f"  {'ok  ' if ok else 'FAIL'} {what} {note}")
    if not ok:
        fails.append(what)


# ---- tests

def t_latency():
    print("latency: the dry and the neutral wet path arrive LATENCY samples late, at 2x and 4x, at every rate")
    for sr in (44100, 48000, 96000, 192000):
        for q in (0, 1):
            x = np.zeros((16384, 2))
            x[4000] = 0.01
            d, w = (run("new", x, sr, amount=0, mix=m, os4=q)[0][:, 0] for m in (0, 100))
            n = np.arange(len(x)) - 4000
            D = np.fft.rfft(d)
            gd = np.real(np.fft.rfft(n * d * 1.0) / D)      # group delay
            f = np.fft.rfftfreq(len(x), 1 / sr)
            w_ = np.tan(np.pi * f / sr)                     # less the crossover's own phase shift (its two allpasses)
            h = 1
            for fc in (modes.MODES[0]["f1"], modes.MODES[0]["f2"]):
                s = 1j * w_ / math.tan(math.pi * fc / sr)
                h = h * (1 - math.sqrt(2) * s + s * s) / (1 + math.sqrt(2) * s + s * s)
            gd = gd + np.gradient(np.unwrap(np.angle(h)), f[1]) / (2 * np.pi) * sr
            g = gd[(f > 500) & (f < 5000)].mean()
            check(f"{sr} Hz {'4x' if q else '2x'}: {g:.2f} samples, wet against dry {db(np.abs(w - d).max() / np.abs(d).max()):.0f} dB",
                  abs(g - modes.LATENCY) < 0.6 and np.abs(w - d).max() < 2e-3 * np.abs(d).max())


def t_flat():
    print("flat: the dry path, 20 Hz up")
    x = np.zeros((32768, 2))
    x[4000] = 0.01
    f = np.fft.rfftfreq(len(x), 1 / SR)
    for which in ("old", "new"):
        for q in (0, 1):
            h = 20 * np.log10(np.abs(np.fft.rfft(run(which, x, mix=0, os4=q)[0][:, 0])) / 0.01)
            a, b = (np.abs(h[(f > 20) & (f < e)]).max() for e in (20000, 23000))
            print(f"    {which} {'4x' if q else '2x'}: within {a:.3f} dB to 20 kHz, {b:.2f} dB to 23 kHz")
    check("flat within 0.05 dB to 20 kHz", a < 0.05)


def t_voicing():
    print("voicing: level and band levels against 0.9 on the same music (dB), with the limiter taken out of both, then in both")
    x = music(3)
    f = np.fft.rfftfreq(2 * SR, 1 / SR)
    edges = ((20, 170), (170, 1000), (1000, 3500), (3500, 10000), (10000, 20000))
    for label, a, b, limit in (("before the limiter", "oldopen", "newopen", 0.03), ("whole device", "old", "new", 0.4)):
        worst = 0
        for mode in range(4):
            for amount in (30, 60, 100):
                for punch in (0, 1):
                    o, n = (run(w, x, amount=amount, mode=mode, punch=punch)[0][SR - 4800 + lag:][:2 * SR]
                            for w, lag in ((a, 53), (b, modes.LATENCY)))
                    so, sn = (np.abs(np.fft.rfft(v, axis=0)) ** 2 for v in (o, n))
                    d = [rms(n) - rms(o), *(10 * math.log10(sn[(f >= p) & (f < q)].sum() / so[(f >= p) & (f < q)].sum()) for p, q in edges),
                         rms(n[:, 0] - n[:, 1]) - rms(o[:, 0] - o[:, 1])]
                    if max(map(abs, d)) > abs(worst):
                        worst, where = max(map(abs, d)), f"{modes.MODES[mode]['name']} {amount} %, Punch {'on' if punch else 'off'}"
        check(f"{label}: within {limit} dB", worst < limit, f"(largest {worst:.3f} dB, {where})")
    print("    (the limiter reacts to sample peaks: 0.9 differs from itself by 0.25 dB when the same music comes half a sample later)")


def t_ceiling():
    print("ceiling: nothing passes it, and the limiter (not the safety clamp) holds the peaks")
    top = 0
    for sr in (44100, 48000, 96000, 192000):
        for x in (sine(3000, 0, .4, sr), sine(45, 12, .4, sr), music(1, sr, peak=4.0), st(np.sign(np.sin(np.arange(sr // 2) * .01)))):
            for mode in range(4):
                y, _ = run("new", x, sr, amount=100, mode=mode, punch=mode % 2, os4=mode // 2)
                top = max(top, np.abs(y).max())
    want = 10 ** ((modes.CEIL_DB + modes.LIM_DB) / 20)
    check("largest peak", top < want * 1.0005, f"{db(top):.3f} dBFS (limiter target {modes.CEIL_DB + modes.LIM_DB:.1f})")


def click(y, at, f, sr=SR):
    """Level of what isn't the tone's own band (f +- 1 kHz) around the change, against the same before it."""
    def out(v):
        s = np.abs(np.fft.rfft(v * np.hanning(len(v)))) / len(v)
        q = np.fft.rfftfreq(len(v), 1 / sr)
        return db(np.sqrt(np.sum(s[(q > f + 1500) & (q < 20000)] ** 2)))
    n = 4096
    return max(out(y[at + o:at + o + n, 0]) for o in range(-n // 2, 3 * n // 4, 512)), out(y[at - 2 * n:at - n, 0])


def t_clicks():
    print("clicks: a change during a steady 100 Hz tone; splatter above 1.6 kHz (dB), and before the change")
    x = sine(100, -12, 2)
    at = SR + 137
    step = np.arange(len(x)) >= at
    sweep = np.clip((np.arange(len(x)) // 512 * 512 - SR) / (0.3 * SR), 0, 1) * 70 + 20      # automation in 512-sample steps
    for what, kw in (("Mode Smooth to Heavy", dict(mode=step * HEAVY, amount=60)), ("Mode Heavy to Mids", dict(mode=HEAVY + step, amount=60)),
                     ("Amount 20 to 90", dict(amount=20 + 70. * step)), ("Amount automation", dict(amount=sweep)),
                     ("Output -12 dB", dict(output=-12. * step)), ("Mix 0", dict(mix=100. - 100 * step, amount=60)),
                     ("Punch on", dict(punch=step, amount=60)), ("4x on", dict(os4=step, amount=60)), ("4x off", dict(os4=1 - step, amount=60)), ("Match on", dict(match=step, amount=60)), ("Match off", dict(match=1 - step, amount=60))):
        r = {w: click(run(w, x, **kw)[0], at + 100, 100) for w in ("old", "new")}
        print(f"    {what:22s} 0.9 {r['old'][0]:6.1f} ({r['old'][1]:6.1f})   1.0 {r['new'][0]:6.1f} ({r['new'][1]:6.1f})")
        check(what, r["new"][0] < max(-75, r["new"][1] + 6))


def t_nan():
    print("bad samples: one NaN and one infinity, then music")
    x = music(1)
    clean = run("new", x)[0]
    y = x.copy()
    y[5000, 0], y[9000, 1] = np.nan, np.inf
    o, n = run("old", y)[0], run("new", y)[0]
    print(f"    0.9: {100 * np.mean(~np.isfinite(o[10000:])):.0f} % of the sound after them is lost")
    check("1.0 stays finite and returns to the same sound", np.isfinite(n).all() and np.abs(n[-4800:] - clean[-4800:]).max() < 2e-3)


def t_alias():
    print("aliasing: Tone at 100 %, peaks that aren't harmonics (dB under the loudest)")
    for f0 in (7031.25, 15234.375, 21972.65625):
        res = {}
        for w in ("old", "new"):
            for q in (0, 1):
                s = spec(run(w, sine(f0, -6, 1.5), amount=100, mode=TONE, os4=q)[0][-32768:, 0])
                fr = np.fft.rfftfreq(32768, 1 / SR)
                m = fr > 100
                for h in range(1, 4):
                    m &= np.abs(fr - h * f0) > 60
                res[w, q] = db(s[m & (fr < 20000)].max() / s.max())
        print(f"    {f0:.0f} Hz: 0.9 2x {res['old', 0]:.0f}, 4x {res['old', 1]:.0f}; 1.0 2x {res['new', 0]:.0f}, 4x {res['new', 1]:.0f}")
        check(f"{f0:.0f} Hz no worse", all(res["new", q] < res["old", q] + 1 for q in (0, 1)))


def t_meters():
    print("meters: the peak numbers and bars")
    x = np.concatenate([sine(1000, 0, 1) * 2, sine(1000, -20, 6)])     # +6 dBFS for a second, then -20
    y, d = run("new", x, mix=0)
    v = np.round(d[:, 6].astype(float) * 1048576)
    ip, op = v // 1024 / 10 - 60, v % 1024 / 10 - 60
    a, b = SR - 1, len(x) - 1
    top = db(np.abs(y[:SR]).max())       # the crossover's phase shift lifts the tone's onset a little
    print(f"    during: in {ip[a]:.1f} out {op[a]:.1f}; 6 s later: in {ip[b]:.1f} out {op[b]:.1f}")
    check("+6.0 reads +6.0, then falls to -20.0 after the hold", abs(ip[a] - 6) < .11 and abs(op[a] - top) < .11 and abs(ip[b] + 20) < .3 and abs(op[b] + 20) < .3)
    check("the number doesn't drop below the new level", ip[SR:].min() > -20.3)
    _, d = run("new", music(2), amount=60, mode=HEAVY)
    gr = (np.floor(d[:, :3] * 256 + 1e-3) / 240 * 12).max(0)
    check("reduction bars and master move", (gr > 0.5).all() and d[-1, 7] > 0.02, f"(L M H {gr.round(1)} dB)")
    check("mode and amount decode", math.floor(d[-1, 4] * 4 + .001) == HEAVY)


def lufs(v, sr=SR):
    """Integrated loudness without gating: BS.1770's K-weighting, worked out on the spectrum."""
    f = np.fft.rfftfreq(len(v), 1 / sr)
    s = 1j * np.tan(np.pi * f / sr)
    k = math.tan(math.pi * 1681.9744509555319 / sr)
    h = (1.584864701130855 * s * s + 1.2587209302325581 * k / .7071752369554196 * s + k * k) / (s * s + k / .7071752369554196 * s + k * k)
    k = math.tan(math.pi * 38.13547087613982 / sr)
    h = h * s * s / (s * s + k / .5003270373253953 * s + k * k)
    p = np.abs(np.fft.rfft(v, axis=0) * h[:, None]) ** 2
    return 10 * math.log10(p[1:].sum() * 2 / len(v) ** 2 + 1e-20) - .691


def t_match():
    print("match: the loudness of the result against the dry signal's (LU), 3 s after the start; off it changes nothing")
    x = music(6)
    dry = run("new", x, mix=0)[0]
    worst = 0
    for mode in range(4):
        for amount in (30, 100):
            for mix in (50, 100):
                off, on = (run("new", x, mode=mode, amount=amount, mix=mix, match=m)[0][3 * SR:] for m in (0, 1))
                d0, d1 = (lufs(v) - lufs(dry[3 * SR:]) for v in (off, on))
                want = min(d0, 0)            # it never turns up
                worst = max(worst, abs(d1 - want))
                if mix == 100:
                    print(f"    {modes.MODES[mode]['name']:6s} {amount:3d} %: off {d0:+.1f}, on {d1:+.1f}")
    check("within 0.5 LU", worst < 0.5, f"(largest {worst:.2f})")
    for sr in (44100, 192000):
        v = music(4, sr)
        d = lufs(run("new", v, sr, amount=100, match=1)[0][2 * sr:], sr) - lufs(run("new", v, sr, mix=0)[0][2 * sr:], sr)
        check(f"{sr} Hz too", abs(d) < .5, f"({d:+.2f} LU)")
    a, b = (run("new", x, amount=60, match=m)[0] for m in (0, 1))
    g = np.array([np.dot(b[i:i + 480, 0], a[i:i + 480, 0]) / np.dot(a[i:i + 480, 0], a[i:i + 480, 0]) for i in range(3 * SR, 6 * SR, 480)])
    check("it holds still on a beat", db(g.max()) - db(g.min()) < 1.0, f"(moves {db(g.max()) - db(g.min()):.2f} dB)")
    step = run("new", x, amount=np.where(np.arange(len(x)) < 2 * SR, 0, 100), match=1)[0]
    d = [lufs(step[int(s * SR):int((s + .5) * SR)]) - lufs(dry[int(s * SR):int((s + .5) * SR)]) for s in (2, 3, 4, 5)]
    check("settles within 3 s of Amount 0 to 100 %", abs(d[-1]) < .6, "(" + ", ".join(f"{v:+.1f}" for v in d) + " LU after 0, 1, 2, 3 s)")
    late = run("new", x, amount=100, match=np.arange(len(x)) >= 4 * SR)[0]
    d = lufs(late[int(4.1 * SR):int(5.1 * SR)]) - lufs(run("new", x, amount=100, match=1)[0][int(4.1 * SR):int(5.1 * SR)])
    check("right at once when switched on", abs(d) < .05, f"({d:+.3f} LU)")
    gap = np.concatenate([x[:3 * SR], np.zeros((5 * SR, 2)), x[:SR]])
    d = lufs(run("new", gap, amount=100, match=1)[0][8 * SR:]) - lufs(run("new", gap, mix=0)[0][8 * SR:])
    check("still right after 5 s of silence", abs(d) < 1.0, f"({d:+.2f} LU)")
    top = max(np.abs(run("new", v, amount=100, match=1, mode=m)[0]).max() for v in (sine(45, 12, .4), music(1, peak=4.0), .02 * x) for m in range(4))
    check("the ceiling still holds", top < CEIL, f"({db(top):.2f} dBFS)")


def t_cpu():
    print("CPU: per cent of one core at 48 kHz, controls still")
    x = music(4)
    for mode in (SMOOTH, TONE):
        for q in (0, 1):
            t = {}
            for w in ("old", "new"):
                t[w] = min((run(w, x, amount=60, mode=mode, os4=q), run.secs)[1] for _ in range(4)) / 4 * 100
            print(f"    {modes.MODES[mode]['name']:6s} {'4x' if q else '2x'}: 0.9 {t['old']:.2f} %, 1.0 {t['new']:.2f} %")


if __name__ == "__main__":
    build("new", (HERE / "enhance.nitro").read_text())
    build("old", subprocess.run(["git", "show", f"{OLD}:./enhance.nitro"], cwd=HERE, capture_output=True, text=True, check=True).stdout)
    for w in ("old", "new"):          # the same with the limiter and the ceiling out of reach
        src = re.sub(r"fmin\(1\.0, [\d.]+ / lpk\)", "1.0", (TMP / f"{w}.nitro").read_text())
        build(w + "open", re.sub(r"bound\(wd\[(\d)\], [^)]*\)", r"wd[\1]", src))
    for name in sys.argv[1:] or [k[2:] for k in dict(globals()) if k.startswith("t_")]:
        globals()[f"t_{name}"]()
    print("TESTS_FAILED: " + ", ".join(fails) if fails else "TESTS_OK")
    sys.exit(bool(fails))
