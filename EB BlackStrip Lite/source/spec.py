"""EB BlackStrip Lite's controls and panel. gen.py writes the Nitro from the same list."""
from math import log

LATENCY = 6     # samples, always (test_dsp.py measures it)

# name, identifier, min, max, default, digits, tooltip, nitro port name
SPEC = {
    "shared_frame": "retro.sksl",  # eb-unit/frame.sksl and retro.sksl are prepended to panel.sksl
    "keywords": "elodea blackstar EB blackstrip lite channel strip console eq compressor limiter clipper tube tape",
    "decimals": [
        ("Gain", "GAIN", -24.0, 24.0, 0.0, 1, "Input gain in dB", "gain_db"),
        ("Mono", "MONO_HZ", log(20.0), log(500.0), log(20.0), 0, "Mono below this frequency; 20 Hz is off", "mono_hz"),
        ("High-Pass", "HP_HZ", log(10.0), log(20000.0), log(10.0), 0, "High-pass frequency, 12 dB per octave; 10 Hz is off", "hp_hz"),
        ("Low-Pass", "LP_HZ", log(20.0), log(20000.0), log(20000.0), 0, "Low-pass frequency, 12 dB per octave; 20 kHz is off", "lp_hz"),
        ("Low Gain", "LOW_GAIN", -15.0, 15.0, 0.0, 1, "Low shelf gain in dB", "low_gain"),
        ("Low Freq", "LOW_HZ", log(30.0), log(450.0), log(100.0), 0, "Low shelf frequency", "low_hz"),
        ("Low-Mid Gain", "LM_GAIN", -15.0, 15.0, 0.0, 1, "Low-mid bell gain in dB", "lm_gain"),
        ("Low-Mid Freq", "LM_HZ", log(100.0), log(2000.0), log(500.0), 0, "Low-mid bell frequency", "lm_hz"),
        ("High-Mid Gain", "HM_GAIN", -15.0, 15.0, 0.0, 1, "High-mid bell gain in dB", "hm_gain"),
        ("High-Mid Freq", "HM_HZ", log(600.0), log(8000.0), log(2500.0), 0, "High-mid bell frequency", "hm_hz"),
        ("High Gain", "HIGH_GAIN", -15.0, 15.0, 0.0, 1, "High shelf gain in dB", "high_gain"),
        ("High Freq", "HIGH_HZ", log(1500.0), log(16000.0), log(8000.0), 0, "High shelf frequency", "high_hz"),
        ("Threshold", "THRESHOLD", -60.0, 0.0, 0.0, 1, "Threshold in dB; the compressor rests at 0. With Limit on, peaks stop here", "threshold"),
        ("Ratio", "RATIO", 1.0, 20.0, 4.0, 1, "Compression ratio (not used with Limit on)", "ratio"),
        ("Attack", "ATTACK", 0.1, 100.0, 10.0, 1, "Attack in ms (not used with Limit on)", "attack"),
        ("Release", "RELEASE", 10.0, 2000.0, 100.0, 0, "Release in ms", "release"),
        ("Makeup", "MAKEUP", 0.0, 24.0, 0.0, 1, "Makeup gain in dB, into the -0.1 dB ceiling", "makeup"),
        ("Amount", "AMOUNT", 0.0, 100.0, 50.0, 0, "Character amount in percent", "amount"),
        ("Drive", "DRIVE", 0.0, 24.0, 0.0, 1, "Gain into the clipper's -0.1 dB ceiling", "drive"),
        ("Hardness", "HARDNESS", 0.0, 100.0, 70.0, 0, "100 clips only at the ceiling; lower rounds the peaks earlier", "hardness"),
        ("Output", "OUTPUT", -24.0, 24.0, 0.0, 1, "Output gain in dB, after the ceiling", "output_db"),
    ],
    "choices": [("Character", "CHARACTER", ("Off", "Tube", "Tape"), 0, "Character: Off, Tube or Tape", "character"),
                ("Loudness Target", "LUFS_TARGET", ("-6", "-8", "-10", "-14", "-16"), 3, "Loudness target in LUFS: INT turns green within 1 LU of it, orange above", "lufs_target")],
    "integer_choices": {"CHARACTER": 0.08},
    # name, identifier, default, tooltip, nitro port, position (unused by the retro look), icon
    "toggles": [
        ("Limit", "LIMIT", False, "Limiter instead of compressor", "limit_on", None, "center-peak.svg"),
        ("Clip", "CLIP_ON", False, "Clipper on", "clip_on", None, "center-peak.svg"),
        ("Delta", "DELTA", False, "Listen to only what the clipper removes", "delta", None, "ear.svg"),
        ("LUFS", "LUFS_ON", True, "Loudness meter on; switch it off and on to restart INT", "lufs_on", None, "center-peak.svg"),
    ],
    "cols": 2, "meters": {}, "vectors": 2, "display_w": 8, "display_h": 45, "revision": 1,
    "log_params": ("MONO_HZ", "HP_HZ", "LP_HZ", "LOW_HZ", "LM_HZ", "HM_HZ", "HIGH_HZ"), "log_domain": 7, "log_engine_domain": 7,
    "units": {k: 4 for k in ("MONO_HZ", "HP_HZ", "LP_HZ", "LOW_HZ", "LM_HZ", "HM_HZ", "HIGH_HZ")},
    "latency": (LATENCY, 0),
    "preflight_extra": {"recallSafety": {"canary": "runtime_magic", "arrays": []}},
}


