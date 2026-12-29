"""sphere.nitro translated to C (as EB Enhance's test_dsp.py does) against ref.py's `device`, plus clicks, bad input and CPU.
Run: uv run --no-project --with numpy --with numba python test_nitro.py   (needs clang)"""
import ctypes
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

import ref

TMP = Path(tempfile.mkdtemp())
HERE = Path(__file__).parent
FAILS = []
COUNT = 0


def check(name, ok, detail=""):
    print(f"  {'pass' if ok else 'FAIL'}  {name}  {detail}")
    FAILS.extend([] if ok else [name])


def to_c(src):
    s = re.sub(r"//[^\n]*", "", src)
    s = s[s.index("{", s.index("component")) + 1:s.rindex("}")]
    s = s.replace("audio_inport in;", "static f2 in;").replace("audio_outport out;", "static f2 out;")
    s = re.sub(r"(audio_inport|audio_outport|value_inport) ", "static ", s)
    s = s.replace("EC.samplerate", "SRATE").replace("f32<4>", "f4")
    s = re.sub(r"(f32|i32)\[(\d+)\] (\w+);", r"static \1 \3[\2];", s)
    while "cast(" in s:
        i = s.index("cast(")
        j, d = i + 5, 1
        while d:
            d += {"(": 1, ")": -1}.get(s[j], 0)
            j += 1
        e, t = s[i + 5:j - 1].rsplit(",", 1)
        s = f"{s[:i]}(({t.strip()})({e})){s[j:]}"
    s = re.sub(r"out = <(.*)>;", r"out = (f2){\1};", s)
    s = re.sub(r"display = <(.*)>;", r"display = (f4){\1};", s)
    s = re.sub(r"(?<![\w.])(\d+\.\d+(?:e-?\d+)?|\d+e-?\d+)", r"\1f", s)
    s = s.replace("bool ", "int ").replace("const f32", "static const f32")
    s = re.sub(r"\breset\s*\{", "void reset_(void) {", s)
    s = re.sub(r"\bprocess\s*\{", "void process_(void) {", s)
    out, depth = [], 0
    for ln in s.split("\n"):
        if depth == 0 and re.match(r"\s*(f32|i32) \w+ = .*;", ln):
            ln = "static " + ln.strip()
        depth += ln.count("{") - ln.count("}")
        out.append(ln)
    return ("#include <math.h>\n#include <time.h>\ntypedef float f32; typedef int i32;\n"
            "#define sin sinf\n#define cos cosf\n#define exp expf\n#define log logf\n#define sqrt sqrtf\n"
            "#define fabs fabsf\n#define floor floorf\n#define ceil ceilf\n#define fmin fminf\n#define fmax fmaxf\n"
            "typedef float f2 __attribute__((ext_vector_type(2))); typedef float f4 __attribute__((ext_vector_type(4)));\n"
            "static float SRATE;\n" + "\n".join(out) + """
double run(int n, const float *x, const float *k, float sr, float *y, float *d) {
    SRATE = sr; struct timespec a, b; clock_gettime(CLOCK_MONOTONIC, &a);
    for (int i = 0; i < n; i++, k += 9) {
        in = (f2){x[2*i], x[2*i+1]}; pos_x = k[0]; pos_y = k[1]; pos_z = k[2]; near_far = k[3]; output_db = k[4]; room = k[5]; width = k[6]; fade = k[7]; speakers = k[8] > .5f;
        process_(); y[2*i] = out[0]; y[2*i+1] = out[1]; for (int j = 0; j < 4; j++) d[4*i+j] = display[j]; }
    clock_gettime(CLOCK_MONOTONIC, &b); return (b.tv_sec - a.tv_sec) + 1e-9 * (b.tv_nsec - a.tv_nsec); }
""")


