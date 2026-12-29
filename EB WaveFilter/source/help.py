"""EB WaveFilter's F1 help (Bitwig's help view, the ? overlay), written by build.py as EB WaveFilter.help.properties.

The file sits next to the device; SenPi's "Devices: Framework Device Help" mod (fchorney/sp-bitwig-mods) reads it
from the Nitro Devices framework's folders, so the help needs no other mod. Keys are the panel's help IDs
(wavefilter_document: help_ids gives each control eb.wavefilter.<identifier>; the sections, the table view and the
FX box get theirs there) plus .title and .desc. Bitwig's own texts win over the file's.
"""

TEXT = {
    # the device (its panel's root group)
    "eb.wavefilter": (
        "EB WaveFilter",
        "A morphing filter drawn from a wavetable: each frame of the table is one filter response, and Position morphs "
        "from frame to frame. The default table morphs lowpass, bandpass, highpass at 12 dB/oct; the factory presets "
        "bring tables for a driving lowpass, moving notches, a flanger and vowels."),
    # sections: a control's callout shows only inside a group with a help ID
    "eb.wavefilter.display": ("Display", "The wavetable the filter is drawn from, and the filter's response."),
    "eb.wavefilter.filter": ("Filter", "Where in the table the filter takes its shape, and how it is applied."),
    "eb.wavefilter.out": ("Output", "The FX chain, the dry/wet mix, the output level and Auto Gain."),

    "eb.wavefilter.table": (
        "Wavetable",
        "The table the filter is drawn from, in Bitwig's 3D view, following Position. Each frame is one filter "
        "response, read as its harmonics: a sawtooth frame passes everything flat, and a saw through a lowpass gives a "
        "lowpass.\n\nClick the name to browse Bitwig's wavetables: any .wt file, or a WAV with a wavetable chunk (Serum, "
        "Vital). Tables made for filtering work best, such as the default one, the factory presets' tables and "
        "WigTable's Filter tables; WigTable's Edit Wavetable and Apply to Device work here too. An ordinary synth table "
        "works as well, as a filter shaped like its harmonics."),
    "eb.wavefilter.panel_drawing": (
        "Response",
        "The filter's current response from 20 Hz to 20 kHz (after Depth, Resonance and Invert), drawn over the "
        "spectrum of the output."),
    "eb.wavefilter.position": (
        "Position",
        "Where in the table the filter takes its shape, from the first frame (0 %) to the last (100 %). Moving it "
        "morphs the filter smoothly between frames, so it is the control to automate or modulate.\n\nThe default table "
        "goes lowpass at 0 %, bandpass at 50 % and highpass at 100 %."),
    "eb.wavefilter.freq": (
        "Cutoff",
        "Moves the whole curve up or down, 20 Hz to 20 kHz. For filter tables (the default one and the factory "
        "presets') it is the corner or centre frequency.\n\nExactly, it is where the table's 20th harmonic sits: at "
        "400 Hz an ordinary table's harmonics span 20 Hz to 20 kHz as drawn.\n\nAt high sample rates it stops a little "
        "higher than 20 Hz: about 26 Hz at 96 kHz and 53 Hz at 192 kHz."),
    "eb.wavefilter.res": (
        "Resonance",
        "Sharpens the curve: whatever stands above its surroundings (over about 1.5 octaves) rises further, up to "
        "+24 dB, and dips sink deeper. On a lowpass it adds a resonant peak at the corner; on notches, combs and "
        "formants it makes them more pronounced."),
    "eb.wavefilter.depth": (
        "Depth",
        "How strongly the curve is applied: 0 % is flat (no filtering), 100 % the table as it is, 200 % twice its dB, "
        "giving steeper slopes and deeper notches."),
    "eb.wavefilter.invert": (
        "Invert",
        "Turns the curve upside down: what the table passes is cut and what it cuts is passed. A lowpass becomes a "
        "highpass and peaks become notches."),
    "eb.wavefilter.phase": (
        "Phase",
        "Min Phase (default): the curve with the phase an ordinary filter has, tight and without smearing.\n\nTable "
        "Phase: the frame's own phase, which keeps more of the character of tables drawn as waveforms."),
    "eb.wavefilter.fx": (
        "FX",
        "An effects chain on the filtered signal, after the filter and before Mix: for example a saturator after a "
        "resonant lowpass, or a chorus after a vowel sweep. Click it to open the chain, or drop devices on it."),
    "eb.wavefilter.mix": (
        "Mix",
        "Dry/wet: the filtered signal (through the FX chain) against the input. The dry signal is delayed to match the "
        "filter (308 samples, 6.4 ms at 48 kHz), so partial mixes don't comb."),
    "eb.wavefilter.output": ("Output", "Output level after the mix, from -24 to +12 dB."),
    "eb.wavefilter.autogain": (
        "Auto Gain",
        "Auto Gain (the = icon, on by default) keeps the filtered signal as loud as the input, following both over "
        "0.3 s, with at most 24 dB of make-up, so the level stays steady while the filter morphs.\n\nOff: the curve's "
        "own level, its loudest point at 0 dB. It is measured before the FX chain."),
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
