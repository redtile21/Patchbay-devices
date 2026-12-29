"""Generate enhance.nitro. The voicings come from modes.py; test_dsp.py runs the generated code itself (as C).

Chain: 3-band Linkwitz-Riley crossover -> per band: pre gain, compressor (the curve), width, 2x or 4x oversampled
saturation, post gain -> sum at 2x -> LMH mix with the dry -> master compressor -> back to 1x -> lookahead limiter
-> Mix with the equally delayed dry -> Match (turned down to the dry signal's loudness, when on) -> Output.

Everything that depends only on the controls is worked out when a control moves, not on every sample. Amount, Mix,
Output and Punch are smoothed, a new mode's settings are reached in a glide, and 4x fades in and out.
"""
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "common")]
import halfband as hb  # noqa: E402
from modes import (MODES, CEIL_DB, SAT_BASE, AMOUNT_FULL, DRIVE_MAX, LIM_DB, LIM_LA, LIM_REL, LIM_DELAY, PUNCH_ATT,  # noqa: E402
                   PUNCH_LIM, SMOOTH, GLIDE, OS_FADE, LATENCY, MATCH_TIME, MATCH_GLIDE)

I = "        "
J = I + "    "
K = math.sqrt(2.0)
MAGIC = 731100
RING = 256            # limiter buffers (more than LIM_DELAY)
DISP = 32             # samples between display updates
BANDS = ("lo", "mi", "hi")
PARTS = BANDS + ("ms",)
KEYS = ("pre", "thr", "ratio", "knee", "makeup", "post", "sat", "width", "att", "rel")
SHARED = ("lf1", "lf2", "lmh", "clip")                  # ln of the crossover frequencies, so a glide is even by octave
NV = len(SHARED) + len(PARTS) * len(KEYS)               # settings per mode
OS1 = ("os_lo", "os_mi", "os_hi", "os_dry", "os_wd", "os_dd")                             # 1x <-> 2x: the steep half-band
OS2 = ("q_lo", "q_mi", "q_hi", "q_dry", "r_lo", "r_mi", "r_hi", "r_dry")                  # 2x <-> 4x
SVFS = ("x1a", "x1b", "x1c", "x2a", "x2b", "x2c", "xap")
SMOOTHED = (("sa", "amount", 0.0, 100.0), ("sm", "mix", 0.0, 100.0), ("so", "output", -24.0, 12.0), ("sp", None, 0.0, 1.0))


def f(v):
    s = f"{float(v):.12f}".rstrip("0")       # Nitro has no scientific notation
    return s + "0" if s.endswith(".") else s


def at(part, key=None):
    """A mode setting's place in the arrays."""
    if key is None:
        return SHARED.index(part)
    return len(SHARED) + PARTS.index(part) * len(KEYS) + KEYS.index(key)


def mode_values(m):
    return [math.log(m["f1"]), math.log(m["f2"]), m["lmh"], m["clip"]] + [
        b[k] for b in m["bands"] + [m["master"]] for k in KEYS]


def svf(n, x, c):
    """TPT state-variable filter step on stereo x with coefficient set c; defines {n}_b (band) and {n}_l (low)."""
    return (f"{I}f32<> {n}_v3 = {x} - {n}_2;\n"
            f"{I}f32<> {n}_b = {c}1 * {n}_1 + {c}2 * {n}_v3;\n"
            f"{I}f32<> {n}_l = {n}_2 + {c}2 * {n}_1 + {c}3 * {n}_v3;\n"
            f"{I}{n}_1 = 2.0 * {n}_b - {n}_1;\n"
            f"{I}{n}_2 = 2.0 * {n}_l - {n}_2;\n")


def hp(n, x):
    return f"({x} - {f(K)} * {n}_b - {n}_l)"