def bounds():
    """Every array read and write inside its array, at the slowest and fastest rates (address sanitizer)."""
    src = to_c((HERE / "sphere.nitro").read_text()) + """
#include <stdlib.h>
int main(void) { static float x[96000], y[96000], d[192000], k[432000]; float rates[3] = {44100, 48000, 192000};
    for (int r = 0; r < 3; r++) for (int far = 0; far < 2; far++) { for (int i = 0; i < 48000; i++) {
        x[2*i] = rand() / (float)RAND_MAX - .5f; x[2*i+1] = rand() / (float)RAND_MAX - .5f; float s = i / 6000 % 2 ? 100 : -100;
        k[9*i] = s; k[9*i+1] = -s; k[9*i+2] = s; k[9*i+3] = far ? 100 : 50 + s / 2; k[9*i+4] = 0; k[9*i+5] = 100;
        k[9*i+6] = 100; k[9*i+7] = 0; k[9*i+8] = i / 9000 % 2; } run(48000, x, k, rates[r], y, d); } return 0; }"""
    (TMP / "b.c").write_text(src)
    subprocess.run(["clang", "-O1", "-g", "-w", "-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-o", str(TMP / "b"), str(TMP / "b.c")], check=True)
    p = subprocess.run([str(TMP / "b")], capture_output=True, text=True)
    return p.returncode == 0, p.stderr[:600]


def build():
    (TMP / "s.c").write_text(to_c((HERE / "sphere.nitro").read_text()))
    subprocess.run(["clang", "-O2", "-shared", "-fPIC", "-Wall", "-Wno-unused", "-o", str(TMP / "s.dylib"), str(TMP / "s.c")], check=True)


def run(x, lr=0, fb=50, ud=0, nf=35, out=0, speakers=0, sr=48000, room=0, width=0, fade=50):
    global COUNT
    COUNT += 1
    lib = TMP / f"s{COUNT}.dylib"
    lib.write_bytes((TMP / "s.dylib").read_bytes())
    fn = ctypes.CDLL(str(lib)).run
    fn.restype = ctypes.c_double
    fp = np.ctypeslib.ndpointer(np.float32, flags="C")
    fn.argtypes = [ctypes.c_int, fp, fp, ctypes.c_float, fp, fp]
    n = len(x)
    k = np.stack([np.broadcast_to(np.asarray(v, np.float32), n) for v in (lr, fb, ud, nf, out, room, width, fade, speakers)], 1)
    y, d = np.zeros((n, 2), np.float32), np.zeros((n, 4), np.float32)
    run.secs = fn(n, np.ascontiguousarray(x, np.float32), np.ascontiguousarray(k, np.float32), sr, y, d)
    return y.astype(float), d


def db(v):
    return 20 * np.log10(max(float(v), 1e-12))


# C has functions Bitwig's runtime compiler doesn't (atan: no sound at all, 2026-12-24, and EB WaveFilter before it).
# Only these: every one is called by a released EB device.
PROVEN = {"sin", "cos", "exp", "log", "sqrt", "fabs", "floor", "fmin", "fmax", "cast"}
code = re.sub(r"//[^\n]*", "", (HERE / "sphere.nitro").read_text())
own = set(re.findall(r"^    (?:void|f32|i32) (\w+)\(", code, re.M))
unknown = set(re.findall(r"\b([A-Za-z_]\w*)\s*\(", code)) - own - PROVEN - {"if", "for", "while", "return"}
print("functions")
check("only functions proven in Bitwig", not unknown, " ".join(sorted(unknown)))
check("no scientific notation (Bitwig's parser rejects it)", not re.search(r"\b\d[\d.]*[eE][-+]?\d", code))
state, clashes = set(re.findall(r"^    (?:const )?(?:f32|i32|bool)(?:\[\d+\])? (\w+)(?: =|;)", code, re.M)), []
for name, args, body in re.findall(r"^    (?:(?:void|f32|i32) )?(\w+)(\([^)]*\))?\n    \{\n(.*?)^    \}", code, re.M | re.S):
    names = re.findall(r"\b(?:f32|i32|bool) (\w+)", args + ";" + body)
    clashes += [f"{name}: {n}" for n in set(names) if names.count(n) > 1 or n in state]
