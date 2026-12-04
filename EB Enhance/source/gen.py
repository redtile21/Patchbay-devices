"""Generate enhance.nitro. The DSP mirrors ref.py (tested offline by test_dsp.py); the voicings come from modes.py.

Chain: 3-band Linkwitz-Riley crossover -> per band: pre gain, compressor (the curve), width, 2x oversampled saturation,
post gain -> sum at 2x -> LMH mix with the dry -> master compressor -> soft clipper -> back to 1x -> soft ceiling
-> Match (auto gain) -> Mix with the (equally delayed) dry -> Output.
"""
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import halfband as hb  # noqa: E402
from modes import MODES, CEIL_DB, SAT_BASE, AMOUNT_FULL, DRIVE_MAX, LIM_DB, LIM_LA, LIM_REL, LIM_MAX, PUNCH_ATT, PUNCH_LIM  # noqa: E402

I = "        "
K = math.sqrt(2.0)
BANDS = ("lo", "mi", "hi")
KEYS = ("pre", "thr", "ratio", "knee", "makeup", "post", "sat", "width", "att", "rel")
OS_UP = ("os_lo", "os_mi", "os_hi", "os_dry")
OS_DOWN = ("os_wd", "os_dd")
OS4 = ("q_lo", "q_mi", "q_hi", "q_dry", "r_lo", "r_mi", "r_hi", "r_dry")   # 4x: second up (q) and down (r) stages
SVFS = ("x1a", "x1b", "x1c", "x2a", "x2b", "x2c", "xap")


def f(v):
    return f"{float(v)!r}"


def svf(n, x, c):
    """TPT state-variable filter step on stereo x with coefficient set c; defines {n}_b (band) and {n}_l (low)."""
    return (f"{I}f32<> {n}_v3 = {x} - {n}_2;\n"
            f"{I}f32<> {n}_b = {c}1 * {n}_1 + {c}2 * {n}_v3;\n"
            f"{I}f32<> {n}_l = {n}_2 + {c}2 * {n}_1 + {c}3 * {n}_v3;\n"
            f"{I}{n}_1 = 2.0 * {n}_b - {n}_1;\n"
            f"{I}{n}_2 = 2.0 * {n}_l - {n}_2;\n")


def hp(n, x):
    return f"({x} - {f(K)} * {n}_b - {n}_l)"


def mode_table():
    out = []
    for mi, m in enumerate(MODES):
        out.append(f"{I}if (md == {mi})\n{I}{{\n{I}    // {m['name']}\n")
        for k in ("f1", "f2", "lmh", "clip"):
            out.append(f"{I}    m_{k} = {f(m[k])};\n")
        for p, b in zip(BANDS + ("ms",), m["bands"] + [m["master"]]):
            out.append("".join(f"{I}    {p}_{k} = {f(b[k])};\n" for k in KEYS))
        out.append(f"{I}}}\n")
    return "".join(out)


def scaled(p):
    """The setting at Amount a and Drive dv, as ref.scaled computes it."""
    return f"""{I}f32 {p}_g_pre = dbgain(a * {p}_pre);
{I}f32 {p}_r = 1.0 + a * ({p}_ratio - 1.0);
{I}f32 {p}_g_post = dbgain(a * {p}_post);
{I}f32 {p}_sg = {f(SAT_BASE)} * dbgain(a * {p}_sat * dv);
{I}f32 {p}_wd = fmax(0.0, 1.0 + a * ({p}_width - 1.0));
"""


