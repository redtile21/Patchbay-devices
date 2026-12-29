# EB WaveFilter Grid

EB WaveFilter as a Grid module: the same morphing filter, drawn from a wavetable, inside Bitwig's FX Grid and Poly
Grid. Each frame of the table is one filter response and **Position** morphs from frame to frame. The module runs the
device's filter unchanged and sounds the same (checked against the device: within 0.6 dB).

Version 0.1.2, built for Bitwig Studio 6.1.10 and tested on macOS. In Bitwig it's called **EB WaveFilter** (category
Filter); the file is `EB WaveFilter Grid.bwmodule`.

**New in 0.1.2:** less CPU, most while Position moves; same sound. Your patches keep working and need no changes.

**New in 0.1.1:** the device's fixes: no click or level jump when a table loads, dB knobs that show their values below 0 dB (they
showed NaN), and a steadier Auto Gain. Your patches keep working and need no changes.

## Installing

1. **The module:** install it from Patchbay Launcher (`redtile21/Patchbay-devices`, listed as a Grid module), or
   unpack [EB-WaveFilter-Grid-0.1.2.zip](../../releases/EB-WaveFilter-Grid-0.1.2.zip) somewhere permanent and add its
   `Devices` folder in Patchbay under **Tools > Device Folders**. Restart Bitwig.
2. **F1 help (optional):** `EB WaveFilter Grid.help.properties`, shown by SenPi's **Devices: Framework Device Help**
   mod, must sit in the same folder as the module (the ZIP's `Devices` folder has both). The Launcher downloads only
   the module: copy the file from [Bitwig-6.1.10](../../Bitwig-6.1.10) next to it yourself.
3. **Tables:** a new module opens on Bitwig's *Saw Softening*. Click the table's name to browse, or drop a `.wt` on
   it: the ZIP's `Wavetables` folder has EB WaveFilter's own tables (lowpass-bandpass-highpass, driven lowpass,
   notches, flanger, vowels).
   FLAC wavetables load too with the
   [WigTable](https://github.com/redtile21/patchbay-mods/tree/main/wigtable) mod (0.6.1 or later) installed: drop the
   `.flac` on the table view. Projects and presets that use one need the mod as well.

## Using it

- **Monophonic:** it runs once for the whole Grid. Use it in an **FX Grid**, or in a **Poly Grid** set to **Mono**
  voice mode (a polyphonic Poly Grid passes it no audio). One filter per voice was too heavy to run live.
- **Jacks:** In; Position (purple) and Cutoff (orange), each added to its knob times the amount knob beside it
  (Cutoff in semitones: at 120 a pitch signal tracks the keys); Out.
- **Face:** Input gain, the table view, Position, Cutoff (with its value), Resonance, Depth. **Inspector:** Mix,
  Output, Invert, Auto Gain, Phase.
- **Delay:** the output is 315 samples late (308 for the filter, a few for the Grid's rate). A module can't report
  that to the Grid, so a dry path patched around it combs; Mix inside the module stays in phase.
- No FX slot and no response display: patch other modules after it instead.
