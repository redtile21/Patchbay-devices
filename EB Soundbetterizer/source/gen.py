"""Generate soundbetterizer.nitro. The DSP mirrors ref.py (tested offline by test_dsp.py); the voicings come from modes.py.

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
from modes import MODES, CEIL_DB, SAT_BASE, AMOUNT_FULL, DRIVE_FULL, LIM_DB, LIM_LA, LIM_REL, LIM_MAX  # noqa: E402

I = "        "
K = math.sqrt(2.0)
BANDS = ("lo", "mi", "hi")
KEYS = ("pre", "thr", "ratio", "knee", "makeup", "post", "sat", "width", "att", "rel")
OS_UP = ("os_lo", "os_mi", "os_hi", "os_dry")
OS_DOWN = ("os_wd", "os_dd")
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
{I}    {p}_c = exp(-1.0 / ({p}_att * 0.001 * sr));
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
    s += (f"{I}f32<> {b}_e = <sat(os_{b}_e[0], {b}_sg), sat(os_{b}_e[1], {b}_sg)> * {b}_g_post;\n"
          f"{I}f32<> {b}_o = <sat(os_{b}_o[0], {b}_sg), sat(os_{b}_o[1], {b}_sg)> * {b}_g_post;\n")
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
    for p in OS_UP + OS_DOWN:
        state.append(hb.decl(p, "f32<2>"))
    state.append("    f32 m_f1 = 170.0;\n    f32 m_f2 = 3500.0;\n    f32 m_lmh = 1.0;\n    f32 m_clip = 0.0;\n"
                 "    f32 p_in = 0.0;\n    f32 p_wet = 0.0;\n    f32 mg = 1.0;\n"
                 "    f32 in_env = 0.0;\n    f32 out_env = 0.0;\n    f32 in_hold = 0.0;\n    f32 out_hold = 0.0;\n"
                 "    f32 clip_hold = 0.0;\n    f32 lm_env = 1.0;\n    f32 lm_g = 1.0;\n    i32 lm_wp = 0;\n    i32 lm_magic = 0;\n"
                 f"    f32<2>[{LIM_MAX}] lm_wet;\n    f32<2>[{LIM_MAX}] lm_dry;\n    f32[{LIM_MAX}] lm_gt;\n    f32[{LIM_MAX}] lm_eb;\n")
    resets = []
    for n in SVFS:
        resets.append(f"        {n}_1 = 0.0;\n        {n}_2 = 0.0;\n")
    for p in BANDS + ("ms",):
        resets.append(f"        {p}_gr = 0.0;\n        {p}_hold = 0.0;\n")
    for p in OS_UP + OS_DOWN:
        resets.append(hb.reset(p))
    resets.append("        p_in = 0.0;\n        p_wet = 0.0;\n        mg = 1.0;\n        in_env = 0.0;\n        out_env = 0.0;\n"
                  "        in_hold = 0.0;\n        out_hold = 0.0;\n        clip_hold = 0.0;\n        lm_magic = 0;\n")

    ceil = 10 ** (CEIL_DB / 20.0)
    body = [f"""{I}f32 sr = EC.samplerate;
{I}f32<> x = in;
{I}// Amount: the mode's values at AMOUNT_FULL, extrapolated above it; Drive: 1 at half of DRIVE_FULL, 2 at DRIVE_FULL
{I}f32 a = bound(amount, 0.0, 100.0) * {f(1.0 / AMOUNT_FULL)};
{I}f32 dv = bound(drive, 0.0, 100.0) * {f(2.0 / DRIVE_FULL)};
{I}f32 m = bound(mix, 0.0, 100.0) * 0.01;
{I}i32 md = mode;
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
    body.append(f"""
{I}// ---- LMH mix with the dry, master compressor on both 2x samples, back to 1x ----
{I}f32<> we = (lo_e + mi_e + hi_e) * m_lmh + os_dry_e * (1.0 - m_lmh);
{I}f32<> wo = (lo_o + mi_o + hi_o) * m_lmh + os_dry_o * (1.0 - m_lmh);
""")
    body.append(scaled("ms"))
    body.append(f"{I}we = we * ms_g_pre;\n{I}wo = wo * ms_g_pre;\n")
    body.append(gain_computer("ms", "fmax(fmax(fabs(we[0]), fabs(we[1])), fmax(fabs(wo[0]), fabs(wo[1])))"))
    body.append(f"""{I}f32 ms_g = dbgain(ms_gr + a * ms_makeup);
{I}we = we * ms_g;
{I}wo = wo * ms_g;
""")
    body.append(hb.down("os_wd", "we", "wo", I, "f32<>"))
    body.append(hb.down("os_dd", "os_dry_e", "os_dry_o", I, "f32<>"))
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
{I}f32<> lw = os_wd * dbgain(a * m_clip * dv);
{I}// Match before the limiter (input loudness over about 0.4 s, within -24 .. +12 dB): matched, the peaks mostly stay
{I}// under the ceiling and the limiter leaves the transients alone; with Match off the limiter does the loudness
{I}f32 kp = 1.0 - exp(-1.0 / (0.4 * sr));
{I}f32 km = 1.0 - exp(-1.0 / (0.2 * sr));
{I}p_in = p_in + kp * (0.5 * (x[0] * x[0] + x[1] * x[1]) - p_in);
{I}p_wet = p_wet + kp * (0.5 * (lw[0] * lw[0] + lw[1] * lw[1]) - p_wet);
{I}f32 tgt = 1.0;
{I}if (match_on)
{I}{{
{I}    tgt = mg;
{I}    if (p_in > 0.000000001)
{I}    {{
{I}        tgt = bound(sqrt(p_in / fmax(p_wet, 0.000000000001)), {f(10 ** (-24 / 20))}, {f(10 ** (12 / 20))});
{I}    }}
{I}}}
{I}mg = mg + km * (tgt - mg);
{I}lw = lw * mg;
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
{I}f32 mg_n = bound((8.685889638 * log(fmax(0.000001, mg)) + 24.0) / 36.0, 0.0, 1.0);
{I}display = <glo_p, gmi_p, ghi_p, ou_p>;
{I}display2 = <(cast(md, f32) + bound(amount, 0.0, 100.0) * 0.0099) / 4.0, in_p, mg_n, clip_hold>;
""")

    src = f"""// Generated by gen.py from modes.py: edit those, not this file.
component eb_soundbetterizer
{{
    audio_inport in;
    audio_inport f32 amount = 30.0;
    audio_inport f32 drive = 40.0;
    audio_inport f32 mix = 100.0;
    audio_inport f32 output = 0.0;
    value_inport i32 mode;
    value_inport bool match_on;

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
    (HERE / "soundbetterizer.nitro").write_text(src)
    print(f"wrote soundbetterizer.nitro ({src.count(chr(10))} lines)")


if __name__ == "__main__":
    main()
