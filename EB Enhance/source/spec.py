from modes import LATENCY

# name, identifier, min, max, default, digits, tooltip, nitro port name
SPEC = {
    "shared_frame": "retro.sksl",  # eb-unit/frame.sksl and retro.sksl are prepended to panel.sksl
    "keywords": "elodea blackstar EB enhance enhancer soundbetterizer multiband compressor saturation maximizer one knob",
    "decimals": [
        ("Amount", "AMOUNT", 0.0, 100.0, 30.0, 0, "How much: compression, saturation, drive, width and level all rise together; 60% is the mode as voiced, above pushes harder", "amount"),
        ("Mix", "MIX", 0.0, 100.0, 100.0, 0, "Dry/wet mix in percent", "mix"),
        ("Output", "OUTPUT", -24.0, 12.0, 0.0, 1, "Output gain in dB", "output"),
    ],
    "cols": 2, "display_w": 56,
    # Amount is the big knob (size 3, placed by build.py over the top of both columns); Mix and Output sit under it,
    # the mode chooser under them across both columns, the Punch and 4x switches at the bottom. Rows are in pitch_y (12) units from the first control row.
    "knob_pos": [(0, 0), (0, 22 / 12), (1, 22 / 12)],
    "big_knob": ("Amount", 3, 25, 22),  # title, native size (0 small, 1 normal, 2 large, 3 huge), width, height in grid units
    "big_knob_cap": (7.57, 5.75),  # metal cap centre y and radius inside the big knob rect, grid units (measured on a screenshot: covers the native body and its pointer)
    "knob_size": 1, "knob_w": 15, "knob_h": 12, "pitch_x": 16, "pitch_y": 12, "row0": 0, "chooser_style": 0, "revision": 18, "stepped_suffix": "_STEP",
    "integer_choices": {"MODE": 0.08},
    # Option cells (shared frame): (column, row, title, controls[, width])
    "cells": [(0, 34 / 12, 'MODE', ['MODE'], 31)],
    # the whole device is modes.LATENCY samples late at every setting and sample rate; declared to Bitwig (unit 0: samples)
    "latency": (LATENCY, 0),
    "preflight_extra": {"recallSafety": {"canary": "runtime_magic", "arrays": []}},
    "meters": {}, "vectors": 2, "display_h": 45,
    # The hardware look (common/retro.py, in patchbay-mods): positions in grid units. Left to right: input, how much and
    # how, the bands' reduction, mix and level, output.
    "retro": {
        "width": 137,
        "window": (37, 4, 56, 45),
        "extra_windows": [(2, 4, 10, 45), (126, 4, 9, 45)],   # input and output meters: narrower than 0.2105 is the output
        "grooves": [(13.5, 1, 13.5, 52), (35, 1, 35, 52), (95, 1, 95, 52), (124, 1, 124, 52)],
        "knobs": {
            "AMOUNT": {"x": 15, "y": 5, "size": 2, "caption": "AMOUNT", "caption_y": 19.4, "caption_h": 2.9, "marks": ("0", "60", "100")},
            "MODE": {"x": 18, "y": 31, "size": 1, "caption": "MODE", "caption_y": 40.7, "caption_h": 2.1, "detents": ("SMOOTH", "TONE", "HEAVY", "MIDS")},
            "MIX": {"x": 96, "y": 9, "size": 1, "caption": "MIX", "caption_y": 18.7, "caption_h": 2.1, "marks": ("0", "", "100")},
            "OUTPUT": {"x": 110, "y": 9, "size": 1, "caption": "OUTPUT", "caption_y": 18.7, "caption_h": 2.1, "marks": ("-24", "", "+12")},
        },
        "lamps": {
            "PUNCH": {"rect": (96, 31, 9, 12), "at": (100.5, 35.5), "caption": "PUNCH", "caption_y": 41.7},
            "OVERSAMPLING": {"rect": (105, 31, 9, 12), "at": (109.5, 35.5), "caption": "4X", "caption_y": 41.7},
            "MATCH": {"rect": (114, 31, 9, 12), "at": (118.5, 35.5), "caption": "MATCH", "caption_y": 41.7},
        },
    },
    "choices": [
        ("Mode", "MODE", ("Smooth", "Tone", "Heavy", "Mids"), 0,
         "Smooth: every band compressed, lows lifted and narrowed, mids widened. Tone: a gain lift per band into a soft master compressor. Heavy: every band driven hard. Mids: only the mids, driven, into a limiter", "mode"),
    ],
    # name, identifier, default, tooltip, nitro port, (column, y, width), Bitwig device icon, label style (2: icon and title);
    # icon toggles are borderless and light up orange when on
    "toggles": [
        ("Punch", "PUNCH", False, "For drums: compressor attacks of 15-30 ms and less limiter push, so hits keep their attack. A little quieter. Off suits bass and instruments", "punch", (0, 46, 15), "instant.svg", 2),
        ("4x", "OVERSAMPLING", False, "4x oversampling on the saturation instead of 2x: cleaner highs when Amount is pushed (most audible in Tone), more CPU, the same delay", "os4", (1, 46, 15), "sample-rate.svg", 2),
        ("Match", "MATCH", False, "Turns the result down to the loudness of the sound coming in, so that switching the device off and on compares the sound and not the level", "level_match", (1, 46, 15), "equals.svg", 2),
    ],
}
