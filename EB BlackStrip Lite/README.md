# EB BlackStrip Lite

A light channel strip for Bitwig Studio, by Elodea Blackstar, made to sit on every track: gain and bass mono, filters and a
four-band EQ, a compressor that becomes a limiter, tube or tape character, a clipper, and loudness metering. It is one
native (Nitro) Audio FX device, loaded with Patchbay's **Nitro Devices** framework. It needs no companion mod.

![EB BlackStrip Lite](images/panel.png)

Version 0.1.1, built for Bitwig Studio 6.1.10 and tested on macOS (not yet on Windows).

**New in 0.1.1:** brighter highs at 44.1 kHz with the clipper or a character on (they lost 1.8 dB at 18 kHz, now 0.8 dB, as at 48 kHz).
At other sample rates it sounds the same.

**Lite or [EB BlackStrip](../EB%20BlackStrip/README.md)?** Lite has a fixed set of sections and costs much less CPU. EB
BlackStrip has slots you fill with the EB units, more modes, A/B, one-click gain match and an expanded view.

## Installing

1. **The device:** install it from Patchbay Launcher, or unpack
   [EB-BlackStrip-Lite-0.1.1.zip](../releases/EB-BlackStrip-Lite-0.1.1.zip) somewhere permanent and add its `Devices` folder in
   Patchbay under **Tools > Device Folders**, with the framework **Nitro Devices** ticked. Restart Bitwig.
2. **The presets:** copy the ZIP's `Presets/EB BlackStrip Lite` folder (the same `.bwpreset` files are in
   [presets](presets)) into your Bitwig library's `Presets` folder (**Settings > Locations** in Bitwig shows where the
   library is).
3. **F1 help (optional):** the texts are in `EB BlackStrip Lite.help.properties`, shown by the **Devices: Framework Device
   Help** mod (by SenPi, `fchorney/sp-bitwig-mods`). The file must sit in the same folder as the device, as in the ZIP.

## How the sound flows

```
Gain, Mono > HP, LP > EQ > Compressor or Limiter > Character > Clipper > Output
```

Character comes **before** the clipper, though it sits to its right on the panel.

- **A new strip is neutral.** Anything flat or off is skipped, so it costs next to nothing.
- **A fixed -0.1 dBFS ceiling.** While the compressor, limiter or clipper works, sample peaks before Output never pass -0.1 dB.
  Output comes after it, so leave Output at 0 to keep that ceiling. It holds sample peaks; true peaks between samples can pass it.
- **Latency** is always 6 samples and is reported to Bitwig.

## Controls

| Section | Control | What it does |
| --- | --- | --- |
| Input | Gain | -24 to +24 dB. |
| | Mono | Makes everything below this frequency mono. Off at the far left, up to 500 Hz. |
| EQ | Low, High | Shelves, up to 15 dB either way: Low at 30 to 450 Hz, High at 1.5 to 16 kHz. |
| | Lo Mid, Hi Mid | Bells, up to 15 dB either way: 100 Hz to 2 kHz, and 600 Hz to 8 kHz. Broad for small moves, narrower as you turn them up or down. |
| | HP, LP | High-pass and low-pass, 12 dB per octave. HP is off at the far left, LP at the far right. |
| Compressor | Threshold | Where it starts to work. At 0 dB, with no Makeup, the compressor rests. |
| | Ratio, Attack, Release | 1 to 20, 0.1 to 100 ms, 10 to 2000 ms. |
| | Makeup | Up to 24 dB after the compressor or limiter, into the ceiling. |
| | Limit | Turns the compressor into a limiter: peaks stop at Threshold. Ratio and Attack aren't used. |
| Clipper | Clip | Switches the clipper on. |
| | Drive | Pushes the sound into the ceiling: it gets louder until it clips. |
| | Hardness | 100 clips only at the ceiling; lower starts rounding the peaks earlier. |
| | Delta | Listen to only what the clipper removes. |
| Character | Type | Off, Tube (warmer) or Tape (softer highs, a little more low end). |
| | Amount | How strong it is. |
| Output | Gain | -24 to +24 dB, after the ceiling. |
| | Target | The loudness target for INT: -6, -8, -10, -14 or -16 LUFS. |
| | LUFS | The loudness meter, on by default. Switch it off and on to restart INT. |

**Meters:** needles for input and output with the highest recent peak above them (red above 0 dB); GR for how much the
compressor or limiter turns down, and CLIP for how much the clipper and the ceiling take off the peaks. **LUFS** is the
loudness of the last 3 seconds after Output; **INT** is the loudness since the meter started, green within 1 LU of Target and
orange above it.

## Presets

Starting points, set for a track that peaks at about -6 dBFS and matched to be about as loud as the untouched sound. If
yours is quieter or louder, turn **Gain** until GR moves as much as you want.

| Preset | EQ and filters | Compressor | Character | Clipper |
| --- | --- | --- | --- | --- |
| Default | flat | resting | off | off |
| Vocal | HP 90 Hz, less mud, more presence and air | 3:1, medium-fast | Tube 30 | off |
| Drums | mono below 100 Hz, more low end and highs, less box | 4:1, slow attack for punch | Tape 35 | on, Drive 1.5 dB |
| Bass | mono below 120 Hz, HP 30 Hz, more weight and growl | 4:1, evens out the notes | Tube 40 | on, soft |
| Leads | HP 120 Hz, more bite | 3:1 | Tube 35 | off |
| Pads | mono below 200 Hz, HP 120 Hz, less low-mid, more air | 2:1, slow | Tape 35 | off |
| Guitar | HP 80 Hz, less boom, more pick | 3:1 | Tape 30 | off |
| Bus | gentle lift at both ends | 2:1, slow, 1 to 2 dB | Tape 20 | on, hard, catches peaks |

## CPU

On the author's Mac, a project with over 90 of them took 0.8 ms of the 10.7 ms available on average (48 kHz, 512-sample
buffer). Yours will differ with the settings you use.

## Building

Needs a checkout of [bitwig-devices-blueprint](https://github.com/polarity/bitwig-devices-blueprint) at
`~/dev/bitwig-devices-blueprint` (or `$BLUEPRINT`) with its `.venv` and the Bitwig 6.1.10 compiler inputs, and the EB unit
framework from [patchbay-mods](https://github.com/redtile21/patchbay-mods) `channel-strip/devices`, which that repository's
`build-devices.sh` copies into it.

```sh
sh build.sh                                                      # build/EB BlackStrip Lite.bwdevice
cd source && uv run --with numpy python test_dsp.py              # the device's own code, run offline as C (needs clang)
python3 presets/make_presets.py                                  # the presets, from presets/templates/Init.bwpreset
cd presets && uv run --with numpy python test_presets.py         # plays each preset on matching test material
```

`source/gen.py` writes `lite.nitro`: don't edit that by hand. How it works, and why, is in [DESIGN.md](DESIGN.md).

## License

GPL-3.0 (see [LICENSE](../LICENSE)).
