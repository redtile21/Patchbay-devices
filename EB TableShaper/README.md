# EB TableShaper

A waveshaper for Bitwig Studio whose curves come from a wavetable, by Elodea Blackstar. Each frame of the table is a
transfer curve, and **Position** morphs from curve to curve, so the distortion changes character as it moves: soft
saturation into wavefolding, a tube's lopsided warmth, fuzz, rectified octaves, single harmonics, bit steps. Load any
other table (a factory one, a `.wt`, a WigTable table) and the device shapes with it. Second-order anti-aliasing on
top of 2x, 4x or 8x oversampling keeps even hard folds clean.

Version 0.1.2, built for Bitwig Studio 6.1.10 and tested on macOS (not yet on Windows).
See [DESIGN.md](DESIGN.md).

**New in 0.1.2:** less CPU, same sound. Your presets and projects keep working and need no changes.

**New in 0.1.1:** loading a table while playing no longer makes a loud burst; the dB knobs show their values below 0 dB
(they showed NaN); no zipper noise when Mix or Output are automated; Auto Gain is steadier, and a broken input sample
no longer upsets it. Your presets and projects keep working and need no changes.

## Installing

1. **The device:** install it from Patchbay Launcher, or unpack the ZIP somewhere permanent and add its `Devices`
   folder in Patchbay under **Tools > Device Folders**. Restart Bitwig.
2. **The presets:** copy the ZIP's `Presets/EB TableShaper` folder (the same files are in [presets](presets)) into
   your Bitwig library's `Presets` folder (**Settings > Locations** in Bitwig shows where the library is), so it ends
   up as `Presets/EB TableShaper/`. Each preset carries its own wavetable inside it: there are no table files to
   install.
3. **Make Init the default (recommended).** Bitwig only loads a preset when a device is inserted if it's that device's
   default, and a device file can't carry its own wavetable. Without this step a fresh EB TableShaper opens on
   Bitwig's factory *Standard Four* table, not the clean-to-fold one. Do it once: insert EB
   TableShaper, load the **Init** preset from the browser, then right-click the device's header and choose **Save as
   Default Preset**.
4. **F1 help (optional):** the help texts are in `EB TableShaper.help.properties`, shown by the **Devices: Framework
   Device Help** mod (by SenPi, `fchorney/sp-bitwig-mods`). It must sit in the same folder as the device: the ZIP's
   `Devices` folder has both. Without the mod or the file the device works the same; F1 shows only the controls'
   names.

## Controls

| Control | What it does |
| --- | --- |
| Wavetable | The table the curves come from, in Bitwig's 3D view. Click its name to browse, or **drop a `.wt` file on the view** (dropped anywhere else on the device, Bitwig makes a new Polymer from it). FLAC wavetables load too with the [WigTable](https://github.com/redtile21/patchbay-mods/tree/main/wigtable) mod (0.6.1 or later) installed: drop the `.flac` on the view. Projects and presets that use one need the mod as well. |
| Position | Which frame of the table is the curve, 0-100 %. The control to automate or modulate. |
| Drive | Gain into the curve, −24 to +24 dB (0 dB at the centre): down keeps the signal in the curve's gentle middle, up pushes it to the ends. |
| Bias | Shifts the signal along the curve: asymmetry, even harmonics. The offset it makes is removed. |
| Spread | The right channel reads the table at Position + Spread: different curves left and right. |
| Tone | Tilts the signal around 1 kHz before the curve and back after: brighter or darker distortion. With a clean curve it changes nothing. |
| Quality | Oversampling, 2x / 4x / 8x (4x by default). 4x is clean for most material; 8x for heavy folds with high Drive on high notes. The delay is the same at every setting. |
| FX | An effects chain on the shaped signal, before Mix. |
| Mix | Dry/wet; the dry signal is delayed to match the shaper, so partial mixes don't comb. |
| Output | -24 to +12 dB. |
| Auto Gain (=) | Keeps the shaped signal as loud as the input (0.3 s, up to +24 dB). On by default. |

**The display:** the 3D table on top; below it the curve at Position in white (input -1 to +1 left to right, output
up), an orange dot where your signal reaches along it (its level times Drive, plus Bias) with a faint band over the
stretch it sweeps, and a muted scope of the output behind. With Spread on, the display shows the left channel.

## Presets

| Preset | Table | Settings | Notes |
| --- | --- | --- | --- |
| Init | Soft to Fold | everything at its default | Clean at Position 0; saturation up to 50 %, folding beyond. |
| Warm Tube | Tube Asym | Position 40 %, Drive 6 dB, Tone -2 dB | Lopsided saturation: even harmonics, a softer top. |
| Fuzz Box | Hard to Square | Position 75 %, Drive 12 dB, Tone +2 dB | Hard clipping close to a square. |
| Wavefolder | Soft to Fold | Position 70 %, Drive 3 dB | Folds that multiply as the level rises: play it dynamically. |
| Stereo Folds | Soft to Fold | Position 60 %, Spread 15 % | Different folds left and right. |
| Sine Folder | Sine Fold | Position 35 % | Smooth, rounded folds. |
| Octave Up | Rectifier | Position 100 %, Mix 50 % | Full-wave rectification: an octave above, blended with the dry. |
| Harmonic Morph | Harmonic Morph | Position 15 % | A full-scale sine comes out as one harmonic, the 1st to the 7th across Position. Sweep it on a sine. |
| Bit Crusher | Bit Steps | Position 75 %, Quality 8x | A staircase from 256 levels down to 2, without the usual aliasing. |

The tables are in [tables](tables), made by `source/tables.py` (the shapes of WigTable's Shaper mode); every one starts
at or near the clean line at Position 0 and grows stronger towards 100 %.

## Tables

Any `.wt` table works: point *i* of a frame is the output for input -1 + 2*i*/(*n* - 1), so a rising straight line is
clean, and the curve's ends hold beyond -1 and +1. Tables made for waveshaping work best (WigTable's Shaper mode makes
them; it opens this device's tables as Shaper tables because the name contains "Shaper"); an ordinary synth table
works too, as a wild curve.

## Building

Needs a checkout of [bitwig-devices-blueprint](https://github.com/polarity/bitwig-devices-blueprint) at
`~/dev/bitwig-devices-blueprint` (or `$BLUEPRINT`) with its `.venv`, the Bitwig 6.1.10 compiler inputs, and the EB
unit framework copied in by patchbay-mods' `channel-strip/build-devices.sh`.

```sh
sh build.sh             # build/EB TableShaper.bwdevice and build/EB TableShaper.help.properties
sh build.sh --install   # also copy both into ~/dev/_scratch/eb-test-devices (a Device Folder), then restart Bitwig
uv run --with numpy python source/tables.py     # remake tables/
python3 presets/make_presets.py                  # remake the presets (from presets/templates/Init.bwpreset)
cd source && uv run --with numpy --with scipy python test_dsp.py all                       # the DSP model, presets included
sh design/nitro_c/build.sh && uv run --with numpy python design/nitro_c/test_nitro.py all  # the Nitro against the model
```

How it works, every revision and every live test: [DESIGN.md](DESIGN.md).

## License

See [LICENSE](../LICENSE).
