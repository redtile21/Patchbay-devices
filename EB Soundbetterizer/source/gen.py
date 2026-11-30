"""Generate soundbetterizer.nitro. The DSP mirrors ref.py (tested offline by test_dsp.py); the voicings come from modes.py.

Chain: 3-band Linkwitz-Riley crossover -> per band: compressor, (high band: width), 2x oversampled saturation
-> sum at 2x -> soft clipper -> back to 1x -> soft ceiling -> Match (auto gain) -> Mix with the (equally delayed) dry -> Output.
"""
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import halfband as hb  # noqa: E402
from modes import MODES, F1, F2, CEIL_DB, SAT_BASE  # noqa: E402

I = "        "
K = math.sqrt(2.0)
BANDS = ("lo", "mi", "hi")
OS_UP = ("os_lo", "os_mi", "os_hi", "os_dry")
OS_DOWN = ("os_wd", "os_dd")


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
        out.append(f"{I}if (md == {mi})\n{I}{{\n")
        out.append(f"{I}    // {m['name']}\n")
        for b, (depth, ratio, att, rel, sat, eq) in zip(BANDS, m["bands"]):
            out.append(f"{I}    {b}_depth = {f(depth)};\n{I}    {b}_ratio = {f(ratio)};\n{I}    {b}_att = {f(att)};\n"
                       f"{I}    {b}_rel = {f(rel)};\n{I}    {b}_sat = {f(sat)};\n{I}    {b}_eq = {f(eq)};\n")
        out.append(f"{I}    m_width = {f(m['width'])};\n{I}    m_clip = {f(m['clip'])};\n{I}}}\n")
    return "".join(out)


def band(b):
    """Compressor on band {b}; then the high band's width; then upsample and saturate."""
    s = f"""
{I}// ---- {b} band ----
{I}f32 {b}_r = 1.0 + a * ({b}_ratio - 1.0);
{I}f32 {b}_thr = -a * {b}_depth;
{I}f32 {b}_mk = a * {b}_depth * (1.0 - 1.0 / {b}_r) * 0.5 + a * {b}_eq;
{I}f32 {b}_lvl = fmax(fabs({b}[0]), fabs({b}[1]));
{I}f32 {b}_over = 8.685889638 * log(fmax(0.000001, {b}_lvl)) - {b}_thr;
{I}f32 {b}_tgt = 0.0;
{I}if (2.0 * {b}_over > 6.0)
{I}{{
{I}    {b}_tgt = (1.0 / {b}_r - 1.0) * {b}_over;
{I}}}
{I}else
{I}{{
{I}    if (2.0 * {b}_over > -6.0)
{I}    {{
{I}        f32 {b}_k2 = {b}_over + 3.0;
{I}        {b}_tgt = (1.0 / {b}_r - 1.0) * {b}_k2 * {b}_k2 / 12.0;
{I}    }}
{I}}}
{I}f32 {b}_c = exp(-1.0 / ({b}_rel * 0.001 * sr));
{I}if ({b}_tgt < {b}_gr)
{I}{{
{I}    {b}_c = exp(-1.0 / ({b}_att * 0.001 * sr));
{I}}}
{I}{b}_gr = {b}_c * {b}_gr + (1.0 - {b}_c) * {b}_tgt;
{I}f32<> {b}_w = {b} * dbgain({b}_gr + {b}_mk);
"""
    if b == "hi":
        s += (f"{I}f32 hi_m = 0.5 * (hi_w[0] + hi_w[1]);\n"
              f"{I}f32 hi_s = 0.5 * (hi_w[0] - hi_w[1]) * (1.0 + a * m_width);\n"
              f"{I}hi_w = <hi_m + hi_s, hi_m - hi_s>;\n")
    s += hb.up(f"os_{b}", f"{b}_w", I, "f32<>")
    s += (f"{I}f32 {b}_sg = {f(SAT_BASE)} * dbgain(a * {b}_sat * dv);\n"
          f"{I}f32<> {b}_e = <sat(os_{b}_e[0], {b}_sg), sat(os_{b}_e[1], {b}_sg)>;\n"
          f"{I}f32<> {b}_o = <sat(os_{b}_o[0], {b}_sg), sat(os_{b}_o[1], {b}_sg)>;\n")
    return s