def gain_computer(p, lvl):
    """Soft-knee gain computer on level {lvl} with ballistics; updates {p}_gr (dB, <= 0)."""
    return f"""{I}f32 {p}_over = 8.685889638 * log(fmax(0.000001, {lvl})) - {p}_thr;
{I}f32 {p}_kn = fmax({p}_knee, 0.01);
{I}f32 {p}_tgt = 0.0;
{I}if (2.0 * {p}_over > {p}_kn)
{I}{{
{I}    {p}_tgt = (1.0 / {p}_r - 1.0) * {p}_over;
{I}}}
{I}else
{I}{{
{I}    if (2.0 * {p}_over > -{p}_kn)
{I}    {{
{I}        f32 {p}_k2 = {p}_over + {p}_kn * 0.5;
{I}        {p}_tgt = (1.0 / {p}_r - 1.0) * {p}_k2 * {p}_k2 / (2.0 * {p}_kn);
{I}    }}
{I}}}
{I}f32 {p}_c = exp(-1.0 / ({p}_rel * 0.001 * sr));
{I}if ({p}_tgt < {p}_gr)
{I}{{
{I}    {p}_c = exp(-1.0 / (fmax({p}_att, {p}_pa) * 0.001 * sr));
{I}}}
{I}{p}_gr = {p}_c * {p}_gr + (1.0 - {p}_c) * {p}_tgt;
"""


def band(b):
    s = f"\n{I}// ---- {b} band: pre gain, curve, width, 2x saturation, post gain ----\n" + scaled(b)
    s += f"{I}f32<> {b}_w = {b} * {b}_g_pre;\n"
    s += gain_computer(b, f"fmax(fabs({b}_w[0]), fabs({b}_w[1]))")
    s += (f"{I}{b}_w = {b}_w * dbgain({b}_gr + a * {b}_makeup);\n"
          f"{I}f32 {b}_m = 0.5 * ({b}_w[0] + {b}_w[1]);\n"
          f"{I}f32 {b}_s = 0.5 * ({b}_w[0] - {b}_w[1]) * {b}_wd;\n"
          f"{I}{b}_w = <{b}_m + {b}_s, {b}_m - {b}_s>;\n")
    s += hb.up(f"os_{b}", f"{b}_w", I, "f32<>")
    sat = lambda v: f"<sat({v}[0], {b}_sg), sat({v}[1], {b}_sg)>"
    J = I + "    "
    s += f"{I}f32<> {b}_e = 0.0;\n{I}f32<> {b}_o = 0.0;\n{I}if (os4)\n{I}{{\n"
    for half, src in (("a", f"os_{b}_e"), ("b", f"os_{b}_o")):
        s += hb.up(f"q_{b}", src, J, "f32<>", f"q_{b}{half}")
        s += hb.down(f"r_{b}", sat(f"q_{b}{half}_e"), sat(f"q_{b}{half}_o"), J, "f32<>", f"r_{b}{half}")
    s += (f"{J}{b}_e = r_{b}a * {b}_g_post;\n{J}{b}_o = r_{b}b * {b}_g_post;\n{I}}}\n{I}else\n{I}{{\n"
          f"{J}{b}_e = {sat(f'os_{b}_e')} * {b}_g_post;\n{J}{b}_o = {sat(f'os_{b}_o')} * {b}_g_post;\n{I}}}\n")
    return s


def packed(name, value_db, lo, hi, hold, decay):
    """Bar (now) and hold line in one lane: (now * 256 + hold) / 65536, each 0..240 over lo..hi dB."""
    return f"""{I}f32 {name}_n = bound(({value_db} - {f(lo)}) / {f(hi - lo)}, 0.0, 1.0);
{I}{hold} = fmax({name}_n, {hold} - {f(decay)} / sr);
{I}f32 {name}_p = (floor({name}_n * 240.0 + 0.5) * 256.0 + floor(bound({hold}, 0.0, 1.0) * 240.0 + 0.5)) / 65536.0;
"""


