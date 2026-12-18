"""EB TableShaper Grid's F1 help: writes help.properties (the blueprint gate's `sources.help`), which the build copies
beside the module as resources/<file name>/resources.properties (Bitwig's own modules' form: polarity Sonogram) and,
on install, as EB TableShaper Grid.help.properties for the Framework Device Help mod (EB WaveFilter Grid, live test 5).

Keys are the panel items' help IDs, "ebtableshaper.<control>", plus module.ebtableshaper.desc. Each item's tooltip is
its .desc, as the gate requires (GRID004). Texts come from the device's help (../source/help.py) where the control is
the same, on one line, without what the module doesn't have (the FX chain, the scope, the = icon).

Run: python3 help_grid.py  (build.sh runs it)
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "source"))
import help as device_help  # noqa: E402

PREFIX = "ebtableshaper"


def device(key: str) -> str:
    return device_help.TEXT[f"eb.tableshaper.{key}"][1].replace("\n\n", " ")


TEXT = {
    "table": ("Wavetable",
              "The table the curves come from, following Position. Each frame is read as a transfer curve: its first "
              "point is the output for an input of -1, its last for +1, so a rising straight line leaves the sound "
              "clean. Click the name to browse Bitwig's wavetables, or drop a .wt file here. Tables made for "
              "waveshaping work best, such as WigTable's Shaper tables; an ordinary synth table works as a wild curve."),
    "position": ("Position", device("position")),
    "drive": ("Drive", device("drive")),
    "bias": ("Bias", device("bias")),
    "spread": ("Spread", device("spread")),
    "tone": ("Tone", device("tone")),
    "quality": ("Quality", device("quality")),
    "mix": ("Mix",
            "Dry/wet: the shaped signal against the input. The dry signal is delayed to match the shaper, so partial "
            "mixes don't comb. The module can't report its delay (8 samples plus a few for the Grid's rate) to the "
            "Grid: a dry path patched around it will comb slightly."),
    "output": ("Output", device("output")),
    "autogain": ("Auto Gain",
                 "On (default): keeps the shaped signal as loud as the input, following both over 0.3 s, with at most "
                 "24 dB of make-up, so the level stays steady as Drive and Position move. Off: the curve's own level."),
    "in": ("In", "The audio to shape. The output is a few samples late (8 plus the Grid's rate conversion), which the "
                 "Grid doesn't compensate."),
    "position_in": ("Position In",
                    "Added to the Position knob, times the amount knob beside it: an LFO or envelope here morphs "
                    "through the curves."),
    "position_amount": ("Position Amount", "How much the Position jack moves Position, -100 % to +100 %."),
    "drive_in": ("Drive In",
                 "Added to the Drive knob, times the amount knob beside it, in dB: an envelope here pushes the signal "
                 "further along the curve as it opens."),
    "drive_amount": ("Drive Amount", "How far the Drive jack moves Drive, -24 to +24 dB per unit of signal."),
    "out": ("Out", "The shaped audio, after Mix and Output."),
}
MODULE = ("A waveshaper drawn from a wavetable: each frame of the table is a transfer curve, and Position morphs from "
          "curve to curve. The shaper of the EB TableShaper device, once for the whole Grid: in a Poly Grid set the "
          "voice mode to Mono.")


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