def packed(name, value_db, lo, hi, hold, decay):
    """Bar (now) and hold line in one lane: (now * 256 + hold) / 65536, each 0..240 over lo..hi dB."""
    return f"""{I}f32 {name}_n = bound(({value_db} - {f(lo)}) / {f(hi - lo)}, 0.0, 1.0);
{I}{hold} = fmax({name}_n, {hold} - {f(decay)} / sr);
{I}f32 {name}_p = (floor({name}_n * 240.0 + 0.5) * 256.0 + floor(bound({hold}, 0.0, 1.0) * 240.0 + 0.5)) / 65536.0;
"""


def main():
    state = []
    for n in ("x1a", "x1b", "x1c", "x2a", "x2b", "x2c", "xap"):
        state.append(f"    f32<2> {n}_1 = 0.0;\n    f32<2> {n}_2 = 0.0;\n")
    for b in BANDS:
        state.append(f"    f32 {b}_gr = 0.0;\n    f32 {b}_hold = 0.0;\n")
        state.append(f"    f32 {b}_depth = 0.0;\n    f32 {b}_ratio = 1.0;\n    f32 {b}_att = 10.0;\n"
                     f"    f32 {b}_rel = 100.0;\n    f32 {b}_sat = 0.0;\n    f32 {b}_eq = 0.0;\n")
    for p in OS_UP + OS_DOWN:
        state.append(hb.decl(p, "f32<2>"))
    state.append("    f32 m_width = 0.0;\n    f32 m_clip = 0.0;\n    f32 p_in = 0.0;\n    f32 p_wet = 0.0;\n    f32 mg = 1.0;\n"
                 "    f32 in_env = 0.0;\n    f32 out_env = 0.0;\n    f32 in_hold = 0.0;\n    f32 out_hold = 0.0;\n"
                 "    f32 clip_hold = 0.0;\n")
    resets = []
    for n in ("x1a", "x1b", "x1c", "x2a", "x2b", "x2c", "xap"):
        resets.append(f"        {n}_1 = 0.0;\n        {n}_2 = 0.0;\n")
    for b in BANDS:
        resets.append(f"        {b}_gr = 0.0;\n        {b}_hold = 0.0;\n")
    for p in OS_UP + OS_DOWN:
        resets.append(hb.reset(p))
    resets.append("        p_in = 0.0;\n        p_wet = 0.0;\n        mg = 1.0;\n        in_env = 0.0;\n        out_env = 0.0;\n"
                  "        in_hold = 0.0;\n        out_hold = 0.0;\n        clip_hold = 0.0;\n")

    ceil = 10 ** (CEIL_DB / 20.0)
    body = []
    body.append(f"""{I}f32 sr = EC.samplerate;
{I}f32<> x = in;
{I}f32 a = bound(amount, 0.0, 100.0) * 0.01;
{I}f32 dv = bound(drive, 0.0, 200.0) * 0.01;
{I}f32 m = bound(mix, 0.0, 100.0) * 0.01;
{I}i32 md = mode;
""")
    body.append(mode_table())
    # Crossover coefficients: g = tan(pi f / sr) (Nitro has no runtime tan), Q = 1/sqrt(2).
    for c, fr in (("c1", F1), ("c2", F2)):
        body.append(f"""{I}f32 {c}_w = {f(math.pi * fr)} / sr;
{I}f32 {c}_g = sin({c}_w) / cos({c}_w);
{I}f32 {c}1 = 1.0 / (1.0 + {c}_g * ({c}_g + {f(K)}));
{I}f32 {c}2 = {c}_g * {c}1;
{I}f32 {c}3 = {c}_g * {c}2;
""")
    body.append(f"{I}// ---- crossover: Linkwitz-Riley 4th order at {F1:g} Hz and {F2:g} Hz; the bands add up to an allpass ----\n")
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
    body.append(f"""
{I}// ---- sum at 2x, soft clipper, back to 1x ----
{I}f32 cg = dbgain(a * m_clip * dv);
{I}f32<> we = (lo_e + mi_e + hi_e) * cg;
{I}f32<> wo = (lo_o + mi_o + hi_o) * cg;
{I}f32 pre_pk = fmax(fmax(fabs(we[0]), fabs(we[1])), fmax(fabs(wo[0]), fabs(wo[1])));
{I}we = <sclip(we[0], {f(0.6 * ceil)}, {f(ceil)}), sclip(we[1], {f(0.6 * ceil)}, {f(ceil)})>;
{I}wo = <sclip(wo[0], {f(0.6 * ceil)}, {f(ceil)}), sclip(wo[1], {f(0.6 * ceil)}, {f(ceil)})>;
{I}f32 post_pk = fmax(fmax(fabs(we[0]), fabs(we[1])), fmax(fabs(wo[0]), fabs(wo[1])));
""")
    body.append(hb.down("os_wd", "we", "wo", I, "f32<>"))
    body.append(f"{I}// the half-band filter overshoots clipped peaks: a last soft ceiling at the base rate\n"
                f"{I}f32<> wet = <sclip(os_wd[0], {f(0.85 * ceil)}, {f(ceil)}), sclip(os_wd[1], {f(0.85 * ceil)}, {f(ceil)})>;\n")
    body.append(hb.up("os_dry", "dry", I, "f32<>"))
    body.append(hb.down("os_dd", "os_dry_e", "os_dry_o", I, "f32<>"))
    body.append(f"""
{I}// ---- Match: follow the input's loudness (power over about 0.4 s), within -24 .. +12 dB ----
{I}f32 kp = 1.0 - exp(-1.0 / (0.4 * sr));
{I}f32 km = 1.0 - exp(-1.0 / (0.2 * sr));
{I}p_in = p_in + kp * (0.5 * (x[0] * x[0] + x[1] * x[1]) - p_in);
{I}p_wet = p_wet + kp * (0.5 * (wet[0] * wet[0] + wet[1] * wet[1]) - p_wet);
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
{I}f32<> y = (os_dd * (1.0 - m) + wet * (mg * m)) * dbgain(bound(output, -24.0, 12.0));
{I}out = y;

{I}// ---- display ----
{I}f32 ke = exp(-1.0 / (0.3 * sr));
{I}in_env = fmax(fmax(fabs(x[0]), fabs(x[1])), in_env * ke);
{I}out_env = fmax(fmax(fabs(y[0]), fabs(y[1])), out_env * ke);
""")
    body.append(packed("in", "8.685889638 * log(fmax(0.000001, in_env))", -60.0, 6.0, "in_hold", 0.2))
    body.append(packed("ou", "8.685889638 * log(fmax(0.000001, out_env))", -60.0, 6.0, "out_hold", 0.2))
    for b in BANDS:
        body.append(packed(f"g{b}", f"-{b}_gr", 0.0, 24.0, f"{b}_hold", 0.5))
    body.append(f"""{I}f32 cl_n = bound(8.685889638 * log(fmax(1.0, pre_pk / fmax(post_pk, 0.000001))) / 12.0, 0.0, 1.0);
{I}clip_hold = fmax(cl_n, clip_hold - 1.0 / sr);
{I}f32 mg_n = bound((8.685889638 * log(fmax(0.000001, mg)) + 24.0) / 36.0, 0.0, 1.0);
{I}display = <glo_p, gmi_p, ghi_p, ou_p>;
{I}display2 = <(cast(md, f32) + a * 0.99) / 4.0, in_p, mg_n, clip_hold>;
""")

    src = f"""// Generated by gen.py from modes.py: edit those, not this file.
component eb_soundbetterizer
{{
    audio_inport in;
    audio_inport f32 amount = 50.0;
    audio_inport f32 drive = 100.0;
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
