"""Build EB TableShaper's factory presets (preset_list.py) from templates/Init.bwpreset, each with its table inside (how:
common/presets.py). Init was saved from Bitwig with one of our tables dropped on the table view (Soft to Fold, from ../tables).

    python3 make_presets.py [OUT_DIR]   # default: this folder; needs the blueprint's bwmodule-parser
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "common")]
import presets  # noqa: E402
from preset_list import PRESETS, QUALITY  # noqa: E402

PERCENT = {"POSITION", "SPREAD", "MIX"}


def stored(ident, value):
    """What the preset stores: fractions for percent, dB and Bias as is."""
    return value / 100.0 if ident in PERCENT else float(value)


def main(out_dir=HERE):
    presets.table_presets(PRESETS, HERE, out_dir, stored, {"QUALITY": QUALITY}, HERE.parent / "build/EB TableShaper.bwdevice")


if __name__ == "__main__":
    main(*sys.argv[1:])
