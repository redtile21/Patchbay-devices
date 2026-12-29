"""(Written once in patchbay-mods/channel-strip/devices/common and copied to Patchbay-devices/common: tools/shared-code.py.
HIIR's designer and the steeper first stage COEFS_FIRST came with EB TableShaper; the older units use the defaults.)
Nitro code for true 2x oversampling with polyphase IIR half-band filters (after Laurent de Soras' HIIR).

The up/down pair is allpass overall (flat level, 3 to 8 samples of delay, more near the top), so a dry path run
through its own pair stays in phase with the oversampled one. Each chain is one channel (f32); pass ty="f32<2>" for a stereo vector.

    decl("os_in")             -> state declarations (component scope)
    reset("os_in")            -> lines that clear it
    up("os_in", "v")          -> defines f32<> os_in_e, os_in_o (the two oversampled samples, earlier first)
    down("os_out", "a", "b")  -> defines f32<> os_out (back at the base rate)
"""
import math


# ---- HIIR's PolyphaseIir2Designer (Laurent de Soras, WTFPL), in Python

def _transition_param(transition):
    k = math.tan((1 - transition * 2) * math.pi / 4)
    k *= k
    kksqrt = (1 - k * k) ** 0.25
    e = 0.5 * (1 - kksqrt) / (1 + kksqrt)
    e4 = e ** 4
    return k, e * (1 + e4 * (2 + e4 * (15 + 150 * e4)))


def _acc_num(q, order, c):
    i, j, acc = 0, 1, 0.0
    while True:
        t = q ** (i * (i + 1)) * math.sin((i * 2 + 1) * c * math.pi / order) * j
        acc += t
        j, i = -j, i + 1
        if abs(t) <= 1e-100:
            return acc


def _acc_den(q, order, c):
    i, j, acc = 1, -1, 0.0
    while True:
        t = q ** (i * i) * math.cos(i * 2 * c * math.pi / order) * j
        acc += t
        j, i = -j, i + 1
        if abs(t) <= 1e-100:
            return acc


def design(n, transition):
    """n allpass coefficients for a half-band with this transition band (a fraction of the oversampled rate)."""
    k, q = _transition_param(transition)
    order = n * 2 + 1
    out = []
    for c in range(1, n + 1):
        ww = _acc_num(q, order, c) * q ** 0.25 / (_acc_den(q, order, c) + 0.5)
        wwsq = ww * ww
        x = math.sqrt((1 - wwsq * k) * (1 - wwsq / k)) / (1 + wwsq)
        out.append((1 - x) / (1 + x))
    return out


# design(8, 0.04): 8 coefficients, transition band 0.04 (flat to about 21 kHz at 48 kHz)
COEFS = [0.040633460924, 0.150505129023, 0.300757055992, 0.460774504961,
         0.609524314896, 0.738503841119, 0.849223810392, 0.949742783705]
# The first stage (base rate <-> 2x), where the input can reach nearly Nyquist: design(16, 0.01), flat to about
# 23.5 kHz at 48 kHz. With COEFS there, a synth saw's harmonics at 21-23 kHz left images at 25-27 kHz only partly
# rejected, and the curve mixed them down: a C7 saw folded at +24 dB stayed at -57 dB at 8x (EB TableShaper DESIGN.md, live test 3).
COEFS_FIRST = design(16, 0.01)


def decl(p, ty="f32", coefs=COEFS):
    return "".join(f"    {ty} {p}_x{i} = 0.0;\n    {ty} {p}_y{i} = 0.0;\n" for i in range(len(coefs)))


def reset(p, indent="        ", coefs=COEFS):
    return "".join(f"{indent}{p}_x{i} = 0.0;\n{indent}{p}_y{i} = 0.0;\n" for i in range(len(coefs)))


def _chain(p, a, b, indent, ty, t=None, coefs=COEFS):
    t = t or p
    out = []
    for i in range(0, len(coefs), 2):
        for k, var in ((i, a), (i + 1, b)):
            out.append(f"{indent}{ty} {t}_t{k} = ({var} - {p}_y{k}) * {coefs[k]!r} + {p}_x{k};\n"
                       f"{indent}{p}_x{k} = {var};\n{indent}{p}_y{k} = {t}_t{k};\n{indent}{var} = {t}_t{k};\n")
    return "".join(out)


def up(p, v, indent="        ", ty="f32", t=None, coefs=COEFS):
    """Defines {t}_e and {t}_o (t defaults to p): the two oversampled samples for input v, earlier first. A chain run
    twice in one sample (4x: once per 2x sample) passes a different t each time so its temporaries don't clash."""
    t = t or p
    return f"{indent}{ty} {t}_e = {v};\n{indent}{ty} {t}_o = {v};\n" + _chain(p, f"{t}_e", f"{t}_o", indent, ty, t, coefs)


def down(p, a, b, indent="        ", ty="f32", t=None, coefs=COEFS):
    """Defines {t} (t defaults to p): one base-rate sample from the oversampled pair a (earlier), b."""
    t = t or p
    return (f"{indent}{ty} {t}_s0 = {b};\n{indent}{ty} {t}_s1 = {a};\n" + _chain(p, f"{t}_s0", f"{t}_s1", indent, ty, t, coefs)
            + f"{indent}{ty} {t} = 0.5 * ({t}_s0 + {t}_s1);\n")
