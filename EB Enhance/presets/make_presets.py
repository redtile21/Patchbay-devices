"""Build the EB Enhance factory presets from templates/Init.bwpreset.

Bitwig stores a device preset as the full device state (values plus the panel's display data), so presets are not built
from scratch: Init.bwpreset was saved from Bitwig at default settings and only its values and name are changed.
Save a new Init (and rebuild) whenever the device's controls or panel change, so presets carry the current panel.

    python3 make_presets.py [OUT_DIR]     # default: this folder; needs the blueprint's bwmodule-parser
"""
from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
PARSER = Path(os.environ.get("BLUEPRINT", Path.home() / "dev/bitwig-devices-blueprint")) \
    / "tools/document_codec/target/release/bwmodule-parser"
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


def fields(o):
    return o["Object"]["fields"] if "Object" in o else o["fields"]


def build(template, name, values):
    doc = copy.deepcopy(template)
    meta = doc["body"]["fields"]["#5153"]["value"]["fields"]
    meta["preset_name#4830"]["value"] = name
    meta["revision#13648"]["value"] = REVISION
    left = dict(values)
    for cp in meta["#164"]["value"]["fields"]["child_presets#524"]["value"]:
        f = fields(cp)
        ident = f["identifier#697"]["value"]
        f["identifier#697"]["value"] = RENAMED.get(ident, ident)
        if ident not in left:
            continue
        v = left.pop(ident)
        if "value#310" in f:
            f["value#310"]["value"] = float(v)
        elif "#303" in f:
            f["#303"]["value"] = bool(v)
        elif "value#816" in f:            # a stepped knob (Bitwig 6 saves it as an index byte)
            f["value#816"]["value"] = MODES.index(v)
        elif "value#627" in f:            # a dropdown (Inits saved before 1.0's hardware look)
            f["value#627"]["value"] = MODES.index(v)
        else:
            raise SystemExit(f"{name}: {ident} has no value field")
    if left:
        raise SystemExit(f"{name}: no parameter {sorted(left)} in the template")
    return doc


def main(out_dir=HERE):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    template = json.loads(subprocess.run([str(PARSER), "to-json", str(HERE / "templates/Init.bwpreset")],
                                         check=True, capture_output=True, text=True).stdout)
    with TemporaryDirectory() as tmp:
        for name, values in {"Init": {}, **PRESETS}.items():
            src = Path(tmp) / f"{name}.json"
            src.write_text(json.dumps(build(template, name, values)))
            subprocess.run([str(PARSER), "from-json", str(src), str(out / f"{name}.bwpreset")], check=True, capture_output=True)
            print("built", name)


if __name__ == "__main__":
    main(*sys.argv[1:])