check("no local name used twice in a function or shared with the state", not clashes, ", ".join(clashes))

build()
check("arrays stay in bounds, 44.1-192 kHz", *bounds())
rng = np.random.default_rng(3)
noise = rng.standard_normal((24000, 2)) * 0.2
print("same as ref.py (noise, still)")
for sr in (44100, 48000, 96000, 192000):
    worst = -200
    for k in (dict(), dict(lr=100, fb=0), dict(lr=-60, fb=-80, ud=70, nf=5), dict(ud=-100, fb=0, nf=60), dict(lr=0, fb=0, ud=0),
              dict(lr=30, fb=-100, ud=20, nf=100), dict(lr=-100, fb=1, ud=100, nf=0)):
        for spk in (0, 1):
            y, r = run(noise, speakers=spk, sr=sr, **k)[0], ref.device(noise, speakers=bool(spk), sr=sr, **k)
            worst = max(worst, db(abs(y - r).max() / abs(r).max()))
    check(f"{sr} Hz, 7 places, both modes", worst < -80, "largest difference %.0f dB" % worst)

print("same as ref.py (moving)")
n = 48000
t = np.arange(n) / n
turn = dict(lr=90 * np.sin(2 * np.pi * 2 * t), fb=90 * np.cos(2 * np.pi * 2 * t), ud=60 * np.sin(2 * np.pi * 3 * t), nf=20 + 30 * t)
x = rng.standard_normal((n, 2)) * 0.2
for spk in (0, 1):
    y, r = run(x, speakers=spk, **turn)[0], ref.device(x, speakers=bool(spk), **turn)
    e = db(abs(y - r).max() / abs(r).max())
    check("circling twice a second, %s" % ("speakers" if spk else "phones"), e < -70, "%.0f dB" % e)

print("room, width and fade: same as ref.py")
for sr in (44100, 48000, 192000):
    worst = -200
    for k in (dict(room=100), dict(room=30, width=30, lr=-60, fb=-80, ud=70, nf=10, fade=100), dict(room=100, width=100, nf=100, lr=50, fade=0),
              dict(width=60, lr=100, fb=0), dict(room=60, fb=0, nf=0)):
        for spk in (0, 1):
            y, r = run(noise, speakers=spk, sr=sr, **k)[0], ref.device(noise, speakers=bool(spk), sr=sr, **k)
            worst = max(worst, db(abs(y - r).max() / abs(r).max()))
    check(f"{sr} Hz, 5 settings, both modes", worst < -80, "largest difference %.0f dB" % worst)
y, r = run(x, room=80, width=50, **turn)[0], ref.device(x, room=80, width=50, **turn)
# a delay that lands between two samples may round the other way in 32 bits: that shows for two fades (2 x 1024 samples)
e = [db(np.sqrt(((y - r)[i:i + 1024] ** 2).sum() / (r[i:i + 1024] ** 2).sum())) for i in range(0, n - 1023, 1024)]
check("circling twice a second with the room", np.median(e) < -90 and sum(v > -80 for v in e) <= 4 and max(e) < -15,
      "median %.0f dB, %d of %d fades with a delay rounded the other way" % (np.median(e), sum(v > -80 for v in e), len(e)))

