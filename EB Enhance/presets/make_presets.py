"""Build the EB Enhance factory presets from templates/Init.bwpreset (how: common/presets.py).

    python3 make_presets.py [OUT_DIR]     # default: this folder; needs the blueprint's bwmodule-parser
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "common"))
import presets  # noqa: E402

MODES = ("Smooth", "Tone", "Heavy", "Mids")
RENAMED = {"MODE": "MODE_STEP"}      # 1.0.1: templates/Init was saved from 1.0.0, whose Mode could not open 0.9 projects
REVISION = 17

# name -> values; anything left out stays at its default (Amount 30, Mix 100, Output 0, Smooth, Punch and 4x off)
PRESETS = {
    "Drum Bus": {"MODE": "Heavy", "AMOUNT": 40, "MIX": 70, "PUNCH": True},
    "Vocal Lift": {"MODE": "Mids", "AMOUNT": 35},
    "Bass Fatten": {"MODE": "Tone", "AMOUNT": 45},
    "Pad Widen": {"MODE": "Tone", "AMOUNT": 50, "OVERSAMPLING": True},
    "Mix Glue": {"MODE": "Smooth", "AMOUNT": 20, "MIX": 50},
    "Loud & Proud": {"MODE": "Smooth", "AMOUNT": 75},
}


def main(out_dir=HERE):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    template = presets.decode(HERE / "templates/Init.bwpreset")
    for name, values in {"Init": {}, **PRESETS}.items():
        doc = presets.build(template, name, values, choices={"MODE": MODES})
        presets.meta_of(doc)["revision#13648"]["value"] = REVISION
        for f in presets.states(doc):
            ident = f["identifier#697"]
            ident["value"] = RENAMED.get(ident["value"], ident["value"])
        presets.write(doc, out / f"{name}.bwpreset")
        print("built", name)


if __name__ == "__main__":
    main(*sys.argv[1:])
