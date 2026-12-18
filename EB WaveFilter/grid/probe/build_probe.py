"""Builds the P1 probe modules (DESIGN.md, "Milestones"): run inside the blueprint checkout by build_probe.sh.

    In jack -> down.nitro -> probe.nitro -> up.nitro -> Out jack
    Position knob -> scan.nitro (EB WaveFilter's, unchanged) -> wavetable_lfo_atom (the table view's atom) -> probe
    Position jack x Amount -> probe (mode Cache)

Three variants, so one live test answers more than one question:
    EB Grid Probe        the design's polyphony: scan and LFO once (is_polyphonic false), the rest per voice
    EB Grid Probe Mono   everything once (the fallback if mixing mono and per-voice atoms doesn't load)
    EB Grid Probe Lat    as EB Grid Probe, with EB WaveFilter's latency marker (1000 samples) before Out:
                         does Bitwig compensate a module's latency? (no published module tries)

Document structure: polarity's Grid modules (github.com/polarity/bitwig-devices, grid-modules/audio-buffer/build.py,
devices/common/grid_module.py: generic_module 1904, jacks 2002/2000 with 8 channels, port_panel_item, metadata
type application/bitwig-module, device_id module:<uuid>); the table, its view and the latency marker from
EB WaveFilter's wavefilter_document.py; the native atom's channel count STEREO (not PARENT, which is 8 channels in a
Grid) from bo Convolution (github.com/bo3k/bo-bitwig, modules/bo-conv/source/build_bo_conv.py). The channel count
enum (bitwig.jar 6.1.10, class cCF "float_core.channel_count"): PARENT 0, SCALAR 1, MONO 2, STEREO 3, QUAD 4,
SURROUND_5_1 5, OCTA 6. Header document version 202, as polarity's modules: the blueprint's DOC003 says Bitwig 6.1.3
refuses a higher one for application/bitwig-module.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT), str(ROOT / "scripts"), str(ROOT / "devices" / "eb-unit")]

import compiler_profiles  # noqa: E402
from devices.common.document_graph import iter_owned_objects, run  # noqa: E402
from devices.common.panel_helpers import connection, grid_layout, obj, value as v  # noqa: E402
import unit_document2 as u  # noqa: E402

OCTA, STEREO = 6, 3
SIGNAL, ORANGE = 998, 1
SORT_ORDER = 0
MODULE_TYPE = "application/bitwig-module"
WIDTH, HEIGHT = 71, 35
VARIANTS = {
    "EB Grid Probe": ("d2a2c0f4-5d4b-4f3e-9b0e-6a7c1f5e2b11", "mixed", 0),
    "EB Grid Probe Mono": ("7b1e9c53-2f6a-4c8d-a1e4-93d0b6f27c48", "mono", 0),
    "EB Grid Probe Lat": ("3f8d6a21-c94e-4b7a-8e15-0d2c7b9a4f63", "mixed", 1000),
}
DESCRIPTION = "Elodea Blackstar test module (P1): the Grid converters, Bitwig's wavetable LFO and view, a shared cache."


def settings(connections=(), *, poly=False):
    return v("Object", obj(236, "component_settings", {
        "desktop_settings#612": v("Object", obj(17, "desktop_settings", {
            "x#17": v("Int16", 0), "y#18": v("Int16", 0), "color#19": v("Color", [0.5, 0.5, 0.5, 1.0])})),
        "inport_connections#614": v("ObjectList", list(connections)),
        "is_polyphonic#615": v("Bool", poly)}))


def document(name, uuid, mode, latency, bins, profile, table_ref_json, backdrop_sksl):
    poly = mode == "mixed"
    bindings = []

    def ref(target, *, list_entry=False):
        key = "ObjectRef" if list_entry else "value"
        wrapper = {"ObjectRef": 0} if list_entry else v("ObjectRef", 0)
        bindings.append((wrapper, key, target))
        return wrapper

    def wire(target, port=0):
        entry = connection(port=port)
        entry["Object"]["fields"]["source_component#248"] = ref(target)
        return entry

    def nitro(binary, inputs, outputs, connections, *, per_voice):
        return obj(1721, "nitro_atom", {
            "settings#6194": settings(connections, poly=per_voice), "channel_count#607": v("Byte", 0),
            "oversampling#608": v("Byte", 0), "fft_order#6567": v("Byte", 0),
            "code_storage#10421": v("ByteArray", [0, *binary]), "is_code_storage_binary_ast#14616": v("Bool", True),
            "use_code_path#11360": v("Bool", False), "code_path#11357": v("String", ""),
            "nitro_inputs#15756": v("ObjectList", u.owned(*inputs)),
            "nitro_outputs#15757": v("ObjectList", u.owned(*outputs))})

    def jack_in(identifier, title, color, default=0.0):
        return obj(2002, "audio_destination_atom", {
            "settings#6194": settings(poly=poly), "channel_count#607": v("Byte", OCTA), "oversampling#608": v("Byte", 0),
            "port_color#10378": v("Int16", color), "name#7123": v("String", title),
            "preset_identifier#7124": v("String", identifier), "default_value#7234": v("Double", default),
            "colorize_from_source#10380": v("Bool", False)})

    # controls (once: their values are the same for every voice)
    position = u.parameter("Position", "POSITION", 0.0, 1.0, 0.0, 1)
    amount = u.parameter("Amount", "POSITION_AMOUNT", -1.0, 1.0, 0.5, 1)
    for atom in (position, amount):
        atom["fields"]["value_type#702"]["value"]["fields"]["unit#296"] = v("Byte", 1)   # percent
    mode_choice = u.indexed_parameter("Mode", "MODE", ("Thru", "Table", "Cache"), 0)

    jack_audio = jack_in("IN", "In", SIGNAL)
    jack_pos = jack_in("POSITION_IN", "Position", ORANGE)

    scan = nitro(bins["scan"], [u.nitro_port("position", 0, 1, output=False)],
                 [u.nitro_port("phase", 0, 1, output=True), u.nitro_port("index", 1, 1, output=True),
                  u.nitro_port("sync", 2, 2, output=True)], [wire(position)], per_voice=False)
    reference = json.loads(table_ref_json)
    reference["fields"]["#4766"]["value"]["fields"]["#4764"] = v("ObjectList", [ref(reference, list_entry=True)])
    table = obj(4780, "wavetable_lfo_atom", {
        "settings#6194": settings([wire(scan, 0), wire(scan, 1)], poly=False),
        "channel_count#607": v("Byte", STEREO), "oversampling#608": v("Byte", 0),
        "resource#11161": v("Object", reference), "preset_identifier#11163": v("String", "WAVETABLE"),
        "resource_category_filter#11164": v("String", ""), "resource_creator_filter#11165": v("String", ""),
        "module_oversampling#13934": v("Bool", False), "disable_index_interpolation#13935": v("Bool", False),
        "enable_discontinuity#14007": v("Bool", False)})

    down = nitro(bins["down"], [u.nitro_port("input", 0, 8, output=False)], [u.nitro_port("output", 0, 2, output=True)],
                 [wire(jack_audio)], per_voice=poly)
    probe = nitro(bins["probe"],
                  [u.nitro_port("in", 0, 2, output=False), u.nitro_port("table", 1, 1, output=False),
                   u.nitro_port("sync", 2, 2, output=False), u.nitro_port("position", 3, 1, output=False),
                   u.nitro_port("posmod", 4, 8, output=False), u.nitro_port("amount", 5, 1, output=False),
                   u.value_port("mode", 6, boolean=False)],
                  [u.nitro_port("out", 0, 2, output=True)],
                  [wire(down), wire(table), wire(scan, 2), wire(position), wire(jack_pos), wire(amount), wire(mode_choice)],
                  per_voice=poly)
    up = nitro(bins["up"], [u.nitro_port("input", 0, 2, output=False)], [u.nitro_port("output", 0, 8, output=True)],
               [wire(probe)], per_voice=poly)
    last = up
    marker = None
    if latency:
        marker = obj(1437, "processing_delay_placeholder_component", {
            "settings#6194": settings([wire(up), connection()], poly=poly),
            "delay_in_samples#5331": v("Int32", latency), "placeholder_delay_unit#5333": v("Byte", 0),
            "include_input_latency#6435": v("Bool", False), "include_output_latency#5334": v("Bool", False),
            "include_block_size#7158": v("Bool", False)})
        last = marker
    jack_out = obj(2000, "audio_source_atom", {
        "settings#6194": settings([wire(last)], poly=poly), "channel_count#607": v("Byte", OCTA),
        "oversampling#608": v("Byte", 0), "port_color#10378": v("Int16", SIGNAL),
        "name#3639": v("String", "Out"), "preset_identifier#3640": v("String", "OUT")})
    # EB WaveFilter rev 12: a transparent full-panel drawing keeps the 3D table view redrawing as Position moves
    backdrop = obj(5512, "", {
        "settings#6194": settings([connection() for _ in range(9)]), "channel_count#607": v("Byte", 0),
        "name#374": v("String", ""), "prevent_parent_from_sleeping#11002": v("Bool", False),
        "preset_identifier#701": v("String", "BACKDROP"),
        "#16316": v("WideString", backdrop_sksl)})

    def item(class_id, rect, fields, name=""):
        return obj(class_id, name, {"layout_settings#6226": v("Object", grid_layout(*rect)),
                                    "is_visible#6309": v("Bool", True), "is_enabled#6310": v("Bool", True), **fields})

    def port(atom, rect, tip, attenuator=None):
        return item(2001, rect, {"data_model#6220": ref(atom), "attribute_id#11012": v("Byte", 255),
                                 "title#6241": v("String", ""), "tooltip_text#6867": v("String", tip),
                                 "related_attenuator#10547": ref(attenuator) if attenuator else v("NullObject")},
                    "port_panel_item")

    def knob(atom, rect, title, size, tip):
        return item(1687, rect, {"data_model#6220": ref(atom), "attribute_id#11012": v("Int16", 712),
                                 "title#6241": v("String", title), "knob_size#6223": v("Byte", size),
                                 "knob_style#7055": v("Byte", 2), "label_color#7056": v("Int16", 6),
                                 "pie_color#7057": v("Int16", 999), "show_value_popup#10569": v("Bool", True),
                                 "tooltip_text#6867": v("String", tip)}, "knob_panel_item")

    def label(text, rect):
        return item(1683, rect, {"text#6219": v("String", text), "color#6520": v("Int16", 6),
                                 "horizontal_alignment#6400": v("Byte", 1), "vertical_alignment#6401": v("Byte", 1)},
                    "label_panel_item")

    items = [
        item(5517, (0, 0, WIDTH, HEIGHT), {"data_model#6220": ref(backdrop), "tooltip_text#6867": v("String", "")}),
        port(jack_audio, (2, 6, 5, 5), "In: audio"), label("In", (1, 11, 7, 3)),
        port(jack_pos, (2, 17, 5, 5), "Position: added to the Position knob, times Amount (mode Cache)", amount),
        knob(amount, (0, 23, 9, 10), "Amt", 0, "Amount of the Position jack"),
        item(3767, (10, 5, 37, 28), {
            "tooltip_text#6867": v("String", "The wavetable: click its name to browse, or drop a .wt file here"),
            "data_model#6220": ref(table), "table_index#16530": ref(position), "color#11351": v("Byte", 4),
            "use_3d_view#11354": v("Bool", True), "show_title#13939": v("Bool", True),
            "allow_browsing#13940": v("Bool", True)}, "wavetable_panel_item"),
        knob(position, (49, 5, 19, 15), "Position", 2, "Where in the wavetable"),
        item(1714, (49, 22, 19, 5), {"data_model#6220": ref(mode_choice), "attribute_id#11012": v("Int16", 457),
                                     "label_style#6262": v("Byte", 0), "style#6266": v("Byte", 0),
                                     "color#7528": v("Int16", 1),
                                     "tooltip_text#6867": v("String", "Thru: the converters; Table: the LFO; Cache: the shared cache")},
             "popup_chooser_panel_item"),
        port(jack_out, (64, 28, 5, 5), "Out: audio"), label("Out", (56, 29, 8, 3)),
    ]
    root = obj(1681, "grid_panel_item", {
        "items#6221": v("ObjectList", u.owned(*items)), "border_style#6228": v("Byte", 1),
        "title#6242": v("String", name), "show_title#6243": v("Bool", True), "title_color#6522": v("Int16", SIGNAL)})
    panel = obj(1680, "panel", {"name#6211": v("String", "Main"), "root_item#6212": v("Object", root),
                                "width#6232": v("Byte", WIDTH), "height#6233": v("Byte", HEIGHT),
                                "expressions#6277": v("ObjectList", [])})

    children = [backdrop, position, amount, mode_choice, jack_audio, jack_pos, scan, table, down, probe, up,
                *([marker] if marker else []), jack_out]
    body = obj(1904, "generic_module", {
        "settings#6194": v("NullObject"), "child_components#173": v("ObjectList", u.owned(*children)),
        "panels#6213": v("ObjectList", u.owned(panel)), "proxy_in_ports#177": v("ObjectList", []),
        "proxy_out_ports#178": v("ObjectList", []), "fft_order#6566": v("Byte", 0),
        "analysis_fft_order#11047": v("Byte", 11), "analysis_fft_fall_speed#11110": v("Byte", 1),
        "device_revision#13647": v("Byte", 1), "device_UUID#6369": v("Uuid", uuid),
        "device_name#6370": v("String", name), "description#6371": v("String", DESCRIPTION),
        "creator#6372": v("String", "Elodea Blackstar"), "keywords#6374": v("String", "elodea blackstar EB probe"),
        "category#6375": v("String", "Filter"), "has_been_modified#6376": v("Bool", True),
        "accent_color#9796": v("Byte", 0), "sort_order#10243": v("Byte", SORT_ORDER)})
    ids = {id(o): i for i, o in enumerate(iter_owned_objects(body), 1)}
    for wrapper, key, target in bindings:
        wrapper[key] = ids[id(target)]

    revision = hashlib.sha1(uuid.encode() + b"".join(bins.values())).hexdigest()
    meta = {key: v("String", val) for key, val in (
        ("application_version_name", profile["version"]), ("branch", ""), ("comment", ""),
        ("creator", "Elodea Blackstar"), ("device_category", "Filter"), ("device_description", DESCRIPTION),
        ("device_id", f"module:{uuid}"), ("device_name", name), ("revision_id", revision),
        ("tags", "elodea blackstar EB probe"), ("type", MODULE_TYPE))}
    meta.update(device_uuid=v("Uuid", uuid), revision_no=v("Int32", 1), sort_order=v("Byte", SORT_ORDER))
    return {"header": {"format_version": 3, "serialization_format": 2, "document_version": 202,
                       "object_offset": 0, "resources_offset": 0, "flags": 0},
            "metadata": {"class_id": 4, "class_name": "meta", "wide_names": [False] * len(meta), "fields": meta},
            "body": body, "meta_nonce": "0" * 32, "body_nonce": "0" * 32}


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--compiler-inputs", type=Path, required=True)
    cli.add_argument("--out-dir", type=Path, help="write every variant here (and its JSON)")
    cli.add_argument("--out", type=Path, help="write only EB Grid Probe, to this file (the blueprint's preflight)")
    args = cli.parse_args()
    if bool(args.out) == bool(args.out_dir):
        cli.error("give --out-dir or --out")
    if args.out:
        args.out_dir = args.out.parent
    inputs, profile = compiler_profiles.validate_inputs(args.compiler_inputs)
    codec, _ = compiler_profiles.document_parser(inputs, profile)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="eb-grid-probe-", dir=args.out_dir) as temporary:
        stage = Path(temporary)
        bins = {}
        for key, source in (("scan", "scan.nitro"), ("down", "down.nitro"), ("probe", "probe.nitro"), ("up", "up.nitro")):
            compiled = stage / (key + ".nitrobin")
            compiler_profiles.compile_source(HERE / source, compiled, args.compiler_inputs)
            bins[key] = compiled.read_bytes()
        table_json = (HERE / "table_reference.json").read_text(encoding="utf-8")
        for name, (uuid, mode, latency) in VARIANTS.items():
            if args.out and name != "EB Grid Probe":
                continue
            doc = document(name, uuid, mode, latency, bins, profile, table_json, (HERE / "backdrop.sksl").read_text(encoding="utf-8"))
            source = stage / f"{name}.json"
            source.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
            target = args.out or args.out_dir / f"{name}.bwmodule"
            run([str(codec), "from-json", str(source), str(target)])
            if not args.out:
                (args.out_dir / f"{name}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"{hashlib.sha256(target.read_bytes()).hexdigest()}  {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
