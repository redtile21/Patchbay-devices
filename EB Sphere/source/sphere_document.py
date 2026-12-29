"""EB Sphere's document: the DSP, the display feed (view.nitro) and the hardware panel (spec.py, devices/common/retro.py).
The drag pad is the probe's pad 1 (../probe, live 2026-12-23): the drawing, and over it a native display (1804) with one
point (1806) bound to two parameters, after polarity's Spurlauf. The latency marker is EB Limiter's."""
from __future__ import annotations

import hashlib

import meta as m
import demo_document as d   # EB Gain's builder: parameters, ports, settings
from devices.common import retro
from devices.common.document_graph import iter_owned_objects
from devices.common.panel_helpers import connection, grid_layout, obj, value as v

from spec import RETRO

owned = d.owned
# name, identifier, min, max, default, digits, Nitro port, tooltip. The identifiers are saved in projects: never change them.
PARAMS = (
    ("Left / Right", "POS_X", -100.0, 100.0, 0.0, 0, "pos_x", "Side to side, as a share of the room's width"),
    ("Back / Front", "POS_Y", -100.0, 100.0, 50.0, 0, "pos_y", "Behind you or in front of you"),
    ("Down / Up", "POS_Z", -100.0, 100.0, 0.0, 0, "pos_z", "Below or above you. Needs treble in the sound to work"),
    ("Near / Far", "NEAR_FAR", 0.0, 100.0, 35.0, 0, "near_far", "The room's size: half its width is 0.4 m at 0, 1.6 m at 35, 20 m at 100"),
    ("Output", "OUTPUT", -24.0, 12.0, 0.0, 1, "output_db", "Output level in dB"),
    ("Room", "ROOM", 0.0, 100.0, 30.0, 0, "room", "Wall reflections and reverb: low settings give closeness, high ones a long reverb. The room's size follows Near / Far"),
    ("Width", "WIDTH", 0.0, 100.0, 30.0, 0, "width", "Spreads left and right of a stereo sound apart. 0 is a point; a mono sound stays a point"),
    ("Fade", "FADE", 0.0, 100.0, 50.0, 0, "fade", "How much the level drops with distance. 0: not at all, 100: as in the open air"),
)
WIDTH, HEIGHT = RETRO["width"], retro.H


