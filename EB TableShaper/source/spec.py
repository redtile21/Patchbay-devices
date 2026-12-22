# EB TableShaper's controls and panel (DESIGN.md, "Controls" and "Panel"). Same layout as EB WaveFilter's spec.py.
# Decimals: name, identifier, min, max, default, digits, tooltip, nitro port name. Values are what Nitro receives:
# Position, Spread and Mix are fractions shown as percent (unit 1), Drive, Tone and Output in dB (unit 2).
# Position must run 0..1: Bitwig's table view reads it as its index.
# Mix and Output go to mix.nitro (after the FX slot), the others to tableshaper.nitro.
SPEC = {
    "keywords": "elodea blackstar EB tableshaper wavetable waveshaper shaper distortion fold saturation morph",
    "decimals": [
        ("Position", "POSITION", 0.0, 1.0, 0.0, 1, "Where in the wavetable: the frame here is the shaping curve", "position"),
        ("Drive", "DRIVE", -24.0, 24.0, 0.0, 1, "Gain into the curve, in dB: pushes the signal further along it", "drive"),
        ("Bias", "BIAS", -1.0, 1.0, 0.0, 2, "Shifts the signal along the curve: asymmetry, even harmonics", "bias"),
        ("Spread", "SPREAD", -0.5, 0.5, 0.0, 1, "The right channel reads the table at Position + Spread: stereo shaping", "spread"),
        ("Tone", "TONE", -6.0, 6.0, 0.0, 1, "Tilt around 1 kHz before the curve, undone after: brighter or darker distortion, the same clean sound", "tone"),
        ("Mix", "MIX", 0.0, 1.0, 1.0, 1, "Dry/wet mix: the shaped signal, through the FX slot, against the input", "mix"),
        ("Output", "OUTPUT", -24.0, 12.0, 0.0, 1, "Output gain in dB", "output"),
    ],
    "units": {"POSITION": 1, "DRIVE": 2, "SPREAD": 1, "TONE": 2, "MIX": 1, "OUTPUT": 2},
    # name, identifier, items, default, tooltip, nitro port (value_inport i32)
    "choices": [
        ("Quality", "QUALITY", ("2x", "4x", "8x"), 1, "Oversampling: more is less aliasing (folds need it most) and more CPU. The delay is the same at every setting", "quality"),
    ],
    # name, identifier, default, tooltip, nitro port, (unused), Bitwig device icon, label style (1: icon only,
    # 2: icon and title)
    "toggles": [
        ("Auto Gain", "AUTOGAIN", True, "Auto Gain: matches the output's loudness to the input's (over 0.3 s, at most +24 dB). Measured before the FX slot", "autogain", None, "equals.svg", 1),
    ],
    "chooser_style": 0,
    # The panel (tableshaper_document.native_panel), in grid units, as EB WaveFilter's: the display (the table in 3D
    # over the scope, eight tiles of 8), the shaper's knobs in two columns, then the output column. Knobs are 19 x 15
    # (Bitwig's LARGE titled knob).
    "panel": {"width": 132, "sections": [
        (0, 0, 66, 53, [("table", 1, 1, 64, 26), ("scope", 1, 28, 64, 24)]),
        (67, 0, 43, 53, [("knob", "Position", 2, 1), ("knob", "Drive", 22, 1),
                         ("knob", "Bias", 2, 18), ("knob", "Spread", 22, 18),
                         ("knob", "Tone", 2, 35), ("chooser", "Quality", 22, 40, 19, 5)]),
        (111, 0, 21, 53, [("fx", 1, 1, 19, 8), ("knob", "Mix", 1, 12), ("knob", "Output", 1, 29),
                          ("toggle", "Auto Gain", 8, 46, 5, 5)]),
    ],
    # Each section's F1 help ID (eb.tableshaper.<name>).
    "section_help": ("display", "shaper", "out")},
    "meters": {"in": False, "out": False}, "vectors": 2,
    "revision": 3,
}
