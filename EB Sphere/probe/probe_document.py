"""The probe's document. The drag point (class 1806 in a 1804 display) follows polarity's Spurlauf
(bitwig-devices, devices/spurlauf/build.py, region_plot), with both axes bound; the lines (1807) follow Stutter."""
from __future__ import annotations

import hashlib

import demo_document as d   # EB Gain's builder: parameters, ports, settings
from devices.common.document_graph import iter_owned_objects
from devices.common.panel_helpers import connection, grid_layout, obj, value as v

owned = d.owned
PARAMS = (("Left / Right", "POS_X", -100.0, 100.0, 0.0, 0), ("Back / Front", "POS_Y", -100.0, 100.0, 50.0, 0),
          ("Down / Up", "POS_Z", -100.0, 100.0, 0.0, 0))
WIDTH, HEIGHT = 172, 53


def document(project, binary, shader):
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
    x, y, z = params = [d.parameter(*p) for p in PARAMS]
    dsp = obj(1721, "nitro_atom", {
        "settings#6194": d.settings([wire(source), *(wire(p) for p in params)]),
        "channel_count#607": v("Byte", 0), "oversampling#608": v("Byte", 0), "fft_order#6567": v("Byte", 0),
        "code_storage#10421": v("ByteArray", [0, *binary]), "is_code_storage_binary_ast#14616": v("Bool", True),
        "use_code_path#11360": v("Bool", False), "code_path#11357": v("String", ""),
        "nitro_inputs#15756": v("ObjectList", owned(d.nitro_port("in", 0, 2, output=False), *(
            d.nitro_port(n, i, 1, output=False) for i, n in enumerate(("pos_x", "pos_y", "pos_z"), 1)))),
        "nitro_outputs#15757": v("ObjectList", owned(d.nitro_port("out", 0, 2, output=True),
                                                      d.nitro_port("display", 1, 4, output=True)))})
    drawing = obj(5512, "", {
        "settings#6194": d.settings([wire(dsp, 1), *(connection() for _ in range(8))]),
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

    def point(px, py, modulated):
        return handle(1806, "display_point_panel_item", {
            "component_x#6512": ref(px) if px else v("NullObject"), "component_y#6513": ref(py) if py else v("NullObject"),
            "gain_x#6991": v("Double", 1), "gain_y#6992": v("Double", 1),
            "offset_x#6500": v("Double", 0), "offset_y#6501": v("Double", 0),
            "label#6496": v("String", ""), "point_style#13594": v("Byte", 0),
            "show_modulated_value#6730": v("Bool", modulated), "tooltip_text#6867": v("String", "Drag me")})

    def line(target, horizontal):
        return handle(1807, "display_line_panel_item", {
            "component#6503": ref(target), "is_horizontal#6498": v("Bool", horizontal), "offset#6497": v("Double", 0)})

    def plot(children, *at):
        return obj(1804, "display_panel_item", {
            "layout_settings#6226": v("Object", grid_layout(*at)), "items#6221": v("ObjectList", owned(*children)), **shown,
            "border_style#6228": v("Byte", 0), "brightness#6245": v("Byte", 0),
            "x_min#6504": v("Double", -110), "x_max#6505": v("Double", 110), "x_domain#6506": v("Byte", 0), "x_unit#6507": v("Byte", 0),
            "y_min#6508": v("Double", -110), "y_max#6509": v("Double", 110), "y_domain#6510": v("Byte", 0), "y_unit#6511": v("Byte", 0),
            **{f"{s}_margin_visible#{i}": v("Bool", False) for s, i in zip(("left", "right", "top", "bottom"), range(10289, 10293))}})

    def label(text, *at):
        return obj(1683, "label_panel_item", {
            "layout_settings#6226": v("Object", grid_layout(*at)), "text#6219": v("String", text), "color#6520": v("Int16", 1),
            "horizontal_alignment#6400": v("Byte", 1), "vertical_alignment#6401": v("Byte", 1)})

    def knob(param, title, *at):
        return obj(1687, "knob_panel_item", {
            "layout_settings#6226": v("Object", grid_layout(*at)), **shown, "tooltip_text#6867": v("String", title),
            "data_model#6220": ref(param), "title#6241": v("String", title), "knob_size#6223": v("Byte", 1),
            "show_value_popup#10569": v("Bool", True), "attribute_id#11012": v("Int16", 712), "knob_style#7055": v("Byte", 3),
            "label_color#7056": v("Int16", 6), "pie_color#7057": v("Byte", 6)})

    pad, strip = (44, 45), (8, 45)
    items = [
        # 1: the picture first, the native handle over it; the handle shows the set value
        label("1 handle on top", 2, 1, 44, 5), picture(2, 7, *pad), plot([point(x, y, False)], 2, 7, *pad),
        label("Up", 48, 1, 8, 5), picture(48, 7, *strip), plot([point(None, z, False)], 48, 7, *strip),
        # 2: the native handle first, the picture over it (as Stutter and Spurlauf); it must still take the mouse
        label("2 picture on top", 58, 1, 44, 5), plot([point(x, y, False)], 58, 7, *pad), picture(58, 7, *pad),
        # 3: the fallback, two lines; and whether show_modulated_value draws anything
        label("3 lines + modulated", 104, 1, 44, 5), picture(104, 7, *pad),
        plot([line(x, True), line(y, False), point(x, y, True)], 104, 7, *pad),
        *(knob(p, spec[0], 150, 2 + 17 * i, 20, 16) for i, (p, spec) in enumerate(zip(params, PARAMS)))]
    grid = obj(1681, "grid_panel_item", {
        "layout_settings#6226": v("NullObject"), "items#6221": v("ObjectList", owned(*items)), "border_style#6228": v("Byte", 0),
        "title#6242": v("String", ""), "show_title#6243": v("Bool", False), "title_color#6522": v("Byte", 6), "brightness#6245": v("Byte", 0)})
    panel = obj(1680, "panel", {"name#6211": v("String", "Main"), "root_item#6212": v("Object", grid),
                                "width#6232": v("Int16", WIDTH), "height#6233": v("Byte", HEIGHT), "expressions#6277": v("ObjectList", [])})
    out = d.proxy(output=True)
    out["fields"]["settings#6194"] = d.settings([wire(dsp, 0)])
    ident, text = project["identity"], project["presentation"]["description"]
    body = obj(151, "device_contents", {
        "child_components#173": v("ObjectList", owned(audio, *params, dsp, drawing)), "panels#6213": v("ObjectList", owned(panel)),
        "proxy_in_ports#177": v("ObjectList", [ref(source, entry=True), *owned(d.proxy(note=True))]),
        "proxy_out_ports#178": v("ObjectList", owned(out)),
        "device_UUID#385": v("Uuid", ident["uuid"]), "device_name#386": v("String", project["name"]), "description#2057": v("String", text),
        "creator#387": v("String", ident["creator"]), "category#390": v("String", ident["category"]),
        "suggest_for_note_input#4846": v("Bool", False), "suggest_for_audio_input#4847": v("Bool", True),
        "settings#6194": v("NullObject"), "fft_order#6566": v("Byte", 0), "analysis_fft_order#11047": v("Byte", 11),
        "analysis_fft_fall_speed#11110": v("Byte", 1), "device_revision#13647": v("Byte", 1),
        "sleep_level_threshold#1977": v("Double", -96.0), "sleep_level_timeout#1978": v("Double", 0.05), "prevent_sleep#14608": v("Bool", False),
        "comment#388": v("String", ""), "keywords#389": v("String", "test"), "device_type#391": v("Byte", 0),
        "has_been_modified#392": v("Bool", True), "color_tint#13354": v("Color", [0.0] * 4)})
    ids = {id(o): i for i, o in enumerate(iter_owned_objects(body), 1)}
    for wrapper, key, target in bindings:
        wrapper[key] = ids[id(target)]
    meta = d.metadata(project, hashlib.sha1(f"{ident['uuid']}/v1".encode()).hexdigest())
    meta["fields"]["tags"] = v("String", "test")
    return {"header": {"format_version": 3, "serialization_format": 2, "document_version": 207, "object_offset": 0, "resources_offset": 0, "flags": 0},
            "metadata": meta, "body": body, "meta_nonce": "0" * 32, "body_nonce": "0" * 32}
