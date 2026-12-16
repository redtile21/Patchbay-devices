"""EB TableShaper's factory presets: name -> table and settings, in the knobs' units (Position, Spread and Mix in
percent, Drive, Tone and Output in dB, Bias as shown, Quality as its item). Anything left out stays at its default
(Position 0 %, Drive 0 dB, Bias 0, Spread 0 %, Tone 0 dB, Mix 100 %, Output 0 dB, Quality 4x, Auto Gain on).
Read by make_presets.py and by source/test_dsp.py (presets: each one's aliasing and level in ref.py)."""

PRESETS = {
    "Init": {"table": "Soft to Fold"},
    "Warm Tube": {"table": "Tube Asym", "POSITION": 40, "DRIVE": 6, "TONE": -2},
    "Fuzz Box": {"table": "Hard to Square", "POSITION": 75, "DRIVE": 12, "TONE": 2},
    "Wavefolder": {"table": "Soft to Fold", "POSITION": 70, "DRIVE": 3},
    "Stereo Folds": {"table": "Soft to Fold", "POSITION": 60, "SPREAD": 15},
    "Sine Folder": {"table": "Sine Fold", "POSITION": 35},
    "Octave Up": {"table": "Rectifier", "POSITION": 100, "MIX": 50},
    "Harmonic Morph": {"table": "Harmonic Morph", "POSITION": 15},
    "Bit Crusher": {"table": "Bit Steps", "POSITION": 75, "QUALITY": "8x"},   # the steps alias: -67 dB at 4x
}

# the model's parameter for each identifier, and the factor from the knob's unit
MODEL = {"POSITION": ("position", 0.01), "DRIVE": ("drive", 1.0), "BIAS": ("bias", 1.0), "SPREAD": ("spread", 0.01),
         "TONE": ("tone", 1.0), "MIX": ("mix", 0.01), "OUTPUT": ("output", 1.0)}
QUALITY = ("2x", "4x", "8x")
