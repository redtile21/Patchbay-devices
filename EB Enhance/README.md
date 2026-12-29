# EB Enhance

A one-knob enhancer for Bitwig Studio: turn up **Amount** and the sound gets denser, warmer and louder in one
move. Native (Nitro) Audio FX device, loaded with Patchbay's **Nitro Devices** framework.

Version 1.1.0, built for Bitwig Studio 6.1.10 and tested on macOS. Install it with Patchbay Launcher from
`redtile21/Patchbay-devices`, or by hand from [EB-Enhance-1.1.0.zip](../releases/EB-Enhance-1.1.0.zip) (see the
[repository README](../README.md#installing)).

## New in 1.1.0

- **Match:** turns the result down to the loudness of the sound coming in, so you can compare with the device off without the
  louder one winning. Off by default; old projects sound the same.
- The **Init** preset starts at Amount 30%, like a new device (it was 65%).
- The ZIP now holds the F1 help texts.

## New in 1.0.1

- **Projects saved with 0.9 open again.** With 1.0.0 the device loaded empty in such a project, and Bitwig could crash while
  opening it.
- To fix that, **Mode** had to become a new parameter. With the mod **EB Strip Console** 1.0.3 or later, an old project keeps its
  Mode and shows the current display. Without the mod, Mode starts at Smooth once and the old display stays until you delete the
  device and add it again. Automation of Mode has to be drawn again either way. Everything else keeps its value.
- The factory presets are updated.

## New in 1.0

The voicing is 0.9's; saved settings carry over, except Mode (see 1.0.1).

- The delay (102 samples, 2.1 ms at 48 kHz) is reported to Bitwig, so parallel tracks and layers stay in time.
- Moving or automating Amount, Mix and Output, and switching Mode, Punch or 4x, no longer clicks.
- A corrupt sample from an earlier device no longer silences it.
- About a quarter to a half less CPU.
- The peak numbers read above +6 dB and hold for five seconds. F1 help for every control.
- A hardware look to match the EB BlackStrip units: needle meters for in and out, the four bands' reduction as LED
  ladders, a Mode knob that clicks between Smooth, Tone, Heavy and Mids, and lamps for Punch and 4x.
- Presets rebuilt for 1.0.

## Controls

| Control | What it does |
| --- | --- |
| Amount | The big knob: how much. Compression, saturation, drive, width, band levels and limiting all rise together. 60% is the mode as voiced; above that it pushes harder. |
| Mix | Dry/wet. The dry path is delayed to stay in phase with the processed sound. |
| Output | Output gain, -24 to +12 dB. |
| Mode | **Smooth** every band compressed, lows lifted and narrowed, mids widened; **Tone** a gain lift per band (mids most) into a soft master compressor; **Heavy** every band driven hard, lower high crossover; **Mids** only the mids, driven, into a limiter. Voiced after the A-D presets of FL Studio's Soundgoodizer. |
| Punch | For drums (off is for bass and instruments). The compressors attack no faster than 30 ms on the lows, 25 ms on the mids, 15 ms on the highs and 30 ms on the master, so the start of each hit gets through, and the limiter is pushed 30% less. On a drum loop at Amount 100% that keeps 0.5-2 dB more crest (peak over loudness), for about as much loudness. |
| 4x | 4x oversampling on the saturation instead of 2x. Matters when Amount is pushed in Tone (high notes alias less); the other modes are already clean at 2x. Costs more CPU; the delay is the same. |
| Match | For comparing: turns the result down to the loudness of the sound coming in (K-weighted, over about a second), so that switching the device off and on compares the sound and not the level. It never turns up, and Output works on top of it. Off by default. |

The display shows input and output meters with their highest peak of the last five seconds, gain reduction per band (L, M, H), how hard the master compressor and limiter work (MSTR) and the mode's name.

## Presets

`presets/` holds the factory presets, built by `presets/make_presets.py` from `presets/templates/Init.bwpreset` (saved
from Bitwig at default settings; save a new one when the controls or panel change):

| Preset | Settings |
| --- | --- |
| Init | Smooth, Amount 30% |
| Drum Bus | Heavy, 40%, Mix 70%, Punch |
| Vocal Lift | Mids, 35% |
| Bass Fatten | Tone, 45% |
| Pad Widen | Tone, 50%, 4x |
| Mix Glue | Smooth, 20%, Mix 50% |
| Loud & Proud | Smooth, 75% |

## How it works

```
in -> 3-band Linkwitz-Riley crossover (frequencies per mode; the bands add back up flat)
        low / mid / high: pre gain -> compressor curve -> stereo width -> 2x (or 4x) oversampled saturation -> post gain
   -> sum at 2x -> mix with the dry (LMH mix) -> master compressor -> back to 1x
   -> lookahead limiter (1 ms, holds sample peaks at -0.5 dBFS, no clipping) -> Mix with the dry signal -> Match -> Output -> out
```

The limiter looks at samples, not at the peaks between them: at Amount 100 % true peaks reached +0.3 to +1.5 dBTP in tests,
depending on the mode. On a master, put a true-peak limiter such as EB Limiter after it.

Each mode sets, per band and for the master, the gains, the curve (threshold, ratio, knee, makeup), saturation, width
and timing, plus the crossover frequencies and the LMH mix. Amount moves all of it from neutral to the mode's values.
All of that is in `source/modes.py`. A new mode's settings are reached in a 30 ms glide. The values were fitted against Soundgoodizer A-D renders of the same audio:
per-band level change, dynamics and width, total loudness and crest factor.

## Building

Needs a checkout of [bitwig-devices-blueprint](https://github.com/polarity/bitwig-devices-blueprint) at
`~/dev/bitwig-devices-blueprint` (or `$BLUEPRINT`), with its `.venv` and the Bitwig 6.1.10
compiler inputs. The device uses the EB unit framework (panel layout, knobs, frame captions) from
[patchbay-mods](https://github.com/redtile21/patchbay-mods) `channel-strip/devices`, which that repo's
`build-devices.sh` copies into the checkout.

```sh
sh build.sh             # build/EB Enhance.bwdevice
sh build.sh --install   # also copy it into Patchbay Launcher's device folder, then restart Bitwig
```

`build/` is not committed, so a test build is never offered by the Launcher. A release copies the device into
`../Bitwig-6.1.10/` and adds it to the table in `../README.md`.

## Sources (`source/`)

| File | |
| --- | --- |
| `modes.py` | The four voicings, crossover frequencies, ceiling, Punch amounts. Edit this to retune. |
| `gen.py` | Writes `enhance.nitro` from `modes.py` (the build runs it). Don't edit the `.nitro` by hand. |
| `test_dsp.py` | Runs the device's own code offline, as C, next to 0.9's: delay, voicing, ceiling, clicks, bad samples, aliasing, meters, CPU. `cd source && uv run --with numpy python test_dsp.py` (under a minute; needs clang). |
| `help.py` | The F1 help texts, written to `EB Enhance.help.properties` next to the device. |
| `../common/halfband.py` | Half-band oversampling filters (copied from patchbay-mods; the steep one first, a second stage makes 4x). |
| `panel.sksl` | The display shader. |
| `spec.py`, `meta.py`, `make_project.py`, `build.py` | Controls, identity (UUID) and the build glue used by the EB unit framework. |

## License

GPL-3.0 (see `../LICENSE`).
