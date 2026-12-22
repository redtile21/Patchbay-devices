"""EB TableShaper as a Grid module: the document (DESIGN.md). Built from EB WaveFilter's module
(../../EB WaveFilter/grid/module_document.py): the same converters, jacks, face layout and help.

    In jack ─► down.nitro ─┬──────────────────────────────► tableshaper.nitro ─► mix.nitro ─► up.nitro ─► Out jack
                           │                                   ▲  ▲   ▲               ▲ dry
                           └───────────────────────────────────┼──┼───┼───────────────┘
    Position, Drive knobs + jacks × amounts ─► ctl.nitro ──────┘  │   │
    Position, Spread knobs ─► scan.nitro ─► wavetable_lfo_atom ───┘   │
                         └─────────────(sync)──────────────────────────┘

tableshaper.nitro, scan.nitro and mix.nitro are the device's, unchanged (../source); every atom runs once
(is_polyphonic false), as EB WaveFilter Grid 0.1.0. Parameters come from the device's spec.py.
"""
from __future__ import annotations

import hashlib
import json

from devices.common.document_graph import iter_owned_objects
from devices.common.panel_helpers import connection, grid_layout, obj, value as v
import unit_document2 as u

OCTA, STEREO = 6, 3            # bitwig.jar cCF (float_core.channel_count)
SIGNAL, ORANGE, PURPLE, BLACK = 998, 1, 5, 7     # panel colours (998 follows the module colour)
MODULE_TYPE = "application/bitwig-module"
WIDTH, HEIGHT = 71, 35
INSPECTOR_W, INSPECTOR_H = 39, 19
SORT_ORDER = 0
MIXER = ("MIX", "OUTPUT")
SHAPER_ORDER = ("POSITION", "DRIVE", "BIAS", "SPREAD", "TONE")      # tableshaper.nitro's decimal ports, in order


def decibels(vt):
    """A value in dB: domain and engine domain DECIBEL with unit DECIBEL (polarity's Filar, Output), so Bitwig shows the
    stored dB and the Nitro still gets dB. With the LINEAR domain Bitwig takes the value for a gain and shows its
    20 log10: NaN below zero (live, 2026-12-21). Origin 3: the arc starts at the default, 0 dB."""
    vt["domain#294"] = v("Byte", 1)
    vt["engine_domain#295"] = v("Byte", 1)
    vt["value_origin#3014"] = v("Byte", 3)
    vt["unit#296"] = v("Byte", 2)


def settings(connections=(), *, poly=False):
    return v("Object", obj(236, "component_settings", {
        "desktop_settings#612": v("Object", obj(17, "desktop_settings", {
            "x#17": v("Int16", 0), "y#18": v("Int16", 0), "color#19": v("Color", [0.5, 0.5, 0.5, 1.0])})),
        "inport_connections#614": v("ObjectList", list(connections)),
        "is_polyphonic#615": v("Bool", poly)}))


