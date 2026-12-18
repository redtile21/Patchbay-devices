"""The Grid module's filter units as C, several voices at once (design/nitro_c/nitro2c.py with NITRO_C_MONO): each voice
is its own copy of the unit (its own state), the `mono` members one shared set, as in a Poly Grid. The scan and the
wavetable LFO run once (as in the module), from voice 0's Position.

    build(voices)  -> ctypes library build/polyc/libpoly<V>.dylib with V Poly voices (prefix P0..) and V Mono (Q0..)
    run(lib, unit, x, params, frames, warm)  unit "poly", "mono", or "both" (Mono into Poly's alt, as the module); x: V x n x 2; params: V x n x 10
        (position 0..1, freq 0..1 knob as the device harness, depth, res, mix, output, invert, autogain, phase, mode)
        -> (out V x n x 2, seconds per 512-sample block, all voices)
"""
from __future__ import annotations

import ctypes
import os
import subprocess
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
GRID = HERE.parent
N2C = GRID.parent / "design" / "nitro_c" / "nitro2c.py"
OUT = HERE / "build" / "polyc"
F32P = ctypes.POINTER(ctypes.c_float)
F64P = ctypes.POINTER(ctypes.c_double)
UNITS = {"poly": ("wavefilter_grid_poly.nitro", "P"), "mono": ("wavefilter_grid_mono.nitro", "Q")}


def _tr(src, prefix, dst, mono):
    env = dict(os.environ, NITRO_C_MONO=mono)
    subprocess.run(["python3", str(N2C), str(src), prefix, str(dst)], check=True, env=env)


