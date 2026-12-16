"""Writes tableshaper.nitro and mix.nitro (as EB Enhance's gen.py: the half-band code comes from halfband.py, so the
Nitro and ref.py use the same filters). Run by build.sh; edit this file, not the generated .nitro files.

Milestone 2 (DESIGN.md): everything in ref.process. Quality runs one of three paths (2x, 4x, 8x), each padded to about
LATENCY samples (ref.EQ, ref.PAD); switching Quality runs the old and the new path side by side for XF samples and crossfades
(the new path starts from cleared filters). mix.nitro does the same with the dry signal, so the two stay in phase.
"""
from pathlib import Path

import halfband as hb

HERE = Path(__file__).resolve().parent
I = "        "
LATENCY = 8      # ref.LATENCY
PAD = (0, 0, 0)  # ref.PAD
EQ = (  # ref.EQ (test_dsp.py latency checks they match)
      (-0.016722547366741752, 0.0699413937267127, -0.2412010759335363, 1.3759644591471307, -0.2412010759335363, 0.0699413937267127, -0.016722547366741752),
      (0.006251251568641808, -0.039815263962289564, 1.0671280247872956, -0.039815263962289564, 0.006251251568641808),
      (-0.007598369978663458, 1.015196739957327, -0.007598369978663458))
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


def adaa_seq(args):
    """The shaper: Drive and Bias, then ADAA2 of the curve (ad2) over this input and the two before it."""
    def f(samples, pfx, ind):
        code, outs = "", []
        hist = [f"{pfx}p2", f"{pfx}p1"]           # the inputs before this block, oldest first
        for i, v in enumerate(samples):
            u = f"{pfx}u{i}"
            code += f"{ind}f32 {u} = {v} * gain + bs;\n"
            code += f"{ind}f32 {pfx}y{i} = ad2({u}, {hist[-1]}, {hist[-2]}, {args});\n"
            hist.append(u)
            outs.append(f"{pfx}y{i}")
        code += f"{ind}{pfx}p2 = {hist[-2]};\n{ind}{pfx}p1 = {hist[-1]};\n"
        return code, outs, [f"{pfx}p1", f"{pfx}p2"]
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


