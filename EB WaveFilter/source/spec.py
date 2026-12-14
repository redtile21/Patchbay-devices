# Decimals: name, identifier, min, max, default, digits, tooltip, nitro port name. Values are what Nitro receives:
# Position, Depth, Resonance and Mix are fractions shown as percent (unit 1), Output in dB (unit 2). Cutoff (FREQ) is
# where the table's harmonic 20 sits, 20 Hz..20 kHz (harmonic 1 at a twentieth): unit Hz (4) on the LOG domain (7),
# Bitwig's NumericUnit and NumericDomain ids from bitwig.jar. A LOG value is stored as ln(Hz) and shown as e^value
# (stored as Hz it showed infinity, first live test), so min, max and default are ln 20, ln 20000, ln 1000; engine
# domain LOG too, so the Nitro gets ln(Hz) (atek303's evidence: engine_domain picks what the Nitro receives).
# Mix and Output go to mix.nitro (after the FX slot), the others to wavefilter.nitro.
# Position must run 0..1: Bitwig's table view reads it as its index.
SPEC = {
    "keywords": "elodea blackstar EB wavefilter wavetable filter morph curve eq spectral shape lowpass formant",
    "decimals": [
        ("Position", "POSITION", 0.0, 1.0, 0.0, 1, "Where in the wavetable: the filter takes its shape from the frame here", "position"),
        ("Cutoff", "FREQ", 2.995732273553991, 9.903487552536127, 6.907755278982137, 0, "Moves the table's curve up or down, 20 Hz to 20 kHz: the frequency where the table's harmonic 20 sits. At 400 Hz the table's curve fills 20 Hz to 20 kHz as drawn", "freq"),
        ("Depth", "DEPTH", 0.0, 2.0, 1.0, 1, "How strongly the curve is applied: 0% flat, 100% the table, 200% twice its dB", "depth"),
        ("Resonance", "RES", 0.0, 1.0, 0.0, 1, "Sharpens the curve: peaks rise above their surroundings (up to +24 dB) and dips sink, measured over 1.5 octaves around each harmonic", "res"),
        ("Mix", "MIX", 0.0, 1.0, 1.0, 1, "Dry/wet mix: the filtered signal, through the FX slot, against the input", "mix"),
        ("Output", "OUTPUT", -24.0, 12.0, 0.0, 1, "Output gain in dB", "output"),
    ],
    "log_params": ("FREQ",), "log_domain": 7, "log_engine_domain": 7,
    "units": {"POSITION": 1, "FREQ": 4, "DEPTH": 1, "RES": 1, "MIX": 1, "OUTPUT": 2},
    # name, identifier, items, default, tooltip, nitro port (value_inport i32)
    "choices": [
        ("Phase", "PHASE", ("Min Phase", "Table Phase"), 0, "Min Phase: the curve with the phase a normal filter has (tight, no smearing; the default). Table Phase: the frame's own phase, its character, started at once", "phase"),
    ],
    # name, identifier, default, tooltip, nitro port, (unused), Bitwig device icon, label style (1: icon only,
    # 2: icon and title)
    "toggles": [
        ("Invert", "INVERT", False, "Flips the curve upside down: what the table passes is cut and what it cuts passes (a lowpass becomes a highpass)", "invert", None, "phase.svg", 2),
        ("Auto Gain", "AUTOGAIN", True, "Auto Gain: matches the output's loudness to the input's (over 0.3 s, at most +24 dB). Off: the curve's raw level (its loudest point at 0 dB). Measured before the FX slot", "autogain", None, "equals.svg", 1),
    ],
    "chooser_style": 0,
    # The panel (wavefilter_document.native_panel): sections (x, y, w, h, contents), contents relative to the section,
    # in grid units; "loose" items sit on the panel itself (panel coordinates). Knobs are 19 x 15 (Bitwig's LARGE titled knob). The display: the table (3D) over the response;
    # the filter: Position, Cutoff, Resonance, Depth, Invert and Phase; the output, like a native device's right-hand
    # column: the FX slot's box, Mix, Output and Auto Gain (its icon).
    "panel": {"width": 132, "sections": [
        (0, 0, 66, 53, [("table", 1, 1, 64, 26), ("response", 1, 28, 64, 24)]),
        (67, 0, 43, 53, [("knob", "Position", 2, 3), ("knob", "Cutoff", 22, 3),
                         ("knob", "Resonance", 2, 21), ("knob", "Depth", 22, 21),
                         ("toggle", "Invert", 2, 43, 19, 5), ("chooser", "Phase", 22, 43, 19, 5)]),
        (111, 0, 21, 53, [("fx", 1, 1, 19, 8), ("knob", "Mix", 1, 12), ("knob", "Output", 1, 29),
                          ("toggle", "Auto Gain", 8, 46, 5, 5)]),
    ],
    # Each section's F1 help ID (eb.wavefilter.<name>): Bitwig's help view shows a control's callout only inside a
    # group with a help ID below the root. The table view is back in the display section (rev 8 moved it out while
    # chasing the 3D view standing still, which the backdrop drawing fixed).
    "section_help": ("display", "filter", "out")},
    "meters": {"in": False, "out": False}, "vectors": 2,
    "revision": 11,
}