def document(spec, identity, bins, profile, table_ref_json, backdrop_sksl, *, polyphonic=False, help_text=None):
    """bins: compiled scan, ctl, down, shaper, mix, up. identity: name, uuid, description, revision."""
    poly = polyphonic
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

    def port(name, index, channels):
        return u.nitro_port(name, index, channels, output=False)

    def oport(name, index, channels):
        return u.nitro_port(name, index, channels, output=True)

    def jack_in(identifier, title, color):
        return obj(2002, "audio_destination_atom", {
            "settings#6194": settings(poly=poly), "channel_count#607": v("Byte", OCTA), "oversampling#608": v("Byte", 0),
            "port_color#10378": v("Int16", color), "name#7123": v("String", title),
            "preset_identifier#7124": v("String", identifier), "default_value#7234": v("Double", 0.0),
            "colorize_from_source#10380": v("Bool", False)})

    # the device's parameters (spec.py), built as tableshaper_document.py builds them
    decs = {}
    for d in spec["decimals"]:
        atom = u.parameter(d[0], d[1], d[2], d[3], d[4], d[5])
        vt = atom["fields"]["value_type#702"]["value"]["fields"]
        if d[1] in spec.get("log_params", ()):
            vt["domain#294"] = v("Byte", spec.get("log_domain", 1))
            if "log_engine_domain" in spec:
                vt["engine_domain#295"] = v("Byte", spec["log_engine_domain"])
        if d[1] in spec.get("units", {}):
            vt["unit#296"] = v("Byte", spec["units"][d[1]])
            if spec["units"][d[1]] == 2:
                decibels(vt)
        decs[d[1]] = atom
    toggles = {t[1]: u.boolean_parameter(t[0], t[1], t[2]) for t in spec["toggles"]}
    choices = {c[1]: u.indexed_parameter(c[0], c[1], c[2], c[3]) for c in spec["choices"]}
    pos_amount = u.parameter("Position Amount", "POSITION_AMOUNT", -1.0, 1.0, 1.0, 1)
    pos_amount["fields"]["value_type#702"]["value"]["fields"]["unit#296"] = v("Byte", 1)          # percent
    drive_amount = u.parameter("Drive Amount", "DRIVE_AMOUNT", -24.0, 24.0, 12.0, 1)            # dB per unit
    decibels(drive_amount["fields"]["value_type#702"]["value"]["fields"])

    jack_audio = jack_in("IN", "In", SIGNAL)
    jack_pos = jack_in("POSITION_IN", "Position", PURPLE)     # the Grid's phase colour
    jack_drive = jack_in("DRIVE_IN", "Drive", ORANGE)

    ctl = nitro(bins["ctl"],
                [port("position", 0, 1), port("position_in", 1, 8), port("position_amount", 2, 1),
                 port("drive", 3, 1), port("drive_in", 4, 8), port("drive_amount", 5, 1)],
                [oport("position_out", 0, 1), oport("drive_out", 1, 1)],
                [wire(decs["POSITION"]), wire(jack_pos), wire(pos_amount),
                 wire(decs["DRIVE"]), wire(jack_drive), wire(drive_amount)], per_voice=poly)
    scan = nitro(bins["scan"], [port("position", 0, 1), port("spread", 1, 1)],
                 [oport("phase", 0, 1), oport("index", 1, 1), oport("sync", 2, 2)],
                 [wire(decs["POSITION"]), wire(decs["SPREAD"])], per_voice=False)
    reference = json.loads(table_ref_json)
    reference["fields"]["#4766"]["value"]["fields"]["#4764"] = v("ObjectList", [ref(reference, list_entry=True)])
    table = obj(4780, "wavetable_lfo_atom", {
        "settings#6194": settings([wire(scan, 0), wire(scan, 1)], poly=False),
        "channel_count#607": v("Byte", STEREO), "oversampling#608": v("Byte", 0),
        "resource#11161": v("Object", reference), "preset_identifier#11163": v("String", "WAVETABLE"),
        "resource_category_filter#11164": v("String", ""), "resource_creator_filter#11165": v("String", ""),
        "module_oversampling#13934": v("Bool", False), "disable_index_interpolation#13935": v("Bool", False),
        "enable_discontinuity#14007": v("Bool", False)})
    # down.nitro's Input gain stays at 0 dB: Drive is the gain into the curve (the device has no other)
    down = nitro(bins["down"], [port("input", 0, 8)], [oport("output", 0, 2)], [wire(jack_audio)], per_voice=poly)

    # tableshaper.nitro's ports, in its declaration order (as tableshaper_document.py)
    sources = {"POSITION": (ctl, 0), "DRIVE": (ctl, 1), "BIAS": (decs["BIAS"], 0), "SPREAD": (decs["SPREAD"], 0),
               "TONE": (decs["TONE"], 0)}
    inputs = [port("in", 0, 2)] + [port(next(d[7] for d in spec["decimals"] if d[1] == k), 1 + i, 1)
                                   for i, k in enumerate(SHAPER_ORDER)]
    n = 1 + len(SHAPER_ORDER)
    inputs += [u.value_port(t[4], n + i, boolean=True) for i, t in enumerate(spec["toggles"])]
    n += len(spec["toggles"])
    inputs += [u.value_port(c[5], n + i, boolean=False) for i, c in enumerate(spec["choices"])]
    n += len(spec["choices"])
    inputs += [port("table", n, 1), port("sync", n + 1, 2)]
    outputs = [oport("out", 0, 2), oport("display", 1, 4), oport("display2", 2, 4)]
    dsp = nitro(bins["shaper"], inputs, outputs,
                [wire(down), *(wire(*sources[k]) for k in SHAPER_ORDER),
                 *(wire(toggles[t[1]]) for t in spec["toggles"]), *(wire(choices[c[1]]) for c in spec["choices"]),
                 wire(table), wire(scan, 2)], per_voice=poly)
    mixer = nitro(bins["mix"], [port("wet", 0, 2), port("dry", 1, 2), port("mix", 2, 1), port("output", 3, 1),
                                u.value_port("quality", 4, boolean=False)],
                  [oport("out", 0, 2)],
                  [wire(dsp), wire(down), wire(decs["MIX"]), wire(decs["OUTPUT"]), wire(choices["QUALITY"])],
                  per_voice=poly)
    up = nitro(bins["up"], [port("input", 0, 2)], [oport("output", 0, 8)], [wire(mixer)], per_voice=poly)
    jack_out = obj(2000, "audio_source_atom", {
        "settings#6194": settings([wire(up)], poly=poly), "channel_count#607": v("Byte", OCTA),
        "oversampling#608": v("Byte", 0), "port_color#10378": v("Int16", SIGNAL),
        "name#3639": v("String", "Out"), "preset_identifier#3640": v("String", "OUT")})
    backdrop = obj(5512, "", {
        "settings#6194": settings([connection() for _ in range(9)]), "channel_count#607": v("Byte", 0),
        "name#374": v("String", ""), "prevent_parent_from_sleeping#11002": v("Bool", False),
        "preset_identifier#701": v("String", "BACKDROP"), "#16316": v("WideString", backdrop_sksl)})

    tips = {d[1]: d[6] for d in spec["decimals"]} | {t[1]: t[3] for t in spec["toggles"]} | {c[1]: c[4] for c in spec["choices"]}

    def item(class_id, rect, fields, name=""):
        return obj(class_id, name, {"layout_settings#6226": v("Object", grid_layout(*rect)),
                                    "is_visible#6309": v("Bool", True), "is_enabled#6310": v("Bool", True), **fields})

    def jack_item(atom, rect, tip, attenuator=None):
        return item(2001, rect, {"data_model#6220": ref(atom), "attribute_id#11012": v("Byte", 255),
                                 "title#6241": v("String", ""), "tooltip_text#6867": v("String", tip),
                                 "related_attenuator#10547": ref(attenuator) if attenuator else v("NullObject")},
                    "port_panel_item")

    def knob(atom, rect, title, size, tip, pie=998):
        return item(1687, rect, {"data_model#6220": ref(atom), "attribute_id#11012": v("Int16", 712),
                                 "title#6241": v("String", title), "knob_size#6223": v("Byte", size),
                                 "knob_style#7055": v("Byte", 2), "label_color#7056": v("Int16", 6),
                                 "pie_color#7057": v("Int16", pie), "show_value_popup#10569": v("Bool", True),
                                 "tooltip_text#6867": v("String", tip)}, "knob_panel_item")

    def toggle(atom, rect, title, tip):
        return item(1702, rect, {"data_model#6220": ref(atom), "attribute_id#11012": v("Byte", 255),
                                 "title#6241": v("String", title), "style#6240": v("Byte", 4),
                                 "label_style#6267": v("Byte", 0), "color#7527": v("Int16", SIGNAL),
                                 "tooltip_text#6867": v("String", tip)}, "toggle_button_panel_item")

    def chooser(atom, rect, tip):
        return item(1714, rect, {"data_model#6220": ref(atom), "attribute_id#11012": v("Int16", 457),
                                 "label_style#6262": v("Byte", 0), "style#6266": v("Byte", 0),
                                 "color#7528": v("Int16", 1), "tooltip_text#6867": v("String", tip)},
                    "popup_chooser_panel_item")

    def image(svg, rect, color, scale):
        # Bitwig's own icons (resources/icons/device/), tinted; 4 px per panel unit (bo gridmod.colour_fill)
        return item(1719, rect, {"tooltip_text#6867": v("String", ""), "filename#6258": v("String", svg),
                                 "svg_data#6259": v("String", ""), "color#6521": v("Int16", color),
                                 "scale#6767": v("Double", scale), "opacity#6768": v("Double", 1.0)},
                    "image_panel_item")

    def label(text, rect):
        return item(1683, rect, {"text#6219": v("String", text), "color#6520": v("Int16", 6),
                                 "horizontal_alignment#6400": v("Byte", 1), "vertical_alignment#6401": v("Byte", 1)},
                    "label_panel_item")

    face = [
        item(5517, (0, 0, WIDTH, HEIGHT), {"data_model#6220": ref(backdrop), "tooltip_text#6867": v("String", "")}),
        # Bitwig's own filter modules (SVF, as bo EQ1 copies it): jacks on the left edge, each modulation jack with a
        # small orange amount knob beside it, Out on the right edge at the top; knob sizes 1 small, 2 large (0 is
        # not a size: it drew the amount knobs oversized and clipped).
        jack_item(jack_audio, (0, 6, 5, 5), "In: audio"),
        jack_item(jack_pos, (0, 15, 5, 5), "Position: added to the Position knob, times its amount", pos_amount),
        knob(pos_amount, (5, 14, 7, 7), "", 1, "Position jack amount", pie=PURPLE),
        jack_item(jack_drive, (0, 24, 5, 5), "Drive: added to the Drive knob, times its amount in dB", drive_amount),
        knob(drive_amount, (5, 23, 7, 7), "", 1, "Drive jack amount, dB", pie=ORANGE),
        # black behind the table view: blockade.svg (a filled 15 px square) at 4 s / 15 for s units
        image("blockade.svg", (14, 5, 26, 26), BLACK, 26 * 4 / 15),
        item(3767, (14, 5, 26, 26), {
            "tooltip_text#6867": v("String", "The wavetable: click its name to browse, or drop a .wt file here"),
            "data_model#6220": ref(table), "table_index#16530": ref(decs["POSITION"]), "color#11351": v("Byte", 4),
            "use_3d_view#11354": v("Bool", True), "show_title#13939": v("Bool", True),
            "allow_browsing#13940": v("Bool", True)}, "wavetable_panel_item"),
        # captions as labels of their own on shared baselines (EB WaveFilter Grid, live test 4); Drive shows its
        # value (DRIVE_display), as Cutoff does there
        knob(decs["POSITION"], (42, 4, 11, 11), "", 2, tips["POSITION"], pie=PURPLE),
        label("Position", (40, 15, 15, 4)),
        knob(decs["DRIVE"], (54, 4, 11, 11), "", 2, tips["DRIVE"]),
        drive_label := label("Drive", (52, 15, 15, 4)),
        knob(decs["TONE"], (44, 21, 7, 7), "", 1, tips["TONE"]),
        label("Tone", (40, 28, 15, 4)),
        knob(decs["SPREAD"], (56, 21, 7, 7), "", 1, tips["SPREAD"]),
        label("Spread", (52, 28, 15, 4)),
        jack_item(jack_out, (WIDTH - 5, 6, 5, 5), "Out: audio"),
    ]
    inspector = [
        knob(decs["MIX"], (1, 1, 12, 11), "Mix", 1, tips["MIX"]),
        knob(decs["OUTPUT"], (13, 1, 12, 11), "Output", 1, tips["OUTPUT"]),
        knob(decs["BIAS"], (26, 1, 12, 11), "Bias", 1, tips["BIAS"]),
        toggle(toggles["AUTOGAIN"], (1, 13, 18, 5), "Auto Gain", tips["AUTOGAIN"]),
        chooser(choices["QUALITY"], (20, 13, 18, 5), tips["QUALITY"]),
    ]

    # F1 help (help_grid.py): each item its help ID; the tooltip is the help's description (the gate, GRID004).
    # Callouts: face jacks and amounts on the left, the rest of the face on the right, the Inspector's below.
    if help_text is not None:
        face_keys = ["in", "position_in", "position_amount", "drive_in", "drive_amount", "table", "position",
                     "drive", "tone", "spread", "out"]
        inspector_keys = ["mix", "output", "bias", "autogain", "quality"]
        helped = [i for i in face if i["fields"].get("data_model#6220") and i is not face[0]]
        for f, k in zip(helped, face_keys, strict=True):
            location = 1 if k in ("in", "position_in", "position_amount", "drive_in", "drive_amount") else 2
            f["fields"].update({"help_id#10543": v("String", f"ebtableshaper.{k}"),
                                "help_location#10546": v("Byte", location),
                                "tooltip_text#6867": v("String", help_text[f"ebtableshaper.{k}.desc"])})
        for f, k in zip(inspector[:5], inspector_keys, strict=True):
            f["fields"].update({"help_id#10543": v("String", f"ebtableshaper.{k}"),
                                "help_location#10546": v("Byte", 4),
                                "tooltip_text#6867": v("String", help_text[f"ebtableshaper.{k}.desc"])})

    expressions = [obj(1728, "panel_expression", {"expression#6274": v("String", "DRIVE_display"),
                                                  "panel_item#6275": ref(drive_label),
                                                  "attribute_id#6316": v("Int16", 6219)})]    # the label's text

    def panel(name, items, width, height, *, border, title, exprs=()):
        root = obj(1681, "grid_panel_item", {
            "items#6221": v("ObjectList", u.owned(*items)), "border_style#6228": v("Byte", border),
            "title#6242": v("String", title), "show_title#6243": v("Bool", bool(title)),
            "title_color#6522": v("Int16", SIGNAL)})
        return obj(1680, "panel", {"name#6211": v("String", name), "root_item#6212": v("Object", root),
                                   "width#6232": v("Byte", width), "height#6233": v("Byte", height),
                                   "expressions#6277": v("ObjectList", u.owned(*exprs))})

    main = panel("Main", face, WIDTH, HEIGHT, border=1, title=identity["name"], exprs=expressions)
    side = panel("Inspector", inspector, INSPECTOR_W, INSPECTOR_H, border=0, title="")
    children = [backdrop, *decs.values(), *toggles.values(), *choices.values(), pos_amount, drive_amount,
                jack_audio, jack_pos, jack_drive, ctl, scan, table, down, dsp, mixer, up, jack_out]
    body = obj(1904, "generic_module", {
        "settings#6194": v("NullObject"), "child_components#173": v("ObjectList", u.owned(*children)),
        "panels#6213": v("ObjectList", u.owned(main, side)), "proxy_in_ports#177": v("ObjectList", []),
        "proxy_out_ports#178": v("ObjectList", []), "fft_order#6566": v("Byte", 0),
        "analysis_fft_order#11047": v("Byte", 11), "analysis_fft_fall_speed#11110": v("Byte", 1),
        "device_revision#13647": v("Byte", identity["revision"]), "device_UUID#6369": v("Uuid", identity["uuid"]),
        "device_name#6370": v("String", identity["name"]), "description#6371": v("String", identity["description"]),
        "creator#6372": v("String", "Elodea Blackstar"), "keywords#6374": v("String", spec["keywords"]),
        "category#6375": v("String", "Distortion"), "has_been_modified#6376": v("Bool", True),
        "accent_color#9796": v("Byte", 0), "sort_order#10243": v("Byte", SORT_ORDER)})
    body["fields"]["inspector_panel#9820"] = ref(side)
    ids = {id(o): i for i, o in enumerate(iter_owned_objects(body), 1)}
    for wrapper, key, target in bindings:
        wrapper[key] = ids[id(target)]

    revision = hashlib.sha1(identity["uuid"].encode() + bytes([identity["revision"]]) + b"".join(bins.values())).hexdigest()
    meta = {key: v("String", val) for key, val in (
        ("application_version_name", profile["version"]), ("branch", ""), ("comment", ""),
        ("creator", "Elodea Blackstar"), ("device_category", "Distortion"), ("device_description", identity["description"]),
        ("device_id", f"module:{identity['uuid']}"), ("device_name", identity["name"]), ("revision_id", revision),
        ("tags", spec["keywords"]), ("type", MODULE_TYPE))}
    meta.update(device_uuid=v("Uuid", identity["uuid"]), revision_no=v("Int32", identity["revision"]),
                sort_order=v("Byte", SORT_ORDER))
    return {"header": {"format_version": 3, "serialization_format": 2, "document_version": 202,
                       "object_offset": 0, "resources_offset": 0, "flags": 0},
            "metadata": {"class_id": 4, "class_name": "meta", "wide_names": [False] * len(meta), "fields": meta},
            "body": body, "meta_nonce": "0" * 32, "body_nonce": "0" * 32}
