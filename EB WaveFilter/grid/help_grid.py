"""EB WaveFilter Grid's F1 help: writes help.properties (the blueprint gate's `sources.help`), which the build copies
beside the module as resources/<file name>/resources.properties (Bitwig's own modules' form: polarity Sonogram).

Keys are the panel items' help IDs, "ebwavefilter.<control>", plus module.ebwavefilter.desc. Each item's tooltip is
its .desc, as the gate requires (GRID004). Texts come from the device's help (../source/help.py) where the control is
the same, on one line, without what the module doesn't have (the FX chain, the presets, the = icon).

Run: python3 help_grid.py  (build.sh runs it)
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "source"))
import help as device_help  # noqa: E402

PREFIX = "ebwavefilter"


def device(key: str) -> str:
    return device_help.TEXT[f"eb.wavefilter.{key}"][1].replace("\n\n", " ")


TEXT = {
    "table": ("Wavetable",
              "The table the filter is drawn from, following Position. Each frame is one filter response, read as its "
              "harmonics: a sawtooth frame passes everything flat, and a saw through a lowpass gives a lowpass. Click "
              "the name to browse Bitwig's wavetables, or drop a .wt file here. Tables made for filtering work best, "
              "such as the default one and WigTable's Filter tables; an ordinary synth table works as a filter shaped "
              "like its harmonics."),
    "position": ("Position", device("position")),
    "freq": ("Cutoff", device("freq")),
    "res": ("Resonance", device("res")),
    "depth": ("Depth", device("depth")),
    "invert": ("Invert", device("invert")),
    "phase": ("Phase", device("phase")),
    "mix": ("Mix",
            "Dry/wet: the filtered signal against the input. The dry signal is delayed to match the filter (308 "
            "samples, 6.4 ms at 48 kHz), so partial mixes don't comb. The module can't report this delay to the Grid: "
            "a dry path patched around it will comb."),
    "output": ("Output", device("output")),
    "autogain": ("Auto Gain",
                 "On (default): keeps the filtered signal as loud as the input, following both over 0.3 s, with at "
                 "most 24 dB of make-up, so the level stays steady while the filter morphs. Off: the curve's own "
                 "level, its loudest point at 0 dB."),
    "in": ("In", "The audio to filter. The output is 308 samples (6.4 ms at 48 kHz) late, which the Grid doesn't "
                 "compensate."),
    "input": ("Input", "Input gain before the filter, -24 to +24 dB. It sets how hard the input drives the filter and "
                       "the level of the dry signal alike."),
    "position_in": ("Position In",
                    "Added to the Position knob, times the amount knob below it: an LFO or envelope here morphs "
                    "through the table."),
    "position_amount": ("Position Amount", "How much the Position jack moves Position, -100 % to +100 %."),
    "freq_in": ("Cutoff In",
                "Added to the Cutoff knob, times the amount knob below it, in semitones. At 120 a pitch signal tracks "
                "the keys exactly."),
    "freq_amount": ("Cutoff Amount", "How far the Cutoff jack moves Cutoff, -120 to +120 semitones."),
    "out": ("Out", "The filtered audio, after Mix and Output."),
}
MODULE = ("A morphing filter drawn from a wavetable: each frame of the table is one filter response, and Position "
          "morphs from frame to frame. The filter of the EB WaveFilter device, once for the whole Grid: in a Poly "
          "Grid set the voice mode to Mono.")


def key(name: str) -> str:
    return f"{PREFIX}.{name}"


def strings() -> dict[str, str]:
    out = {f"module.{PREFIX}.desc": MODULE}
    for name, (title, desc) in TEXT.items():
        out[f"{key(name)}.title"] = title
        out[f"{key(name)}.desc"] = desc
    return out


def properties() -> str:
    lines = []
    for k, text in strings().items():
        if not text.isascii() or "\n" in text:
            raise SystemExit(f"help_grid: {k}: ASCII on one line only")
        lines.append(f"{k}={text}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    (HERE / "help.properties").write_text(properties(), encoding="ascii")
