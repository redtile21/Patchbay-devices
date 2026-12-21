"""Compile the Nitro source and write the device (generic EB unit)."""
from __future__ import annotations
import argparse, hashlib, json, sys
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT), str(ROOT / "scripts"), str(ROOT / "devices" / "eb-unit")]

import compiler_profiles, project_contracts
import help
from spec import SPEC
from unit_document2 import document
from devices.common.document_graph import run
from devices.common import metal_knob


def big_knob(doc):
    """Make the spec's big_knob the largest native knob, centred over the control columns at the top.
    The EB unit framework gives every knob one size; this device has one main knob."""
    title, size, w, h = SPEC["big_knob"]
    found = []

    def walk(o):
        if isinstance(o, dict):
            if o.get("class_name") == "knob_panel_item" and o["fields"].get("title#6241", {}).get("value") == title:
                found.append(o)
            for x in o.values():
                walk(x)
        elif isinstance(o, list):
            for x in o:
                walk(x)
    walk(doc)
    if len(found) != 1:
        raise SystemExit(f"big_knob: expected one knob titled {title}, found {len(found)}")
    f = found[0]["fields"]
    lay = f["layout_settings#6226"]["value"]["fields"]
    rect = tuple(lay[k]["value"] for k in ("x#6215", "y#6216", "width#6217", "height#6218"))
    # The framework's metal cap and pointer images (common/metal_knob.py: the cap, then one pointer per step) sit
    # over the knob's original small rect. Redraw them in place for the large rect (removing or adding objects would
    # shift the panel's object references); their visibility expressions still follow the knob.
    imgs = []

    def collect(o):
        if isinstance(o, dict):
            if o.get("class_name") == "image_panel_item":
                l = o["fields"]["layout_settings#6226"]["value"]["fields"]
                if tuple(l[k]["value"] for k in ("x#6215", "y#6216", "width#6217", "height#6218")) == rect:
                    imgs.append(o)
            for x in o.values():
                collect(x)
        elif isinstance(o, list):
            for x in o:
                collect(x)
    collect(doc)
    if len(imgs) != 1 + metal_knob.STEPS:
        raise SystemExit(f"big_knob: expected {1 + metal_knob.STEPS} cap images over {title}, found {len(imgs)}")
    cols_w = 2 * SPEC.get("pitch_x", 16) - 1
    lay["x#6215"]["value"] = lay["x#6215"]["value"] + (cols_w - w) // 2
    lay["width#6217"]["value"], lay["height#6218"]["value"] = w, h
    f["knob_size#6223"]["value"] = size
    from unit_document2 import CAP_CY, CAP_R
    ow, oh = rect[2], rect[3]
    for i, o in enumerate(imgs[1:]):     # check the pointers are in step order before redrawing them
        if o["fields"]["svg_data#6259"]["value"] != metal_knob.pointer_svg(ow, oh, ow / 2.0, CAP_CY, CAP_R, i):
            raise SystemExit(f"big_knob: cap image {i + 1} is not pointer step {i}")
    cy, r = SPEC["big_knob_cap"]
    for i, o in enumerate(imgs):
        l = o["fields"]["layout_settings#6226"]["value"]["fields"]
        for k in ("x#6215", "y#6216", "width#6217", "height#6218"):
            l[k]["value"] = lay[k]["value"]
        o["fields"]["svg_data#6259"]["value"] = (metal_knob.cap_svg(w, h, w / 2.0, cy, r) if i == 0 else
                                                 pointer_svg(w, h, w / 2.0, cy, r, i - 1, 0.30 * r / CAP_R))
    return doc


def pointer_svg(w_units, h_units, cx, cy, r, step, width):
    """metal_knob.pointer_svg with the line width (grid units) scaled to the cap, so the big cap's line isn't thin."""
    import math
    a = math.radians(-metal_knob.SWEEP / 2 + metal_knob.SWEEP * step / (metal_knob.STEPS - 1))
    sx, sy, u = math.sin(a), -math.cos(a), metal_knob.UNIT_PX
    r0, r1 = 0.30 * r, 0.80 * r
    return metal_knob._wrap(w_units, h_units,
                            f'<line x1="{(cx + r0 * sx) * u:.2f}" y1="{(cy + r0 * sy) * u:.2f}" x2="{(cx + r1 * sx) * u:.2f}" '
                            f'y2="{(cy + r1 * sy) * u:.2f}" stroke="{metal_knob.POINTER}" stroke-width="{width * u:.2f}" stroke-linecap="round"/>')


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--compiler-inputs", type=Path, required=True)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--project-file", type=Path, default=HERE / "bitwig-project.json")
    args = cli.parse_args()
    project = project_contracts.load(args.project_file.resolve())
    inputs, profile = compiler_profiles.validate_inputs(args.compiler_inputs)
    compiler_profiles.require_target(profile, project["target"])
    codec, _ = compiler_profiles.document_parser(inputs, profile)
    output = (args.out or HERE / project["output"]["path"]).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    nitro, = project["sources"]["nitro"]
    sksl, = project["sources"]["sksl"]
    with TemporaryDirectory(prefix="eb-unit-", dir=output.parent) as temporary:
        staging = Path(temporary)
        compiled = staging / "unit.nitrobin"
        compiler_profiles.compile_source(HERE / nitro, compiled, args.compiler_inputs)
        source = staging / "device.json"
        doc = document(SPEC, project, compiled.read_bytes(), (HERE / sksl).read_text(encoding="utf-8"))
        if "retro" not in SPEC:     # the retro look (common/retro.py) places and draws its own knobs
            doc = big_knob(doc)
        source.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        candidate = staging / output.name
        run([str(codec), "from-json", str(source), str(candidate)])
        candidate.replace(output)
    # the F1 help texts next to the device (read by the Framework Device Help mod); every help ID needs one
    missing = help.help_ids_used(doc) - set(help.TEXT)
    unused = {k for k in help.TEXT if k.count(".") >= 2} - help.help_ids_used(doc)
    if missing or unused:
        raise SystemExit(f"help texts: missing {sorted(missing)}, not on the panel {sorted(unused)} (source/help.py)")
    output.with_name(f"{project['name']}.help.properties").write_text(help.properties(project["name"]), encoding="utf-8")
    print(f"{hashlib.sha256(output.read_bytes()).hexdigest()}  {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