print("clicks: a 500 Hz tone, level above 4 kHz")
tone = np.repeat(0.5 * np.sin(2 * np.pi * 500 * np.arange(n) / 48000)[:, None], 2, 1)
step = np.where(np.arange(n) < n // 2, -1.0, 1.0)


def splatter(y):
    z = y[n // 2 - 2400:n // 2 + 7200] * np.hanning(9600)[:, None]
    f = np.fft.rfftfreq(9600, 1 / 48000)
    return db(np.abs(np.fft.rfft(z, axis=0))[f > 4000].max() / 2400)


saw = np.floor(np.arange(n) / 512) * 512 / n * 2 - 1                  # automation as Bitwig sends it: a step every 512 samples
for name, k in {"jump side to side": dict(lr=100 * step), "jump front to back": dict(fb=100 * step), "jump through the head": dict(lr=60 * step, fb=0),
                "jump near to far": dict(nf=50 + 50 * step), "jump down to up": dict(ud=100 * step, fb=10), "mode switch": dict(lr=60, speakers=step > 0),
                "sweep over the ear": dict(lr=100, fb=8 * saw, ud=20 * saw), "output -24 to 12": dict(out=-6 + 18 * step),
                "stepped automation": dict(lr=100 * saw), "room: jump side to side": dict(lr=100 * step, room=100, width=50),
                "room: jump near to far": dict(nf=50 + 50 * step, room=100), "room knob 0 to 100": dict(room=50 + 50 * step),
                "width 0 to 100": dict(width=50 + 50 * step), "fade 0 to 100": dict(fade=50 + 50 * step, nf=90),
                "room: mode switch": dict(lr=60, room=100, speakers=step > 0)}.items():
    s = splatter(run(tone, **k)[0])
    check(name, s < -65, "%.0f dB" % s)

print("bad input, extremes, CPU")
z = noise.copy()
z[5000], z[5001] = np.nan, np.inf
y, _ = run(z)
good, _ = run(noise)
check("NaN and infinity pass as silence", np.isfinite(y).all() and np.sqrt((y[12000:] ** 2).mean()) > 0.5 * np.sqrt((good[12000:] ** 2).mean()))
m = np.repeat(noise[:, :1], 2, 1)
e = db(abs(run(m, width=100)[0] - run(m, width=0)[0]).max())
check("Width leaves a mono input alone", e < -100, "%.0f dB" % e)
burst = np.zeros((48000 * 12, 2))
burst[:24000] = noise
for nf in (0, 35, 100):
    y, _ = run(burst, nf=nf, room=100, fade=0, width=100)
    a, b = (np.sqrt((y[i:i + 24000] ** 2).mean()) for i in (0, 48000 * 11))
    check(f"the tail dies away, Near/Far {nf}", b < 1e-6 * a, "%.0f dB after 10.5 s" % db(b / a))
y, _ = run(noise, lr=np.nan, fb=1e9, ud=-1e9, nf=np.nan)
check("wild knob values stay finite", np.isfinite(y).all() and abs(y).max() < 20, "peak %.1f" % abs(y).max())
y, d = run(noise, lr=-40, fb=20, ud=70, nf=80)
check("display gets the position", np.allclose(d[-1], [-.4, .2, .7, .8], atol=1e-3), d[-1])
peaks = {k: db(np.sqrt((run(noise, nf=k, lr=70)[0][4000:] ** 2).mean()) / np.sqrt((noise.mean(1) ** 2).mean())) for k in (0, 35, 70, 100)}
print("        noise level by Near/Far, front right:", {k: "%.1f dB" % v for k, v in peaks.items()})
print("        noise by Down/Up, dB against level:", {k: "%.1f (peak %.1f)" % (
    db(np.sqrt((run(noise, ud=k)[0][4000:] ** 2).mean()) / np.sqrt((run(noise)[0][4000:] ** 2).mean())),
    db(abs(run(noise, ud=k)[0][4000:]).max() / abs(run(noise)[0][4000:]).max())) for k in (-100, -50, 50, 100)})
x = rng.standard_normal((48000 * 4, 2)) * 0.2
run(x, room=50, width=50, **{k: np.resize(v, len(x)) for k, v in turn.items()})
ns = run.secs / len(x) * 1e9
check("CPU", ns < 600, "%.0f ns a sample, %.2f %% of one core at 48 kHz (C, this Mac)" % (ns, ns * 48000 / 1e7))
print("NITRO_OK" if not FAILS else "FAILED: " + ", ".join(FAILS))
sys.exit(bool(FAILS))
