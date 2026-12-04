# EB Enhance

A one-knob enhancer for Bitwig Studio: turn up **Amount** and the sound gets denser, warmer and louder in one
move. Native (Nitro) Audio FX device, loaded with Patchbay's **Nitro Devices** framework.

Version 0.9.0, built for Bitwig Studio 6.1.7 and tested on macOS. Install it with Patchbay Launcher from
`redtile21/Patchbay-devices`, or by hand from [EB-Enhance-0.9.0.zip](../releases/EB-Enhance-0.9.0.zip) (see the
[repository README](../README.md#installing)).

## Controls

| Control | What it does |
| --- | --- |
| Amount | The big knob: how much. Compression, saturation, drive, width, band levels and limiting all rise together. 60% is the mode as voiced; above that it pushes harder. |
| Mix | Dry/wet. The dry path is delayed (including the limiter's 1 ms lookahead) to stay in phase with the processed sound. |
| Output | Output gain, -24 to +12 dB. |
| Mode | **Smooth** every band compressed, lows lifted and narrowed, mids widened; **Tone** a gain lift per band (mids most) into a soft master compressor; **Heavy** every band driven hard, lower high crossover; **Mids** only the mids, driven, into a limiter. Voiced after the A-D presets of FL Studio's Soundgoodizer. |
| Punch | For drums (off is for bass and instruments). The compressors attack no faster than 30 ms on the lows, 25 ms on the mids, 15 ms on the highs and 30 ms on the master, so the start of each hit gets through, and the limiter is pushed 30% less. On a drum loop at Amount 100% that keeps 0.5-2 dB more crest (peak over loudness), for about as much loudness. |
| 4x | 4x oversampling on the saturation instead of 2x. Matters when Amount is pushed in Tone (high notes alias at 2x: -36 dB at 7 kHz, -66 dB at 4x); the other modes are already clean at 2x. Costs more CPU and a few samples more delay. |

The display shows input and output meters, gain reduction per band (L, M, H), how hard the master compressor and limiter work (MSTR) and the mode's name.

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
   -> lookahead limiter (1 ms, ceiling -0.3 dBFS, no clipping) -> Mix with the dry signal -> Output -> out
```

Each mode sets, per band and for the master, the gains, the curve (threshold, ratio, knee, makeup), saturation, width
and timing, plus the crossover frequencies and the LMH mix. Amount moves all of it from neutral to the mode's values.
All of that is in `source/modes.py`. The values were fitted against Soundgoodizer A-D renders of the same audio:
per-band level change, dynamics and width, total loudness and crest factor.

## Building

Needs a checkout of [bitwig-devices-blueprint](https://github.com/polarity/bitwig-devices-blueprint) at
`~/Developer/bitwig-blueprint-work/bitwig-devices-blueprint` (or `$BLUEPRINT`), with its `.venv` and the Bitwig 6.1.7
compiler inputs. The device uses the EB unit framework (panel layout, knobs, frame captions) from
[patchbay-mods](https://github.com/redtile21/patchbay-mods) `channel-strip/devices`, which that repo's
`build-devices.sh` copies into the checkout.

```sh
sh build.sh             # build/EB Enhance.bwdevice
sh build.sh --install   # also copy it into Patchbay Launcher's device folder, then restart Bitwig
```

`build/` is not committed, so a test build is never offered by the Launcher. A release copies the device into
`../Bitwig-6.1.7/` and adds it to the table in `../README.md`.

## Sources (`source/`)

| File | |
| --- | --- |
| `modes.py` | The four voicings, crossover frequencies, ceiling, Punch amounts. Edit this to retune. |
| `gen.py` | Writes `enhance.nitro` from `modes.py` (the build runs it). Don't edit the `.nitro` by hand. |
| `ref.py`, `test_dsp.py` | A Python model of the same DSP and its checks: flat crossover, transparent at Amount 0 (also with 4x), peaks under the ceiling (also with Punch and 4x). Run `<blueprint>/.venv/bin/python source/test_dsp.py` (about 5 minutes; `crossover` alone is quick). |
| `halfband.py` | Half-band oversampling filters (from patchbay-mods; a second stage makes 4x). |
| `panel.sksl` | The display shader. |
| `spec.py`, `meta.py`, `make_project.py`, `build.py` | Controls, identity (UUID) and the build glue used by the EB unit framework. |

## License

GPL-3.0 (see `../LICENSE`).
