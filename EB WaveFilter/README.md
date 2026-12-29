# EB WaveFilter

A morphing filter for Bitwig Studio whose response comes from a wavetable. Each frame of the table is one filter
response, and **Position** morphs from frame to frame. Its factory table morphs lowpass, bandpass, highpass at
12 dB/oct, and the factory presets bring tables for a driving lowpass, moving notches, a flanger and vowels. Load any
other table (a factory one, a `.wt`, a WigTable table, or a Serum or Vital WAV) and the filter takes its shape.
Native (Nitro) Audio FX device, loaded with Patchbay's **Nitro Devices** framework.

Version 0.9.3, built for Bitwig Studio 6.1.10 and tested on macOS. Install it with Patchbay Launcher from
`redtile21/Patchbay-devices`, or by hand from [EB-WaveFilter-0.9.3.zip](../releases/EB-WaveFilter-0.9.3.zip) (see the
[repository README](../README.md#installing)).

## Installing

1. **The device:** install it from Patchbay Launcher, or unpack the ZIP somewhere permanent and add its `Devices`
   folder in Patchbay under **Tools > Device Folders**. Restart Bitwig.
2. **The presets:** copy the ZIP's `Presets/EB WaveFilter` folder (the same files are in [presets](presets)) into your
   Bitwig library's `Presets` folder (**Settings > Locations** in Bitwig shows where the library is), so it ends up as
   `Presets/EB WaveFilter/`. Each preset carries
   its own wavetable inside it: there are no table files to install.
3. **Make Init the default (recommended).** Bitwig only loads a preset when a device is inserted if it's that device's
   default, and a device file can't carry its own wavetable. Without this step a fresh EB WaveFilter opens on
   Bitwig's factory *Saw Softening* table, not the lowpass-bandpass-highpass one. Do it once: insert EB WaveFilter,
   load the **Init** preset from the browser, then right-click the device's header and choose **Save as Default
   Preset**.
4. **F1 help (optional):** the help texts are in `EB WaveFilter.help.properties`, shown by the **Devices: Framework
   Device Help** mod (by SenPi, `fchorney/sp-bitwig-mods`). It must sit in the same folder as the device: the ZIP's
   `Devices` folder has both. The Launcher downloads only the device, so with the Launcher copy the file from
   [Bitwig-6.1.10](../Bitwig-6.1.10) next to it yourself. Without the mod or the file the device works the same; F1
   shows only the controls' names.

**New in 0.9.3:** less CPU, most while Position moves; same sound. Your presets and projects keep working and need no changes.

**New in 0.9.2:** loading a table while playing no longer clicks, and with Auto Gain on the level no longer jumps; the
Output knob shows its value below 0 dB (it showed NaN); Auto Gain is steadier, and a broken input sample no longer
upsets it. Your presets and projects keep working and need no changes.

**New in 0.9.1:** black displays with the filter shape as a white line and the output spectrum in purple; cleaner
loud signals (the safety limiter now starts at +6 dBFS, not -6 dBFS); no zipper noise when Cutoff, Mix or Output are
automated. Coming from 0.9.0, install the presets again and save Init as the default again: the old ones bring the
old display back.

## Controls

| Control | What it does |
| --- | --- |
| Wavetable | The table the filter is drawn from, in Bitwig's 3D view. Click its name to browse. FLAC wavetables load too with the [WigTable](https://github.com/redtile21/patchbay-mods/tree/main/wigtable) mod (0.6.1 or later) installed: drop the `.flac` on the view. Projects and presets that use one need the mod as well. Each frame is read as its harmonics: a sawtooth frame passes everything flat, a saw through a lowpass gives a lowpass. |
| Position | Where in the table the filter takes its shape, 0-100 %. The control to automate or modulate. |
| Cutoff | Moves the whole curve, 20 Hz to 20 kHz: the corner (or centre) of the factory tables. Exactly, where the table's 20th harmonic sits. In 96 kHz projects it goes no lower than about 26 Hz, in 192 kHz ones about 53 Hz. |
| Resonance | Sharpens the curve: peaks rise (up to +24 dB) and dips sink, over about 1.5 octaves. |
| Depth | 0 % flat, 100 % the table, 200 % twice its dB. |
| Invert | Turns the curve upside down: a lowpass becomes a highpass, peaks become notches. |
| Phase | Min Phase (an ordinary filter's phase; the default) or Table Phase (the frame's own). |
| FX | An effects chain on the filtered signal, before Mix. |
| Mix | Dry/wet; the dry signal is delayed to match the filter (308 samples), so partial mixes don't comb. |
| Output | -24 to +12 dB. |
| Auto Gain (=) | Keeps the filtered signal as loud as the input (0.3 s, up to +24 dB). On by default. |

The display shows the filter's response over the output's spectrum.

## Presets

| Preset | Table | Settings | Notes |
| --- | --- | --- | --- |
| Init | LP-BP-HP 12dB | Cutoff 1 kHz | 2-pole state-variable morph: lowpass at 0 %, bandpass at 50 %, highpass at 100 %. |
| Clean to Driven LP | Clean to Driven LP | 800 Hz, Res 15 % | A clean 12 dB lowpass growing into a resonant 24 dB one with a thinner low end. For real distortion add a saturator in the FX slot. |
| Neuro Bass | Neuro Notches | 250 Hz, Res 30 %, Position 25 % | Six deep notches that spread as they sweep up 2.5 octaves. Modulate Position. |
| Morphing Flanger | Flanger Sweep | 400 Hz, Res 20 %, Position 30 % | A feedback comb, 2.5 to 0.4 ms. Put an LFO on Position for the sweep. |
| Formant Filter | Formant AEIOU | 400 Hz, Res 20 % | The vowels A, E, I, O, U in turn. |

The tables are in `tables/`, made by `source/tables.py`; `presets/make_presets.py` builds the presets from
`presets/templates/Init.bwpreset` (saved in Bitwig) and packs each table into its preset.

## Building

Needs a checkout of [bitwig-devices-blueprint](https://github.com/polarity/bitwig-devices-blueprint) at
`~/dev/bitwig-devices-blueprint` (or `$BLUEPRINT`) with its `.venv`, the Bitwig 6.1.10 compiler inputs, and the EB
unit framework copied in by patchbay-mods' `channel-strip/build-devices.sh`.

```sh
sh build.sh             # build/EB WaveFilter.bwdevice and build/EB WaveFilter.help.properties
sh build.sh --install   # also copy both into ~/dev/_scratch/eb-test-devices (a Device Folder), then restart Bitwig
uv run --with numpy python source/tables.py     # remake tables/
python3 presets/make_presets.py                  # remake the presets
```

How it works, every revision and every live test: [DESIGN.md](DESIGN.md).

## License

See [LICENSE](../LICENSE).