def build(voices: int, files: dict | None = None, tag: str = ""):
    """files: {"poly"|"mono": path} to build other versions of the units; tag: their own build folder."""
    OUT = HERE / "build" / ("polyc" + (("-" + tag) if tag else ""))
    OUT.mkdir(parents=True, exist_ok=True)
    srcs = []
    for unit, (file, pre) in UNITS.items():
        src = Path((files or {}).get(unit, GRID / file))
        defs = OUT / f"{pre}_mono.c"
        _tr(src, pre + "X", defs, "defs")
        # each unit's shared state gets its own names: rename mono_ -> <pre>mono_ in its defs and voices
        defs.write_text(defs.read_text().replace("mono_", f"{pre}mono_"))
        srcs.append(defs)
        for v in range(voices):
            c = OUT / f"{pre}{v}.c"
            _tr(src, f"{pre}{v}", c, "extern")
            c.write_text(c.read_text().replace("mono_", f"{pre}mono_"))
            srcs.append(c)
    s = OUT / "s.c"
    env = dict(os.environ, NITRO_C_EXPORT="0")
    subprocess.run(["python3", str(N2C), str(GRID.parent / "source" / "scan.nitro"), "S", str(s)], check=True, env=env)
    srcs.append(s)
    h = [f"#define TB {TB}", "#include <math.h>", "#include <time.h>", "extern float S_sr, S_position, S_phase, S_index, S_sync[2];",
         "extern void S_process(void);"]
    for unit, (_, pre) in UNITS.items():
        for v in range(voices):
            p = f"{pre}{v}"
            h += [f"extern float {p}_sr, {p}_in[2], {p}_position, {p}_freq, {p}_depth, {p}_res, {p}_table, {p}_sync[2];",
                  f"extern int {p}_invert, {p}_autogain, {p}_phase, {p}_mode;", f"extern float {p}_out[2];",
                  f"extern void {p}_process(void);", f"extern void {p}_stop(void);"]
            if unit == "poly":
                h.append(f"extern float {p}_alt[2];")
    for unit, (_, pre) in UNITS.items():
        body = []
        for v in range(voices):
            p = f"{pre}{v}"
            body.append(f"""        {{ const float *q = params + ((size_t){v} * n + (i < 0 ? 0 : i)) * 10;
          {p}_sr = sr; {p}_table = t; {p}_sync[0] = S_sync[0]; {p}_sync[1] = S_sync[1];
          {p}_position = q[0]; {p}_freq = 2.9957323f + q[1] * 6.9077553f; {p}_depth = q[2]; {p}_res = q[3];
          {p}_invert = q[6] > 0.5f; {p}_autogain = q[7] > 0.5f; {p}_phase = q[8] > 0.5f ? 1 : 0; {p}_mode = (int)q[9];
          {p}_in[0] = i < 0 ? 0.0f : x[((size_t){v} * n + i) * 2]; {p}_in[1] = i < 0 ? 0.0f : x[((size_t){v} * n + i) * 2 + 1];
          {"" if unit == "mono" else f"{p}_alt[0] = 0.0f; {p}_alt[1] = 0.0f;"}
          {p}_process();
          if (i >= 0) {{ out[((size_t){v} * n + i) * 2] = {p}_out[0]; out[((size_t){v} * n + i) * 2 + 1] = {p}_out[1]; }} }}""")
        h.append(f"""
static float prev_{unit} = 0.0f;
void run_{unit}(int n, const float *x, const float *params, const float *frames, int nframes, float sr, float *out,
               double *blocks, int warm)
{{
    S_sr = sr;
    int b = 0;
    struct timespec t0, t1;
    clock_gettime(CLOCK_MONOTONIC, &t0);
    for (int i = -warm; i < n; i++) {{
        S_position = params[(i < 0 ? 0 : i) * 10];
        S_process();
        float f = S_index * (nframes - 1);
        int i0 = (int)floorf(f);
        int i1 = i0 + 1 < nframes ? i0 + 1 : nframes - 1;
        float a = f - i0;
        float ph = S_phase * 2048.0f;
        int j0 = ((int)floorf(ph)) % 2048;
        int j1 = (j0 + 1) % 2048;
        float bb = ph - floorf(ph);
        float v0 = (1 - bb) * frames[i0 * 2048 + j0] + bb * frames[i0 * 2048 + j1];
        float v1 = (1 - bb) * frames[i1 * 2048 + j0] + bb * frames[i1 * 2048 + j1];
        float t = (1 - a) * v0 + a * v1;
{chr(10).join(body)}
        if (i >= 0 && (i + 1) % TB == 0) {{
            clock_gettime(CLOCK_MONOTONIC, &t1);
            blocks[b++] = (t1.tv_sec - t0.tv_sec) + 1e-9 * (t1.tv_nsec - t0.tv_nsec);
            t0 = t1;
        }}
        if (i == -1) clock_gettime(CLOCK_MONOTONIC, &t0);
    }}
}}""")
    body = []
    for v in range(voices):
        blk = []
        for pre in ("Q", "P"):
            p = f"{pre}{v}"
            blk.append(f"""          {p}_sr = sr; {p}_table = t; {p}_sync[0] = S_sync[0]; {p}_sync[1] = S_sync[1];
          {p}_position = q[0]; {p}_freq = 2.9957323f + q[1] * 6.9077553f; {p}_depth = q[2]; {p}_res = q[3];
          {p}_invert = q[6] > 0.5f; {p}_autogain = q[7] > 0.5f; {p}_phase = q[8] > 0.5f ? 1 : 0; {p}_mode = (int)q[9];
          {p}_in[0] = i < 0 ? 0.0f : x[((size_t){v} * n + i) * 2]; {p}_in[1] = i < 0 ? 0.0f : x[((size_t){v} * n + i) * 2 + 1];""")
        body.append(f"""        {{ const float *q = params + ((size_t){v} * n + (i < 0 ? 0 : i)) * 10;
{blk[0]}
          Q{v}_process();
{blk[1]}
          P{v}_alt[0] = Q{v}_out[0]; P{v}_alt[1] = Q{v}_out[1];
          P{v}_process();
          if (i >= 0) {{ out[((size_t){v} * n + i) * 2] = P{v}_out[0]; out[((size_t){v} * n + i) * 2 + 1] = P{v}_out[1]; }} }}""")
    h.append(h[-1].split("static float prev_")[0] if False else "")
    both = h[-2] if False else None
    h.append(f"""
void run_both(int n, const float *x, const float *params, const float *frames, int nframes, float sr, float *out,
              double *blocks, int warm)
{{
    S_sr = sr;
    int b = 0;
    struct timespec t0, t1;
    clock_gettime(CLOCK_MONOTONIC, &t0);
    for (int i = -warm; i < n; i++) {{
        S_position = params[(i < 0 ? 0 : i) * 10];
        S_process();
        float f = S_index * (nframes - 1);
        int i0 = (int)floorf(f);
        int i1 = i0 + 1 < nframes ? i0 + 1 : nframes - 1;
        float a = f - i0;
        float ph = S_phase * 2048.0f;
        int j0 = ((int)floorf(ph)) % 2048;
        int j1 = (j0 + 1) % 2048;
        float bb = ph - floorf(ph);
        float v0 = (1 - bb) * frames[i0 * 2048 + j0] + bb * frames[i0 * 2048 + j1];
        float v1 = (1 - bb) * frames[i1 * 2048 + j0] + bb * frames[i1 * 2048 + j1];
        float t = (1 - a) * v0 + a * v1;
{chr(10).join(body)}
        if (i >= 0 && (i + 1) % TB == 0) {{
            clock_gettime(CLOCK_MONOTONIC, &t1);
            blocks[b++] = (t1.tv_sec - t0.tv_sec) + 1e-9 * (t1.tv_nsec - t0.tv_nsec);
            t0 = t1;
        }}
        if (i == -1) clock_gettime(CLOCK_MONOTONIC, &t0);
    }}
}}""")
    hc = OUT / "harness.c"
    hc.write_text("\n".join(h) + "\n")
    srcs.append(hc)
    lib = OUT / f"libpoly{voices}.dylib"
    objs = []
    for c in srcs:
        o = c.with_suffix(".o")
        if not o.exists() or o.stat().st_mtime < c.stat().st_mtime:
            subprocess.run(["clang", "-O2", "-fPIC", "-c", "-Wno-unused-variable", "-Wno-unused-function",
                            "-Wno-tautological-compare", "-Wno-parentheses-equality", str(c), "-o", str(o)], check=True)
        objs.append(str(o))
    subprocess.run(["clang", "-shared", "-o", str(lib), *objs], check=True)
    return ctypes.CDLL(str(lib))


TB = 32        # samples per timing block


def run(lib, unit, x, params, frames, warm=12000, sr=48000.0):
    V, n, _ = x.shape
    xa = np.ascontiguousarray(x, np.float32)
    pa = np.ascontiguousarray(params, np.float32)
    fr = np.ascontiguousarray(frames, np.float32)
    out = np.zeros((V, n, 2), np.float32)
    blocks = np.zeros(n // TB + 1)
    getattr(lib, f"run_{unit}")(ctypes.c_int(n), xa.ctypes.data_as(F32P), pa.ctypes.data_as(F32P),
                                fr.ctypes.data_as(F32P), ctypes.c_int(len(fr)), ctypes.c_float(sr),
                                out.ctypes.data_as(F32P), blocks.ctypes.data_as(F64P), ctypes.c_int(warm))
    return out.astype(float), blocks[: n // TB]
