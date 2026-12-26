"""EB Enhance voicings: what Amount = 100% means in each mode. gen.py reads this.

The four modes follow the character of the A-D presets of FL Studio's Soundgoodizer (Maximus): which bands compress,
widths, crossovers, saturation. Thresholds are in dBFS and were set on real mixes and drums peaking at -6 dBFS so the
bands do the compressing (about 1-4 dB in Smooth, 3-8 dB in Heavy) and the master only glues (0.5-2 dB) with the
limiter only catching peaks. Reading Maximus' curves literally left the bands idle and slammed the master and clipper.

Each band runs: pre gain -> gain computer (threshold, ratio, knee, makeup: the curve) -> 2x saturation -> post gain,
with its own stereo width (below 1 narrows, above 1 widens; Maximus' separation knob). A band with ratio 1 and no gains
passes untouched (Maximus' OFF), ratio 1 with gains is Maximus' COMP OFF.
Curves used:
  "limit"  1:1 up to 0 dB, then flat (ratio 20, no knee)
  "soft"   leaves the diagonal near the threshold and rises slowly above it (ratio about 3, wide knee)
  "lift"   above the diagonal below 0 dB, flat above: quiet parts come up, peaks stay at 0 dB
           (ratio 20, threshold -T, makeup +T, knee wide enough to reach 0 dB)
The bands are mixed with the dry signal (lmh: Maximus' LMH MIX), then a master compressor, then a 1 ms lookahead
limiter ("clip" is the gain in dB driven into it). Nothing clips: the limiter's gain reaches each peak's target in time.
Amount scales every gain, ratio, width and drive from neutral (0%) to these values (100%).
"""
CEIL_DB = -0.3  # output ceiling, dBFS
LIM_DB = -0.2   # lookahead limiter threshold, dB relative to the ceiling (the ceiling itself is a hard bound it never reaches)
LIM_LA = 1.0    # lookahead, ms (at most LIM_DELAY samples, so 0.5 ms at 192 kHz)
LIM_DELAY = 96  # the limiter's audio delay in samples at every rate (a declared latency can't be given in ms)
LATENCY = 102   # the whole device's delay, declared to Bitwig: LIM_DELAY and the oversampling filters (test_dsp.py latency)
LIM_REL = 100.0 # release, ms
SMOOTH = 0.007  # Amount, Mix, Output, Punch: three one-poles of this, s
GLIDE = 0.03    # a mode change moves every setting below from the old mode's value to the new one's, s
MATCH_TIME = 1.0    # Match compares the loudness (K-weighted) of the dry signal and the result over this, s
MATCH_GLIDE = 0.03  # Match switching on or off, and its gain, glide over this, s
OS_FADE = 0.01  # 4x fades in and out, s
AMOUNT_FULL = 60.0  # Amount (%) where a mode reaches the values below; higher pushes past them
DRIVE_MAX = 2.5     # the drive (saturation and limiter) is 2x the Amount fraction: 1 at 30%, 2 at 60%, capped here (from 75%)
PUNCH_ATT = (30.0, 25.0, 15.0, 30.0)  # Punch (for drums): compressor attack at least this, ms, for low, mid, high, master,
                                      # so the first part of a hit gets through; a mode's slower attack is kept
PUNCH_LIM = 0.7  # Punch: this fraction of the limiter push, so the limiter flattens fewer hits
SAT_BASE = 0.3  # saturator input gain at Amount 0 (th(x * g) / g is nearly linear there)

NEUTRAL = dict(pre=0.0, thr=0.0, ratio=1.0, knee=0.0, makeup=0.0, post=0.0, sat=0.0, width=1.0, att=3.0, rel=120.0)


def band(**kw):
    b = dict(NEUTRAL)
    b.update(kw)
    return b


def lift(t, knee):
    return dict(thr=-t, ratio=20.0, knee=knee, makeup=t)


def soft(thr, ratio, knee):
    return dict(thr=thr, ratio=ratio, knee=knee)


MODES = [
    {   # A: every band compressed, lows narrowed, mids widened, gentle glue on the master
        "name": "Smooth", "f1": 170.0, "f2": 3500.0, "lmh": 0.85, "clip": 1.5,
        "bands": [
            band(pre=2.0, **soft(-20.0, 3.0, 10.0), makeup=3.0, post=5.5, sat=6.0, width=0.0, att=30.0, rel=180.0),
            band(pre=2.0, **soft(-16.0, 1.7, 10.0), makeup=2.5, post=2.0, sat=3.0, width=1.0, att=20.0, rel=140.0),
            band(pre=2.0, **soft(-28.0, 3.0, 10.0), makeup=4.0, post=6.0, sat=6.0, att=10.0, rel=100.0),
        ],
        "master": band(**soft(-10.0, 2.0, 8.0), att=25.0, rel=150.0),
    },
    {   # B: no band compression (Maximus COMP OFF), a gain lift per band (mids most) with saturation, soft master
        "name": "Tone", "f1": 170.0, "f2": 3500.0, "lmh": 0.85, "clip": 1.5,
        "bands": [
            band(post=1.8, sat=9.0, width=0.6),
            band(post=5.0, sat=3.0, width=1.25),
            band(post=3.0, sat=9.0),
        ],
        "master": band(**soft(-12.0, 2.5, 10.0), att=25.0, rel=150.0),
    },
    {   # C: lower high crossover, every band compressed harder, heavier master
        "name": "Heavy", "f1": 170.0, "f2": 1800.0, "lmh": 0.85, "clip": 3.0,
        "bands": [
            band(pre=4.0, **soft(-22.0, 4.0, 10.0), makeup=5.0, post=-2.4, sat=10.0, width=0.45, att=30.0, rel=200.0),
            band(pre=4.0, **soft(-20.0, 4.0, 10.0), makeup=5.0, post=2.0, sat=3.0, width=1.25, att=20.0, rel=140.0),
            band(pre=4.0, **soft(-30.0, 4.0, 10.0), makeup=5.0, post=5.3, sat=3.0, att=10.0, rel=100.0),
        ],
        "master": band(**soft(-12.0, 3.0, 8.0), att=25.0, rel=150.0),
    },
    {   # D: lows and highs untouched, mids pushed into a compressor, master limiter
        "name": "Mids", "f1": 170.0, "f2": 3500.0, "lmh": 0.85, "clip": 2.0,
        "bands": [
            band(post=3.4, width=1.25),
            band(pre=6.0, **soft(-16.0, 4.0, 10.0), makeup=3.0, post=1.5, att=20.0, rel=140.0),
            band(post=3.2),
        ],
        "master": band(thr=-3.0, ratio=10.0, knee=4.0, att=25.0, rel=100.0),
    },
]
