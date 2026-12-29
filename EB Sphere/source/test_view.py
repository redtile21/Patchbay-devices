"""view.nitro as C against render_panel.py's feed(): the numbers the display unpacks. uv run ... --with skia-python --with pillow"""
import re, subprocess, tempfile, ctypes, math
from pathlib import Path
import numpy as np
import render_panel
HERE = Path(__file__).parent; TMP = Path(tempfile.mkdtemp()); FAILS = []
def check(name, ok, detail=""):
    print(f"  {'pass' if ok else 'FAIL'}  {name}  {detail}"); FAILS.extend([] if ok else [name])
code = re.sub(r"//[^\n]*", "", (HERE / "view.nitro").read_text())
s = code[code.index("{", code.index("component")) + 1:code.rindex("}")]
assert not re.search(r"\b\d[\d.]*[eE][-+]?\d", s)
unknown = set(re.findall(r"\b([A-Za-z_]\w*)\s*\(", s)) - {"whole", "packed", "sin", "cos", "exp", "log", "sqrt", "fabs", "floor", "fmin", "fmax", "cast", "if", "for"}
check("only functions proven in Bitwig", not unknown, str(unknown))
s = s.replace("audio_inport in;", "static f2 in;")
s = re.sub(r"(audio_inport|audio_outport) ", "static ", s).replace("EC.samplerate", "SRATE").replace("f32<4>", "f4")
s = re.sub(r"(f32|i32)\[(\d+)\] (\w+);", r"static \1 \3[\2];", s)
s = re.sub(r"cast\(floor\((.*?)\), i32\)", r"(int)floorf(\1)", s); s = re.sub(r"cast\((\w+), f32\)", r"(float)\1", s)
s = re.sub(r"= <(.*)>;", r"= (f4){\1};", s); s = re.sub(r"(?<![\w.])(\d+\.\d+)", r"\1f", s)
s = re.sub(r"\breset\s*\{", "void reset_(void) {", s); s = re.sub(r"\bprocess\s*\{", "void process_(void) {", s)
s = re.sub(r"^    (f32|i32) (\w+ = )", r"    static \1 \2", s, flags=re.M)
(TMP / "v.c").write_text("#include <math.h>\ntypedef float f32; typedef int i32; typedef float f2 __attribute__((ext_vector_type(2))); typedef float f4 __attribute__((ext_vector_type(4)));\n"
    "#define exp expf\n#define log logf\n#define fabs fabsf\n#define floor floorf\n#define fmin fminf\n#define fmax fmaxf\nstatic float SRATE;\n" + s + """
void run(int n, float sr, const float *a, const float *p, float wd, float rm, float *o) { SRATE = sr; width = wd; room = rm;
  for (int i = 0; i < n; i++) { in = (f2){a[2*i], a[2*i+1]}; place = (f4){p[4*i], p[4*i+1], p[4*i+2], p[4*i+3]}; process_();
    for (int j = 0; j < 4; j++) { o[12*i+j] = now[j]; o[12*i+4+j] = recent[j]; o[12*i+8+j] = older[j]; } } }""")
def run(sr, a, p, w, r):
    lib = TMP / f"v{len(list(TMP.iterdir()))}.dylib"
    subprocess.run(["clang", "-O2", "-shared", "-fPIC", "-Wall", "-Wno-unused", "-o", lib, TMP / "v.c"], check=True)
    f, fp = ctypes.CDLL(str(lib)).run, np.ctypeslib.ndpointer(np.float32, flags="C")
    f.argtypes = [ctypes.c_int, ctypes.c_float, fp, fp, ctypes.c_float, ctypes.c_float, fp]; f.restype = None
    o = np.zeros((len(a), 12), np.float32); f(len(a), sr, np.ascontiguousarray(a, np.float32), np.ascontiguousarray(p, np.float32), w, r, o); return o
rng = np.random.default_rng(1)
for sr in (44100, 48000, 96000, 192000):
    n = int(sr * 1.5); t = np.arange(n) / sr; path = lambda q: (.9 * np.sin(3 * q), .9 * np.cos(3 * q), .5 * np.sin(2 * q))
    pos = np.stack([*path(t), np.full(n, .35)], 1); a = rng.standard_normal((n, 2)) * .1
    o = run(sr, a, pos, 30, 60)[-1]; step = math.floor(sr * .075); phase = (n % step) / step
    want = np.array(sum((list(v) for v in render_panel.feed(lambda age: [float(c) for c in path(t[-1] - age)], 0, 0, 35, 60, phase)), []))
    low, high = lambda v: v % 4096, lambda v: v // 4096
    near = [abs(low(o[i]) - low(want[i])) for i in range(4)]
    trail = max(abs((int(o[4 + k]) >> b & 255) - (int(want[4 + k]) >> b & 255)) for k in range(8) for b in (0, 8, 16))
    check(f"{sr} Hz: place, trail and room as the preview", max(near) <= 1 and trail <= 1 and high(o[3]) == high(want[3]) and abs(high(o[0]) - high(want[0])) <= 2, f"{max(near):.0f} {trail}")
    check(f"{sr} Hz: whole numbers below 2^24", (o == np.floor(o)).all() and o.max() < 2 ** 24)
still = np.tile([0, .5, 0, .35], (48000, 1)); high = lambda v: v // 4096 / 255
m = rng.standard_normal((120000, 1)) * .1
check("a mono sound shows as a point within 2.5 s", high(run(48000, np.repeat(m, 2, 1), np.tile(still[:1], (120000, 1)), 100, 0)[-1][2]) < .01)
check("a stereo sound shows its Width", high(run(48000, rng.standard_normal((48000, 2)) * .1, still, 100, 0)[-1][2]) > .97)
check("silence keeps the Width shown, and is dim", high(run(48000, np.zeros((48000, 2)), still, 50, 0)[-1][2]) > .49 and high(run(48000, np.zeros((48000, 2)), still, 50, 0)[-1][1]) == 0)
bad = np.zeros((4800, 2)); bad[100] = np.nan; bad[200] = np.inf
check("bad input leaves the numbers good", np.isfinite(run(48000, bad, still[:4800], 30, 30)).all())
print("VIEW_OK" if not FAILS else f"FAILED: {FAILS}")
raise SystemExit(bool(FAILS))