def paths(tag, srcs, shaped_for):
    """All three Quality paths for both channels: (state declarations, reset functions, process code). The process
    code leaves the chosen path's output in {tag}nl/{tag}nr and the old one's in {tag}ol/{tag}or."""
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
        decl += "".join(f"    f32 {v} = 0.0;\n" for v in svars)
        regs_all = [f"{tag}{k}z{ch}{i}" for ch in "lr" for i in range(len(EQ[q]) - 1)] + svars
        funcs += (f"    void {tag}clear{k}()\n    {{\n" + "".join(hb.reset(pfx, "        ", coefs_of(stage_of(pfx))) for pfx in pre)
                  + "".join(f"        {r} = 0.0;\n" for r in regs_all) + "    }\n\n")
        body += (f"{I}f32 {tag}{k}l = 0.0;\n{I}f32 {tag}{k}r = 0.0;\n"
                 f"{I}if ({tag}qcur == {q} || ({tag}xf < {XF} && {tag}qold == {q}))\n{I}{{\n{block}{I}}}\n")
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

    f32[262144] cache;
    f64[262144] gcum;     // each step's running second integral (64-bit: ADAA2 divides differences of it twice)
    f64 rfi = 0.0;        // the readout's running first integral (of the step being read)
    f64 pf = 0.0;         // prim's results: the curve, its integral, its second integral
    f64 pF = 0.0;
    f64 pG = 0.0;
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
        if (valid[s0] < 0.5 || valid[s1] < 0.5)
        {
            // (no && in a loop condition indexes valid[]: Nitro may not short-circuit)
            i32 lo = -1;
            i32 k = s0;
            while (k >= 0)
            {
                if (valid[k] > 0.5)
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
                if (valid[k] > 0.5)
                {
                    hi = k;
                    k = 128;
                }
                k = k + 1;
            }
            if (lo >= 0 && hi <= 127 && hi > lo)
            {
                ps0 = lo;
                ps1 = hi;
                pw = (fpos - cast(lo, f32)) / cast(hi - lo, f32);
            }
            else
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

@FUNCS@    process
    {
        f32 sr = EC.samplerate;
        f32 pin = position;      // ports are read once (patchbay-mods docs)
        f32 din = drive;
        f32 bin = bias;
        f32 spin = spread;
        f32 toin = tone;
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
            haslast = 0;
            rcount = 0;
            rstep = -1;
            pos = bound(pin, 0.0, 1.0);
            pos1 = pos;
            pos2 = pos;
            spr = bound(spin, -0.5, 0.5);
            spr1 = spr;
            spr2 = spr;
            dsm = bound(din, 0.0, 36.0);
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
        i32 la = ps0;
        i32 lb = ps1;
        f32 lw = pw;
        i32 ln = pnone;
        pick(bound(pos + spr, 0.0, 1.0));
        i32 ra = ps0;
        i32 rb = ps1;
        f32 rw = pw;
        i32 rn = pnone;
        dsm1 = dsm1 + posa * (bound(din, 0.0, 36.0) - dsm1);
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
        if (xl != xl || xr != xr)
        {
            xl = 0.0;
            xr = 0.0;
        }
        agin = agin + aga * (0.5 * (xl * xl + xr * xr) - agin);
        // Tone: EB Saturation's tilt around 1 kHz (ref.tilt)
        tpl = tpl + ta * (xl - tpl);
        tpr = tpr + ta * (xr - tpr);
        f32 vl = tpl * tlo + (xl - tpl) * thi;
        f32 vr = tpr * tlo + (xr - tpr) * thi;

        // ---- Quality's path
@SWITCH@@PATHS@@FADE@
        // DC blocker, Tone undone (ref.untilt), Auto Gain, safety
        dcl = dcl + dca * (yl - dcl);
        dcr = dcr + dca * (yr - dcr);
        f32 hl = yl - dcl;
        f32 hr = yr - dcr;
        f32 wl = (hl - (tlo - thi) * (1.0 - ta) * tul) / tden;
        f32 wr = (hr - (tlo - thi) * (1.0 - ta) * tur) / tden;
        tul = tul + ta * (wl - tul);
        tur = tur + ta * (wr - tur);
        agout = agout + aga * (0.5 * (wl * wl + wr * wr) - agout);
        if (agon)
        {
            f32 ag = fmin(15.848931924611133, sqrt(agin / fmax(agout, 0.000000000001)));
            wl = wl * ag;
            wr = wr * ag;
        }
        out = <safety(wl), safety(wr)>;
        display = <0.0, 0.0, 0.0, 0.0>;
        display2 = <0.0, 0.0, 0.0, 0.0>;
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
            i32 ci = step * 2048 + pj;
            f32 old = cache[ci];
            dz = fmax(dz, fabs(old - t));
            if (pj < 2047)
            {
                dn = fmax(dn, fabs(cache[ci + 1] - t));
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
                if (valid[step] > 0.5 && fmin(dz, fmin(dn, dv)) > 0.01)
                {
                    i32 vj = 0;
                    while (vj < 128)
                    {
                        valid[vj] = 0.0;
                        vj = vj + 1;
                    }
                }
                valid[step] = 1.0;
                laststep = step;
                haslast = 1;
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

@STATES@@Q@
@FUNCS@    process
    {
        f32<2> w = wet;
        f32<2> d = dry;
        f32 mx = fmin(fmax(mix, 0.0), 1.0);
        f32 og = exp(fmin(fmax(output, -24.0), 12.0) * 0.11512925464970229);
        f32 dl = d[0];
        f32 dr = d[1];
        if (dl != dl || dr != dr)
        {
            dl = 0.0;
            dr = 0.0;
        }
@SWITCH@@PATHS@@FADE@
        f32 wl = w[0];
        f32 wr = w[1];
        if (wl != wl || wr != wr)
        {
            wl = 0.0;
            wr = 0.0;
        }
        out = <(zl + (wl - zl) * mx) * og, (zr + (wr - zr) * mx) * og>;
    }
}
"""


def main():
    shaped = {"l": adaa_seq("la, lb, lw, ln"), "r": adaa_seq("ra, rb, rw, rn")}
    decl, funcs, body = paths("s", ("vl", "vr"), lambda ch: shaped[ch])
    shaper = (SHAPER.replace("@STATES@", decl).replace("@Q@", qstate("s")).replace("@FUNCS@", funcs)
              .replace("@SWITCH@", switch("s")).replace("@PATHS@", body).replace("@FADE@", fade("s", "yl", "yr"))
              .replace("@READOUT@", READOUT).replace("LATENCY", str(LATENCY)))
    decl, funcs, body = paths("m", ("dl", "dr"), lambda ch: average_seq)
    mix = (MIX.replace("@STATES@", decl).replace("@Q@", qstate("m")).replace("@FUNCS@", funcs)
           .replace("@SWITCH@", switch("m")).replace("@PATHS@", body).replace("@FADE@", fade("m", "zl", "zr")))
    (HERE / "tableshaper.nitro").write_text(shaper)
    (HERE / "mix.nitro").write_text(mix)


if __name__ == "__main__":
    main()
