from modes import LATENCY

# name, identifier, min, max, default, digits, tooltip, nitro port name
SPEC = {
    "shared_frame": True,  # eb-unit/frame.sksl (captions, letters) is prepended to panel.sksl
    "keywords": "elodea blackstar EB enhance enhancer soundbetterizer multiband compressor saturation maximizer one knob",
    "decimals": [
        ("Amount", "AMOUNT", 0.0, 100.0, 30.0, 0, "How much: compression, saturation, drive, width and level all rise together; 60% is the mode as voiced, above pushes harder", "amount"),
        ("Mix", "MIX", 0.0, 100.0, 100.0, 0, "Dry/wet mix in percent", "mix"),
        ("Output", "OUTPUT", -24.0, 12.0, 0.0, 1, "Output gain in dB", "output"),
    ],
    "cols": 2, "display_w": 60,
    # Amount is the big knob (size 3, placed by build.py over the top of both columns); Mix and Output sit under it,
    # the mode chooser under them across both columns, the Punch and 4x switches at the bottom. Rows are in pitch_y (12) units from the first control row.
    "knob_pos": [(0, 0), (0, 22 / 12), (1, 22 / 12)],
    "big_knob": ("Amount", 3, 25, 22),  # title, native size (0 small, 1 normal, 2 large, 3 huge), width, height in grid units
    "big_knob_cap": (7.57, 5.75),  # metal cap centre y and radius inside the big knob rect, grid units (measured on a screenshot: covers the native body and its pointer)
    "knob_size": 1, "knob_w": 15, "knob_h": 12, "pitch_x": 16, "pitch_y": 12, "row0": 0, "chooser_style": 0, "revision": 15,
    # Option cells (shared frame): (column, row, title, controls[, width])
    "cells": [(0, 34 / 12, 'MODE', ['MODE'], 31)],
    # the whole device is modes.LATENCY samples late at every setting and sample rate; declared to Bitwig (unit 0: samples)
    "latency": (LATENCY, 0),
    "preflight_extra": {"recallSafety": {"canary": "runtime_magic", "arrays": []}},
    "meters": {}, "vectors": 2, "display_h": 51,
    "choices": [
        ("Mode", "MODE", ("Smooth", "Tone", "Heavy", "Mids"), 0,
         "Smooth: every band compressed, lows lifted and narrowed, mids widened. Tone: a gain lift per band into a soft master compressor. Heavy: every band driven hard. Mids: only the mids, driven, into a limiter", "mode"),
    ],
    # name, identifier, default, tooltip, nitro port, (column, y, width), Bitwig device icon, label style (2: icon and title);
    # icon toggles are borderless and light up orange when on
    "toggles": [
        ("Punch", "PUNCH", False, "For drums: compressor attacks of 15-30 ms and less limiter push, so hits keep their attack. A little quieter. Off suits bass and instruments", "punch", (0, 46, 15), "instant.svg", 2),
        ("4x", "OVERSAMPLING", False, "4x oversampling on the saturation instead of 2x: cleaner highs when Amount is pushed (most audible in Tone), more CPU, the same delay", "os4", (1, 46, 15), "sample-rate.svg", 2),
    ],
}
