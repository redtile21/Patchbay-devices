"""A unit's own Nitro code as C, so a test can run it (EB Enhance's test_dsp.py, made general: clang's vector types do f32<2>
arithmetic as Nitro does). Of the imports it knows Bitwig's STFFT, analysis only: the same framing, sqrt-Hann window and
1/N scaling with a plain FFT, as eb-visualizer/test_dsp.py. A construct it doesn't know fails to compile rather than misbehave.

    unit = Unit((HERE / "eq.nitro").read_text())
    y, d = unit.run(x, sr, low_gain=6.0, mode=1)      # every control: a number, or one value per sample
    unit.secs                                         # what that run took
"""
import ctypes
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np

HEAD = """#include <tgmath.h>
#include <time.h>
typedef float f32; typedef int i32; typedef double f64;
typedef float f2 __attribute__((ext_vector_type(2))); typedef float f4 __attribute__((ext_vector_type(4)));
static float SRATE;
"""
FFT = r"""
#include <string.h>
typedef struct { int size, hop, at, n; float ring[8192], out[8192]; } St;
static void st_init(St *s) { s->at = s->n = 0; memset(s->ring, 0, sizeof s->ring); }
static int st_push(St *s, float x) { s->ring[s->at] = x; s->at = (s->at + 1) % s->size; s->n++; return s->n >= s->size && s->n % s->hop == 0; }
static float *st_pull(St *s) {
    static double re[8192], im[8192];
    int N = s->size, bits = 0;
    while ((1 << bits) < N) bits++;
    for (int i = 0; i < N; i++) {
        int j = 0; for (int b = 0; b < bits; b++) j |= ((i >> b) & 1) << (bits - 1 - b);
        re[j] = s->ring[(s->at + i) % N] * sin(M_PI * i / (double)N) / N; im[j] = 0; }
    for (int h = 1; h < N; h *= 2) for (int k = 0; k < h; k++) {
        double c = cos(M_PI * k / h), d = -sin(M_PI * k / h);
        for (int i = k; i < N; i += 2 * h) { int j = i + h;
            double a = re[j] * c - im[j] * d, b = re[j] * d + im[j] * c;
            re[j] = re[i] - a; im[j] = im[i] - b; re[i] += a; im[i] += b; } }
    for (int k = 0; k < N / 2; k++) { s->out[2 * k] = re[k]; s->out[2 * k + 1] = im[k]; }
    return s->out; }
"""