def main():
    state = []
    for n in SVFS:
        state.append(f"    f32<2> {n}_1 = 0.0;\n    f32<2> {n}_2 = 0.0;\n")
    for p in BANDS + ("ms",):
        state.append(f"    f32 {p}_gr = 0.0;\n    f32 {p}_hold = 0.0;\n")
        state.append("".join(f"    f32 {p}_{k} = 0.0;\n" for k in KEYS))
    for p in OS_UP + OS_DOWN + OS4:
        state.append(hb.decl(p, "f32<2>"))
    state.append("    f32 m_f1 = 170.0;\n    f32 m_f2 = 3500.0;\n    f32 m_lmh = 1.0;\n    f32 m_clip = 0.0;\n"
                 ""
                 "    f32 in_env = 0.0;\n    f32 out_env = 0.0;\n    f32 in_hold = 0.0;\n    f32 out_hold = 0.0;\n"
                 "    f32 clip_hold = 0.0;\n    f32 lm_env = 1.0;\n    f32 lm_g = 1.0;\n    i32 lm_wp = 0;\n    i32 lm_magic = 0;\n"
                 f"    f32<2>[{LIM_MAX}] lm_wet;\n    f32<2>[{LIM_MAX}] lm_dry;\n    f32[{LIM_MAX}] lm_gt;\n    f32[{LIM_MAX}] lm_eb;\n")
    resets = []
    for n in SVFS:
        resets.append(f"        {n}_1 = 0.0;\n        {n}_2 = 0.0;\n")
    for p in BANDS + ("ms",):
        resets.append(f"        {p}_gr = 0.0;\n        {p}_hold = 0.0;\n")
    for p in OS_UP + OS_DOWN + OS4:
        resets.append(hb.reset(p))
    resets.append("        in_env = 0.0;\n        out_env = 0.0;\n"
                  "        in_hold = 0.0;\n        out_hold = 0.0;\n        clip_hold = 0.0;\n        lm_magic = 0;\n")

    ceil = 10 ** (CEIL_DB / 20.0)
    body = [f"""{I}f32 sr = EC.samplerate;
{I}f32<> x = in;
{I}// One knob: the mode's values at AMOUNT_FULL (extrapolated above it); the drive doubles along with it, up to DRIVE_MAX
{I}f32 a = bound(amount, 0.0, 100.0) * {f(1.0 / AMOUNT_FULL)};
{I}f32 dv = fmin({f(DRIVE_MAX)}, 2.0 * a);
{I}f32 m = bound(mix, 0.0, 100.0) * 0.01;
{I}i32 md = mode;
{I}// Punch: slower compressor attacks and less limiter push, so drum hits get through
{I}f32 lo_pa = 0.0;
{I}f32 mi_pa = 0.0;
{I}f32 hi_pa = 0.0;
{I}f32 ms_pa = 0.0;
{I}f32 pl = 1.0;
{I}if (punch)
{I}{{
{I}    lo_pa = {f(PUNCH_ATT[0])};
{I}    mi_pa = {f(PUNCH_ATT[1])};
{I}    hi_pa = {f(PUNCH_ATT[2])};
{I}    ms_pa = {f(PUNCH_ATT[3])};
{I}    pl = {f(PUNCH_LIM)};
{I}}}
""", mode_table()]
    # Crossover coefficients: g = tan(pi f / sr) (Nitro has no runtime tan), Q = 1/sqrt(2).
    for c, fr in (("c1", "m_f1"), ("c2", "m_f2")):
        body.append(f"""{I}f32 {c}_w = {f(math.pi)} * {fr} / sr;
{I}f32 {c}_g = sin({c}_w) / cos({c}_w);
{I}f32 {c}1 = 1.0 / (1.0 + {c}_g * ({c}_g + {f(K)}));
{I}f32 {c}2 = {c}_g * {c}1;
{I}f32 {c}3 = {c}_g * {c}2;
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
    body.append(hb.up("os_dry", "dry", I, "f32<>"))
    # 4x: the dry (mixed in at 2x by LMH, and the Mix dry) goes through the same second up/down pair, staying in phase
    body.append(f"{I}f32<> dq_e = os_dry_e;\n{I}f32<> dq_o = os_dry_o;\n{I}if (os4)\n{I}{{\n")
    for half, src in (("a", "os_dry_e"), ("b", "os_dry_o")):
        body.append(hb.up("q_dry", src, I + "    ", "f32<>", f"q_dry{half}"))
        body.append(hb.down("r_dry", f"q_dry{half}_e", f"q_dry{half}_o", I + "    ", "f32<>", f"r_dry{half}"))
    body.append(f"{I}    dq_e = r_drya;\n{I}    dq_o = r_dryb;\n{I}}}\n")
    body.append(f"""
{I}// ---- LMH mix with the dry, master compressor on both 2x samples, back to 1x ----
{I}f32<> we = (lo_e + mi_e + hi_e) * m_lmh + dq_e * (1.0 - m_lmh);
{I}f32<> wo = (lo_o + mi_o + hi_o) * m_lmh + dq_o * (1.0 - m_lmh);
""")
    body.append(scaled("ms"))
    body.append(f"{I}we = we * ms_g_pre;\n{I}wo = wo * ms_g_pre;\n")
    body.append(gain_computer("ms", "fmax(fmax(fabs(we[0]), fabs(we[1])), fmax(fabs(wo[0]), fabs(wo[1])))"))
    body.append(f"""{I}f32 ms_g = dbgain(ms_gr + a * ms_makeup);
{I}we = we * ms_g;
{I}wo = wo * ms_g;
""")
    body.append(hb.down("os_wd", "we", "wo", I, "f32<>"))
    body.append(hb.down("os_dd", "dq_e", "dq_o", I, "f32<>"))
    body.append(f"""
{I}// ---- lookahead limiter: min-hold of the needed gain over n samples, instant attack and a release on that,
{I}// then a box average over n: the gain reaches each peak's target exactly when that sample leaves the delay ----
{I}if (lm_magic != 731)
{I}{{
{I}    lm_magic = 731;
{I}    lm_wp = 0;
{I}    lm_env = 1.0;
{I}    lm_g = 1.0;
{I}    i32 j = 0;
{I}    while (j < {LIM_MAX})
{I}    {{
{I}        lm_wet[j] = 0.0;
{I}        lm_dry[j] = 0.0;
{I}        lm_gt[j] = 1.0;
{I}        lm_eb[j] = 1.0;
{I}        j = j + 1;
{I}    }}
{I}}}
{I}i32 ln = cast(bound(floor({f(LIM_LA * 0.001)} * sr + 0.5), 1.0, {f(LIM_MAX)}), i32);
{I}f32<> lw = os_wd * dbgain(a * m_clip * dv * pl);
{I}f32 lpk = fmax(0.000000001, fmax(fabs(lw[0]), fabs(lw[1])));
{I}lm_gt[lm_wp] = fmin(1.0, {f(10 ** ((CEIL_DB + LIM_DB) / 20))} / lpk);
{I}lm_wet[lm_wp] = lw;
{I}lm_dry[lm_wp] = os_dd;
{I}f32 gmin = 1.0;
{I}i32 k = 0;
{I}while (k < ln)
{I}{{
{I}    i32 idx = lm_wp - k;
{I}    if (idx < 0)
{I}    {{
{I}        idx = idx + {LIM_MAX};
{I}    }}
{I}    gmin = fmin(gmin, lm_gt[idx]);
{I}    k = k + 1;
{I}}}
{I}f32 lrel = exp(-1.0 / ({f(LIM_REL * 0.001)} * sr));
{I}lm_env = lrel * lm_env + (1.0 - lrel) * gmin;
{I}lm_env = fmin(lm_env, gmin);
{I}lm_eb[lm_wp] = lm_env;
{I}f32 gsum = 0.0;
{I}k = 0;
{I}while (k < ln)
{I}{{
{I}    i32 idx2 = lm_wp - k;
{I}    if (idx2 < 0)
{I}    {{
{I}        idx2 = idx2 + {LIM_MAX};
{I}    }}
{I}    gsum = gsum + lm_eb[idx2];
{I}    k = k + 1;
{I}}}
{I}lm_g = gsum / cast(ln, f32);
{I}i32 rp = lm_wp - ln + 1;
{I}if (rp < 0)
{I}{{
{I}    rp = rp + {LIM_MAX};
{I}}}
{I}f32<> wd = lm_wet[rp] * lm_g;
{I}f32<> wet = <bound(wd[0], {f(-ceil)}, {f(ceil)}), bound(wd[1], {f(-ceil)}, {f(ceil)})>;
{I}f32<> dryd = lm_dry[rp];
{I}lm_wp = lm_wp + 1;
{I}if (lm_wp >= {LIM_MAX})
{I}{{
{I}    lm_wp = 0;
{I}}}
""")
    body.append(f"""
{I}f32<> y = (dryd * (1.0 - m) + wet * m) * dbgain(bound(output, -24.0, 12.0));
{I}out = y;

{I}// ---- display ----
{I}f32 ke = exp(-1.0 / (0.3 * sr));
{I}in_env = fmax(fmax(fabs(x[0]), fabs(x[1])), in_env * ke);
{I}out_env = fmax(fmax(fabs(y[0]), fabs(y[1])), out_env * ke);
""")
    body.append(packed("in", "8.685889638 * log(fmax(0.000001, in_env))", -60.0, 6.0, "in_hold", 0.2))
    body.append(packed("ou", "8.685889638 * log(fmax(0.000001, out_env))", -60.0, 6.0, "out_hold", 0.2))
    for b in BANDS:
        body.append(packed(f"g{b}", f"-{b}_gr", 0.0, 12.0, f"{b}_hold", 0.5))
    body.append(f"""{I}// MSTR bar: the master compressor's and the limiter's reduction together
{I}f32 cl_db = -ms_gr - 8.685889638 * log(fmax(0.000001, lm_g));
{I}f32 cl_n = bound(cl_db / 12.0, 0.0, 1.0);
{I}clip_hold = fmax(cl_n, clip_hold - 1.0 / sr);
{I}display = <glo_p, gmi_p, ghi_p, ou_p>;
{I}display2 = <(cast(md, f32) + bound(amount, 0.0, 100.0) * 0.0099) / 4.0, in_p, 0.0, clip_hold>;
""")

    src = f"""// Generated by gen.py from modes.py: edit those, not this file.
component eb_enhance
{{
    audio_inport in;
    audio_inport f32 amount = 30.0;
    audio_inport f32 mix = 100.0;
    audio_inport f32 output = 0.0;
    value_inport i32 mode;
    value_inport bool punch;
    value_inport bool os4;

    audio_outport out;
    audio_outport f32<4> display;
    audio_outport f32<4> display2;

{"".join(state)}
    f32 dbgain(f32 v)
    {{
        return exp(v * 0.11512925464970229);
    }}
    f32 bound(f32 v, f32 lo, f32 hi)
    {{
        return fmax(lo, fmin(hi, v));
    }}
    // Exact tanh from exp (Nitro folds tanh only on constants); clamped so exp cannot overflow.
    f32 th(f32 v)
    {{
        f32 e = exp(2.0 * fmax(-10.0, fmin(10.0, v)));
        return (e - 1.0) / (e + 1.0);
    }}
    // Saturation that is unity gain for small signals: tanh(v g) / g.
    f32 sat(f32 v, f32 g)
    {{
        return th(v * g) / g;
    }}
    // Soft clip: linear below k, then a tanh curve that approaches lim.
    f32 sclip(f32 v, f32 k, f32 lim)
    {{
        f32 mv = fabs(v);
        if (mv <= k)
        {{
            return v;
        }}
        return copysign(k + (lim - k) * th((mv - k) / (lim - k)), v);
    }}

    reset
    {{
{"".join(resets)}    }}

    process
    {{
{"".join(body)}    }}
}}
"""
    (HERE / "enhance.nitro").write_text(src)
    print(f"wrote enhance.nitro ({src.count(chr(10))} lines)")


if __name__ == "__main__":
    main()
