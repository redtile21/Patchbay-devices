"""Writes tableshaper.nitro and mix.nitro (as EB Enhance's gen.py: the half-band code comes from halfband.py, so the
Nitro and ref.py use the same filters). Run by build.sh; edit this file, not the generated .nitro files.

Milestone 2 (DESIGN.md): everything in ref.process. Quality runs one of three paths (2x, 4x, 8x), each padded to about
LATENCY samples (ref.EQ, ref.PAD); switching Quality runs the old and the new path side by side for XF samples and crossfades
(the new path starts from cleared filters). mix.nitro does the same with the dry signal, so the two stay in phase.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "common"))
import halfband as hb  # noqa: E402

I = "        "
LATENCY = 8      # ref.LATENCY
PAD = (0, 0, 0)  # ref.PAD
EQ = (  # ref.EQ (test_dsp.py latency checks they match)
      (-0.016722547366741752, 0.0699413937267127, -0.2412010759335363, 1.3759644591471307, -0.2412010759335363, 0.0699413937267127, -0.016722547366741752),
      (0.006251251568641808, -0.039815263962289564, 1.0671280247872956, -0.039815263962289564, 0.006251251568641808),
      (-0.007598369978663458, 1.015196739957327, -0.007598369978663458))
DRY_WARM = 512   # samples the dry path runs before Mix leaves 100 % (EB Saturation)
DRY_HOLD = 2.0   # s at Mix 100 % before it rests
XF = 512         # Quality crossfade, samples
STAGES = (1, 2, 3)


def coefs_of(stage):
    """Stage 0 (base rate <-> 2x) uses the steep half-band (halfband.COEFS_FIRST, ref.up/down)."""
    return hb.COEFS_FIRST if stage == 0 else hb.COEFS


def stage_of(prefix):
    """The stage of a half-band state prefix ({tag}{k}u{i}{ch} or {tag}{k}d{i}{ch})."""
    return int(prefix[-2])


def path(tag, q, ch, src, shaped, ind):
    """One channel through Quality q's half-band cascade: up, shaped, down. shaped(samples, prefix, ind) takes the
    oversampled samples in time order and returns (code, their results, its state variables).
    Returns (code, name of the base-rate result, state prefixes, shaped's state variables)."""
    code, prefixes, samples = "", [], [src]
    for i in range(STAGES[q]):
        new = []
        for j, v in enumerate(samples):
            t = f"{tag}u{i}{ch}_{j}"
            code += hb.up(f"{tag}u{i}{ch}", v, ind, "f32", t, coefs_of(i))
            new += [f"{t}_e", f"{t}_o"]
        prefixes.append(f"{tag}u{i}{ch}")
        samples = new
    scode, samples, sstate = shaped(samples, f"{tag}a{ch}", ind)
    code += scode
    for i in reversed(range(STAGES[q])):
        new = []
        for j in range(0, len(samples), 2):
            t = f"{tag}d{i}{ch}_{j // 2}"
            code += hb.down(f"{tag}d{i}{ch}", samples[j], samples[j + 1], ind, "f32", t, coefs_of(i))
            new.append(t)
        prefixes.append(f"{tag}d{i}{ch}")
        samples = new
    return code, samples[0], prefixes, sstate


# What ad2n keeps from one curve sample to the next, per path and channel: the second integral at the last two inputs in
# each of the two steps (not blended: the weight moves with Position), and whether it is there
KEPT = (("ga1", "f64"), ("gb1", "f64"), ("ga2", "f64"), ("gb2", "f64"), ("h1", "i32"), ("h2", "i32"))


def adaa_seq(args, old, share):
    """The shaper: Drive and Bias, then ADAA2 of the curve (ad2) over this input and the two before it; while the
    channel's curve is crossfading (share > 0), blended with ADAA2 of the old curve (`old`: its buffers and weight)."""
    a, b, wgt, none = (v.strip() for v in args.split(","))

    def f(samples, pfx, ind):
        code, outs = "", []
        hist = [f"{pfx}p2", f"{pfx}p1"]           # the inputs before this block, oldest first
        # the second integrals at those two inputs, if this block's steps are still the ones they were read from
        code += "".join(f"{ind}w{v} = {pfx}{v};\n" for v, _ in KEPT)
        code += (f"{ind}if ({pfx}ka != {a} || {pfx}kb != {b} || {pfx}kn != {none})\n{ind}{{\n{ind}    wh1 = 0;\n{ind}    wh2 = 0;\n"
                 f"{ind}    {pfx}ka = {a};\n{ind}    {pfx}kb = {b};\n{ind}    {pfx}kn = {none};\n{ind}}}\n")
        for i, v in enumerate(samples):
            u = f"{pfx}u{i}"
            code += f"{ind}f32 {u} = {v} * gain + bs;\n"
            code += f"{ind}f32 {pfx}y{i} = ad2n({u}, {hist[-1]}, {hist[-2]}, {args});\n"
            code += (f"{ind}if ({share} > 0.0)\n{ind}{{\n{ind}    {pfx}y{i} = {pfx}y{i} + {share} * "
                     f"(ad2({u}, {hist[-1]}, {hist[-2]}, {old}) - {pfx}y{i});\n{ind}}}\n")
            hist.append(u)
            outs.append(f"{pfx}y{i}")
        code += f"{ind}{pfx}p2 = {hist[-2]};\n{ind}{pfx}p1 = {hist[-1]};\n"
        code += "".join(f"{ind}{pfx}{v} = w{v};\n" for v, _ in KEPT)
        return code, outs, [f"{pfx}p1", f"{pfx}p2"] + [(f"{pfx}{v}", t) for v, t in KEPT] + [(f"{pfx}{v}", "i32") for v in ("ka", "kb", "kn")]
    return f


def average_seq(samples, pfx, ind):
    """The dry path: ADAA2 on a straight line, the 3-point mean (ref.average3)."""
    code, outs = "", []
    hist = [f"{pfx}p2", f"{pfx}p1"]
    for i, v in enumerate(samples):
        code += f"{ind}f32 {pfx}y{i} = ({v} + {hist[-1]} + {hist[-2]}) / 3.0;\n"
        hist.append(v)
        outs.append(f"{pfx}y{i}")
    code += f"{ind}{pfx}p2 = {hist[-2]};\n{ind}{pfx}p1 = {hist[-1]};\n"
    return code, outs, [f"{pfx}p1", f"{pfx}p2"]


def paths(tag, srcs, shaped_for, only=None):
    """All three Quality paths for both channels: (state declarations, reset functions, process code). The process
    code leaves the chosen path's output in {tag}nl/{tag}nr and the old one's in {tag}ol/{tag}or.
    only: a condition for running them at all."""
    when = f"{only} && " if only else ""
    decl, funcs, body = "", "", ""
    for q in range(3):
        k = 2 << q
        pre, svars = [], []
        block = ""
        for ch, src in zip("lr", srcs):
            code, res, prefixes, sstate = path(f"{tag}{k}", q, ch, src, shaped_for(ch), I + "    ")
            pre += prefixes
            svars += sstate
            block += code
            # the EQ (ref.eq): its last len - 1 inputs in registers, newest first; then they shift and res goes in
            taps = EQ[q]
            regs = [f"{tag}{k}z{ch}{i}" for i in range(len(taps) - 1)]
            decl += "".join(f"    f32 {r} = 0.0;\n" for r in regs)
            terms = [f"{taps[0]!r} * {res}"] + [f"{t!r} * {r}" for t, r in zip(taps[1:], regs)]
            block += f"{I}    {tag}{k}{ch} = " + " + ".join(terms) + ";\n"
            block += "".join(f"{I}    {regs[i]} = {regs[i - 1]};\n" for i in range(len(regs) - 1, 0, -1))
            block += f"{I}    {regs[0]} = {res};\n" if regs else ""
        decl += "".join(hb.decl(pfx, "f32", coefs_of(stage_of(pfx))) for pfx in pre)
        zero = {"i32": "0"}
        typed = [v if isinstance(v, tuple) else (v, "f32") for v in svars]
        decl += "".join(f"    {t} {v} = {zero.get(t, '0.0')};\n" for v, t in typed)
        regs_all = [f"{tag}{k}z{ch}{i}" for ch in "lr" for i in range(len(EQ[q]) - 1)] + [v for v, t in typed if t != "i32"]
        ints_all = [v for v, t in typed if t == "i32"]
        funcs += (f"    void {tag}clear{k}()\n    {{\n" + "".join(hb.reset(pfx, "        ", coefs_of(stage_of(pfx))) for pfx in pre)
                  + "".join(f"        {r} = 0.0;\n" for r in regs_all) + "".join(f"        {r} = 0;\n" for r in ints_all) + "    }\n\n")
        body += (f"{I}f32 {tag}{k}l = 0.0;\n{I}f32 {tag}{k}r = 0.0;\n"
                 f"{I}if ({when}({tag}qcur == {q} || ({tag}xf < {XF} && {tag}qold == {q})))\n{I}{{\n{block}{I}}}\n")
    for side, which in (("n", "qcur"), ("o", "qold")):
        for ch in "lr":
            body += (f"{I}f32 {tag}{side}{ch} = {tag}8{ch};\n{I}if ({tag}{which} == 0)\n{I}{{\n{I}    {tag}{side}{ch} = {tag}2{ch};\n{I}}}\n"
                     f"{I}if ({tag}{which} == 1)\n{I}{{\n{I}    {tag}{side}{ch} = {tag}4{ch};\n{I}}}\n")
    return decl, funcs, body


def switch(tag):
    """Quality: start a crossfade when it changes (and no crossfade is running); the new path starts cleared."""
    return f"""        i32 {tag}qin = quality;
        if ({tag}qin < 0)
        {{
            {tag}qin = 0;
        }}
        if ({tag}qin > 2)
        {{
            {tag}qin = 2;
        }}
        if ({tag}init == 1)
        {{
            {tag}init = 0;
            {tag}qcur = {tag}qin;
            {tag}qold = {tag}qin;
            {tag}xf = {XF};
        }}
        if ({tag}qin != {tag}qcur && {tag}xf >= {XF})
        {{
            {tag}qold = {tag}qcur;
            {tag}qcur = {tag}qin;
            {tag}xf = 0;
            if ({tag}qcur == 0)
            {{
                {tag}clear2();
            }}
            if ({tag}qcur == 1)
            {{
                {tag}clear4();
            }}
            if ({tag}qcur == 2)
            {{
                {tag}clear8();
            }}
        }}
"""


def fade(tag, a, b):
    """Defines a and b: the chosen path's output, crossfaded from the old one while a switch runs."""
    return f"""        f32 {a} = {tag}nl;
        f32 {b} = {tag}nr;
        if ({tag}xf < {XF})
        {{
            f32 {tag}w = cast({tag}xf + 1, f32) / {XF}.0;
            {a} = {tag}ol + {tag}w * ({tag}nl - {tag}ol);
            {b} = {tag}or + {tag}w * ({tag}nr - {tag}or);
            {tag}xf = {tag}xf + 1;
        }}
"""


def qstate(tag):
    return f"    i32 {tag}qcur = 1;\n    i32 {tag}qold = 1;\n    i32 {tag}xf = {XF};\n    i32 {tag}init = 1;\n"


SHAPER = """// GENERATED by gen.py: edit gen.py. EB TableShaper: the shaper (ref.py: Reader, process), milestone 2, ADAA2 after live test 2.
//
// The table: scan.nitro plays one stored point of one cached Position step per sample through Bitwig's wavetable
// LFO; `table` is what the LFO plays, `sync` says which step and which sample of the window it is (point m - 8 for
// m = 8..2055: the window doesn't wrap, ref.py "reading the table"). The cache holds 128 steps x 2048 points, written
// in place; a step counts as read when all 2048 points arrived in one window. A step re-read more than 0.01 off
// (allowing a one-point shift) is a new table: every other step is then stale until read again, and the curve blends
// the nearest read steps (pick, from EB WaveFilter).
//
// The curve: point j is the output for input -1 + 2 j / 2047; input clamped to +-1 (the ends hold), linear between
// points and between the two steps around the smoothed Position (the right channel's at Position + Spread).
// display, display2: the curve, the output scope and the level marker for the scope tiles (tile<n>.nitro).
// Signal: Tone's tilt, then Quality's path (2x, 4x or 8x: up, Drive and Bias into the curve with second-order ADAA
// (prim, ad2: from gcum, each step's running second integral), down, the EQ that flattens ADAA2's dip; about LATENCY
// samples in all), an 8 Hz DC blocker, Tone undone, Auto Gain, the safety (untouched to +6 dBFS, tanh towards +12).
component eb_tableshaper
{
    audio_inport in;
    audio_inport f32 position = 0.0;
    audio_inport f32 drive = 0.0;     // dB
    audio_inport f32 bias = 0.0;
    audio_inport f32 spread = 0.0;
    audio_inport f32 tone = 0.0;
    value_inport bool autogain;
    value_inport i32 quality;         // 0 2x, 1 4x, 2 8x
    audio_inport f32 table = 0.0;
    audio_inport f32<2> sync;

    audio_outport out;
    audio_outport f32<4> display;
    audio_outport f32<4> display2;

    // The cache: 130 buffers of 2048 points; phys maps each of the 128 steps to the buffer that holds it. A step is
    // read into a spare buffer and swapped in only when the whole pass has arrived, so the curve being played never
    // changes point by point (half old, half new, ADAA2 popped at low levels: live test, 2026-12-16).
    f32[266240] cache;
    f64[266240] gcum;     // each buffer's running second integral (64-bit: ADAA2 divides differences of it twice)
    i32[128] phys;
    i32 spa = 128;        // the spare being written
    i32 spb = 129;        // the other spare (the buffer last swapped out: still faded from for up to FADE samples)
    // the crossfade when a channel's curve changes other than by Position moving smoothly (a new pass swapped in,
    // a stand-in step replaced): from the old buffers and weight, over FADE samples
    i32 pla = 0;
    i32 plb = 0;
    f32 plw = 0.0;
    i32 pln = 1;
    i32 ola = 0;
    i32 olb = 0;
    f32 olw = 0.0;
    i32 oln = 1;
    f32 lfade = 0.0;
    i32 pra = 0;
    i32 prb = 0;
    f32 prw = 0.0;
    i32 prn = 1;
    i32 ora = 0;
    i32 orb = 0;
    f32 orw = 0.0;
    i32 orn = 1;
    f32 rfade = 0.0;
    f32 fadelen = 720.0;
    i32 lheld = 0;        // a change waiting for the running crossfade to end (the old curve plays on)
    i32 rheld = 0;
    // Auto Gain across a curve change: 64 recent inputs of the curve per channel (left, then right; spread over about
    // 0.6 s) and what the curve playing then made of them, to work out how much louder the new curve is
    f32[128] ub;
    f32[128] uy;
    f32 eold = 0.0;       // recurve's sums: the energy as played, and through the new curve
    f32 enew = 0.0;
    f32 ddc = 0.0;        // recurve's result: how far the curve's DC offset moves from the old curve to the new
    f32 dcsl = 0.0;       // what's left to move the DC blockers by, over agn samples (left, right)
    f32 dcsr = 0.0;
    i32 ubi = 0;
    f32 ubwait = 0.0;
    f32 ubrand = 1.0;
    f32 agshift = 0.0;    // what's left to add to the output level (log of the energy), over agn samples
    f32 agn = 0.0;
    f64 rfi = 0.0;        // the readout's running first integral (of the step being read)
    f64 pf = 0.0;         // prim's results: the curve, its integral, its second integral
    f64 pF = 0.0;
    f64 pG = 0.0;
    f64 ga = 0.0;         // second's results: the second integral in steps a and b
    f64 gb = 0.0;
    f64 wga1 = 0.0;       // ad2n's working copies of what a path keeps (gen.py KEPT)
    f64 wgb1 = 0.0;
    f64 wga2 = 0.0;
    f64 wgb2 = 0.0;
    i32 wh1 = 0;
    i32 wh2 = 0;
    f32[128] valid;
    i32 rcount = 0;
    i32 rstep = -1;
    i32 laststep = 0;
    i32 haslast = 0;
    f32 dz = 0.0;
    f32 dn = 0.0;
    f32 dv = 0.0;
    f32 pold = 0.0;

    i32 ps0 = 0;
    i32 ps1 = 0;
    f32 pw = 0.0;
    i32 pnone = 1;
    f32 pos = 0.0;
    f32 spr = 0.0;
    f32 tpl = 0.0;
    f32 tpr = 0.0;
    f32 tul = 0.0;
    f32 tur = 0.0;
    f32 agin = 0.0;
    f32 agout = 0.0;
@AGDECL@    f32 agon_g = 0.0;     // Auto Gain's share, 0 to 1: the button glides over 30 ms
    f32 agstep = 0.0;
    f32 aga = 0.0;
    f32 ta = 0.0;
    f32 posa = 0.0;
    f32 dca = 0.0;
    f32 dcl = 0.0;
    f32 dcr = 0.0;
    f32 gain = 1.0;
    f32 bs = 0.0;
    f32 dsm = 0.0;        // Drive (dB), Bias, Tone (dB), smoothed as Position (ref.smooth)
    f32 bsm = 0.0;
    f32 tsm = 0.0;
    // ref.smooth's first two stages (the third is pos, spr, dsm, bsm, tsm themselves)
    f32 pos1 = 0.0;
    f32 pos2 = 0.0;
    f32 spr1 = 0.0;
    f32 spr2 = 0.0;
    f32 dsm1 = 0.0;
    f32 dsm2 = 0.0;
    f32 bsm1 = 0.0;
    f32 bsm2 = 0.0;
    f32 tsm1 = 0.0;
    f32 tsm2 = 0.0;

    // the display: the left curve (SCOPE_C points, input -1 to +1), streamed one point a sample, and a capture of the
    // left output (SCOPE_P points, about two cycles, from a rising zero crossing of the input, at most every 0.15 s);
    // tile.nitro's units keep them, the scope shaders draw them
    f32 dpk = 0.0;        // input peak, 0.3 s release: the level marker
    f32 dpr = 0.0;
    i32 ck = 0;           // the curve point streamed now
    f32[SCOPE_P] cout;    // the capture
    i32 scst = 0;         // 0 waiting, 1 capturing, 2 streaming
    i32 sci = 0;
    i32 scc = 0;
    i32 scd = 4;          // samples per point
    i32 scwait = 0;
    i32 scsince = 0;
    i32 sarm = 0;
    f32 scper = 480.0;    // the input's period estimate, samples (rising zero crossings)
    f32 cpk = 0.0;
    f32 dsc = 1.0;        // the capture's scale: its peak, falling at most 30 % a capture

    f32 srinit = 0.0;
    i32 magic = 0;

@STATES@@Q@
    reset
    {
        magic = 0;
    }

    f32 bound(f32 v, f32 lo, f32 hi)
    {
        return fmax(lo, fmin(hi, v));
    }

    // untouched up to +6 dBFS, then tanh towards +12 dBFS (ref.safety, KNEE 2, CEIL 4)
    f32 safety(f32 v)
    {
        f32 a = fabs(v);
        if (a <= 2.0)
        {
            return v;
        }
        f32 e = exp(fmin(a - 2.0, 20.0));
        f32 r = 2.0 + 2.0 * (e - 1.0) / (e + 1.0);
        if (v < 0.0)
        {
            return 0.0 - r;
        }
        return r;
    }

    // the steps to blend for Position p (ref.Reader.pick)
    void pick(f32 p)
    {
        f32 fpos = bound(p, 0.0, 1.0) * 127.0;
        i32 s0 = cast(floor(fpos), i32);
        if (s0 > 127)
        {
            s0 = 127;
        }
        i32 s1 = s0 + 1;
        if (s1 > 127)
        {
            s1 = 127;
        }
        ps0 = s0;
        ps1 = s1;
        pw = fpos - cast(s0, f32);
        pnone = 0;
        // Steps read from the current table (valid 1) first: the pair around Position, else the nearest below and
        // above (at most 16 steps apart), blended by distance, else the nearest on one side if within 8 steps. Only then the same with stale
        // steps too (valid 0.6: the table before a change, until re-read), so a single new step far away never
        // stands in alone (a burst on each table load: live test, 2026-12-16).
        i32 found = 0;
        if (valid[s0] > 0.9 && valid[s1] > 0.9)
        {
            found = 1;
        }
        f32 thr = 0.9;
        i32 pass = 0;
        while (pass < 2)
        {
            if (found == 0 && pass == 1 && valid[s0] > 0.5 && valid[s1] > 0.5)
            {
                found = 1;
            }
            if (found == 0)
            {
                // (no && in a loop condition indexes valid[]: Nitro may not short-circuit)
                i32 lo = -1;
                i32 k = s0;
                while (k >= 0)
                {
                    if (valid[k] > thr)
                    {
                        lo = k;
                        k = -1;
                    }
                    k = k - 1;
                }
                i32 hi = 128;
                k = s1;
                while (k <= 127)
                {
                    if (valid[k] > thr)
                    {
                        hi = k;
                        k = 128;
                    }
                    k = k + 1;
                }
                // current steps far apart are not blended: two distant steps of a new table (different fold
                // counts) made a harsh sound neither table makes there (live test 6); the stale pair plays instead
                i32 span = 16;
                if (pass == 1)
                {
                    span = 128;
                }
                if (lo >= 0 && hi <= 127 && hi > lo && hi - lo <= span)
                {
                    ps0 = lo;
                    ps1 = hi;
                    pw = (fpos - cast(lo, f32)) / cast(hi - lo, f32);
                    found = 1;
                }
                else
                {
                    // a current step on one side only: used alone if it's near (within NEAR steps: Position moving
                    // faster than the near steps are read), else stale steps are tried first
                    if (pass == 0)
                    {
                        if (lo >= 0 && s0 - lo <= 8)
                        {
                            ps0 = lo;
                            ps1 = lo;
                            pw = 0.0;
                            found = 1;
                        }
                        else
                        {
                            if (hi <= 127 && hi - s1 <= 8)
                            {
                                ps0 = hi;
                                ps1 = hi;
                                pw = 0.0;
                                found = 1;
                            }
                        }
                    }
                    if (pass == 1)
                    {
                        pw = 0.0;
                        if (lo >= 0)
                        {
                            ps0 = lo;
                        }
                        else
                        {
                            if (hi <= 127)
                            {
                                ps0 = hi;
                            }
                            else
                            {
                                ps0 = laststep;
                                if (haslast == 0)
                                {
                                    pnone = 1;
                                }
                            }
                        }
                        ps1 = ps0;
                    }
                }
            }
            thr = 0.5;
            pass = pass + 1;
        }
    }

    // the curve at steps a, b (weight w of b) (ref.shape); nothing read yet (none): the clean line
    f32 look(f32 v, i32 a, i32 b, f32 w, i32 none)
    {
        f32 c = bound(v, -1.0, 1.0);
        if (none == 1)
        {
            return c;
        }
        f32 u = (c + 1.0) * 1023.5;
        i32 j = cast(floor(u), i32);
        if (j > 2046)
        {
            j = 2046;
        }
        if (j < 0)
        {
            j = 0;
        }
        f32 fr = u - cast(j, f32);
        i32 ia = a * 2048 + j;
        i32 ib = b * 2048 + j;
        f32 va = cache[ia] + fr * (cache[ia + 1] - cache[ia]);
        f32 vb = cache[ib] + fr * (cache[ib + 1] - cache[ib]);
        return va + w * (vb - va);
    }

    // one channel's (from: 0 left, 64 right) recent inputs through the curve at steps a, b: adds their energy (without
    // DC) as played to eold and through this curve to enew, weighted by age as Auto Gain's 0.3 s follower; from now on
    // this curve counts as the one that played them. c, d, wo, no: the curve playing until now, for ddc
    void recurve(i32 from, i32 a, i32 b, f32 w, i32 none, i32 c, i32 d, f32 wo, i32 no)
    {
        f32 o1 = 0.0;
        f32 o2 = 0.0;
        f32 n1 = 0.0;
        f32 c1 = 0.0;
        f32 n2 = 0.0;
        f32 g = 1.0;
        f32 gs = 0.0;
        i32 k = 0;
        i32 i = ubi;
        while (k < 64)
        {
            i = i - 1;
            if (i < 0)
            {
                i = 63;
            }
            f32 yo = uy[from + i];
            f32 yn = look(ub[from + i], a, b, w, none);
            uy[from + i] = yn;
            o1 = o1 + g * yo;
            o2 = o2 + g * yo * yo;
            n1 = n1 + g * yn;
            c1 = c1 + g * look(ub[from + i], c, d, wo, no);
            n2 = n2 + g * yn * yn;
            gs = gs + g;
            g = g * 0.969233;
            k = k + 1;
        }
        o1 = o1 / gs;
        n1 = n1 / gs;
        ddc = n1 - c1 / gs;
        eold = eold + fmax(0.0, o2 / gs - o1 * o1);
        enew = enew + fmax(0.0, n2 / gs - n1 * n1);
    }

    // the curve, its integral and its second integral at v, from -1 (ref.prims), into pf, pF, pG; past the ends the
    // held value integrates on. Only the second integral is stored: the first at point j comes from its differences.
    // 64-bit, arithmetic and cast only (no shipped device calls a built-in on an f64: EB WaveFilter)
    void prim(f64 v, i32 a, i32 b, f32 w, i32 none)
    {
        f64 c = v;
        if (c > 1.0)
        {
            c = 1.0;
        }
        if (c < -1.0)
        {
            c = -1.0;
        }
        f64 e = v - c;
        if (none == 1)
        {
            f64 nf = 0.5 * (c * c - 1.0);
            pf = c;
            pF = nf + e * c;
            pG = c * c * c / 6.0 - 0.5 * c - 0.3333333333333333 + e * nf + 0.5 * e * e * c;
            return;
        }
        f64 tt = (c + 1.0) * 1023.5;
        i32 j = cast(tt, i32);
        if (j > 2046)
        {
            j = 2046;
        }
        if (j < 0)
        {
            j = 0;
        }
        f64 t = tt - cast(j, f64);
        f64 h = 0.0009770395701025891;
        i32 ia = a * 2048 + j;
        i32 ib = b * 2048 + j;
        f64 a0 = cast(cache[ia], f64);
        f64 a1 = cast(cache[ia + 1], f64);
        f64 ag = gcum[ia];
        f64 afj = (gcum[ia + 1] - ag) * 1023.5 - h * (a0 / 3.0 + a1 / 6.0);
        f64 af = a0 + t * (a1 - a0);
        f64 aF = afj + h * t * (a0 + 0.5 * t * (a1 - a0));
        f64 aG = ag + h * t * (afj + h * t * (0.5 * a0 + t * (a1 - a0) / 6.0)) + e * aF + 0.5 * e * e * af;
        aF = aF + e * af;
        f64 b0 = cast(cache[ib], f64);
        f64 b1 = cast(cache[ib + 1], f64);
        f64 bg = gcum[ib];
        f64 bfj = (gcum[ib + 1] - bg) * 1023.5 - h * (b0 / 3.0 + b1 / 6.0);
        f64 bf = b0 + t * (b1 - b0);
        f64 bF = bfj + h * t * (b0 + 0.5 * t * (b1 - b0));
        f64 bG = bg + h * t * (bfj + h * t * (0.5 * b0 + t * (b1 - b0) / 6.0)) + e * bF + 0.5 * e * e * bf;
        bF = bF + e * bf;
        f64 ww = cast(w, f64);
        pf = af + ww * (bf - af);
        pF = aF + ww * (bF - aF);
        pG = aG + ww * (bG - aG);
    }

    // second-order ADAA (ref.shape_adaa2) over the inputs u2, u1, u0 (u0 newest). Input differences under 1e-4
    // (ref.ADAA_TOL) take the next simpler form.
    f32 ad2(f32 u0, f32 u1, f32 u2, i32 a, i32 b, f32 w, i32 none)
    {
        f64 x0 = cast(u0, f64);
        f64 x1 = cast(u1, f64);
        f64 x2 = cast(u2, f64);
        f64 d02 = x0 - x2;
        if (d02 >= 0.0001 || d02 <= -0.0001)
        {
            prim(x1, a, b, w, none);
            f64 g1 = pG;
            f64 d01 = x0 - x1;
            f64 m01 = 0.0;
            if (d01 >= 0.0001 || d01 <= -0.0001)
            {
                prim(x0, a, b, w, none);
                m01 = (pG - g1) / d01;
            }
            else
            {
                prim(0.5 * (x0 + x1), a, b, w, none);
                m01 = pF;
            }
            f64 d12 = x1 - x2;
            f64 m12 = 0.0;
            if (d12 >= 0.0001 || d12 <= -0.0001)
            {
                prim(x2, a, b, w, none);
                m12 = (g1 - pG) / d12;
            }
            else
            {
                prim(0.5 * (x1 + x2), a, b, w, none);
                m12 = pF;
            }
            return cast(2.0 * (m01 - m12) / d02, f32);
        }
        f64 xb = 0.5 * (x0 + x2);
        f64 dl = xb - x1;
        if (dl >= 0.0001 || dl <= -0.0001)
        {
            prim(xb, a, b, w, none);
            f64 fb = pF;
            f64 gb = pG;
            prim(x1, a, b, w, none);
            return cast(2.0 / dl * (fb + (pG - gb) / dl), f32);
        }
        prim(0.5 * (xb + x1), a, b, w, none);
        return cast(pf, f32);
    }

    // prim's second integral alone, in step a and in step b (the same arithmetic), into ga, gb
    void second(f64 v, i32 a, i32 b, i32 none)
    {
        f64 c = v;
        if (c > 1.0)
        {
            c = 1.0;
        }
        if (c < -1.0)
        {
            c = -1.0;
        }
        f64 e = v - c;
        if (none == 1)
        {
            f64 nf = 0.5 * (c * c - 1.0);
            ga = c * c * c / 6.0 - 0.5 * c - 0.3333333333333333 + e * nf + 0.5 * e * e * c;
            gb = ga;
            return;
        }
        f64 tt = (c + 1.0) * 1023.5;
        i32 j = cast(tt, i32);
        if (j > 2046)
        {
            j = 2046;
        }
        if (j < 0)
        {
            j = 0;
        }
        f64 t = tt - cast(j, f64);
        f64 h = 0.0009770395701025891;
        i32 ia = a * 2048 + j;
        i32 ib = b * 2048 + j;
        f64 a0 = cast(cache[ia], f64);
        f64 a1 = cast(cache[ia + 1], f64);
        f64 ag = gcum[ia];
        f64 afj = (gcum[ia + 1] - ag) * 1023.5 - h * (a0 / 3.0 + a1 / 6.0);
        f64 af = a0 + t * (a1 - a0);
        f64 aF = afj + h * t * (a0 + 0.5 * t * (a1 - a0));
        ga = ag + h * t * (afj + h * t * (0.5 * a0 + t * (a1 - a0) / 6.0)) + e * aF + 0.5 * e * e * af;
        f64 b0 = cast(cache[ib], f64);
        f64 b1 = cast(cache[ib + 1], f64);
        f64 bg = gcum[ib];
        f64 bfj = (gcum[ib + 1] - bg) * 1023.5 - h * (b0 / 3.0 + b1 / 6.0);
        f64 bf = b0 + t * (b1 - b0);
        f64 bF = bfj + h * t * (b0 + 0.5 * t * (b1 - b0));
        gb = bg + h * t * (bfj + h * t * (0.5 * b0 + t * (b1 - b0) / 6.0)) + e * bF + 0.5 * e * e * bf;
    }

    // ad2, keeping the second integrals at u1 and u0 for the next two samples (wga1.. on entry: at u1 and u2, where wh1,
    // wh2 say so): one table reading a sample instead of three. The results are ad2's, bit for bit.
    f32 ad2n(f32 u0, f32 u1, f32 u2, i32 a, i32 b, f32 w, i32 none)
    {
        f64 x0 = cast(u0, f64);
        f64 x1 = cast(u1, f64);
        f64 x2 = cast(u2, f64);
        f64 d02 = x0 - x2;
        f64 na = 0.0;
        f64 nb = 0.0;
        i32 nh = 0;
        f32 y = 0.0;
        if (d02 >= 0.0001 || d02 <= -0.0001)
        {
            f64 ww = cast(w, f64);
            if (wh1 == 0)
            {
                second(x1, a, b, none);
                wga1 = ga;
                wgb1 = gb;
                wh1 = 1;
            }
            f64 g1 = wga1 + ww * (wgb1 - wga1);
            f64 d01 = x0 - x1;
            f64 m01 = 0.0;
            if (d01 >= 0.0001 || d01 <= -0.0001)
            {
                second(x0, a, b, none);
                na = ga;
                nb = gb;
                nh = 1;
                m01 = (na + ww * (nb - na) - g1) / d01;
            }
            else
            {
                prim(0.5 * (x0 + x1), a, b, w, none);
                m01 = pF;
            }
            f64 d12 = x1 - x2;
            f64 m12 = 0.0;
            if (d12 >= 0.0001 || d12 <= -0.0001)
            {
                if (wh2 == 0)
                {
                    second(x2, a, b, none);
                    wga2 = ga;
                    wgb2 = gb;
                }
                m12 = (g1 - (wga2 + ww * (wgb2 - wga2))) / d12;
            }
            else
            {
                prim(0.5 * (x1 + x2), a, b, w, none);
                m12 = pF;
            }
            y = cast(2.0 * (m01 - m12) / d02, f32);
        }
        else
        {
            y = ad2(u0, u1, u2, a, b, w, none);
        }
        wga2 = wga1;
        wgb2 = wgb1;
        wh2 = wh1;
        wga1 = na;
        wgb1 = nb;
        wh1 = nh;
        return y;
    }

@FUNCS@    process
    {
        f32 sr = EC.samplerate;
        f32 pin = position;      // ports are read once (patchbay-mods docs)
        f32 din = drive;
        f32 bin = bias;
        f32 spin = spread;
        f32 toin = 0.0 - tone;    // positive Tone: highs cut before the curve, lifted after (ref.tilt_gains)
        bool agon = autogain;
        f32 t = table;
        f32<2> sy = sync;
        f32<2> x = in;
        if (magic != 613 || sr != srinit)
        {
            magic = 613;
            srinit = sr;
            i32 j = 0;
            while (j < 128)
            {
                valid[j] = 0.0;
                j = j + 1;
            }
            i32 pj0 = 0;
            while (pj0 < 128)
            {
                phys[pj0] = pj0;
                pj0 = pj0 + 1;
            }
            spa = 128;
            spb = 129;
            pln = 1;
            prn = 1;
            lfade = 0.0;
            rfade = 0.0;
            // at most 1024 samples: a buffer swapped out is written again 2064 samples later at the earliest, and may
            // be waited on for one crossfade and faded from for another
            fadelen = fmin(1024.0, floor(0.015 * sr));
            lheld = 0;
            rheld = 0;
            i32 uj = 0;
            while (uj < 128)
            {
                ub[uj] = 0.0;
                uy[uj] = 0.0;
                uj = uj + 1;
            }
            ubi = 0;
            ubwait = 0.0;
            ubrand = 1.0;
            agshift = 0.0;
            dcsl = 0.0;
            dcsr = 0.0;
            agn = 0.0;
            haslast = 0;
            rcount = 0;
            rstep = -1;
            pos = bound(pin, 0.0, 1.0);
            pos1 = pos;
            pos2 = pos;
            spr = bound(spin, -0.5, 0.5);
            spr1 = spr;
            spr2 = spr;
            dsm = bound(din, -24.0, 24.0);
            dsm1 = dsm;
            dsm2 = dsm;
            bsm = bound(bin, -1.0, 1.0);
            bsm1 = bsm;
            bsm2 = bsm;
            tsm = bound(toin, -6.0, 6.0);
            tsm1 = tsm;
            tsm2 = tsm;
            posa = 1.0 - exp(-1.0 / (0.007 * sr));
            dca = 1.0 - exp(-6.283185307179586 * 8.0 / sr);
            ta = 1.0 - exp(-6.283185307179586 * 1000.0 / sr);
            aga = 1.0 - exp(-1.0 / (0.3 * sr));
            dcl = 0.0;
            dcr = 0.0;
            tpl = 0.0;
            tpr = 0.0;
            tul = 0.0;
            tur = 0.0;
            agin = 0.0;
            agout = 0.0;
@AGCLEAR@            agstep = 1.0 / (0.03 * sr);
            agon_g = 0.0;
            if (agon)
            {
                agon_g = 1.0;
            }
            dpk = 0.0;
            dpr = exp(-1.0 / (0.3 * sr));
            i32 cj = 0;
            while (cj < SCOPE_P)
            {
                cout[cj] = 0.0;
                cj = cj + 1;
            }
            ck = 0;
            scst = 0;
            sci = 0;
            scc = 0;
            scd = 4;
            scwait = 0;
            scsince = 0;
            sarm = 0;
            scper = 480.0;
            cpk = 0.0;
            dsc = 1.0;
            sinit = 1;
            sclear2();
            sclear4();
            sclear8();
        }

@READOUT@        // ---- parameters
        pos1 = pos1 + posa * (bound(pin, 0.0, 1.0) - pos1);
        pos2 = pos2 + posa * (pos1 - pos2);
        pos = pos + posa * (pos2 - pos);
        spr1 = spr1 + posa * (bound(spin, -0.5, 0.5) - spr1);
        spr2 = spr2 + posa * (spr1 - spr2);
        spr = spr + posa * (spr2 - spr);
        pick(pos);
        i32 la = phys[ps0];
        i32 lb = phys[ps1];
        f32 lw = pw;
        i32 ln = pnone;
        pick(bound(pos + spr, 0.0, 1.0));
        i32 ra = phys[ps0];
        i32 rb = phys[ps1];
        f32 rw = pw;
        i32 rn = pnone;
        // a curve change other than Position moving across a step: crossfade from the old selection
        i32 ldisc = 0;
        if (ln != pln)
        {
            ldisc = 1;
        }
        if (ln == 0 && pln == 0 && (la != pla || lb != plb))
        {
            ldisc = 1;
            if (la == plb && plw > 0.9 && lw < 0.1)
            {
                ldisc = 0;
            }
            if (lb == pla && plw < 0.1 && lw > 0.9)
            {
                ldisc = 0;
            }
        }
        if (lheld == 1)
        {
            ldisc = 1;
        }
        lheld = 0;
        if (ldisc == 1)
        {
            if (lfade > 0.0)
            {
                // a crossfade is running: it ends first (starting over dropped what was left of the old curve at once)
                lheld = 1;
                ldisc = 0;
                la = pla;
                lb = plb;
                lw = plw;
                ln = pln;
            }
            else
            {
                ola = pla;
                olb = plb;
                olw = plw;
                oln = pln;
                lfade = fadelen;
            }
        }
        pla = la;
        plb = lb;
        plw = lw;
        pln = ln;
        i32 rdisc = 0;
        if (rn != prn)
        {
            rdisc = 1;
        }
        if (rn == 0 && prn == 0 && (ra != pra || rb != prb))
        {
            rdisc = 1;
            if (ra == prb && prw > 0.9 && rw < 0.1)
            {
                rdisc = 0;
            }
            if (rb == pra && prw < 0.1 && rw > 0.9)
            {
                rdisc = 0;
            }
        }
        if (rheld == 1)
        {
            rdisc = 1;
        }
        rheld = 0;
        if (rdisc == 1)
        {
            if (rfade > 0.0)
            {
                // a crossfade is running: it ends first (starting over dropped what was left of the old curve at once)
                rheld = 1;
                rdisc = 0;
                ra = pra;
                rb = prb;
                rw = prw;
                rn = prn;
            }
            else
            {
                ora = pra;
                orb = prb;
                orw = prw;
                orn = prn;
                rfade = fadelen;
            }
        }
        pra = ra;
        prb = rb;
        prw = rw;
        prn = rn;
        // Auto Gain's output level follows a curve change at once: it moves over the crossfade by how much louder the new
        // curve makes the recent input (its 0.3 s follower alone kept the old table's gain: up to +9 dB after a load)
        if (ldisc == 1 || rdisc == 1)
        {
            eold = 0.0;
            enew = 0.0;
            agn = fadelen;
            i32 ca = la;
            i32 cb = lb;
            f32 cw = lw;
            i32 cn = ln;
            if (ldisc == 1)
            {
                ca = ola;
                cb = olb;
                cw = olw;
                cn = oln;
            }
            recurve(0, la, lb, lw, ln, ca, cb, cw, cn);
            dcsl = dcsl + ddc;
            ca = ra;
            cb = rb;
            cw = rw;
            cn = rn;
            if (rdisc == 1)
            {
                ca = ora;
                cb = orb;
                cw = orw;
                cn = orn;
            }
            recurve(64, ra, rb, rw, rn, ca, cb, cw, cn);
            dcsr = dcsr + ddc;
            if (enew > 0.0000000001 && eold > 0.0000000001)
            {
                agshift = agshift + log(enew / eold);
            }
        }
        f32 lfg = 0.0;          // the old curve's share, 1 to 0
        if (lfade > 0.0)
        {
            lfg = lfade / fadelen;
            lfade = lfade - 1.0;
        }
        f32 rfg = 0.0;
        if (rfade > 0.0)
        {
            rfg = rfade / fadelen;
            rfade = rfade - 1.0;
        }
        dsm1 = dsm1 + posa * (bound(din, -24.0, 24.0) - dsm1);
        dsm2 = dsm2 + posa * (dsm1 - dsm2);
        dsm = dsm + posa * (dsm2 - dsm);
        bsm1 = bsm1 + posa * (bound(bin, -1.0, 1.0) - bsm1);
        bsm2 = bsm2 + posa * (bsm1 - bsm2);
        bsm = bsm + posa * (bsm2 - bsm);
        tsm1 = tsm1 + posa * (bound(toin, -6.0, 6.0) - tsm1);
        tsm2 = tsm2 + posa * (tsm1 - tsm2);
        tsm = tsm + posa * (tsm2 - tsm);
        gain = exp(dsm * 0.11512925464970229);
        bs = bsm;
        f32 tn = tsm;
        f32 tlo = exp(-tn * 0.5 * 0.11512925464970229);
        f32 thi = exp(tn * 0.5 * 0.11512925464970229);
        f32 tden = thi + (tlo - thi) * ta;

        f32 xl = x[0];
        f32 xr = x[1];
        // A NaN or infinite sample (from an earlier device) would stick in the filters and the Auto Gain followers: it
        // becomes silence instead, as in every EB 1.0 unit. A comparison with NaN is false.
        i32 finite_in = 0;
        if (fabs(xl) < 1000000.0 && fabs(xr) < 1000000.0)
        {
            finite_in = 1;
        }
        if (finite_in == 0)
        {
            xl = 0.0;
            xr = 0.0;
        }
        // Auto Gain's input level, LATENCY samples late as the shaped signal is (undelayed, it opened too loud after a
        // silence: +3.8 dB over the first 32 samples)
        agin = agin + aga * (@AGLAST@ - agin);
@AGSHIFT@        agd0 = 0.5 * (xl * xl + xr * xr);
        // Tone: EB Saturation's tilt around 1 kHz (ref.tilt)
        tpl = tpl + ta * (xl - tpl);
        tpr = tpr + ta * (xr - tpr);
        f32 vl = tpl * tlo + (xl - tpl) * thi;
        f32 vr = tpr * tlo + (xr - tpr) * thi;

        // the curve's inputs now and then, at uneven spacing (even spacing could lock to a note), for energy()
        ubwait = ubwait - 1.0;
        if (ubwait <= 0.0)
        {
            ub[ubi] = vl * gain + bs;
            ub[64 + ubi] = vr * gain + bs;
            uy[ubi] = look(ub[ubi], la, lb, lw, ln);
            uy[64 + ubi] = look(ub[64 + ubi], ra, rb, rw, rn);
            ubi = ubi + 1;
            if (ubi >= 64)
            {
                ubi = 0;
            }
            ubrand = ubrand * 171.0 - floor(ubrand * 171.0 / 30269.0) * 30269.0;
            ubwait = 0.009375 * sr * (0.5 + ubrand / 30269.0);
        }

        // ---- Quality's path
@SWITCH@@PATHS@@FADE@
        // DC blocker, Tone undone (ref.untilt), Auto Gain, safety
        // a curve change moves the DC offset too: the blockers move with it, over the crossfade (their 20 ms settling was
        // a low thump)
        if (agn > 0.0)
        {
            f32 dl_ = dcsl / agn;
            f32 dr_ = dcsr / agn;
            dcl = dcl + dl_;
            dcr = dcr + dr_;
            dcsl = dcsl - dl_;
            dcsr = dcsr - dr_;
        }
        dcl = dcl + dca * (yl - dcl);
        dcr = dcr + dca * (yr - dcr);
        f32 hl = yl - dcl;
        f32 hr = yr - dcr;
        f32 wl = (hl - (tlo - thi) * (1.0 - ta) * tul) / tden;
        f32 wr = (hr - (tlo - thi) * (1.0 - ta) * tur) / tden;
        tul = tul + ta * (wl - tul);
        tur = tur + ta * (wr - tur);
        agout = agout + aga * (0.5 * (wl * wl + wr * wr) - agout);
        if (agn > 0.0)
        {
            f32 ags = agshift / agn;
            agout = agout * exp(ags);
            agshift = agshift - ags;
            agn = agn - 1.0;
        }
        if (agon)
        {
            agon_g = fmin(1.0, agon_g + agstep);
        }
        else
        {
            agon_g = fmax(0.0, agon_g - agstep);
        }
        if (agon_g > 0.0)
        {
            f32 ag = 1.0 + agon_g * (fmin(15.848931924611133, sqrt(agin / fmax(agout, 0.000000000001))) - 1.0);
            wl = wl * ag;
            wr = wr * ag;
        }

        // ---- display. display: <curve point, its output, scope point (-1: none), its value over the scale>;
        // display2: the level marker, <x, the curve there, the band's low end, 0>: x = Bias + the input's peak times
        // Drive, the band reaching down to Bias - the same (both held to -1..+1)
        f32 so = safety(wl);
        out = <so, safety(wr)>;
        dpk = fmax(fmax(fabs(xl), fabs(xr)), dpk * dpr);
        f32 cx = -1.0 + 2.0 * cast(ck, f32) / SCOPE_CW.0;
        f32 cy = look(cx, la, lb, lw, ln);
        f32 sk = cast(ck, f32);
        ck = ck + 1;
        if (ck >= SCOPE_C)
        {
            ck = 0;
        }
        f32 mreach = dpk * gain;
        f32 mx = bound(bs + mreach, -1.0, 1.0);
        f32 mlo = bound(bs - mreach, -1.0, 1.0);
        f32 my = look(mx, la, lb, lw, ln);
        scsince = scsince + 1;
        if (xl < -0.05 * dpk)
        {
            sarm = 1;
        }
        i32 rise = 0;
        if (sarm == 1 && xl >= 0.0)
        {
            rise = 1;
            sarm = 0;
            if (scsince >= 16 && scsince <= 4800)
            {
                scper = scper + 0.5 * (cast(scsince, f32) - scper);
            }
            scsince = 0;
        }
        if (scst == 0)
        {
            scwait = scwait + 1;
            f32 waited = cast(scwait, f32);
            if (dpk >= 0.001 && ((rise == 1 && waited > 0.15 * sr) || waited > 0.3 * sr))
            {
                scst = 1;
                sci = 0;
                scc = 0;
                cpk = 0.0;
                scd = cast(floor(fmin(64.0, fmax(1.0, 2.0 * scper / SCOPE_W.0 + 0.5))), i32);
            }
        }
        if (scst == 1)
        {
            if (scc == 0)
            {
                cout[sci] = so;
                cpk = fmax(cpk, fabs(so));
                sci = sci + 1;
            }
            scc = scc + 1;
            if (scc >= scd)
            {
                scc = 0;
            }
            if (sci >= SCOPE_P)
            {
                // a capture of near-silence (under -60 dBFS) isn't shown: the last picture stays
                scst = 0;
                scwait = 0;
                if (cpk >= 0.001)
                {
                    scst = 2;
                    sci = 0;
                    dsc = fmax(cpk, 0.7 * dsc);
                }
            }
        }
        f32 sm = -1.0;
        f32 sv = 0.0;
        if (scst == 2)
        {
            sm = cast(sci, f32);
            sv = cout[sci] / dsc;
            sci = sci + 1;
            if (sci >= SCOPE_P)
            {
                scst = 0;
            }
        }
        display = <sk, cy, sm, sv>;
        display2 = <mx, my, mlo, 0.0>;
    }
}
"""

READOUT = """        // ---- readout: point m - 8 of step `step` (ref.Reader.tick)
        i32 step = cast(floor(sy[0] + 0.5), i32);
        i32 m = cast(floor(sy[1] + 0.5), i32);
        if (step < 0)
        {
            step = 0;
        }
        if (step > 127)
        {
            step = 127;
        }
        if (m >= 8 && m < 2056)
        {
            i32 pj = m - 8;
            if (pj == 0)
            {
                rcount = 0;
                rstep = step;
                dz = 0.0;
                dn = 0.0;
                dv = 0.0;
            }
            if (step == rstep && pj == rcount)
            {
                rcount = rcount + 1;
            }
            i32 pbi = phys[step] * 2048 + pj;     // the step as played now
            i32 ci = spa * 2048 + pj;             // the spare this pass goes into
            f32 old = cache[pbi];
            dz = fmax(dz, fabs(old - t));
            if (pj < 2047)
            {
                dn = fmax(dn, fabs(cache[pbi + 1] - t));
            }
            if (pj == 0)
            {
                dv = fmax(dv, fabs(old - t));
            }
            else
            {
                dv = fmax(dv, fabs(pold - t));
            }
            pold = old;
            cache[ci] = t;
            if (pj == 0)
            {
                gcum[ci] = 0.0;
                rfi = 0.0;
            }
            else
            {
                f64 cpv = cast(cache[ci - 1], f64);
                f64 cnw = cast(t, f64);
                gcum[ci] = gcum[ci - 1] + 0.0009770395701025891 * (rfi + 0.0009770395701025891 * (cpv / 3.0 + cnw / 6.0));
                rfi = rfi + (cpv + cnw) * 0.00048851978505129456;
            }
            if (pj == 2047 && rcount == 2048)
            {
                // swap the pass in, unless the step is read and this is the same (dz tiny) or the same table a
                // sample off (the LFO answering late on one pass and not another: swapping that in moves every
                // step of a staircase by a point)
                // valid: 0 unread, 0.6 stale (the table before a change: played until re-read, so a new table
                // comes in step by step, each crossfaded, rather than through a far stand-in), 1 read
                i32 commit = 1;
                i32 keep = 1;
                if (valid[step] > 0.9)
                {
                    if (dz <= 0.000001)
                    {
                        commit = 0;
                    }
                    if (dz > 0.01 && fmin(dn, dv) <= 0.01)
                    {
                        commit = 0;
                    }
                    if (fmin(dz, fmin(dn, dv)) > 0.01)
                    {
                        i32 vj = 0;
                        while (vj < 128)
                        {
                            valid[vj] = fmin(valid[vj], 0.6);
                            vj = vj + 1;
                        }
                        // a new table: this pass may have begun on the old one (Bitwig switches mid-pass), its
                        // curve half old, half new with a break between: dropped (a harsh noise for up to 0.1 s
                        // after loading, live test 6). The step stays stale until read again.
                        commit = 0;
                        keep = 0;
                    }
                }
                if (commit == 1)
                {
                    i32 freed = phys[step];
                    phys[step] = spa;
                    spa = spb;
                    spb = freed;
                }
                if (keep == 1)
                {
                    valid[step] = 1.0;
                    laststep = step;
                    haslast = 1;
                }
            }
        }

"""

MIX = """// GENERATED by gen.py: edit gen.py. EB TableShaper: the mixer, after the FX slot (EB WaveFilter's mix.nitro). The dry
// signal runs through the same Quality paths as the shaped one (unshaped but for ADAA2's 3-point mean, which is
// what ADAA2 does to a straight line), with the same EQ and the same crossfade on a Quality switch, so the two stay
// in phase.
component eb_tableshaper_mix
{
    audio_inport wet;
    audio_inport dry;
    audio_inport f32 mix = 1.0;
    audio_inport f32 output = 0.0;
    value_inport i32 quality;

    audio_outport out;

    f32 m1 = 1.0;
    f32 m2 = 1.0;
    f32 m3 = 1.0;
    f32 o1 = 0.0;
    f32 o2 = 0.0;
    f32 o3 = 0.0;
    f32 sa = 0.0;
    f32 srinit = 0.0;
    i32 magic = 0;
    i32 dry_n = 0;        // samples the dry path has run for (up to DRY_WARM); 0: it rests
    f32 rest_n = 0.0;     // samples Mix has been at 100 %

@STATES@@Q@
    reset
    {
        magic = 0;
    }

@FUNCS@    process
    {
        f32<2> w = wet;
        f32<2> d = dry;
        f32 sr = EC.samplerate;
        // Mix and Output (dB) through three 2 ms one-poles each, as EB WaveFilter's mix.nitro: Bitwig sends automation
        // in steps of 128-512 samples, and unsmoothed every step clicked
        f32 wm = fmin(fmax(mix, 0.0), 1.0);
        f32 wo = fmin(fmax(output, -24.0), 12.0);
        if (magic != 613 || sr != srinit)
        {
            magic = 613;
            srinit = sr;
            sa = 1.0 - exp(-1.0 / (0.002 * sr));
            m1 = wm;
            m2 = wm;
            m3 = wm;
            o1 = wo;
            o2 = wo;
            o3 = wo;
            minit = 1;
            mclear2();
            mclear4();
            mclear8();
            dry_n = 0;
            rest_n = DRY_HOLD * sr;
            if (wm < 1.0)
            {
                dry_n = DRY_WARM;
            }
        }
        // After DRY_HOLD s at Mix 100 % the dry path rests (not sooner: Mix modulated in rhythm keeps its timing). When Mix
        // leaves 100 %, its filters run for DRY_WARM samples before Mix moves (as EB Saturation's)
        if (wm >= 1.0 && m3 > 0.9999)
        {
            if (rest_n < DRY_HOLD * sr)
            {
                rest_n = rest_n + 1.0;
                if (dry_n > 0 && dry_n < DRY_WARM)
                {
                    dry_n = dry_n + 1;
                }
            }
            else
            {
                m1 = 1.0;
                m2 = 1.0;
                m3 = 1.0;
                dry_n = 0;
            }
        }
        else
        {
            rest_n = 0.0;
            if (dry_n == 0)
            {
                mclear2();
                mclear4();
                mclear8();
            }
            if (dry_n < DRY_WARM)
            {
                dry_n = dry_n + 1;
                wm = 1.0;
            }
        }
        m1 = m1 + sa * (wm - m1);
        m2 = m2 + sa * (m1 - m2);
        m3 = m3 + sa * (m2 - m3);
        o1 = o1 + sa * (wo - o1);
        o2 = o2 + sa * (o1 - o2);
        o3 = o3 + sa * (o2 - o3);
        f32 mx = m3;
        f32 og = exp(o3 * 0.11512925464970229);
        f32 dl = d[0];
        f32 dr = d[1];
        // A NaN or infinite sample (from an earlier device) would stick in the filters and the Auto Gain followers: it
        // becomes silence instead, as in every EB 1.0 unit. A comparison with NaN is false.
        i32 finite_dry = 0;
        if (fabs(dl) < 1000000.0 && fabs(dr) < 1000000.0)
        {
            finite_dry = 1;
        }
        if (finite_dry == 0)
        {
            dl = 0.0;
            dr = 0.0;
        }
@SWITCH@@PATHS@@FADE@
        f32 wl = w[0];
        f32 wr = w[1];
        i32 finite_wet = 0;
        if (fabs(wl) < 1000000.0 && fabs(wr) < 1000000.0)
        {
            finite_wet = 1;
        }
        if (finite_wet == 0)
        {
            wl = 0.0;
            wr = 0.0;
        }
        out = <(zl + (wl - zl) * mx) * og, (zr + (wr - zr) * mx) * og>;
    }
}
"""


TILES = 8           # scope tiles: a shader sees only its unit's three float4 outputs (36 codes of 8 bits)
TILE_CURVE = 16     # curve intervals per tile (17 points)
TILE_SCOPE = 12     # scope intervals per tile (13 points)
SCOPE_CW = TILES * TILE_CURVE
SCOPE_C = SCOPE_CW + 1
SCOPE_W = TILES * TILE_SCOPE
SCOPE_P = SCOPE_W + 1

TILE = """// GENERATED by gen.py: edit gen.py. EB TableShaper display, tile @T@ of @TILES@: keeps its share of the shaper's
// display (tableshaper.nitro): curve points @CLO@-@CHI@, scope points @SLO@-@SHI@ (each new capture blended 40 % into
// what is shown) and the level marker, for scope@T@.sksl, as 8-bit codes, (v + 1.1) / 2.2 * 255, three to a float
// over 2^24: codes 0-16 the curve, 17-29 the scope, 30-32 the marker (x, the curve there, the band's low end).
component eb_tableshaper_scope@T@
{
    audio_inport f32<4> scope;
    audio_inport f32<4> head;

    audio_outport f32<4> d0;
    audio_outport f32<4> d1;
    audio_outport f32<4> d2;

    f32[36] code;
    f32[13] shown;      // the scope as shown (blended)
    f32[12] packed;     // code, three to a float (only those holding new codes are repacked)
    i32 magic = 0;
    i32 mark = 0;       // samples until the marker is next drawn (every 32)

    reset
    {
        magic = 0;
    }

    f32 enc(f32 v)
    {
        return floor(fmin(255.0, fmax(0.0, (v + 1.1) * 115.9090909090909)) + 0.5);
    }

    f32 pack(i32 i)
    {
        return ((code[3 * i] * 256.0 + code[3 * i + 1]) * 256.0 + code[3 * i + 2]) / 16777216.0;
    }

    process
    {
        f32<4> s = scope;
        f32<4> h = head;
        if (magic != 613)
        {
            magic = 613;
            i32 j = 0;
            while (j < 36)
            {
                code[j] = enc(0.0);
                j = j + 1;
            }
            i32 js = 0;
            while (js < 13)
            {
                shown[js] = 0.0;
                js = js + 1;
            }
            i32 jj = 0;
            while (jj < 12)
            {
                packed[jj] = pack(jj);
                jj = jj + 1;
            }
        }
        f32 sk = s[0];
        f32 cy = s[1];
        f32 sm = s[2];
        f32 sv = s[3];
        f32 mx = h[0];
        f32 my = h[1];
        f32 ml = h[2];
        if (sk != sk || cy != cy || sm != sm || sv != sv)
        {
            sk = -1.0;
            sm = -1.0;
        }
        if (mx != mx || my != my || ml != ml)
        {
            mx = 0.0;
            my = 0.0;
            ml = 0.0;
        }
        i32 jc = cast(floor(sk + 0.5), i32) - @CLO@;
        if (sk >= 0.0 && jc >= 0 && jc <= 16)
        {
            code[jc] = enc(cy);
            i32 pa = jc / 3;
            packed[pa] = pack(pa);
        }
        i32 jm = cast(floor(sm + 0.5), i32) - @SLO@;
        if (sm >= 0.0 && jm >= 0 && jm <= 12)
        {
            shown[jm] = shown[jm] + 0.4 * (sv - shown[jm]);
            code[17 + jm] = enc(shown[jm]);
            i32 pb = (17 + jm) / 3;
            packed[pb] = pack(pb);
        }
        mark = mark - 1;
        if (mark <= 0)
        {
            mark = 32;
            code[30] = enc(mx);
            code[31] = enc(my);
            code[32] = enc(ml);
            packed[10] = pack(10);
        }
        d0 = <packed[0], packed[1], packed[2], packed[3]>;
        d1 = <packed[4], packed[5], packed[6], packed[7]>;
        d2 = <packed[8], packed[9], packed[10], packed[11]>;
    }
}
"""


def tile_nitro(t):
    return (TILE.replace("@TILES@", str(TILES)).replace("@T@", str(t))
            .replace("@CLO@", str(t * TILE_CURVE)).replace("@CHI@", str(t * TILE_CURVE + TILE_CURVE))
            .replace("@SLO@", str(t * TILE_SCOPE)).replace("@SHI@", str(t * TILE_SCOPE + TILE_SCOPE)))


def tile_shader(t):
    return (HERE / "scope_tile.sksl").read_text().replace("@TILE@", f"{t}.").replace("@TILES@", f"{TILES}.")


def main():
    shaped = {"l": adaa_seq("la, lb, lw, ln", "ola, olb, olw, oln", "lfg"),
              "r": adaa_seq("ra, rb, rw, rn", "ora, orb, orw, orn", "rfg")}
    decl, funcs, body = paths("s", ("vl", "vr"), lambda ch: shaped[ch])
    shaper = (SHAPER.replace("@STATES@", decl).replace("@Q@", qstate("s")).replace("@FUNCS@", funcs)
              .replace("@SWITCH@", switch("s")).replace("@PATHS@", body).replace("@FADE@", fade("s", "yl", "yr"))
              .replace("@AGDECL@", "".join(f"    f32 agd{i} = 0.0;\n" for i in range(LATENCY)))
              .replace("@AGCLEAR@", "".join(f"            agd{i} = 0.0;\n" for i in range(LATENCY)))
              .replace("@AGSHIFT@", "".join(f"        agd{i} = agd{i - 1};\n" for i in range(LATENCY - 1, 0, -1)))
              .replace("@AGLAST@", f"agd{LATENCY - 1}")
              .replace("@READOUT@", READOUT).replace("LATENCY", str(LATENCY)).replace("SCOPE_P", str(SCOPE_P)).replace("SCOPE_W", str(SCOPE_W)).replace("SCOPE_CW", str(SCOPE_CW))
              .replace("SCOPE_C", str(SCOPE_C)))
    decl, funcs, body = paths("m", ("dl", "dr"), lambda ch: average_seq, "dry_n > 0")
    mix = (MIX.replace("@STATES@", decl).replace("@Q@", qstate("m")).replace("@FUNCS@", funcs)
           .replace("@SWITCH@", switch("m")).replace("@PATHS@", body).replace("@FADE@", fade("m", "zl", "zr")))
    mix = mix.replace("DRY_HOLD", f"{DRY_HOLD!r}").replace("DRY_WARM", str(DRY_WARM))
    (HERE / "tableshaper.nitro").write_text(shaper)
    (HERE / "mix.nitro").write_text(mix)
    for t in range(TILES):
        (HERE / f"tile{t}.nitro").write_text(tile_nitro(t))
        (HERE / f"scope{t}.sksl").write_text(tile_shader(t))


if __name__ == "__main__":
    main()
