"""Build the EB BlackStrip Lite factory presets from templates/Init.bwpreset, as EB Enhance's builder does.

Init.bwpreset was saved from Bitwig at default settings; only its values and name are changed. Save a new Init (and
rebuild) whenever the device's controls or panel change: every run checks that Init still matches the built device.

    python3 make_presets.py [OUT_DIR]     # default: this folder; needs the blueprint's bwmodule-parser and a build
"""
from __future__ import annotations

import copy
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "source"))
from spec import SPEC  # noqa: E402

PARSER = Path(os.environ.get("BLUEPRINT", Path.home() / "dev/bitwig-devices-blueprint")) \
    / "tools/document_codec/target/release/bwmodule-parser"
DEVICE = HERE.parent / "build/EB BlackStrip Lite.bwdevice"
VALUE_FIELDS = ("value#310", "#303", "value#816", "value#627")      # knob, toggle, stepped knob, chooser
CHOICES = {c[1]: c[2] for c in SPEC["choices"]}
RANGES = {d[1]: d[2:4] for d in SPEC["decimals"]}
DEFAULTS = {d[1]: d[4] for d in SPEC["decimals"]} | {c[1]: c[3] for c in SPEC["choices"]} | {t[1]: t[2] for t in SPEC["toggles"]}

# name -> values, frequencies in Hz; anything left out stays at its default. Set for a track peaking at about -6 dBFS and
# matched in loudness to the strip bypassed (test_presets.py). Output stays at 0 so the ceiling stays at -0.1 dBFS.
PRESETS = {
    "Default": {},
    "Vocal": {"HP_HZ": 90, "LM_GAIN": -2.5, "LM_HZ": 300, "HM_GAIN": 2, "HM_HZ": 3500, "HIGH_GAIN": 2, "HIGH_HZ": 11000,
              "THRESHOLD": -17, "RATIO": 3, "ATTACK": 8, "RELEASE": 120, "MAKEUP": 6, "CHARACTER": "Tube", "AMOUNT": 30},
    "Drums": {"MONO_HZ": 100, "HP_HZ": 28, "LOW_GAIN": 2, "LOW_HZ": 70, "LM_GAIN": -2.5, "LM_HZ": 400, "HIGH_GAIN": 2, "HIGH_HZ": 9000,
              "THRESHOLD": -16, "RATIO": 4, "ATTACK": 30, "RELEASE": 100, "MAKEUP": 1, "CHARACTER": "Tape", "AMOUNT": 35,
              "CLIP_ON": True, "DRIVE": 1.5, "HARDNESS": 80},
    "Bass": {"MONO_HZ": 120, "HP_HZ": 30, "LOW_GAIN": 1.5, "LOW_HZ": 80, "LM_GAIN": -2, "LM_HZ": 250, "HM_GAIN": 2, "HM_HZ": 900,
             "THRESHOLD": -13, "RATIO": 4, "ATTACK": 20, "RELEASE": 150, "MAKEUP": 6.5, "CHARACTER": "Tube", "AMOUNT": 40,
             "CLIP_ON": True, "HARDNESS": 60},
    "Leads": {"HP_HZ": 120, "LM_GAIN": -2, "LM_HZ": 400, "HM_GAIN": 2, "HM_HZ": 3000, "HIGH_GAIN": 1.5, "HIGH_HZ": 10000,
              "THRESHOLD": -12, "RATIO": 3, "ATTACK": 15, "RELEASE": 120, "MAKEUP": 5.5, "CHARACTER": "Tube", "AMOUNT": 35},
    "Pads": {"MONO_HZ": 200, "HP_HZ": 120, "LM_GAIN": -2.5, "LM_HZ": 350, "HIGH_GAIN": 2, "HIGH_HZ": 10000,
             "THRESHOLD": -16, "RATIO": 2, "ATTACK": 30, "RELEASE": 300, "MAKEUP": 5.5, "CHARACTER": "Tape", "AMOUNT": 35},
    "Guitar": {"HP_HZ": 80, "LM_GAIN": -2.5, "LM_HZ": 250, "HM_GAIN": 2, "HM_HZ": 3000, "HIGH_GAIN": 1.5, "HIGH_HZ": 10000,
               "THRESHOLD": -15, "RATIO": 3, "ATTACK": 15, "RELEASE": 150, "MAKEUP": 3, "CHARACTER": "Tape", "AMOUNT": 30},
    "Bus": {"MONO_HZ": 100, "HP_HZ": 20, "LOW_GAIN": 1, "LOW_HZ": 60, "LM_GAIN": -1, "LM_HZ": 350, "HIGH_GAIN": 1, "HIGH_HZ": 12000,
            "THRESHOLD": -14, "RATIO": 2, "ATTACK": 30, "RELEASE": 150, "MAKEUP": 1.5, "CHARACTER": "Tape", "AMOUNT": 20,
            "CLIP_ON": True, "HARDNESS": 90},
}


