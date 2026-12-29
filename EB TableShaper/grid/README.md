# EB TableShaper Grid

EB TableShaper as a Grid module: the same wavetable waveshaper inside Bitwig's FX Grid and Poly Grid. Each frame of
the table is a transfer curve and **Position** morphs from curve to curve, from soft saturation into wavefolding. The
module runs the device's shaper unchanged.

Version 0.1.2, built for Bitwig Studio 6.1.10 and tested on macOS. In Bitwig it's called **EB TableShaper**; the file
is `EB TableShaper Grid.bwmodule`.

**New in 0.1.2:** less CPU, same sound. Your patches keep working and need no changes.

**New in 0.1.1:** the device's fixes: no burst when a table loads, dB knobs that show their values below 0 dB (they
showed NaN), and a steadier Auto Gain. Your patches keep working and need no changes.

## Installing

1. **The module:** install it from Patchbay Launcher (`redtile21/Patchbay-devices`, listed as a Grid module), or
   unpack [EB-TableShaper-Grid-0.1.2.zip](../../releases/EB-TableShaper-Grid-0.1.2.zip) somewhere permanent and add
   its `Devices` folder in Patchbay under **Tools > Device Folders**. Restart Bitwig.
2. **F1 help (optional):** `EB TableShaper Grid.help.properties`, shown by SenPi's **Devices: Framework Device Help**
   mod, must sit in the same folder as the module (the ZIP's `Devices` folder has both). The Launcher downloads only
   the module: copy the file from [Bitwig-6.1.10](../../Bitwig-6.1.10) next to it yourself.
3. **Tables:** a new module opens on Bitwig's *Saw Softening*. Click the table's name to browse, or drop a `.wt` on
   it: the ZIP's `Wavetables` folder has EB TableShaper's own curves (tube, folds, rectifier, bit steps and more).
   WigTable's Shaper tables work too.
   FLAC wavetables load too with the
   [WigTable](https://github.com/redtile21/patchbay-mods/tree/main/wigtable) mod (0.6.1 or later) installed: drop the
   `.flac` on the table view. Projects and presets that use one need the mod as well.

## Using it

- **Monophonic:** it runs once for the whole Grid. Use it in an **FX Grid**, or in a **Poly Grid** set to **Mono**
  voice mode (a polyphonic Poly Grid passes it no audio).
- **Jacks:** In; Position (purple) and Drive (orange, dB), each added to its knob times the amount knob beside it;
  Out.
- **Face:** the table view, Position, Drive (with its value), Tone, Spread. **Inspector:** Mix, Output, Bias, Auto
  Gain, Quality (2x/4x/8x oversampling).
- **Delay:** the output is about 14 samples late (8 for the shaper, a few for the Grid's rate). A module can't report
  that to the Grid; Mix inside the module stays in phase.
- No FX slot and no curve display: patch other modules after it instead.
