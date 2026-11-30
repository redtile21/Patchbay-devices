# name, identifier, min, max, default, digits, tooltip, nitro port name
SPEC = {
    "keywords": "elodea blackstar EB soundbetterizer enhancer multiband compressor saturation maximizer one knob",
    "decimals": [
        ("Amount", "AMOUNT", 0.0, 100.0, 50.0, 0, "How much: compression, saturation, width and clipping all rise together", "amount"),
        ("Drive", "DRIVE", 0.0, 200.0, 100.0, 0, "Scales the saturation and clipper drive (100% is the voicing as designed)", "drive"),
        ("Mix", "MIX", 0.0, 100.0, 100.0, 0, "Dry/wet mix in percent", "mix"),
        ("Output", "OUTPUT", -24.0, 12.0, 0.0, 1, "Output gain in dB", "output"),
    ],
    "cols": 2, "display_w": 60,
    "knob_pos": [(0, 0), (1, 0), (0, 1), (1, 1)],
    "knob_size": 1, "knob_w": 15, "knob_h": 12, "pitch_x": 16, "pitch_y": 12, "row0": 0, "chooser_style": 0, "revision": 1,
    # Option cells (shared frame): (column, row, title, controls[, width])
    "cells": [(0, 2, 'MODE', ['MODE']), (1, 2, 'MATCH', ['MATCH'])],
    "meters": {}, "vectors": 2, "display_h": 51,
    "choices": [
        ("Mode", "MODE", ("Glue", "Punch", "Air", "Loud"), 0,
         "Glue: gentle and even. Punch: slower attack on the lows and mids, more low end. Air: brighter and wider top. Loud: fast and heavy, clipper pushed", "mode"),
    ],
    # name, identifier, default, tooltip, nitro port, (column, y, width), icon
    "toggles": [
        ("Match", "MATCH", True, "Match: keep the output as loud as the input, so you hear the change and not just more level", "match_on", None, "equals.svg"),
    ],
}