def matching():
    """Match's gain mt_g: the dry signal's loudness over the result's, both K-weighted, so bypassing compares the sound
    and not the level. It only turns down (the ceiling stays one), is measured before Output so that Output still works,
    and holds in silence. The loudness is followed with Match off too, so it is right the moment it goes on."""
    c = f"{I}// ---- Match: the result at the dry signal's loudness ----\n{I}if (in_env > 0.0003)\n{I}{{\n"
    for n, x in (("kd", "dryd"), ("kw", "mixed")):
        c += f"""{J}f32<> {n}_y = kb0 * {x} + {n}_s1;
{J}{n}_s1 = kb1 * {x} - ka1 * {n}_y + {n}_s2;
{J}{n}_s2 = kb2 * {x} - ka2 * {n}_y;
{J}f32<> {n}_z = {n}_y + {n}_t1;
{J}{n}_t1 = {n}_t2 - 2.0 * {n}_y - kc1 * {n}_z;
{J}{n}_t2 = {n}_y - kc2 * {n}_z;
{J}{n}_ms = {n}_ms + k_mt * ({n}_z[0] * {n}_z[0] + {n}_z[1] * {n}_z[1] - {n}_ms);
"""
    return c + f"""{I}}}
{I}if (disp_n == 0)
{I}{{
{J}mt_to = 1.0;
{J}if (p_match && kw_ms > kd_ms)
{J}{{
{J}    mt_to = sqrt(kd_ms / kw_ms);
{J}}}
{I}}}
{I}mt_g = mt_g + k_mg * (mt_to - mt_g);
{I}if (fabs(mt_to - mt_g) < 0.00001)
{I}{{
{J}mt_g = mt_to;
{I}}}
"""


def settings():
    """Everything that follows from the (gliding) mode settings cv, the smoothed Amount and Punch."""
    s = f"""    // Run when a control moved: the gains, curves and coefficients the audio path uses
    void settings(f32 amt, f32 pun, f32 sr, i32 filters)
    {{
        // One knob: the mode's values at AMOUNT_FULL (extrapolated above it); the drive doubles along with it, up to DRIVE_MAX
        f32 a = amt * {f(1.0 / AMOUNT_FULL)};
        f32 dv = fmin({f(DRIVE_MAX)}, 2.0 * a);
        lmh = cv[{at('lmh')}];
        // Punch pushes the limiter less, so drum hits get through
        clip_g = dbgain(a * cv[{at('clip')}] * dv * (1.0 - {f(1.0 - PUNCH_LIM)} * pun));
"""
    for p in PARTS:
        v = lambda k: f"cv[{at(p, k)}]"  # noqa: E731,B023
        s += f"""        {p}_pre = dbgain(a * {v('pre')});
        {p}_mk = dbgain(a * {v('makeup')});
        {p}_post = dbgain(a * {v('post')});
        {p}_sg = {f(SAT_BASE)} * dbgain(a * {v('sat')} * dv);
        {p}_wd = fmax(0.0, 1.0 + a * ({v('width')} - 1.0));
        {p}_thr = {v('thr')};
        {p}_kn = fmax({v('knee')}, 0.01);
        {p}_sl = 1.0 / (1.0 + a * ({v('ratio')} - 1.0)) - 1.0;
        {p}_on = dbgain({p}_thr - 0.5 * {p}_kn);
"""
    s += "        if (filters == 1)\n        {\n            // Punch: compressor attacks no faster than these\n"
    for p, pa in zip(PARTS, PUNCH_ATT):
        s += (f"            {p}_ka = exp(-1.0 / (fmax(cv[{at(p, 'att')}], {f(pa)} * pun) * 0.001 * sr));\n"
              f"            {p}_kr = exp(-1.0 / (cv[{at(p, 'rel')}] * 0.001 * sr));\n")
    # Crossover coefficients: g = tan(pi f / sr) (Nitro has no runtime tan), Q = 1/sqrt(2).
    for c, i in (("c1", at("lf1")), ("c2", at("lf2"))):
        s += f"""            f32 {c}_w = {f(math.pi)} * exp(cv[{i}]) / sr;
            f32 {c}_g = sin({c}_w) / cos({c}_w);
            {c}1 = 1.0 / (1.0 + {c}_g * ({c}_g + {f(K)}));
            {c}2 = {c}_g * {c}1;
            {c}3 = {c}_g * {c}2;
"""
    return s + "        }\n    }\n"


