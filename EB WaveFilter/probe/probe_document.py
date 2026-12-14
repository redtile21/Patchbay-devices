"""EB WaveFilter Probe (revision 7): the device document. Answers the questions to settle before the real device is
built: can a Patchbay device read a wavetable through Bitwig's own atoms, follow Position, and pick up new tables from
the table view (browsing, dropped .wt files, WigTable's Apply to Device)?

Graph:

    clock.nitro --phase (one cycle / 2048 samples)--> wavetable_lfo_atom --Out--> reader.nitro --> display
    Position --------------------------- Table Index --^      ^ table view          ^
    audio in ---------------------------------------------------------------------'--> audio out

The wavetable oscillator atom (revisions 1-4) never sounded in a Patchbay device. The LFO's 8x mode, fed to 8-wide
Nitro ports (revision 6), crashed the audio engine. Both are gone; see README.md for the history.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

from devices.common.document_graph import iter_owned_objects
from devices.common.panel_helpers import connection, grid_layout, obj, value as v
import unit_document2 as u

HERE = Path(__file__).resolve().parent
PANEL_HEIGHT = u.PANEL_HEIGHT
TOP = u.TOP


def table_reference():
    """Bitwig's factory 'Standard Four' as a wavetable_reference (class 3843), in the form Bitwig 6.1.10 itself
    wrote it into a Poly Grid preset (table_reference.json, taken from the user's 'Wavetable Oscillator' preset).
    The file reference's last field lists its owner: it is rebound to this object by the caller."""
    return json.loads((HERE / "table_reference.json").read_text(encoding="utf-8"))


def document(spec, project, clock_bin, reader_bin, shader):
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

    def nitro(binary, inputs, outputs, connections):
        return obj(1721, "nitro_atom", {
            "settings#6194": u.settings(connections), "channel_count#607": v("Byte", 0), "oversampling#608": v("Byte", 0),
            "fft_order#6567": v("Byte", 0), "code_storage#10421": v("ByteArray", [0, *binary]),
            "is_code_storage_binary_ast#14616": v("Bool", True),
            "use_code_path#11360": v("Bool", False), "code_path#11357": v("String", ""),
            "nitro_inputs#15756": v("ObjectList", u.owned(*inputs)),
            "nitro_outputs#15757": v("ObjectList", u.owned(*outputs))})

    g = u.geometry(spec)
    input_proxy = u.proxy()
    input_owner = connection()
    input_owner["Object"]["fields"]["source_component#248"] = v("Object", input_proxy)
    audio_source = obj(2000, "audio_source_atom", {
        "settings#6194": u.settings([input_owner]), "channel_count#607": v("Byte", 0),
        "oversampling#608": v("Byte", 0), "port_color#10378": v("Int16", 999),
        "name#3639": v("String", "In"), "preset_identifier#3640": v("String", "IN")})
    compensation = obj(1371, "delay_compensation_atom", {
        "settings#6194": u.settings([wire(input_proxy)]), "channel_count#607": v("Byte", 0), "oversampling#608": v("Byte", 0)})

    (pname, pid, pmin, pmax, pdef, pdig, ptip, _), = spec["decimals"]
    position = u.parameter(pname, pid, pmin, pmax, pdef, pdig)
    read, listen = [u.indexed_parameter(c[0], c[1], c[2], c[3]) for c in spec["choices"]]

    clock = nitro(clock_bin, [], [u.nitro_port("phase", 0, 1, output=True)], [])
    empty = connection
    # Bitwig's wavetable LFO: ports Phase, Table Index -> Out, all mono; it plays the table at the phase it is given.
    # Nitro sweeps the phase through one cycle every 2048 samples; Position picks the frame.
    reference = table_reference()
    reference["fields"]["#4766"]["value"]["fields"]["#4764"] = v("ObjectList", [ref(reference, list_entry=True)])
    table = obj(4780, "wavetable_lfo_atom", {
        "settings#6194": u.settings([wire(clock), wire(position)]),
        "channel_count#607": v("Byte", 0), "oversampling#608": v("Byte", 0),
        "resource#11161": v("Object", reference), "preset_identifier#11163": v("String", "WAVETABLE"),
        "resource_category_filter#11164": v("String", ""), "resource_creator_filter#11165": v("String", ""),
        "module_oversampling#13934": v("Bool", False), "disable_index_interpolation#13935": v("Bool", False),
        "enable_discontinuity#14007": v("Bool", False)})
    reader = nitro(reader_bin,
                   [u.nitro_port("in", 0, 2, output=False), u.nitro_port("table", 1, 1, output=False),
                    u.value_port("read", 2, boolean=False), u.value_port("listen", 3, boolean=False)],
                   [u.nitro_port("out", 0, 2, output=True), u.nitro_port("display", 1, 4, output=True),
                    u.nitro_port("display2", 2, 4, output=True)],
                   [wire(compensation), wire(table), wire(read), wire(listen)])
    # Bitwig's own peak meter on the LFO's output
    osc_meter = u.vu_meter([wire(table)])

    drawing = obj(5512, "", {
        "settings#6194": u.settings([wire(reader, 1), wire(reader, 2)] + [connection() for _ in range(7)]),
        "channel_count#607": v("Byte", 0), "name#374": v("String", ""),
        "prevent_parent_from_sleeping#11002": v("Bool", False),
        "preset_identifier#701": v("String", "PANEL_DRAWING"), "#16316": v("WideString", shader)})
    output_proxy = u.proxy(output=True)
    output_proxy["fields"]["settings#6194"] = u.settings([wire(reader, 0)])

    # Display: Bitwig's wavetable view on top, the probe's bars below.
    dx, dw, dh = g["disp_x"], g["dw"], spec["display_h"]
    table_h = spec["table_h"]
    table_view = obj(3767, "wavetable_panel_item", {
        "layout_settings#6226": v("Object", grid_layout(dx, TOP, dw, table_h)),
        "is_visible#6309": v("Bool", True), "is_enabled#6310": v("Bool", True),
        "tooltip_text#6867": v("String", "The wavetable: click the name to browse, or drop a .wt file here"),
        "help_id#10543": v("String", ""), "help_location#10546": v("Byte", 0),
        "data_model#6220": ref(table), "table_index#16530": ref(position),
        "color#11351": v("Byte", 4), "use_3d_view#11354": v("Bool", False),
        "show_title#13939": v("Bool", True), "allow_browsing#13940": v("Bool", True)})

    frames = [(dx - .3, TOP - .3, dx + dw + .3, TOP + dh + .3),
              (g["knob_x"] - .8, TOP - .3, g["width"] - .3, PANEL_HEIGHT - TOP + .3)]
    backdrop = obj(5512, "", {
        "settings#6194": u.settings([connection() for _ in range(9)]),
        "channel_count#607": v("Byte", 0), "name#374": v("String", ""),
        "prevent_parent_from_sleeping#11002": v("Bool", False),
        "preset_identifier#701": v("String", "BACKDROP"), "#16316": v("WideString", u.backdrop_shader(g["width"], frames))})

    def overlay(rects):
        items, exprs = [], []
        for kx, ky, kw, kh, dec in rects:
            its, rules = u.knob_overlay((kx, ky, kw, kh), (kw / 2.0, u.CAP_CY), u.CAP_R, dec[1], dec[2], dec[3])
            items += its
            exprs += [obj(1728, "panel_expression", {"expression#6274": v("String", e), "panel_item#6275": ref(t),
                       "attribute_id#6316": v("Int16", 6309)}) for e, t in rules]
        return items, exprs

    panel = u.main_panel(spec, g, [ref(position)], [ref(read), ref(listen)], ref(drawing), ref(osc_meter), None, table_view, (),
                         ref(backdrop), overlay, [])
    for item in panel["fields"]["root_item#6212"]["value"]["fields"]["items#6221"]["value"]:
        if item["Object"]["class_id"] == 1724:
            item["Object"]["fields"]["tooltip_text#6867"] = v("String", "The wavetable LFO's output (Bitwig's own meter)")
    # main_panel sizes the table view to the whole display, over the bars: put it back to the top part.
    table_view["fields"]["layout_settings#6226"] = v("Object", grid_layout(dx, TOP, dw, table_h))
    # main_panel gives the shader the whole display; move it under the table view.
    for item in panel["fields"]["root_item#6212"]["value"]["fields"]["items#6221"]["value"]:
        o = item["Object"]
        if o["class_id"] == 5517 and any(o["fields"].get("data_model#6220") is w for w, _, t in bindings if t is drawing):
            o["fields"]["layout_settings#6226"] = v("Object", grid_layout(dx, TOP + table_h + 1, dw, dh - table_h - 1))

    identity = project["identity"]
    children = [backdrop, audio_source, compensation, position, read, listen, clock, table, reader, drawing, osc_meter]
    body = obj(151, "device_contents", {
        "child_components#173": v("ObjectList", u.owned(*children)),
        "panels#6213": v("ObjectList", u.owned(panel)),
        "proxy_in_ports#177": v("ObjectList", [ref(input_proxy, list_entry=True), *u.owned(u.proxy(note=True))]),
        "proxy_out_ports#178": v("ObjectList", u.owned(output_proxy)),
        "device_UUID#385": v("Uuid", identity["uuid"]), "device_name#386": v("String", project["name"]),
        "description#2057": v("String", project["presentation"]["description"]),
        "creator#387": v("String", identity["creator"]), "category#390": v("String", identity["category"]),
        "suggest_for_note_input#4846": v("Bool", False), "suggest_for_audio_input#4847": v("Bool", True),
        "settings#6194": v("NullObject"), "fft_order#6566": v("Byte", 0),
        "analysis_fft_order#11047": v("Byte", 11), "analysis_fft_fall_speed#11110": v("Byte", 1),
        "device_revision#13647": v("Byte", spec.get("revision", 1)), "sleep_level_threshold#1977": v("Double", -96.0),
        "sleep_level_timeout#1978": v("Double", 0.05), "prevent_sleep#14608": v("Bool", True),
        "comment#388": v("String", ""), "keywords#389": v("String", spec["keywords"]),
        "device_type#391": v("Byte", 0), "has_been_modified#392": v("Bool", True),
        "color_tint#13354": v("Color", [0.0, 0.0, 0.0, 0.0])})
    object_ids = {id(item): index for index, item in enumerate(iter_owned_objects(body), 1)}
    for wrapper, key, target in bindings:
        wrapper[key] = object_ids[id(target)]
    revision = hashlib.sha1(f"{identity['uuid']}/v{spec.get('revision', 1)}".encode("utf-8")).hexdigest()
    return {"header": {"format_version": 3, "serialization_format": 2, "document_version": 207,
                       "object_offset": 0, "resources_offset": 0, "flags": 0},
            "metadata": u.metadata(project, revision), "body": body, "meta_nonce": "0" * 32, "body_nonce": "0" * 32}
