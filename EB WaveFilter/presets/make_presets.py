"""Build EB WaveFilter's factory presets from templates/Init.bwpreset.

As for EB Enhance: Bitwig stores a device preset as the full device state, so presets are not built from scratch.
Init.bwpreset is saved from Bitwig with the default table (LP-BP-HP 12dB, loaded from the installed tables folder) and
default settings; each preset changes its name, its values and its table. Save a new Init (and rebuild) whenever the
device's controls or panel change.

Tables travel inside the presets, as Bitwig saves a preset that uses a user table: the document is followed by a ZIP
(the header's resources offset points at it) holding wavetables/<name>.wt, and the table's file reference (class 1190)
names that entry (#3386) instead of a package path (#3284), with its MD5 (#1299) and size (#23). Read from a Poly Grid
preset Bitwig saved with user tables. The origin record (#3387: machine, user, original path) is left out.

    python3 make_presets.py [OUT_DIR]   # default: this folder; needs the blueprint's bwmodule-parser
"""
from __future__ import annotations

import copy
import hashlib
import io
import json
import math
import os
import subprocess
import sys
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
TABLES = HERE.parent / "tables"
PARSER = Path(os.environ.get("BLUEPRINT", Path.home() / "dev/bitwig-devices-blueprint")) \
    / "tools/document_codec/target/release/bwmodule-parser"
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


def fields(o):
    return o["Object"]["fields"] if "Object" in o else o["fields"]


def stored(ident, value):
    """What the preset stores: ln(Hz) for Cutoff (its LOG domain), fractions for percent, dB as is."""
    if ident == "FREQ":
        return math.log(value)
    return value / 100.0 if ident in PERCENT else float(value)


def table_refs(o):
    """Every wavetable reference (class 3843) in the document."""
    if isinstance(o, dict):
        if o.get("class_id") == 3843:
            yield o
        for v in o.values():
            yield from table_refs(v)
    elif isinstance(o, list):
        for v in o:
            yield from table_refs(v)


def set_table(doc, name):
    """Point every wavetable reference at the embedded tables/<name>.wt; returns (entry name, bytes) for the ZIP."""
    data = (TABLES / f"{name}.wt").read_bytes()
    entry = f"wavetables/{name}.wt"
    refs = list(table_refs(doc))
    if not refs:
        raise SystemExit("the template has no wavetable reference")
    for r in refs:
        f = r["fields"]
        f["#4767"]["value"] = name
        file = f["#4766"]["value"]["fields"]
        file["#1298"]["value"] = f"{name}.wt"
        file["#3386"]["value"] = entry
        file["#3284"]["value"] = ""
        file["#3387"] = {"type": "NullObject"}
        file["#1299"]["value"]["fields"]["#22"]["value"] = list(hashlib.md5(data).digest())
        file["#23"] = {"type": "Int32", "value": len(data)}
    doc["metadata"]["fields"]["referenced_packaged_file_ids"]["value"] = []
    # the body's two "has embedded files" flags: Bitwig unpacks the ZIP only when one is set (TOd: fields byo / Nr),
    # True in the Poly Grid preset Bitwig saved with user tables, False in a preset without (the template)
    doc["body"]["fields"]["#5155"]["value"] = True
    doc["body"]["fields"]["#5386"]["value"] = True
    return entry, data


def with_resources(document: bytes, files) -> bytes:
    """Append a ZIP of files and point the header's resources offset (hex, characters 24-40) at it."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for entry, data in files:
            z.writestr(entry, data)
    header = document[:42].decode("ascii")
    header = header[:24] + f"{len(document):016x}" + header[40:]
    return header.encode("ascii") + document[42:] + buf.getvalue()


def build(template, name, values):
    doc = copy.deepcopy(template)
    meta = doc["body"]["fields"]["#5153"]["value"]["fields"]
    meta["preset_name#4830"]["value"] = name
    left = {k: v for k, v in values.items() if k != "table"}
    for cp in meta["#164"]["value"]["fields"]["child_presets#524"]["value"]:
        f = fields(cp)
        ident = f.get("identifier#697", {}).get("value")
        if ident not in left:
            continue
        val = left.pop(ident)
        if "value#310" in f:
            f["value#310"]["value"] = stored(ident, val)
        elif "#303" in f:
            f["#303"]["value"] = bool(val)
        elif "value#627" in f:
            f["value#627"]["value"] = PHASES.index(val)
        else:
            raise SystemExit(f"{name}: {ident} has no value field")
    if left:
        raise SystemExit(f"{name}: no parameter {sorted(left)} in the template")
    return doc, set_table(doc, values["table"])


def main(out_dir=HERE):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    template = json.loads(subprocess.run([str(PARSER), "to-json", str(HERE / "templates/Init.bwpreset")],
                                         check=True, capture_output=True, text=True).stdout)
    with TemporaryDirectory() as tmp:
        for name, values in PRESETS.items():
            src = Path(tmp) / f"{name}.json"
            doc, table = build(template, name, values)
            src.write_text(json.dumps(doc))
            plain = Path(tmp) / f"{name}.bwpreset"
            subprocess.run([str(PARSER), "from-json", str(src), str(plain)], check=True, capture_output=True)
            (out / f"{name}.bwpreset").write_bytes(with_resources(plain.read_bytes(), [table]))
            print("built", name)


if __name__ == "__main__":
    main(*sys.argv[1:])