def gain_computer(p, lvl):
    """Soft-knee gain computer on level {lvl} with ballistics; updates {p}_gr (dB, <= 0) and defines {p}_g (with makeup)."""
    return f"""{I}f32 {p}_lv = {lvl};
{I}f32 {p}_tgt = 0.0;
{I}if ({p}_lv > {p}_on)
{I}{{
{J}f32 {p}_over = 8.685889638 * log({p}_lv) - {p}_thr;
{J}if (2.0 * {p}_over > {p}_kn)
{J}{{
{J}    {p}_tgt = {p}_sl * {p}_over;
{J}}}
{J}else
{J}{{
{J}    f32 {p}_k2 = fmax(0.0, {p}_over + {p}_kn * 0.5);
{J}    {p}_tgt = {p}_sl * {p}_k2 * {p}_k2 / (2.0 * {p}_kn);
{J}}}
{I}}}
{I}f32 {p}_c = {p}_kr;
{I}if ({p}_tgt < {p}_gr)
{I}{{
{J}{p}_c = {p}_ka;
{I}}}
{I}{p}_gr = {p}_c * {p}_gr + (1.0 - {p}_c) * {p}_tgt;
{I}f32 {p}_g = {p}_mk;
{I}if ({p}_gr < -0.00001)
{I}{{
{J}{p}_g = {p}_g * dbgain({p}_gr);
{I}}}
"""


def oversampled(b, fn, gain=""):
    """The 2x samples os_{b}_e/o through fn, at 2x and (while osf is above 0) at 4x: defines {b}_e, {b}_o."""
    s = f"{I}f32<> {b}_e = 0.0;\n{I}f32<> {b}_o = 0.0;\n{I}if (osf < 1.0)\n{I}{{\n"
    # at 2x the pair leaves three 2x samples late, the delay 4x's own filters add, so both arrive together
    s += f"{J}{b}_e = z_{b}1;\n{J}{b}_o = z_{b}2;\n{I}}}\n"
    s += f"{I}z_{b}1 = z_{b}3;\n{I}z_{b}2 = 0.0;\n{I}z_{b}3 = 0.0;\n"
    s += f"{I}if (osf < 1.0)\n{I}{{\n{J}z_{b}2 = {fn(f'os_{b}_e')};\n{J}z_{b}3 = {fn(f'os_{b}_o')};\n{I}}}\n"
    s += f"{I}if (osf > 0.0)\n{I}{{\n"
    for half in "eo":
        s += hb.up(f"q_{b}", f"os_{b}_{half}", J, "f32<>", f"q_{b}{half}")
        s += hb.down(f"r_{b}", fn(f"q_{b}{half}_e"), fn(f"q_{b}{half}_o"), J, "f32<>", f"r_{b}{half}")
        s += f"{J}{b}_{half} = {b}_{half} + osf * (r_{b}{half} - {b}_{half});\n"
    return s + f"{I}}}\n"


def band(b):
    s = f"\n{I}// ---- {b} band: pre gain, curve, width, oversampled saturation, post gain ----\n"
    s += f"{I}f32<> {b}_w = {b} * {b}_pre;\n"
    s += gain_computer(b, f"fmax(fabs({b}_w[0]), fabs({b}_w[1]))")
    s += (f"{I}f32 {b}_m = 0.5 * ({b}_w[0] + {b}_w[1]) * {b}_g;\n"
          f"{I}f32 {b}_s = 0.5 * ({b}_w[0] - {b}_w[1]) * {b}_g * {b}_wd;\n"
          f"{I}{b}_w = <{b}_m + {b}_s, {b}_m - {b}_s>;\n")
    s += hb.up(f"os_{b}", f"{b}_w", I, "f32<>", coefs=hb.COEFS_FIRST)
    return s + oversampled(b, lambda v: f"<sat({v}[0], {b}_sg), sat({v}[1], {b}_sg)>")


def peak_hold(n, env, sample):
    """{n}_pk: the highest peak of the last 5 s, for the number and the line; falls back to the meter's level."""
    return f"""{I}{n}_env = fmax({sample}, {n}_env * k_env);
{I}{n}_t = {n}_t + 1;
{I}if ({n}_env >= {n}_pk)
{I}{{
{J}{n}_pk = {n}_env;
{J}{n}_t = 0;
{I}}}
{I}if ({n}_t > hold_n)
{I}{{
{J}{n}_pk = {n}_env;
{J}{n}_t = 0;
{I}}}
"""


def packed(name, now, hold):
    """Bar (now) and hold line in one lane: (now * 256 + hold) / 65536, each 0..240 over the bar."""
    return (f"{J}f32 {name}_p = (floor(bound({now}, 0.0, 1.0) * 240.0 + 0.5) * 256.0"
            f" + floor(bound({hold}, 0.0, 1.0) * 240.0 + 0.5)) / 65536.0;\n")


def db(v):
    return f"8.685889638 * log(fmax(0.000001, {v}))"