def fields(o):
    return o["Object"]["fields"] if "Object" in o else o["fields"]


def decode(path):
    return json.loads(subprocess.run([str(PARSER), "to-json", str(path)], check=True, capture_output=True, text=True).stdout)


def meta_of(doc):
    return doc["body"]["fields"]["#5153"]["value"]["fields"]


def states(doc):
    return [fields(c) for c in meta_of(doc)["#164"]["value"]["fields"]["child_presets#524"]["value"]]


def value_field(f):
    return next((k for k in VALUE_FIELDS if k in f), None)


def values_of(doc):
    """identifier -> value, as saved (frequencies as ln(Hz))"""
    return {f["identifier#697"]["value"]: f[k]["value"] for f in states(doc) if (k := value_field(f))}


def stored(name, ident, v):
    """A recipe's value as the preset stores it."""
    if ident in CHOICES:
        return CHOICES[ident].index(v)
    if ident not in RANGES:
        return bool(v)
    v = math.log(v) if ident in SPEC["log_params"] else float(v)
    lo, hi = RANGES[ident]
    if not lo <= v <= hi:
        raise SystemExit(f"{name}: {ident} is outside its range")
    return v


def check_template(doc):
    got = values_of(doc)
    off = [i for i, v in DEFAULTS.items() if i not in got or abs(got[i] - v) > 1e-6]
    if off or set(got) - set(DEFAULTS):
        raise SystemExit(f"templates/Init.bwpreset isn't at the device's defaults: {off or set(got) - set(DEFAULTS)}")
    dev = decode(DEVICE)["body"]["fields"]
    built = {fields(c)["preset_identifier#701"]["value"]: fields(c)["#16316"]["value"]
             for c in dev["child_components#173"]["value"] if "#16316" in fields(c)}
    if {f["identifier#697"]["value"]: f["#16331"]["value"] for f in states(doc) if "#16331" in f} != built \
            or meta_of(doc)["revision#13648"]["value"] != dev["device_revision#13647"]["value"] \
            or meta_of(doc)["#153"]["value"] != dev["device_UUID#385"]["value"]:
        raise SystemExit("templates/Init.bwpreset was saved from another version of the device: save a new one")


def build(template, name, recipe):
    doc = copy.deepcopy(template)
    meta_of(doc)["preset_name#4830"]["value"] = name
    left = {i: stored(name, i, v) for i, v in recipe.items()}
    for f in states(doc):
        i = f["identifier#697"]["value"]
        if i in left:
            f[value_field(f)]["value"] = left.pop(i)
    if left:
        raise SystemExit(f"{name}: the template has no {sorted(left)}")
    return doc


def main(out_dir=HERE):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    template = decode(HERE / "templates/Init.bwpreset")
    check_template(template)
    with TemporaryDirectory() as tmp:
        for name, recipe in PRESETS.items():
            src, dst = Path(tmp) / f"{name}.json", out / f"{name}.bwpreset"
            doc = build(template, name, recipe)
            src.write_text(json.dumps(doc))
            subprocess.run([str(PARSER), "from-json", str(src), str(dst)], check=True, capture_output=True)
            back = decode(dst)
            if values_of(back) != values_of(doc) or meta_of(back)["preset_name#4830"]["value"] != name:
                raise SystemExit(f"{name}: the written preset doesn't read back the same")
            print("built", name)
    print("PRESETS_OK")


if __name__ == "__main__":
    main(*sys.argv[1:])
