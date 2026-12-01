# name, identifier, min, max, default, digits, tooltip, nitro port name
SPEC = {
    "keywords": "elodea blackstar EB soundbetterizer enhancer multiband compressor saturation maximizer one knob",
    "decimals": [
        ("Amount", "AMOUNT", 0.0, 100.0, 30.0, 0, "How much: compression, saturation, width and level all rise together; 60% is the mode as voiced, above pushes harder", "amount"),
        ("Drive", "DRIVE", 0.0, 100.0, 40.0, 0, "Saturation and limiter drive (40% is the voicing as designed, 80% doubles it)", "drive"),
        ("Mix", "MIX", 0.0, 100.0, 100.0, 0, "Dry/wet mix in percent", "mix"),
        ("Output", "OUTPUT", -24.0, 12.0, 0.0, 1, "Output gain in dB", "output"),
    ],
    "cols": 2, "display_w": 60,
    "knob_pos": [(0, 0), (1, 0), (0, 1), (1, 1)],
    "knob_size": 1, "knob_w": 15, "knob_h": 12, "pitch_x": 16, "pitch_y": 12, "row0": 0, "chooser_style": 0, "revision": 3,
    # Option cells (shared frame): (column, row, title, controls[, width])
    "cells": [(0, 2, 'MODE', ['MODE']), (1, 2, 'MATCH', ['MATCH'])],
    "meters": {}, "vectors": 2, "display_h": 51,
    "choices": [
        ("Mode", "MODE", ("Smooth", "Tone", "Heavy", "Mids"), 0,
         "Smooth: every band compressed, lows lifted and narrowed, mids widened. Tone: a gain lift per band into a soft master compressor. Heavy: every band driven hard. Mids: only the mids, driven, into a limiter", "mode"),
    ],
    # name, identifier, default, tooltip, nitro port, (column, y, width), icon
    "toggles": [
        ("Match", "MATCH", True, "Match: keep the output as loud as the input, so you hear the change and not just more level", "match_on", None, "equals.svg"),
    ],
}
