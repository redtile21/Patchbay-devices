"""What the devices' presets/make_presets.py share.

Bitwig stores a device preset as the full device state (values plus the panel's display data), so presets are not built from
scratch: templates/Init.bwpreset was saved from Bitwig at default settings, and a preset is a copy of it with another name,
other values and, for the wavetable devices, another table. Save a new Init (and rebuild) whenever a device's controls or
panel change, so presets carry the current panel. Needs the blueprint's bwmodule-parser ($BLUEPRINT).
"""
from __future__ import annotations

import copy
import hashlib
import io
import json
import os
import subprocess
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

PARSER = Path(os.environ.get("BLUEPRINT", Path.home() / "dev/bitwig-devices-blueprint")) \
    / "tools/document_codec/target/release/bwmodule-parser"
VALUE_FIELDS = ("value#310", "#303", "value#816", "value#627")      # knob, toggle, stepped knob (an index), chooser (an index)


def fields(o):
    return o["Object"]["fields"] if "Object" in o else o["fields"]


def decode(path):
    return json.loads(subprocess.run([str(PARSER), "to-json", str(path)], check=True, capture_output=True, text=True).stdout)


def encode(doc, path):
    with TemporaryDirectory() as tmp:
        src = Path(tmp) / "preset.json"
        src.write_text(json.dumps(doc))
        subprocess.run([str(PARSER), "from-json", str(src), str(path)], check=True, capture_output=True)


def meta_of(doc):
    return doc["body"]["fields"]["#5153"]["value"]["fields"]


def states(doc):
    """The fields of every saved parameter."""
    return [fields(c) for c in meta_of(doc)["#164"]["value"]["fields"]["child_presets#524"]["value"]]


def value_field(f):
    return next((k for k in VALUE_FIELDS if k in f), None)


def values_of(doc):
    """identifier -> value, as saved"""
    return {f["identifier#697"]["value"]: f[k]["value"] for f in states(doc) if (k := value_field(f))}


def build(template, name, values, stored=lambda ident, v: float(v), choices=None):
    """A copy of the template with this name and these values. stored(ident, v): what a knob saves for v; choices: identifier ->
    the names of a chooser's or stepped knob's choices, in order."""
    doc = copy.deepcopy(template)
    meta_of(doc)["preset_name#4830"]["value"] = name
    left = dict(values)
    for f in states(doc):
        ident = f.get("identifier#697", {}).get("value")
        if ident not in left:
            continue
        v, k = left.pop(ident), value_field(f)
        if k is None:
            raise SystemExit(f"{name}: {ident} has no value field")
        f[k]["value"] = stored(ident, v) if k == "value#310" else bool(v) if k == "#303" else (choices or {})[ident].index(v)
    if left:
        raise SystemExit(f"{name}: no parameter {sorted(left)} in the template")
    return doc


# ---- wavetables. Tables travel inside the presets, as Bitwig saves a preset that uses a user table: the document is followed
# by a ZIP (the header's resources offset points at it) holding wavetables/<name>.wt, and the table's file reference (class
# 1190) names that entry (#3386) instead of a package path (#3284), with its MD5 (#1299) and size (#23). Read from a Poly Grid
# preset Bitwig saved with user tables. The origin record (#3387: machine, user, original path) is left out.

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


def set_table(doc, file):
    """Point every wavetable reference at the embedded copy of `file` (a .wt); returns (entry name, bytes) for the ZIP."""
    data, entry = Path(file).read_bytes(), f"wavetables/{Path(file).name}"
    refs = list(table_refs(doc))
    if not refs:
        raise SystemExit("the template has no wavetable reference")
    for r in refs:
        f = r["fields"]
        f["#4767"]["value"] = Path(file).stem
        ref = f["#4766"]["value"]["fields"]
        ref["#1298"]["value"] = Path(file).name
        ref["#3386"]["value"] = entry
        ref["#3284"]["value"] = ""
        ref["#3387"] = {"type": "NullObject"}
        ref["#1299"]["value"]["fields"]["#22"]["value"] = list(hashlib.md5(data).digest())
        ref["#23"] = {"type": "Int32", "value": len(data)}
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


def write(doc, path, table=None):
    """The document as a .bwpreset, with its table if it has one."""
    encode(doc, path)
    if table:
        Path(path).write_bytes(with_resources(Path(path).read_bytes(), [table]))


def table_presets(presets, here, out_dir, stored, choices):
    """The wavetable devices' presets: {name: {"table": a name in ../tables, identifier: value, ...}}."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    template = decode(here / "templates/Init.bwpreset")
    for name, values in presets.items():
        doc = build(template, name, {k: v for k, v in values.items() if k != "table"}, stored, choices)
        write(doc, out / f"{name}.bwpreset", set_table(doc, here.parent / "tables" / f"{values['table']}.wt"))
        print("built", name)
