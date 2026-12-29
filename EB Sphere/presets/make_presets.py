"""Build EB Sphere's presets from the built device and EB Enhance's Init.

A preset Bitwig saves is the same for every EB device apart from the device's name, UUID and revision and the list of its
knobs' values and drawings. So no Init saved from EB Sphere is needed: EB Enhance's saved one is the shell. Every run
first proves that on EB BlackStrip Lite: this code must make exactly the Init Bitwig saved for it (its tags apart).

    python3 make_presets.py [OUT_DIR]     # default: this folder; needs the blueprint's bwmodule-parser and a build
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
sys.path.insert(0, str(HERE))
from presets import PRESETS  # noqa: E402

REPO = HERE.parents[1]
PARSER = Path(os.environ.get("BLUEPRINT", Path.home() / "dev/bitwig-devices-blueprint")) \
    / "tools/document_codec/target/release/bwmodule-parser"
DEVICE = HERE.parent / "build/EB Sphere.bwdevice"
SHELL = REPO / "EB Enhance/presets/templates/Init.bwpreset"
LITE = REPO / "EB BlackStrip Lite/presets/templates/Init.bwpreset", REPO / "Bitwig-6.1.10/EB BlackStrip Lite.bwdevice"
VALUE_FIELDS = ("value#310", "#303", "value#816", "value#627")      # knob, toggle, stepped knob, chooser


def decode(path):
    return json.loads(subprocess.run([str(PARSER), "to-json", str(path)], check=True, capture_output=True, text=True).stdout)


def meta_of(doc):
    return doc["body"]["fields"]["#5153"]["value"]["fields"]


def child_list(doc):
    return meta_of(doc)["#164"]["value"]["fields"]["child_presets#524"]


def states(doc):
    return [c["Object"]["fields"] for c in child_list(doc)["value"]]


def values_of(doc):
    """identifier -> value, as saved"""
    return {f["identifier#697"]["value"]: f[k]["value"] for f in states(doc) for k in VALUE_FIELDS if k in f}


def init(shell, device):
    """The device at its defaults, as Bitwig saves it."""
    doc, body = copy.deepcopy(shell), device["body"]["fields"]
    kids = []

    def keep(cid, ident, **rest):
        kids.append({"Object": {"class_id": cid, "class_name": "", "fields": {
            "identifier#697": {"type": "String", "value": ident}, **rest}}})
    for c in body["child_components#173"]["value"]:
        o = c.get("Object", c)
        f = o["fields"]
        ident = f.get("preset_identifier#701", {}).get("value")
        if not ident:
            continue
        now = next((q["value"] for k, q in f.items() if k.startswith("value#")), None)
        if o["class_id"] == 5512:
            keep(5516, ident, **{"#16331": {"type": "String", "value": f["#16316"]["value"]}})
        elif o["class_id"] == 289:
            keep(133, ident, **{"value#310": {"type": "Double", "value": now}})
        elif o["class_id"] == 87:
            keep(127, ident, **{"#303": {"type": "Bool", "value": now}})
        elif o["class_id"] == 394:
            keep(393, ident, **{"value#816": {"type": "Byte", "value": now}})
        elif o["class_id"] == 180:
            keep(247, ident, **{"value#627": {"type": "Byte", "value": now},
                                "is_legacy_preset_with_index_as_value#2003": {"type": "Bool", "value": False}})
        else:
            raise SystemExit(f"don't know how Bitwig saves {ident} (class {o['class_id']})")
    m, t = meta_of(doc), doc["metadata"]["fields"]
    m["#154"]["value"] = t["device_name"]["value"] = body["device_name#386"]["value"]
    m["#153"]["value"] = t["device_id"]["value"] = body["device_UUID#385"]["value"]
    t["referenced_device_ids"]["value"] = [body["device_UUID#385"]["value"]]
    m["revision#13648"]["value"] = body["device_revision#13647"]["value"]
    child_list(doc)["value"] = kids
    return doc


def prove(shell):
    saved = decode(LITE[0])
    made = init(shell, decode(LITE[1]))
    for doc in (saved, made):          # what the user typed when saving, and the file offset that follows from its length
        meta_of(doc)["keywords#162"]["value"] = meta_of(doc)["preset_category#161"]["value"] = ""
        doc["metadata"]["fields"]["tags"]["value"] = doc["metadata"]["fields"]["preset_category"]["value"] = ""
        doc["header"]["object_offset"] = 0
        meta_of(doc)["revision#13648"]["value"] = 0        # Lite 0.1.1 has the same controls and panel
    if made != saved:
        raise SystemExit("this code no longer makes the Init that Bitwig saved for EB BlackStrip Lite")


def main(out_dir=HERE):
    out, shell = Path(out_dir), decode(SHELL)
    out.mkdir(parents=True, exist_ok=True)
    prove(shell)
    device = decode(DEVICE)
    template = init(shell, device)
    limits = {}
    for c in device["body"]["fields"]["child_components#173"]["value"]:
        f = c.get("Object", c)["fields"]
        t = f.get("value_type#702", {}).get("value", {}).get("fields", {})
        lo, hi = (next((q["value"] for k, q in t.items() if k.startswith(n)), None) for n in ("min#", "max#"))
        if lo is not None:
            limits[f["preset_identifier#701"]["value"]] = lo, hi
    with TemporaryDirectory() as tmp:
        for name, recipe in PRESETS.items():
            doc, left = copy.deepcopy(template), dict(recipe)
            meta_of(doc)["preset_name#4830"]["value"] = name
            for f in states(doc):
                i = f["identifier#697"]["value"]
                if i in left:
                    v = left.pop(i)
                    if "#303" in f:
                        f["#303"]["value"] = bool(v)
                    elif limits[i][0] <= v <= limits[i][1]:
                        f["value#310"]["value"] = float(v)
                    else:
                        raise SystemExit(f"{name}: {i} is outside its range")
            if left:
                raise SystemExit(f"{name}: the device has no {sorted(left)}")
            src, dst = Path(tmp) / "p.json", out / f"{name}.bwpreset"
            src.write_text(json.dumps(doc))
            subprocess.run([str(PARSER), "from-json", str(src), str(dst)], check=True, capture_output=True)
            back = decode(dst)
            if values_of(back) != values_of(doc) or states(back) != states(doc) or meta_of(back)["preset_name#4830"]["value"] != name:
                raise SystemExit(f"{name}: the written preset doesn't read back the same")
            print("built", name)
    print("PRESETS_OK")


if __name__ == "__main__":
    main(*sys.argv[1:])