def translate(src):
    """-> (C code, [(control, type)], [display outputs])"""
    s = re.sub(r"//[^\n]*", "", src)
    s = s[s.index("{", s.index("component")) + 1:s.rindex("}")]
    controls = [(n, t) for t, n in re.findall(r"(?:audio|value)_inport (f32|i32|bool) (\w+)", s)]
    displays = re.findall(r"audio_outport f32<4> (\w+);", s)
    s = re.sub(r"audio_(in|out)port (\w+);", r"static f2 \2;", s)
    s = re.sub(r"(audio_inport|audio_outport|value_inport) ", "static ", s)
    s = s.replace("EC.samplerate", "SRATE")
    s = re.sub(r"STFFT!<(\d+), (\d+)> (\w+);", lambda m: f"static St {m[3]} = {{{m[1]}, {int(m[1]) - int(m[2])}}};", s)
    s = re.sub(r"f32\[\d+\]& (\w+) = (\w+)\.pull_input_fft\(\);", r"float *\1 = st_pull(&\2);", s)
    s = re.sub(r"(\w+)\.push_input_sample\(", r"st_push(&\1, ", s)
    s = re.sub(r"(\w+)\.initialize\(WindowType\.HANNING\);", r"st_init(&\1);", s)
    s = re.sub(r"f32<2?>\[(\d+)\] (\w+);", r"static f2 \2[\1];", s)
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
    four = {n for n in re.findall(r"\bf4 (\w+)", s)}
    s = re.sub(r"\b(\w+) = <([^;]*)>;", lambda m: f"{m[1]} = ({'f4' if m[1] in four else 'f2'}){{{m[2]}}};", s)
    s = re.sub(r"<(?=[^\s=])(.*?)(?<=\S)>", r"((f2){\1})", s)      # a vector inside an expression; comparisons have spaces
    s = re.sub(r"(?<![\w.])(\d+\.\d+)", r"\1f", s).replace("bool ", "int ")
    s = re.sub(r"\b(true|false)\b", lambda m: str(int(m[1] == "true")), s)
    s = re.sub(r"\breset\s*\{", "void reset_(void) {", s)
    s = re.sub(r"\bprocess\s*\{", "void process_(void) {", s)
    out, depth = [], 0
    for ln in s.split("\n"):          # state (depth 0) is static
        if depth == 0 and re.match(r"\s*(f32|i32|f64|f2|f4|int) \w+( = .*)?;", ln):
            ln = "static " + ln.strip()
        depth += ln.count("{") - ln.count("}")
        out.append(ln)
    sets = " ".join(f"{n} = c[{k}];" for k, (n, _) in enumerate(controls))
    grab = " ".join(f"d[{4 * k} + j] = {n}[j];" for k, n in enumerate(displays))
    run = f"""
double run(int n, const float *x, const float *c, float sr, float *y, float *d) {{
    SRATE = sr; struct timespec a_, b_; clock_gettime(CLOCK_MONOTONIC, &a_);
    for (int i = 0; i < n; i++, c += {len(controls)}, d += {4 * len(displays)}) {{
        in = (f2){{x[2*i], x[2*i+1]}}; {sets}
        process_(); y[2*i] = out[0]; y[2*i+1] = out[1];
        for (int j = 0; j < 4; j++) {{ {grab} }} }}
    clock_gettime(CLOCK_MONOTONIC, &b_); return (b_.tv_sec - a_.tv_sec) + 1e-9 * (b_.tv_nsec - a_.tv_nsec); }}
"""
    return HEAD + (FFT if "STFFT" in src else "") + "\n".join(out) + run, controls, displays


class Unit:
    def __init__(self, src):
        code, self.controls, self.displays = translate(src)
        self.defaults = {n: float(m[1]) if (m := re.search(rf"inport f32 {n} = (-?[\d.]+);", src)) else 0.0 for n, _ in self.controls}
        self.defaults |= {n: float(v == "true") for n, v in re.findall(r"inport bool (\w+) = (true|false);", src)}
        self.tmp = tempfile.TemporaryDirectory()
        self.dir, self.count = Path(self.tmp.name), 0
        (self.dir / "unit.c").write_text(code)
        subprocess.run(["clang", "-O2", "-shared", "-fPIC", "-w", "-o", str(self.dir / "unit.dylib"), str(self.dir / "unit.c")], check=True)

    def run(self, x, sr=48000.0, **controls):
        """A fresh copy of the unit on x (n, 2) -> audio (n, 2), displays (n, 4 for each display output)."""
        unknown = set(controls) - {n for n, _ in self.controls}
        assert not unknown, f"no such control: {unknown}"
        self.count += 1
        lib = self.dir / f"run{self.count}.dylib"         # a new file: its own state
        lib.write_bytes((self.dir / "unit.dylib").read_bytes())
        fn = ctypes.CDLL(str(lib)).run
        fn.restype = ctypes.c_double
        fp = np.ctypeslib.ndpointer(np.float32, flags="C")
        fn.argtypes = [ctypes.c_int, fp, fp, ctypes.c_float, fp, fp]
        n = len(x)
        c = np.stack([np.broadcast_to(np.asarray(controls.get(k, self.defaults[k]), np.float32), n) for k, _ in self.controls], 1) if self.controls else np.zeros((n, 1), np.float32)
        y, d = np.zeros((n, 2), np.float32), np.zeros((n, 4 * len(self.displays)), np.float32)
        self.secs = fn(n, np.ascontiguousarray(x, np.float32), np.ascontiguousarray(c, np.float32), sr, y, d)
        lib.unlink()
        return y, d
