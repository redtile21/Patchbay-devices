"""Build EB WaveFilter's factory presets from templates/Init.bwpreset, each with its table inside (how: common/presets.py).
Init was saved from Bitwig with the default table (LP-BP-HP 12dB, loaded from the installed tables folder).

    python3 make_presets.py [OUT_DIR]   # default: this folder; needs the blueprint's bwmodule-parser
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "common"))
import presets  # noqa: E402

PHASES = ("Min Phase", "Table Phase")

# name -> table and values; anything left out stays at its default (Position 0, Cutoff 1 kHz, Depth 100, Resonance 0,
# Mix 100, Output 0, Invert off, Auto Gain on, Min Phase). Cutoff in Hz, the rest as shown on the knobs (percent).
PRESETS = {
    "Init": {"table": "LP-BP-HP 12dB"},
    "Clean to Driven LP": {"table": "Clean to Driven LP", "FREQ": 800, "RES": 15},
    "Neuro Bass": {"table": "Neuro Notches", "FREQ": 250, "RES": 30, "POSITION": 25},
    "Morphing Flanger": {"table": "Flanger Sweep", "FREQ": 400, "RES": 20, "POSITION": 30},
    "Formant Filter": {"table": "Formant AEIOU", "FREQ": 400, "RES": 20},
}
PERCENT = {"POSITION", "DEPTH", "RES", "MIX"}


def stored(ident, value):
    """What the preset stores: ln(Hz) for Cutoff (its LOG domain), fractions for percent, dB as is."""
    if ident == "FREQ":
        return math.log(value)
    return value / 100.0 if ident in PERCENT else float(value)


def main(out_dir=HERE):
    presets.table_presets(PRESETS, HERE, out_dir, stored, {"PHASE": PHASES}, HERE.parent / "build/EB WaveFilter.bwdevice")


if __name__ == "__main__":
    main(*sys.argv[1:])
