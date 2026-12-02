# name, identifier, min, max, default, digits, tooltip, nitro port name
SPEC = {
    "keywords": "elodea blackstar EB soundbetterizer enhancer multiband compressor saturation maximizer one knob",
    "decimals": [
        ("Amount", "AMOUNT", 0.0, 100.0, 30.0, 0, "How much: compression, saturation, drive, width and level all rise together; 60% is the mode as voiced, above pushes harder", "amount"),
        ("Mix", "MIX", 0.0, 100.0, 100.0, 0, "Dry/wet mix in percent", "mix"),
        ("Output", "OUTPUT", -24.0, 12.0, 0.0, 1, "Output gain in dB", "output"),
    ],
    "cols": 2, "display_w": 60,
    # Amount is the big knob (size 3, placed by build.py over the top of both columns); Mix and Output sit under it,
    # the mode chooser under them across both columns. Rows are in pitch_y (12) units from the first control row.
    "knob_pos": [(0, 0), (0, 23 / 12), (1, 23 / 12)],
    "big_knob": ("Amount", 3, 25, 22),  # title, native size (0 small, 1 normal, 2 large, 3 huge), width, height in grid units
    "big_knob_cap": (7.57, 5.75),  # metal cap centre y and radius inside the big knob rect, grid units (measured on a screenshot: covers the native body and its pointer)
    "knob_size": 1, "knob_w": 15, "knob_h": 12, "pitch_x": 16, "pitch_y": 12, "row0": 0, "chooser_style": 0, "revision": 10,
    # Option cells (shared frame): (column, row, title, controls[, width])
    "cells": [(0, 35 / 12, 'MODE', ['MODE'], 31)],
    "meters": {}, "vectors": 2, "display_h": 51,
    "choices": [
        ("Mode", "MODE", ("Smooth", "Tone", "Heavy", "Mids"), 0,
         "Smooth: every band compressed, lows lifted and narrowed, mids widened. Tone: a gain lift per band into a soft master compressor. Heavy: every band driven hard. Mids: only the mids, driven, into a limiter", "mode"),
    ],
}
