"""EB WaveFilter: the device document. The EB unit framework's document() (devices/eb-unit/unit_document2.py), plus:

    Position ──► scan.nitro ──phase, index──► wavetable_lfo_atom (the table) ──Out──┐
                    └──────── sync <step, m> ─────────────────────────────────────┐ │
    audio in ──► delay compensation ──► wavefilter.nitro ◄── knobs, toggles, Phase ◄──┴─┘
                     │                       ├─ out ──► latency marker (0) ──► FX slot ──┐
                     └──► delay compensation (dry) ─────────────────────────────────┴─► mix.nitro (Mix, Output)
                                             │                                              ├─► latency marker (308) ──► out
                                             │                                              └─► spectrum analyser
                                             └─ display, display2 ──► response shader

The FX slot wiring is polarity's Multiband FX-4's. mix.nitro delays the dry input by 308 samples itself, matching the
filter (a fourth output on wavefilter.nitro is NITRO014's risk).

The filter's delay is fixed at LATENCY samples; the placeholder reports it to Bitwig, which compensates it (proved by
probe 2's bounce, ../../bitwig-devices-blueprint/devices/wavefilter-probe2).

Panel: Bitwig's table view (browsable; WigTable's Apply to Device reaches the LFO) over the response display (the
native spectrum of the output behind the response shader), the controls on the right.

What the probe established (../probe/README.md): Bitwig's wavetable oscillator stays silent in a Patchbay device, the
wavetable LFO works; the table view must drive the one atom that reads the table; Position must run 0..1; Nitro ports
wider than 4 crash the engine; the framework's main_panel sizes a display item to the whole display.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from devices.common.document_graph import iter_owned_objects
from devices.common.panel_helpers import connection, grid_layout, obj, value as v
import unit_document2 as u

HERE = Path(__file__).resolve().parent
TOP, PANEL_HEIGHT = u.TOP, u.PANEL_HEIGHT
LATENCY = 308   # wavefilter.nitro's fixed delay (ref.latency)


def decibels(vt):
    """A value in dB: domain and engine domain DECIBEL with unit DECIBEL (polarity's Filar, Output), so Bitwig shows the
    stored dB and the Nitro still gets dB. With the LINEAR domain Bitwig takes the value for a gain and shows its
    20 log10: NaN below zero (live, 2026-12-21). Origin 3: the arc starts at the default, 0 dB."""
    vt["domain#294"] = v("Byte", 1)
    vt["engine_domain#295"] = v("Byte", 1)
    vt["value_origin#3014"] = v("Byte", 3)
    vt["unit#296"] = v("Byte", 2)


def table_reference():
    """The default table, Bitwig's factory Analog/Saw Softening (128 frames: a saw growing darker, the factory table
    closest to a lowpass sweep), as a wavetable_reference (class 3843): the form Bitwig 6.1.10 wrote into a Poly Grid
    preset, with the file's name, package path, MD5 and size. The file reference's last field lists its owner; the
    caller binds it. Our own LP-BP-HP 12dB can't be the device's table: embedded in the device file (as in a preset)
    Bitwig ignores it and loads its default, Standard Four (rev 10 live test); the Init preset carries it instead."""
    return json.loads((HERE / "table_reference.json").read_text(encoding="utf-8"))


# The panel, as Bitwig's own devices (and animatek's atek303, github.com/animatek/animatek-bitwig) build it: framed
# sections (grid_panel_item, border style 1) on the device background, controls placed relative to their section,
# titled knobs at Bitwig's LARGE size (19 x 15, knob style 2, the native arc colour 999), and the FX slot's chain box
# (component_display_panel_item, as Multiband FX-4). The EB metal caps sit over the knobs (common/metal_knob.py).
KNOB_W, KNOB_H, KNOB_SIZE, KNOB_STYLE = 19, 15, 2, 2
# the cap over a LARGE knob: centre and radius in grid units. Radius: V0 HAT's knob body in a screenshot (3.9 units;
# arc 5.4). Centre: the native arc's centre, fitted in a screenshot of this panel (6.01 px a unit), 0.2 left of and
# 0.45 above the rect's centre line and the first estimate (5.9).
CAP = (9.3, 5.45, 3.9)


def native_panel(spec, ref, backdrop_ref, knobs, toggles, choices, drawing_ref, spectrum, table_ref, position_ref, fx_ref, ground_ref):
    from devices.common import metal_knob
    by_name = {d[0]: d for d in spec["decimals"]}
    tog = {t[0]: t for t in spec["toggles"]}
    cho = {c[0]: c for c in spec["choices"]}
    exprs = []

    def common(x, y, w, h):
        return {"layout_settings#6226": v("Object", grid_layout(x, y, w, h)),
                "is_visible#6309": v("Bool", True), "is_enabled#6310": v("Bool", True)}

    def knob(name, x, y):
        d = by_name[name]
        item = obj(1687, "knob_panel_item", {
            **common(x, y, KNOB_W, KNOB_H), "tooltip_text#6867": v("String", d[6]), "data_model#6220": knobs[name],
            "title#6241": v("String", name), "knob_size#6223": v("Byte", KNOB_SIZE),
            "show_value_popup#10569": v("Bool", True), "attribute_id#11012": v("Int16", 712),
            "knob_style#7055": v("Byte", KNOB_STYLE), "label_color#7056": v("Int16", 6), "pie_color#7057": v("Int16", 999)})
        cx, cy, r = CAP
        caps = [metal_knob.image_item(x, y, KNOB_W, KNOB_H, metal_knob.cap_svg(KNOB_W, KNOB_H, cx, cy, r))]
        for j in range(metal_knob.STEPS):
            it = metal_knob.image_item(x, y, KNOB_W, KNOB_H, pointer(cx, cy, r, j), visible=False)
            caps.append(it)
            exprs.append(obj(1728, "panel_expression", {
                "expression#6274": v("String", metal_knob.step_rule(d[1], d[2], d[3], j)), "panel_item#6275": ref(it),
                "attribute_id#6316": v("Int16", 6309)}))
        return [item, *caps]

    def pointer(cx, cy, r, step):
        import math
        a = math.radians(-metal_knob.SWEEP / 2 + metal_knob.SWEEP * step / (metal_knob.STEPS - 1))
        sx, sy, u_ = math.sin(a), -math.cos(a), metal_knob.UNIT_PX
        return metal_knob._wrap(KNOB_W, KNOB_H,
                                f'<line x1="{(cx + .3 * r * sx) * u_:.2f}" y1="{(cy + .3 * r * sy) * u_:.2f}" '
                                f'x2="{(cx + .8 * r * sx) * u_:.2f}" y2="{(cy + .8 * r * sy) * u_:.2f}" '
                                f'stroke="{metal_knob.POINTER}" stroke-width="{.3 * r / 2.17 * u_:.2f}" stroke-linecap="round"/>')

    def toggle(name, x, y, w, h):
        t = tog[name]
        return [obj(1702, "toggle_button_panel_item", {
            **common(x, y, w, h), "tooltip_text#6867": v("String", t[3]), "data_model#6220": toggles[name],
            "title#6241": v("String", name), "icon_name#6239": v("String", t[6]), "style#6240": v("Byte", 2),
            "label_style#6267": v("Byte", t[7]), "color#7527": v("Int16", 1)})]

    def chooser(name, x, y, w, h):
        c = cho[name]
        return [obj(1714, "popup_chooser_panel_item", {
            **common(x, y, w, h), "tooltip_text#6867": v("String", c[4]), "data_model#6220": choices[name],
            "attribute_id#11012": v("Int16", 457), "label_style#6262": v("Byte", 0),
            "style#6266": v("Byte", spec.get("chooser_style", 0)), "color#7528": v("Int16", 1)})]

    def drawing(x, y, w, h):
        return [obj(5517, "", {**common(x, y, w, h), "tooltip_text#6867": v("String", ""),
                               "help_id#10543": v("String", ""), "help_location#10546": v("Byte", 0),
                               "data_model#6220": drawing_ref})]

    def ground(x, y, w, h):
        # black under the table view and the display (rev 12, EB TableShaper): an opaque drawing; no F1 callout
        return obj(5517, "", {**common(x, y, w, h), "tooltip_text#6867": v("String", ""),
                              "help_id#10543": v("String", ""), "help_location#10546": v("Byte", 0),
                              "data_model#6220": ground_ref})

    def table(x, y, w, h):
        return [ground(x, y, w, h), obj(3767, "wavetable_panel_item", {
            **common(x, y, w, h),
            "tooltip_text#6867": v("String", "The wavetable: click its name to browse, or drop a .wt file here. WigTable's Apply to Device loads here too"),
            "help_id#10543": v("String", "eb.wavefilter.table"), "help_location#10546": v("Byte", 0),
            "data_model#6220": table_ref, "table_index#16530": position_ref,
            "color#11351": v("Byte", 4), "use_3d_view#11354": v("Bool", True),
            "show_title#13939": v("Bool", True), "allow_browsing#13940": v("Bool", True)})]

    def response(x, y, w, h):
        spectrum["fields"]["layout_settings#6226"] = v("Object", grid_layout(x, y, w, h))
        # one F1 callout for the display: the response drawing's (an empty help ID keeps help_ids from adding one)
        spectrum["fields"]["help_id#10543"] = v("String", "")
        spectrum["fields"]["help_location#10546"] = v("Byte", 0)
        return [ground(x, y, w, h), spectrum, *drawing(x, y, w, h)]    # black, the native spectrum, the response shader

    def fx(x, y, w, h):
        return [obj(1704, "component_display_panel_item", {**common(x, y, w, h), "data_model#6220": fx_ref,
                                                            "help_id#10543": v("String", "eb.wavefilter.fx"),
                                                            "help_location#10546": v("Byte", 0)})]

    build = {"knob": knob, "toggle": toggle, "chooser": chooser, "table": table, "response": response, "fx": fx}
    sections = []
    for (sx, sy, sw, sh, contents), help_name in zip(spec["panel"]["sections"], spec["panel"]["section_help"]):
        items = [it for kind, *args in contents for it in build[kind](*args)]
        sections.append(obj(1681, "grid_panel_item", {
            "layout_settings#6226": v("Object", grid_layout(sx, sy, sw, sh)), "items#6221": v("ObjectList", u.owned(*items)),
            "border_style#6228": v("Byte", 1), "title#6242": v("String", ""), "show_title#6243": v("Bool", False),
            "title_color#6522": v("Byte", 6), "brightness#6245": v("Byte", 0),
            "help_id#10543": v("String", f"eb.wavefilter.{help_name}"), "help_location#10546": v("Byte", 0)}))
    loose = [it for kind, *args in spec["panel"].get("loose", ()) for it in build[kind](*args)]
    back = obj(5517, "", {**common(0, 0, spec["panel"]["width"], PANEL_HEIGHT), "tooltip_text#6867": v("String", ""),
                          "help_id#10543": v("String", ""), "help_location#10546": v("Byte", 0),
                          "data_model#6220": backdrop_ref})
    root = obj(1681, "grid_panel_item", {
        "layout_settings#6226": v("NullObject"), "items#6221": v("ObjectList", u.owned(back, *sections, *loose)),
        "border_style#6228": v("Byte", 0), "title#6242": v("String", ""), "show_title#6243": v("Bool", False),
        "title_color#6522": v("Byte", 6), "brightness#6245": v("Byte", 1)})
    panel = obj(1680, "panel", {
        "name#6211": v("String", "Main"), "root_item#6212": v("Object", root),
        "width#6232": v("Int16", spec["panel"]["width"]), "height#6233": v("Byte", PANEL_HEIGHT),
        "expressions#6277": v("ObjectList", u.owned(*exprs))})
    return panel, exprs


def document(spec, project, scan_bin, filter_bin, mix_bin, shader, ground_shader):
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

    input_proxy = u.proxy()
    input_owner = connection()
    input_owner["Object"]["fields"]["source_component#248"] = v("Object", input_proxy)
    audio_source = obj(2000, "audio_source_atom", {
        "settings#6194": u.settings([input_owner]), "channel_count#607": v("Byte", 0),
        "oversampling#608": v("Byte", 0), "port_color#10378": v("Int16", 999),
        "name#3639": v("String", "In"), "preset_identifier#3640": v("String", "IN")})
    compensation = obj(1371, "delay_compensation_atom", {
        "settings#6194": u.settings([wire(input_proxy)]), "channel_count#607": v("Byte", 0), "oversampling#608": v("Byte", 0)})

    decs = [u.parameter(d[0], d[1], d[2], d[3], d[4], d[5]) for d in spec["decimals"]]
    for d, atom in zip(spec["decimals"], decs):
        vt = atom["fields"]["value_type#702"]["value"]["fields"]
        if d[1] in spec.get("log_params", ()):
            vt["domain#294"] = v("Byte", spec.get("log_domain", 1))
            if "log_engine_domain" in spec:
                vt["engine_domain#295"] = v("Byte", spec["log_engine_domain"])
        if d[1] in spec.get("units", {}):
            vt["unit#296"] = v("Byte", spec["units"][d[1]])
            if spec["units"][d[1]] == 2:
                decibels(vt)
    tgs = [u.boolean_parameter(t[0], t[1], t[2]) for t in spec.get("toggles", [])]
    chs = [u.indexed_parameter(c[0], c[1], c[2], c[3]) for c in spec["choices"]]
    by_id = {d[1]: atom for d, atom in zip(spec["decimals"], decs)}
    MIXER = ("MIX", "OUTPUT")      # mix.nitro's; the rest are wavefilter.nitro's, in spec order
    fdecs = [(d, a) for d, a in zip(spec["decimals"], decs) if d[1] not in MIXER]

    # the scan and the table
    scan = nitro(scan_bin, [u.nitro_port("position", 0, 1, output=False)],
                 [u.nitro_port("phase", 0, 1, output=True), u.nitro_port("index", 1, 1, output=True),
                  u.nitro_port("sync", 2, 2, output=True)],
                 [wire(by_id["POSITION"])])
    reference = table_reference()
    reference["fields"]["#4766"]["value"]["fields"]["#4764"] = v("ObjectList", [ref(reference, list_entry=True)])
    table = obj(4780, "wavetable_lfo_atom", {
        "settings#6194": u.settings([wire(scan, 0), wire(scan, 1)]),
        "channel_count#607": v("Byte", 0), "oversampling#608": v("Byte", 0),
        "resource#11161": v("Object", reference), "preset_identifier#11163": v("String", "WAVETABLE"),
        "resource_category_filter#11164": v("String", ""), "resource_creator_filter#11165": v("String", ""),
        "module_oversampling#13934": v("Bool", False), "disable_index_interpolation#13935": v("Bool", False),
        "enable_discontinuity#14007": v("Bool", False)})

    # the filter
    n_dec = len(fdecs)
    inputs = [u.nitro_port("in", 0, 2, output=False)]
    inputs += [u.nitro_port(d[7], 1 + i, 1, output=False) for i, (d, _) in enumerate(fdecs)]
    inputs += [u.value_port(t[4], 1 + n_dec + i, boolean=True) for i, t in enumerate(spec["toggles"])]
    inputs += [u.value_port(c[5], 1 + n_dec + len(tgs) + i, boolean=False) for i, c in enumerate(spec["choices"])]
    n = 1 + n_dec + len(tgs) + len(chs)
    inputs += [u.nitro_port("table", n, 1, output=False), u.nitro_port("sync", n + 1, 2, output=False)]
    outputs = [u.nitro_port("out", 0, 2, output=True), u.nitro_port("display", 1, 4, output=True),
               u.nitro_port("display2", 2, 4, output=True)]
    dsp = nitro(filter_bin, inputs, outputs,
                [wire(compensation), *(wire(a) for _, a in fdecs), *(wire(t) for t in tgs), *(wire(c) for c in chs), wire(table),
                 wire(scan, 2)])

    drawing = obj(5512, "", {
        "settings#6194": u.settings([wire(dsp, 1), wire(dsp, 2)] + [connection() for _ in range(7)]),
        "channel_count#607": v("Byte", 0), "name#374": v("String", ""),
        "prevent_parent_from_sleeping#11002": v("Bool", False),
        "preset_identifier#701": v("String", "PANEL_DRAWING"), "#16316": v("WideString", shader)})
    # The FX slot, after the filter and before Mix: polarity's Multiband FX-4 wiring (github.com/polarity/bitwig-devices,
    # devices/multiband-fx-4). The slot's input is a 0-sample latency marker ("a fixed zero-delay input boundary");
    # the dry branch goes through its own delay compensation atom, so Bitwig can pad it for a latent device in the
    # slot; the device's latency (308) is declared once, by a marker after the mixer. (Rev 8's first builds put
    # 308-sample markers on both branches before the mixer: Bitwig's PDC kept rewinding and aborted.)
    def latency_marker(source, samples):
        return obj(1437, "processing_delay_placeholder_component", {
            "settings#6194": u.settings([wire(source), connection()]),
            "delay_in_samples#5331": v("Int32", samples), "placeholder_delay_unit#5333": v("Byte", 0),
            "include_input_latency#6435": v("Bool", False), "include_output_latency#5334": v("Bool", False),
            "include_block_size#7158": v("Bool", False)})
    boundary = latency_marker(dsp, 0)
    note_proxy = u.proxy(note=True)
    note_owner = connection()
    note_owner["Object"]["fields"]["source_component#248"] = v("Object", note_proxy)
    fx = obj(587, "nested_device_chain_slot", {
        "settings#6194": u.settings([wire(boundary), note_owner]),
        "preset_identifier#836": v("String", "FX"), "name#835": v("String", "FX"),
        "tooltip_text#2315": v("String", "FX: devices here process the filtered signal, before Mix"),
        "chain_color#10863": v("Byte", 0), "subtrack_sends_count#1374": v("Byte", 0),
        "sends_access_mode#12052": v("Byte", 0),
        "suggest_audio_input_devices#2435": v("Bool", True), "suggest_audio_output_devices#5769": v("Bool", True),
        "must_have_device_chain#2270": v("Bool", True),
        "suggest_note_input_devices#2434": v("Bool", False), "suggest_note_output_devices#5768": v("Bool", False),
        "show_mixer_as_subtrack#1373": v("Bool", False), "#2076": v("Bool", False),
        "has_volume_and_pan#2079": v("Bool", False), "#2077": v("Bool", False),
        "has_solo#2220": v("Bool", False), "has_note_led#9926": v("Bool", False),
        "should_devices_in_slot_determine_device_type#5361": v("Bool", False),
        "handle_pdc_separately#13583": v("Bool", False)})
    dry_path = obj(1371, "delay_compensation_atom", {
        "settings#6194": u.settings([wire(compensation)]), "channel_count#607": v("Byte", 0), "oversampling#608": v("Byte", 0)})
    mixer = nitro(mix_bin,
                  [u.nitro_port("wet", 0, 2, output=False), u.nitro_port("dry", 1, 2, output=False),
                   u.nitro_port("mix", 2, 1, output=False), u.nitro_port("output", 3, 1, output=False)],
                  [u.nitro_port("out", 0, 2, output=True)],
                  [wire(fx), wire(dry_path), wire(by_id["MIX"]), wire(by_id["OUTPUT"])])
    latency = latency_marker(mixer, LATENCY)
    analyser = obj(1851, "spectrum_analyser_component", {
        "settings#6194": u.settings([wire(mixer, 0)]), "channel_count#607": v("Byte", 0), "name#374": v("String", "Output"),
        "prevent_parent_from_sleeping#11002": v("Bool", False), "oversampling#13595": v("Byte", 0),
        "overlap#6571": v("Double", 0.5), "window_function#6573": v("Byte", 12)})
    # The x range is in MIDI notes (x_domain 2), not Hz: 20 Hz - 20 kHz. Hz values here (20, 20000) put the axis at
    # an infinite frequency, and Bitwig's tick loop for it never ends: the GUI froze on insert (first live test).
    spectrum = u.spectrum_display(ref(analyser), (15.486821, 135.076232), (-84.0, -6.0))
    # purple spectrum (rev 12): Bitwig's display colours (bitwig.jar Lpr, 6.1.10) store RED 0, ORANGE 1, YELLOW 2,
    # GREEN 3, BLUE 4, PURPLE 5, WHITE 6, BLACK 7, LIGHT_GREY 8, LIME 9 ...
    def recolour(o):
        if isinstance(o, dict):
            if o.get("class_id") == 1852:
                o["fields"]["color#6577"] = v("Byte", 5)
                return 1
            return sum(recolour(x) for x in o.values())
        if isinstance(o, list):
            return sum(recolour(x) for x in o)
        return 0
    assert recolour(spectrum) == 1, "no spectrum item to colour"
    ground = obj(5512, "", {
        "settings#6194": u.settings([connection() for _ in range(9)]),
        "channel_count#607": v("Byte", 0), "name#374": v("String", ""),
        "prevent_parent_from_sleeping#11002": v("Bool", False),
        "preset_identifier#701": v("String", "GROUND"), "#16316": v("WideString", ground_shader)})

    output_proxy = u.proxy(output=True)
    output_proxy["fields"]["settings#6194"] = u.settings([wire(latency, 0)])

    # A full-panel drawing behind everything, transparent. Every build that had one (the old painted backdrop) redrew
    # the 3D table view as Position moved; without it the view stood still while the sound changed (live test 6).
    backdrop = obj(5512, "", {
        "settings#6194": u.settings([connection() for _ in range(9)]),
        "channel_count#607": v("Byte", 0), "name#374": v("String", ""),
        "prevent_parent_from_sleeping#11002": v("Bool", False),
        "preset_identifier#701": v("String", "BACKDROP"),
        "#16316": v("WideString", "half4 main(float2 fragCoord) {\n    return half4(0.);\n}\n")})
    panel, expressions = native_panel(spec, ref, ref(backdrop), {d[0]: ref(a) for d, a in zip(spec["decimals"], decs)},
                                      {t[0]: ref(a) for t, a in zip(spec["toggles"], tgs)},
                                      {c[0]: ref(a) for c, a in zip(spec["choices"], chs)},
                                      ref(drawing), spectrum, ref(table), ref(by_id["POSITION"]), ref(fx), ref(ground))

    identity = project["identity"]
    children = [backdrop, audio_source, compensation, *decs, *tgs, *chs, scan, table, dsp, boundary, fx, dry_path, mixer, latency,
                drawing, analyser, ground]
    body = obj(151, "device_contents", {
        "child_components#173": v("ObjectList", u.owned(*children)),
        "panels#6213": v("ObjectList", u.owned(panel)),
        "proxy_in_ports#177": v("ObjectList", [ref(input_proxy, list_entry=True), ref(note_proxy, list_entry=True)]),
        "proxy_out_ports#178": v("ObjectList", u.owned(output_proxy)),
        "device_UUID#385": v("Uuid", identity["uuid"]), "device_name#386": v("String", project["name"]),
        "description#2057": v("String", project["presentation"]["description"]),
        "creator#387": v("String", identity["creator"]), "category#390": v("String", identity["category"]),
        "suggest_for_note_input#4846": v("Bool", False), "suggest_for_audio_input#4847": v("Bool", True),
        "settings#6194": v("NullObject"), "fft_order#6566": v("Byte", 0),
        "analysis_fft_order#11047": v("Byte", 11), "analysis_fft_fall_speed#11110": v("Byte", 1),
        "device_revision#13647": v("Byte", spec.get("revision", 1)), "sleep_level_threshold#1977": v("Double", -96.0),
        "sleep_level_timeout#1978": v("Double", 0.05), "prevent_sleep#14608": v("Bool", False),
        "comment#388": v("String", ""), "keywords#389": v("String", spec["keywords"]),
        "device_type#391": v("Byte", 0), "has_been_modified#392": v("Bool", True),
        "color_tint#13354": v("Color", [0.0, 0.0, 0.0, 0.0])})
    object_ids = {id(item): index for index, item in enumerate(iter_owned_objects(body), 1)}
    for wrapper, key, target in bindings:
        wrapper[key] = object_ids[id(target)]
    revision = hashlib.sha1(f"{identity['uuid']}/v{spec.get('revision', 1)}".encode("utf-8")).hexdigest()
    from devices.common import help_ids
    doc = help_ids.apply({"header": {"format_version": 3, "serialization_format": 2, "document_version": 207,
                          "object_offset": 0, "resources_offset": 0, "flags": 0},
                          "metadata": u.metadata(project, revision), "body": body, "meta_nonce": "0" * 32, "body_nonce": "0" * 32},
                         project["name"].replace("EB ", "").replace("-", "").lower())

    def quiet_grounds(o):     # help_ids gives the black ground drawings an ID of their own: they need no callout
        if isinstance(o, dict):
            f = o.get("fields", {})
            if f.get("help_id#10543", {}).get("value") == "eb.wavefilter.ground":
                f["help_id#10543"] = v("String", "")
            for x in o.values():
                quiet_grounds(x)
        elif isinstance(o, list):
            for x in o:
                quiet_grounds(x)
    quiet_grounds(panel)
    callout_sides(panel, spec["panel"]["width"])
    return doc


def callout_sides(panel, width):
    """F1 callouts on the side of the panel each item sits on. help_ids decides by the item's own x, but items in a
    section are placed relative to it, so here the section's x counts (the display's on the left, the controls' on the
    right)."""
    def x_of(item):
        ls = item["fields"].get("layout_settings#6226", {}).get("value")
        return ls["fields"]["x#6215"]["value"] + ls["fields"]["width#6217"]["value"] / 2 if isinstance(ls, dict) else 0

    def items(group):
        return [e.get("Object", e) for e in group["fields"]["items#6221"]["value"]]

    def mark(item, side):
        f = item["fields"]
        if item.get("class_id") != 1681 and f.get("help_id#10543", {}).get("value", "").count(".") >= 2:
            f["help_location#10546"] = v("Byte", side)

    root = panel["fields"]["root_item#6212"]["value"]
    for item in items(root.get("Object", root)):
        side = 1 if x_of(item) < width / 2 else 2
        mark(item, side)
        if item.get("class_id") == 1681:
            item["fields"]["help_location#10546"] = v("Byte", 0)    # a section: no callout of its own
            for child in items(item):
                mark(child, side)