def main():
    state, clear = [], []

    def var(ty, name, init, keep=False):
        state.append(f"    {ty} {name} = {init};\n")
        if not keep:
            clear.append(f"        {name} = {init};\n")

    for n in BANDS + ("dry",):
        for i in (1, 2, 3):
            var("f32<2>", f"z_{n}{i}", "0.0")
    for n in SVFS:
        for i in (1, 2):
            var("f32<2>", f"{n}_{i}", "0.0")
    for p in PARTS:
        var("f32", f"{p}_gr", "0.0")
        var("f32", f"{p}_hold", "0.0")
        for k in ("pre", "mk", "post", "sg", "wd", "thr", "kn", "sl", "on", "ka", "kr"):
            var("f32", f"{p}_{k}", "0.0", keep=True)
    for c in ("c1", "c2"):
        for i in (1, 2, 3):
            var("f32", f"{c}{i}", "0.0", keep=True)
    for n, _, _, _ in SMOOTHED:
        for i in (1, 2, 3):
            var("f32", f"{n}{i}", "0.0", keep=True)
    for n, v in (("lmh", 1.0), ("clip_g", 1.0), ("out_g", 1.0), ("c_a", -1000.0), ("c_p", -1000.0), ("c_o", -1000.0),
                 ("ksm", 0.0), ("k_env", 0.0), ("k_vu", 0.0), ("k_lim", 0.0), ("p_sr", 0.0), ("osf", 0.0),
                 ("kb0", 1.0), ("kb1", 0.0), ("kb2", 0.0), ("ka1", 0.0), ("ka2", 0.0), ("kc1", 0.0), ("kc2", 0.0), ("k_mt", 0.0), ("k_mg", 0.0),
                 ("mt_to", 1.0), ("mt_g", 1.0)):
        var("f32", n, f(v), keep=True)
    for n in ("in", "ou"):
        var("f32", f"{n}_env", "0.0")
        var("f32", f"{n}_pk", "0.0")
        var("i32", f"{n}_t", "0")
        var("f32", f"{n}_vu", "0.0")  # the needle: the level smoothed as a VU meter (display only)
    for n in ("glide", "md", "ln", "hold_n"):
        var("i32", n, "0", keep=True)
    for n in ("wp", "dq_head", "dq_count", "disp_n"):
        var("i32", n, "0")
    var("f32", "lm_hold", "0.0")
    for n in ("kd", "kw"):          # Match: the loudness filters and mean squares of the dry signal and the result
        for i in ("s1", "s2", "t1", "t2"):
            var("f32<2>", f"{n}_{i}", "0.0")
        var("f32", f"{n}_ms", "0.0")
    var("f32", "lm_env", "1.0")
    var("f32", "lm_g", "1.0")
    var("f32", "lm_min", "1.0")
    var("f64", "gsum", "0.0")
    var("f32<4>", "disp_a", "0.0")
    var("f32<4>", "disp_b", "0.0")
    var("i32", "runtime_magic", "0", keep=True)
    for p in OS1:
        state.append(hb.decl(p, "f32<2>", hb.COEFS_FIRST))
        clear.append(hb.reset(p, coefs=hb.COEFS_FIRST))
    for p in OS2:
        state.append(hb.decl(p, "f32<2>"))
    arrays = f"""    f32[{NV * len(MODES)}] mt;      // the modes' settings (modes.py), {NV} each
    f32[{NV}] cv;       // the settings in use, and their step per sample during a glide
    f32[{NV}] cs;
    f32<2>[{RING}] lm_wet;
    f32<2>[{RING}] lm_dry;
    f32[{RING}] lm_eb;
    f32[{RING}] lm_gd;
    i32[{RING}] dq_pos;
    f32[{RING}] dq_val;
"""
    table = "".join(f"        // {m['name']}\n" + "".join(
        f"        mt[{mi * NV + i}] = {f(v)};\n" for i, v in enumerate(mode_values(m))) for mi, m in enumerate(MODES))

    body = [f"""{I}f32<> x = in;
{I}f32 p_amount = amount;     // ports are read once (patchbay-mods docs)
{I}f32 p_mix = mix;
{I}f32 p_output = output;
{I}i32 p_mode = mode;
{I}bool p_punch = punch;
{I}bool p_os4 = os4;
{I}bool p_match = level_match;
{I}// A NaN or infinite input sample (from an earlier device) would stick in the filters and silence the device until
{I}// Bitwig resets it, so it becomes silence instead. A comparison with NaN is false.
{I}f32 finite_in = 0.0;
{I}if (fabs(x[0]) < 1000000.0 && fabs(x[1]) < 1000000.0)
{I}{{
{J}finite_in = 1.0;
{I}}}
{I}if (finite_in < 0.5)
{I}{{
{J}x = 0.0;
{I}}}
{I}f32 sr = EC.samplerate;
{I}f32 t_sa = bound(p_amount, 0.0, 100.0);
{I}f32 t_sm = bound(p_mix, 0.0, 100.0);
{I}f32 t_so = bound(p_output, -24.0, 12.0);
{I}f32 t_sp = 0.0;
{I}if (p_punch)
{I}{{
{J}t_sp = 1.0;
{I}}}
{I}i32 want = p_mode;
{I}if (want < 0)
{I}{{
{J}want = 0;
{I}}}
{I}if (want > {len(MODES) - 1})
{I}{{
{J}want = {len(MODES) - 1};
{I}}}
{I}i32 filt = 0;
{I}i32 dirty = 0;
{I}if (runtime_magic != {MAGIC} || sr != p_sr)
{I}{{
{J}// start: cleared, with every control at its current value
{J}runtime_magic = {MAGIC};
{J}p_sr = sr;
{J}load_modes();
{J}clear_all();
{J}clear_4x();
{J}md = want;
{J}glide = 0;
{J}i32 iv = 0;
{J}while (iv < {NV})
{J}{{
{J}    cv[iv] = mt[md * {NV} + iv];
{J}    cs[iv] = 0.0;
{J}    iv = iv + 1;
{J}}}
{J}ksm = 1.0 - exp(-1.0 / ({f(SMOOTH)} * sr));
{J}k_env = exp(-1.0 / (0.3 * sr));
{J}k_vu = 1.0 - exp(-1.0 / (0.065 * sr));  // the needles: 99 % in 300 ms
{J}k_lim = exp(-1.0 / ({f(LIM_REL * 0.001)} * sr));
{J}hold_n = cast(5.0 * sr, i32);
{J}// Match: BS.1770's K-weighting (as EB Visualizer's levels.nitro)
{J}k_mt = 1.0 - exp(-1.0 / ({f(MATCH_TIME)} * sr));
{J}k_mg = 1.0 - exp(-1.0 / ({f(MATCH_GLIDE / 3)} * sr));
{J}mt_to = 1.0;
{J}mt_g = 1.0;
{J}f32 ww1 = 3.141592653589793 * 1681.9744509555319 / sr;
{J}f32 wk1 = sin(ww1) / cos(ww1);
{J}f32 wq1 = 0.7071752369554196;
{J}f32 wn1 = 1.0 + wk1 / wq1 + wk1 * wk1;
{J}kb0 = (1.584864701130855 + 1.2587209302325581 * wk1 / wq1 + wk1 * wk1) / wn1;
{J}kb1 = 2.0 * (wk1 * wk1 - 1.584864701130855) / wn1;
{J}kb2 = (1.584864701130855 - 1.2587209302325581 * wk1 / wq1 + wk1 * wk1) / wn1;
{J}ka1 = 2.0 * (wk1 * wk1 - 1.0) / wn1;
{J}ka2 = (1.0 - wk1 / wq1 + wk1 * wk1) / wn1;
{J}f32 ww2 = 3.141592653589793 * 38.13547087613982 / sr;
{J}f32 wk2 = sin(ww2) / cos(ww2);
{J}f32 wq2 = 0.5003270373253953;
{J}f32 wn2 = 1.0 + wk2 / wq2 + wk2 * wk2;
{J}kc1 = 2.0 * (wk2 * wk2 - 1.0) / wn2;
{J}kc2 = (1.0 - wk2 / wq2 + wk2 * wk2) / wn2;
{J}ln = cast(bound(floor({f(LIM_LA * 0.001)} * sr + 0.5), 1.0, {f(LIM_DELAY)}), i32);
{J}gsum = cast(ln, f64);
{"".join(f"{J}{n}{i} = t_{n};{chr(10)}" for n, _, _, _ in SMOOTHED for i in (1, 2, 3))}{J}osf = 0.0;
{J}if (p_os4)
{J}{{
{J}    osf = 1.0;
{J}}}
{J}c_o = -1000.0;
{J}dirty = 1;
{J}filt = 1;
{I}}}

{I}// ---- controls: smoothed by three one-poles ({SMOOTH * 1000:g} ms each), then set exactly to the target ----
"""]
    for n, _, _, _ in SMOOTHED:
        body.append(f"""{I}if ({n}3 != t_{n} || {n}1 != t_{n})
{I}{{
{J}{n}1 = {n}1 + ksm * (t_{n} - {n}1);
{J}{n}2 = {n}2 + ksm * ({n}1 - {n}2);
{J}{n}3 = {n}3 + ksm * ({n}2 - {n}3);
{J}if (fabs(t_{n} - {n}1) + fabs(t_{n} - {n}2) + fabs(t_{n} - {n}3) < 0.002)
{J}{{
{J}    {n}1 = t_{n};
{J}    {n}2 = t_{n};
{J}    {n}3 = t_{n};
{J}}}
{I}}}
""")
    body.append(f"""{I}if (so3 != c_o)
{I}{{
{J}c_o = so3;
{J}out_g = dbgain(so3);
{I}}}
{I}// A new mode: all its settings are reached together in {GLIDE * 1000:g} ms
{I}if (want != md)
{I}{{
{J}md = want;
{J}glide = cast({f(GLIDE)} * sr, i32);
{J}f32 per = 1.0 / cast(glide, f32);
{J}i32 ig = 0;
{J}while (ig < {NV})
{J}{{
{J}    cs[ig] = (mt[md * {NV} + ig] - cv[ig]) * per;
{J}    ig = ig + 1;
{J}}}
{I}}}
{I}if (glide > 0)
{I}{{
{J}glide = glide - 1;
{J}i32 ih = 0;
{J}while (ih < {NV})
{J}{{
{J}    cv[ih] = cv[ih] + cs[ih];
{J}    if (glide == 0)
{J}    {{
{J}        cv[ih] = mt[md * {NV} + ih];
{J}    }}
{J}    ih = ih + 1;
{J}}}
{J}dirty = 1;
{J}filt = 1;
{I}}}
{I}if (sp3 != c_p)
{I}{{
{J}c_p = sp3;
{J}dirty = 1;
{J}filt = 1;
{I}}}
{I}if (sa3 != c_a)
{I}{{
{J}c_a = sa3;
{J}dirty = 1;
{I}}}
{I}if (dirty == 1)
{I}{{
{J}settings(sa3, sp3, sr, filt);
{I}}}
{I}// 4x fades in (from cleared filters) and out
{I}if (p_os4)
{I}{{
{J}if (osf < 1.0)
{J}{{
{J}    if (osf <= 0.0)
{J}    {{
{J}        clear_4x();
{J}    }}
{J}    osf = fmin(1.0, osf + {f(1.0 / OS_FADE)} / sr);
{J}}}
{I}}}
{I}else
{I}{{
{J}osf = fmax(0.0, osf - {f(1.0 / OS_FADE)} / sr);
{I}}}

""")
    body.append(f"{I}// ---- crossover: Linkwitz-Riley 4th order at the mode's two frequencies; the bands add up to an allpass ----\n")
    body.append(svf("x1a", "x", "c1"))
    body.append(f"{I}f32<> x1_hp = {hp('x1a', 'x')};\n")
    body.append(svf("x1b", "x1a_l", "c1"))
    body.append(svf("x1c", "x1_hp", "c1"))
    body.append(f"{I}f32<> rest = {hp('x1c', 'x1_hp')};\n")
    body.append(svf("x2a", "rest", "c2"))
    body.append(f"{I}f32<> x2_hp = {hp('x2a', 'rest')};\n")
    body.append(svf("x2b", "x2a_l", "c2"))
    body.append(svf("x2c", "x2_hp", "c2"))
    body.append(f"{I}f32<> mi = x2b_l;\n{I}f32<> hi = {hp('x2c', 'x2_hp')};\n")
    body.append(svf("xap", "x1b_l", "c2"))
    body.append(f"{I}f32<> lo = x1b_l - {f(2 * K)} * xap_b;\n")
    body.append(f"{I}f32<> dry = lo + mi + hi;\n")
    for b in BANDS:
        body.append(band(b))
    # 4x: the dry (mixed in at 2x by LMH, and the Mix dry) goes through the same second up/down pair, staying in phase
    body.append(f"\n{I}// ---- the dry through the same filters ----\n")
    body.append(hb.up("os_dry", "dry", I, "f32<>", coefs=hb.COEFS_FIRST))
    body.append(oversampled("dry", lambda v: v))
    body.append(f"""
{I}// ---- LMH mix with the dry, master compressor on both 2x samples, back to 1x ----
{I}f32 dq = 1.0 - lmh;
{I}f32<> we = (lo_e * lo_post + mi_e * mi_post + hi_e * hi_post) * lmh + dry_e * dq;
{I}f32<> wo = (lo_o * lo_post + mi_o * mi_post + hi_o * hi_post) * lmh + dry_o * dq;
{I}we = we * ms_pre;
{I}wo = wo * ms_pre;
""")
    body.append(gain_computer("ms", "fmax(fmax(fabs(we[0]), fabs(we[1])), fmax(fabs(wo[0]), fabs(wo[1])))"))
    body.append(f"{I}we = we * ms_g;\n{I}wo = wo * ms_g;\n")
    body.append(hb.down("os_wd", "we", "wo", I, "f32<>", coefs=hb.COEFS_FIRST))
    body.append(hb.down("os_dd", "dry_e", "dry_o", I, "f32<>", coefs=hb.COEFS_FIRST))
    body.append(f"""
{I}// ---- lookahead limiter (as EB Limiter 1.0): the lowest gain needed over ln samples (a queue), instant attack and a
{I}// release on that, then an average over ln (a running sum): the gain reaches each peak's target exactly in time.
{I}// The audio is always {LIM_DELAY} samples late, so the delay reported to Bitwig is the same at every sample rate. ----
{I}f32<> lw = os_wd * clip_g;
{I}f32 lpk = fmax(0.000000001, fmax(fabs(lw[0]), fabs(lw[1])));
{I}f32 need = fmin(1.0, {f(10 ** ((CEIL_DB + LIM_DB) / 20))} / lpk);
{I}wp = wrap(wp + 1);
{I}lm_wet[wp] = lw;
{I}lm_dry[wp] = os_dd;
{I}dq_push(wp, need);
{I}i32 drop = 1;
{I}while (drop == 1)
{I}{{
{J}drop = 0;
{J}if (wrap(wp - dq_pos[dq_head]) >= ln)
{J}{{
{J}    dq_head = wrap(dq_head + 1);
{J}    dq_count = dq_count - 1;
{J}    drop = 1;
{J}}}
{I}}}
{I}f32 gmin = dq_val[dq_head];
{I}lm_env = fmin(gmin, k_lim * lm_env + (1.0 - k_lim) * gmin);
{I}gsum = gsum + cast(lm_env - lm_eb[wrap(wp - ln)], f64);
{I}lm_eb[wp] = lm_env;
{I}lm_gd[wp] = cast(gsum / cast(ln, f64), f32);
{I}lm_g = lm_gd[wrap(wp - {LIM_DELAY} + ln - 1)];
{I}i32 rp = wrap(wp - {LIM_DELAY});
{I}f32<> wd = lm_wet[rp] * lm_g;
{I}f32<> wet = <bound(wd[0], {f(-10 ** (CEIL_DB / 20))}, {f(10 ** (CEIL_DB / 20))}), bound(wd[1], {f(-10 ** (CEIL_DB / 20))}, {f(10 ** (CEIL_DB / 20))})>;
{I}f32<> dryd = lm_dry[rp];
{I}f32 m = sm3 * 0.01;
{I}f32<> mixed = dryd * (1.0 - m) + wet * m;
{matching()}{I}f32<> y = mixed * (out_g * mt_g);
{I}out = y;

{I}// ---- display, every {DISP} samples ----
""")
    body.append(peak_hold("in", "in_env", "fmax(fabs(x[0]), fabs(x[1]))"))
    body.append(peak_hold("ou", "ou_env", "fmax(fabs(y[0]), fabs(y[1]))"))
    body.append(f"{I}in_vu = in_vu + k_vu * (in_env - in_vu);\n{I}ou_vu = ou_vu + k_vu * (ou_env - ou_vu);\n")
    body.append(f"""{I}lm_min = fmin(lm_min, lm_g);
{I}disp_n = disp_n + 1;
{I}if (disp_n >= {DISP})
{I}{{
{J}disp_n = 0;
{J}f32 fall = {f(0.5 * DISP)} / sr;
{J}f32 in_pd = {db('in_pk')};
{J}f32 ou_pd = {db('ou_pk')};
""")
    for n in ("in", "ou"):
        body.append(packed(n, f"({db(n + '_vu')} + 60.0) / 66.0", f"({n}_pd + 60.0) / 66.0"))  # the needle and the peak
    for b in BANDS:
        body.append(f"{J}f32 {b}_now = bound(-{b}_gr / 12.0, 0.0, 1.0);\n{J}{b}_hold = fmax({b}_now, {b}_hold - fall);\n")
        body.append(packed(b, f"{b}_now", f"{b}_hold"))
    body.append(f"""{J}// MSTR bar: the master compressor's and the limiter's reduction together
{J}lm_hold = fmax(bound((-ms_gr - {db('lm_min')}) / 12.0, 0.0, 1.0), lm_hold - 2.0 * fall);
{J}lm_min = 1.0;
{J}// the peak numbers: tenths of a dB from -60 to +40
{J}f32 pks = (floor(bound(in_pd + 60.0, 0.0, 100.0) * 10.0 + 0.5) * 1024.0 + floor(bound(ou_pd + 60.0, 0.0, 100.0) * 10.0 + 0.5)) / 1048576.0;
{J}disp_a = <lo_p, mi_p, hi_p, ou_p>;
{J}disp_b = <(cast(md, f32) + sa3 * 0.0099) / 4.0, in_p, pks, lm_hold>;
{I}}}
{I}display = disp_a;
{I}display2 = disp_b;
""")

    src = f"""// Generated by gen.py from modes.py: edit those, not this file.
// EB Enhance 1.0. The whole device is {LATENCY} samples late (oversampling filters and the limiter's {LIM_DELAY}), declared to Bitwig.
component eb_enhance
{{
    audio_inport in;
    audio_inport f32 amount = 30.0;
    audio_inport f32 mix = 100.0;
    audio_inport f32 output = 0.0;
    value_inport i32 mode;
    value_inport bool punch;
    value_inport bool os4;
    value_inport bool level_match;

    audio_outport out;
    audio_outport f32<4> display;
    audio_outport f32<4> display2;

{arrays}{"".join(state)}
    f32 dbgain(f32 v)
    {{
        return exp(v * 0.11512925464970229);
    }}
    f32 bound(f32 v, f32 lo, f32 hi)
    {{
        return fmax(lo, fmin(hi, v));
    }}
    // Saturation that is unity gain for small signals: tanh(v g) / g. The tanh comes from exp (Nitro folds tanh only
    // on constants), clamped so exp cannot overflow.
    f32 sat(f32 v, f32 g)
    {{
        f32 e = exp(2.0 * fmax(-10.0, fmin(10.0, v * g)));
        return (e - 1.0) / ((e + 1.0) * g);
    }}
    i32 wrap(i32 i)
    {{
        i32 r = i;
        if (r < 0)
        {{
            r = r + {RING};
        }}
        if (r >= {RING})
        {{
            r = r - {RING};
        }}
        return r;
    }}
    // Window minimum: a queue of (position, needed gain), gains rising from front to back. Push drops every entry
    // at or above the new one from the back.
    void dq_push(i32 pos, f32 v)
    {{
        i32 go = 1;
        while (go == 1)
        {{
            go = 0;
            if (dq_count > 0)
            {{
                i32 tl = wrap(dq_head + dq_count - 1);
                if (dq_val[tl] >= v)
                {{
                    dq_count = dq_count - 1;
                    go = 1;
                }}
            }}
        }}
        i32 nt = wrap(dq_head + dq_count);
        dq_pos[nt] = pos;
        dq_val[nt] = v;
        dq_count = dq_count + 1;
    }}
    void load_modes()
    {{
{table}    }}
    void clear_4x()
    {{
{"".join(hb.reset(p) for p in OS2)}    }}
    void clear_all()
    {{
{"".join(clear)}        i32 jc = 0;
        while (jc < {RING})
        {{
            lm_wet[jc] = 0.0;
            lm_dry[jc] = 0.0;
            lm_eb[jc] = 1.0;
            lm_gd[jc] = 1.0;
            dq_pos[jc] = 0;
            dq_val[jc] = 1.0;
            jc = jc + 1;
        }}
    }}
{settings()}
    reset
    {{
        runtime_magic = 0;
    }}

    process
    {{
{"".join(body)}    }}
}}
"""
    (HERE / "enhance.nitro").write_text(src)
    print(f"wrote enhance.nitro ({src.count(chr(10))} lines)")


if __name__ == "__main__":
    main()