def document(project, binary, view_binary, shader):
    bindings = []

    def ref(target, *, entry=False):
        wrapper = {"ObjectRef": 0} if entry else v("ObjectRef", 0)
        bindings.append((wrapper, "ObjectRef" if entry else "value", target))
        return wrapper

    def wire(target, port=0):
        w = connection(port=port)
        w["Object"]["fields"]["source_component#248"] = ref(target)
        return w

    source = d.proxy()
    first = connection()
    first["Object"]["fields"]["source_component#248"] = v("Object", source)
    audio = obj(2000, "audio_source_atom", {
        "settings#6194": d.settings([first]), "channel_count#607": v("Byte", 0), "oversampling#608": v("Byte", 0),
        "port_color#10378": v("Int16", 999), "name#3639": v("String", "In"), "preset_identifier#3640": v("String", "IN")})
    x, y, z, *_ = params = [d.parameter(*p[:6]) for p in PARAMS]
    speakers = d.boolean_parameter("Speakers", "SPEAKERS", False)
    dsp = obj(1721, "nitro_atom", {
        "settings#6194": d.settings([wire(source), *(wire(p) for p in params), wire(speakers)]),
        "channel_count#607": v("Byte", 0), "oversampling#608": v("Byte", 0), "fft_order#6567": v("Byte", 0),
        "code_storage#10421": v("ByteArray", [0, *binary]), "is_code_storage_binary_ast#14616": v("Bool", True),
        "use_code_path#11360": v("Bool", False), "code_path#11357": v("String", ""),
        "nitro_inputs#15756": v("ObjectList", owned(d.nitro_port("in", 0, 2, output=False), *(
            d.nitro_port(p[6], i, 1, output=False) for i, p in enumerate(PARAMS, 1)),
            d.value_port("speakers", 1 + len(PARAMS), boolean=True))),
        "nitro_outputs#15757": v("ObjectList", owned(d.nitro_port("out", 0, 2, output=True),
                                                      d.nitro_port("display", 1, 4, output=True)))})
    named = dict(zip((p[1] for p in PARAMS), params))
    # what the display shows: the sound's place as the DSP uses it (modulation included), a trail, the input's level
    view = obj(1721, "nitro_atom", {
        "settings#6194": d.settings([wire(source), wire(dsp, 1), wire(named["WIDTH"]), wire(named["ROOM"])]),
        "channel_count#607": v("Byte", 0), "oversampling#608": v("Byte", 0), "fft_order#6567": v("Byte", 0),
        "code_storage#10421": v("ByteArray", [0, *view_binary]), "is_code_storage_binary_ast#14616": v("Bool", True),
        "use_code_path#11360": v("Bool", False), "code_path#11357": v("String", ""),
        "nitro_inputs#15756": v("ObjectList", owned(*(d.nitro_port(n, i, c, output=False) for i, (n, c) in enumerate(
            (("in", 2), ("place", 4), ("width", 1), ("room", 1)))))),
        "nitro_outputs#15757": v("ObjectList", owned(*(d.nitro_port(n, i, 4, output=True) for i, n in enumerate(("now", "recent", "older")))))})
    drawing = obj(5512, "", {
        "settings#6194": d.settings([*(wire(view, i) for i in range(3)), *(connection() for _ in range(6))]),
        "channel_count#607": v("Byte", 0), "name#374": v("String", ""),
        "prevent_parent_from_sleeping#11002": v("Bool", True),       # the glow must move with nothing playing
        "preset_identifier#701": v("String", "PANEL_DRAWING"), "#16316": v("WideString", shader)})

    shown = {"is_visible#6309": v("Bool", True), "is_enabled#6310": v("Bool", True)}

    def picture(*at):
        return obj(5517, "", {"layout_settings#6226": v("Object", grid_layout(*at)), **shown,
                              "tooltip_text#6867": v("String", ""), "help_id#10543": v("String", ""),
                              "help_location#10546": v("Byte", 0), "data_model#6220": ref(drawing)})

    def handle(cid, name, fields):
        return obj(cid, name, {
            "layout_settings#6226": v("Object", obj(1803, "stack_panel_item_layout_settings", {
                "width#6217": v("Int16", 0), "height#6218": v("Int16", 0)})),
            "is_visible#6309": v("Bool", True), "is_enabled#6310": v("Bool", True),
            "is_interactive#6499": v("Bool", True), "limit_to_display_range#11117": v("Bool", True),
            "color#6518": v("Byte", 6), "press_action#10779": v("String", ""), "release_action#10888": v("String", ""),
            **fields})

    def point(px, py, tip):
        return handle(1806, "display_point_panel_item", {
            "component_x#6512": ref(px) if px else v("NullObject"), "component_y#6513": ref(py) if py else v("NullObject"),
            "gain_x#6991": v("Double", 1), "gain_y#6992": v("Double", 1),
            "offset_x#6500": v("Double", 0), "offset_y#6501": v("Double", 0),
            "label#6496": v("String", ""), "point_style#13594": v("Byte", 0),
            "show_modulated_value#6730": v("Bool", False), "tooltip_text#6867": v("String", tip)})

    def plot(children, help_id, *at):
        return obj(1804, "display_panel_item", {
            "layout_settings#6226": v("Object", grid_layout(*at)), "items#6221": v("ObjectList", owned(*children)), **shown,
            "help_id#10543": v("String", help_id), "help_location#10546": v("Byte", 0),
            "border_style#6228": v("Byte", 0), "brightness#6245": v("Byte", 0),
            "x_min#6504": v("Double", -110), "x_max#6505": v("Double", 110), "x_domain#6506": v("Byte", 0), "x_unit#6507": v("Byte", 0),
            "y_min#6508": v("Double", -110), "y_max#6509": v("Double", 110), "y_domain#6510": v("Byte", 0), "y_unit#6511": v("Byte", 0),
            **{f"{s}_margin_visible#{i}": v("Bool", False) for s, i in zip(("left", "right", "top", "bottom"), range(10289, 10293))}})

    def knob(param, info, place):
        g = retro.KNOBS[place["size"]]
        return obj(1687, "knob_panel_item", {
            "layout_settings#6226": v("Object", grid_layout(place["x"], place["y"], g["w"], g["h"])), **shown,
            "tooltip_text#6867": v("String", info[7]), "data_model#6220": ref(param), "title#6241": v("String", info[0]),
            "knob_size#6223": v("Byte", place["size"]), "show_value_popup#10569": v("Bool", True), "attribute_id#11012": v("Int16", 712),
            "knob_style#7055": v("Byte", g["style"]), "label_color#7056": v("Int16", 6), "pie_color#7057": v("Byte", 1)})

    # Bitwig's own controls, then the faceplate over them with holes for the windows and the knobs' value arcs; the
    # pictures take no clicks, so knobs, switch and drag points work through it
    room, (top, side) = RETRO["window"], RETRO["extra_windows"]
    pictures, rules = retro.overlay(RETRO, [(p[0], p[1], *p[2:5]) for p in PARAMS])
    items = [
        picture(*room), picture(*top), plot([point(x, y, "Drag: left / right and back / front")], "eb.sphere.pad", *top),
        picture(*side), plot([point(None, z, "Drag: down / up")], "eb.sphere.strip", *side),
        *(knob(p, q, RETRO["knobs"][q[1]]) for p, q in zip(params, PARAMS)),
        obj(1702, "toggle_button_panel_item", {
            "layout_settings#6226": v("Object", grid_layout(*RETRO["lamps"]["SPEAKERS"]["rect"])), **shown,
            "tooltip_text#6867": v("String", "Off: full 3D for headphones. On: panning and tone that hold up on speakers and in mono"),
            "data_model#6220": ref(speakers), "title#6241": v("String", "Speakers"), "icon_name#6239": v("String", ""),
            "style#6240": v("Byte", 2), "label_style#6267": v("Byte", 1), "color#7527": v("Int16", 6)}),
        *pictures]
    expressions = [obj(1728, "panel_expression", {"expression#6274": v("String", e), "panel_item#6275": ref(t),
                                                  "attribute_id#6316": v("Int16", 6309)}) for e, t in rules]
    grid = obj(1681, "grid_panel_item", {
        "layout_settings#6226": v("NullObject"), "items#6221": v("ObjectList", owned(*items)), "border_style#6228": v("Byte", 0),
        "title#6242": v("String", ""), "show_title#6243": v("Bool", False), "title_color#6522": v("Byte", 6), "brightness#6245": v("Byte", 0)})
    panel = obj(1680, "panel", {"name#6211": v("String", "Main"), "root_item#6212": v("Object", grid),
                                "width#6232": v("Int16", WIDTH), "height#6233": v("Byte", HEIGHT), "expressions#6277": v("ObjectList", owned(*expressions))})
    latency = obj(1437, "processing_delay_placeholder_component", {
        "settings#6194": d.settings([wire(dsp, 0), connection()]), "delay_in_samples#5331": v("Int32", 2),
        "placeholder_delay_unit#5333": v("Byte", 0), "include_input_latency#6435": v("Bool", False),
        "include_output_latency#5334": v("Bool", False), "include_block_size#7158": v("Bool", False)})
    out = d.proxy(output=True)
    out["fields"]["settings#6194"] = d.settings([wire(latency, 0)])
    ident, text = project["identity"], project["presentation"]["description"]
    body = obj(151, "device_contents", {
        "child_components#173": v("ObjectList", owned(audio, *params, speakers, dsp, view, drawing, latency)), "panels#6213": v("ObjectList", owned(panel)),
        "proxy_in_ports#177": v("ObjectList", [ref(source, entry=True), *owned(d.proxy(note=True))]),
        "proxy_out_ports#178": v("ObjectList", owned(out)),
        "device_UUID#385": v("Uuid", ident["uuid"]), "device_name#386": v("String", project["name"]), "description#2057": v("String", text),
        "creator#387": v("String", ident["creator"]), "category#390": v("String", ident["category"]),
        "suggest_for_note_input#4846": v("Bool", False), "suggest_for_audio_input#4847": v("Bool", True),
        "settings#6194": v("NullObject"), "fft_order#6566": v("Byte", 0), "analysis_fft_order#11047": v("Byte", 11),
        "analysis_fft_fall_speed#11110": v("Byte", 1), "device_revision#13647": v("Byte", m.REVISION),
        "sleep_level_threshold#1977": v("Double", -96.0), "sleep_level_timeout#1978": v("Double", 1.0), "prevent_sleep#14608": v("Bool", False),
        "comment#388": v("String", ""), "keywords#389": v("String", "spatial 3d panner binaural position distance elodea blackstar EB"), "device_type#391": v("Byte", 0),
        "has_been_modified#392": v("Bool", True), "color_tint#13354": v("Color", [0.0] * 4)})
    ids = {id(o): i for i, o in enumerate(iter_owned_objects(body), 1)}
    for wrapper, key, target in bindings:
        wrapper[key] = ids[id(target)]
    meta = d.metadata(project, hashlib.sha1(f"{ident['uuid']}/v{m.REVISION}".encode()).hexdigest())
    meta["fields"]["tags"] = v("String", "spatial 3d panner binaural position distance elodea blackstar EB")
    return {"header": {"format_version": 3, "serialization_format": 2, "document_version": 207, "object_offset": 0, "resources_offset": 0, "flags": 0},
            "metadata": meta, "body": body, "meta_nonce": "0" * 32, "body_nonce": "0" * 32}