def _k(x, row, caption, marks=None, detents=None):
    y = (8, 23, 38)[row]
    k = {"x": x, "y": y, "size": 1, "caption": caption, "caption_y": y + 9.7, "caption_h": 2.1}
    return k | ({"detents": detents} if detents else {"marks": marks})


# The hardware look (common/retro.py), positions in grid units. The sections go left to right for the hand, not as the
# sound goes: Character comes before the clipper in the sound (gen.py), but sits at the right with Output (user, 2026-12-22).
_IN, _EQ, _CP, _CL, _CH, _OU = 14, 28, 87, 135, 150, 165
SPEC["retro"] = {
    "width": 195,
    "window": (117, 4, 16, 45),                            # gain reduction and clipping: the widest window (panel.sksl)
    "extra_windows": [(2, 4, 10, 45), (184, 4, 9, 45), (166, 21, 15, 14)],    # input and output needles, loudness
    "grooves": [(x, 1, x, 52) for x in (13, 27.5, 85.5, 115.5, 134.5, 149.5, 164.5, 182.5)],
    "text": [(x, 1.0, 2.2, t) for x, t in ((_IN + 6.5, "INPUT"), (_EQ + 27.5, "EQ"), (_CP + 13.5, "COMPRESSOR"),
                                           (_CL + 6.5, "CLIPPER"), (_CH + 6.5, "CHARACTER"), (_OU + 8.5, "OUTPUT"))],
    "knobs": {
        "GAIN": _k(_IN, 0, "GAIN", ("-24", "", "+24")), "MONO_HZ": _k(_IN, 1, "MONO", ("OFF", "", "500")),
        "LOW_GAIN": _k(_EQ, 0, "LOW", ("-15", "", "+15")), "LOW_HZ": _k(_EQ, 1, "FREQ", ("30", "", "450")),
        "HP_HZ": _k(_EQ, 2, "HP", ("OFF", "", "20K")),
        "LM_GAIN": _k(_EQ + 14, 0, "LO MID", ("-15", "", "+15")), "LM_HZ": _k(_EQ + 14, 1, "FREQ", ("100", "", "2K")),
        "HM_GAIN": _k(_EQ + 28, 0, "HI MID", ("-15", "", "+15")), "HM_HZ": _k(_EQ + 28, 1, "FREQ", ("600", "", "8K")),
        "HIGH_GAIN": _k(_EQ + 42, 0, "HIGH", ("-15", "", "+15")), "HIGH_HZ": _k(_EQ + 42, 1, "FREQ", ("1.5K", "", "16K")),
        "LP_HZ": _k(_EQ + 42, 2, "LP", ("20", "", "OFF")),
        "THRESHOLD": _k(_CP, 0, "THRESHOLD", ("-60", "", "0")), "ATTACK": _k(_CP + 14, 0, "ATTACK", (".1", "", "100")),
        "RATIO": _k(_CP, 1, "RATIO", ("1", "", "20")), "RELEASE": _k(_CP + 14, 1, "RELEASE", ("10", "", "2K")),
        "MAKEUP": _k(_CP, 2, "MAKEUP", ("0", "", "24")),
        "DRIVE": _k(_CL, 0, "DRIVE", ("0", "", "24")), "HARDNESS": _k(_CL, 1, "HARDNESS", ("0", "", "100")),
        "CHARACTER": _k(_CH, 0, "TYPE", detents=("OFF", "TUBE", "TAPE")), "AMOUNT": _k(_CH, 1, "AMOUNT", ("0", "", "100")),
        "OUTPUT": _k(_OU + 2, 0, "GAIN", ("-24", "", "+24")),
    },
    "lamps": {n: {"rect": (x, 38, 7, 12), "at": (x + 3.5, 42.5), "caption": c, "caption_y": 47.7}
              for n, x, c in (("LIMIT", _CP + 17, "LIMIT"),
                              ("CLIP_ON", _CL, "CLIP"), ("DELTA", _CL + 7, "DELTA"), ("LUFS_ON", _OU + 11, "LUFS"))},
    "choosers": {"LUFS_TARGET": {"rect": (_OU + 1, 41, 9, 5), "caption": "TARGET"}},
}
