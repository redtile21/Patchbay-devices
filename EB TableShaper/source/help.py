"""EB TableShaper's F1 help (Bitwig's help view, the ? overlay), written by build.py as EB TableShaper.help.properties.

The file sits next to the device; SenPi's "Devices: Framework Device Help" mod (fchorney/sp-bitwig-mods) reads it
from the Nitro Devices framework's folders, so the help needs no other mod. Keys are the panel's help IDs
(tableshaper_document: help_ids gives each control eb.tableshaper.<identifier>; the sections, the table view and the
FX box get theirs there) plus .title and .desc. Bitwig's own texts win over the file's.
"""

TEXT = {
    # the device (its panel's root group)
    "eb.tableshaper": (
        "EB TableShaper",
        "A waveshaper drawn from a wavetable: each frame of the table is a transfer curve (input to output), and "
        "Position morphs from curve to curve, so the distortion changes character as it moves."),
    # sections: a control's callout shows only inside a group with a help ID
    "eb.tableshaper.display": ("Display", "The wavetable the curves come from, and below it the curve at Position, how far the signal reaches along it, and a scope of the output."),
    "eb.tableshaper.shaper": ("Shaper", "Which curve, how hard the signal hits it, and how it is coloured."),
    "eb.tableshaper.out": ("Output", "The FX chain, the dry/wet mix, the output level and Auto Gain."),

    "eb.tableshaper.table": (
        "Wavetable",
        "The table the curves come from, in Bitwig's 3D view, following Position. Each frame is read as a transfer "
        "curve: its first point is the output for an input of -1, its last for +1, so a rising straight line leaves "
        "the sound clean.\n\nClick the name to browse Bitwig's wavetables, or drop a .wt file on this view. Drop it here and not "
        "elsewhere on the device: anywhere else, Bitwig makes a new Polymer from it.\n\nTables made for "
        "waveshaping work best, such as WigTable's Shaper tables; an ordinary synth table works as well, as a wild "
        "curve."),
    "eb.tableshaper.scope": (
        "Curve",
        "The transfer curve at Position, in white: the input runs from -1 on the left to +1 on the right, and the "
        "curve's height is the output. A rising straight line from corner to corner is clean.\n\nThe orange dot "
        "shows how far along the curve the signal reaches: the input's peak times Drive, plus Bias. The faint band "
        "is the stretch of curve the signal sweeps. Behind it, in violet, a scope of the shaped output (about two "
        "cycles, refreshed a few times a second). With Spread on, all of it shows the left channel."),
    "eb.tableshaper.position": (
        "Position",
        "Which frame of the table is the curve, from the first (0 %) to the last (100 %). Moving it morphs smoothly "
        "between curves, so it is the control to automate or modulate."),
    "eb.tableshaper.drive": (
        "Drive",
        "Gain into the curve, -24 to +24 dB: the louder the signal, the further along the curve it reaches. Turn it down "
        "to keep the signal in the curve's gentle middle, up to push it to the ends. Beyond the "
        "curve's ends the output holds the end value."),
    "eb.tableshaper.bias": (
        "Bias",
        "Shifts the signal along the curve before shaping: one side of the wave hits the curve harder than the other, "
        "which adds even harmonics. The offset this makes is removed after the curve."),
    "eb.tableshaper.spread": (
        "Spread",
        "The right channel reads the table at Position + Spread, the left at Position: the two sides are shaped by "
        "different curves, for a wider stereo image. 0 % shapes both alike."),
    "eb.tableshaper.tone": (
        "Tone",
        "Tilts the signal around 1 kHz before the curve and tilts it back after: positive drives the highs harder "
        "(brighter, edgier distortion), negative the lows. With a clean curve it changes nothing."),
    "eb.tableshaper.quality": (
        "Quality",
        "Oversampling: the curve runs at 2, 4 or 8 times the sample rate, which keeps the harmonics it makes from "
        "folding back as aliasing. 4x is clean for most material; use 8x for heavy folds with high Drive on high "
        "notes. More is more CPU; the delay is the same at every setting, so switching never upsets the mix."),
    "eb.tableshaper.fx": (
        "FX",
        "An effects chain on the shaped signal, after the shaper and before Mix: for example a filter to tame the "
        "harmonics. Click it to open the chain, or drop devices on it."),
    "eb.tableshaper.mix": (
        "Mix",
        "Dry/wet: the shaped signal (through the FX chain) against the input. The dry signal is delayed to match the "
        "shaper, so partial mixes don't comb."),
    "eb.tableshaper.output": ("Output", "Output level after the mix, from -24 to +12 dB."),
    "eb.tableshaper.autogain": (
        "Auto Gain",
        "Auto Gain (the = icon, on by default) keeps the shaped signal as loud as the input, following both over "
        "0.3 s, with at most 24 dB of make-up, so the level stays steady as Drive and Position move.\n\nOff: the "
        "curve's own level. It is measured before the FX chain."),
}


def _escape(s: str) -> str:
    """A Java .properties value: backslashes, newlines as \\n; read as UTF-8 by the help mod."""
    return s.replace("\\", "\\\\").replace("\n", "\\n")


def properties(name: str) -> str:
    lines = [f"# {name} help texts (Bitwig's help view). Generated by source/help.py; read by the Framework Device Help",
             "# mod (fchorney/sp-bitwig-mods) from next to the device file.", ""]
    for key, (title, desc) in TEXT.items():
        lines += [f"{key}.title={_escape(title)}", f"{key}.desc={_escape(desc)}", ""]
    return "\n".join(lines)


def help_ids_used(doc) -> set:
    """Every help ID on the device's panels (to check each has a text)."""
    out = set()

    def walk(o):
        if isinstance(o, dict):
            f = o.get("fields")
            if isinstance(f, dict):
                h = f.get("help_id#10543", {}).get("value")
                if h and h.count(".") >= 2:
                    out.add(h)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(doc["body"]["fields"]["panels#6213"])
    return out
