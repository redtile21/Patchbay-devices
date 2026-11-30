# EB Soundbetterizer

A one-knob enhancer for Bitwig Studio: turn up **Amount** and the sound gets denser, warmer and louder in one
move. Native (Nitro) Audio FX device, loaded with Patchbay's **Nitro Devices** framework.

Status: in development, not released yet (not in `../Bitwig-6.1.7/`).

## Controls

| Control | What it does |
| --- | --- |
| Amount | How much. Compression, saturation, width and clipping all rise together. |
| Drive | Scales the saturation and clipper drive, 0 to 200% (100% is the voicing as designed). |
| Mix | Dry/wet. The dry path is delayed to stay in phase with the processed sound. |
| Output | Output gain, -24 to +12 dB. |
| Mode | **Glue** gentle and even; **Punch** slower attack on the lows and mids, more low end; **Air** brighter, wider top; **Loud** fast and heavy, clipper pushed. |
| Match | On by default: keeps the output as loud as the input (within -24 to +12 dB), so you hear the change and not just more level. |

The display shows input and output meters, gain reduction per band (L, M, H), how hard the clipper works (CLIP), the
Match gain (GAIN: blue above the line is a boost, amber below a cut) and the mode's name.

## How it works

```
in -> 3-band Linkwitz-Riley crossover (150 Hz, 2.5 kHz; the bands add back up flat)
        low / mid / high: compressor -> (high: width) -> 2x oversampled saturation
   -> sum at 2x -> soft clipper (-0.3 dBFS) -> back to 1x -> soft ceiling
   -> Match -> Mix with the dry signal -> Output -> out
```

Each mode sets, per band, how far the threshold drops at Amount 100%, the ratio, attack, release, saturation drive and
an EQ lift, plus the high band's width and the clipper drive. All of that is in `source/modes.py`.

## Building

Needs a checkout of [bitwig-devices-blueprint](https://github.com/polarity/bitwig-devices-blueprint) at
`~/Developer/bitwig-blueprint-work/bitwig-devices-blueprint` (or `$BLUEPRINT`), with its `.venv` and the Bitwig 6.1.7
compiler inputs. The device uses the EB unit framework (panel layout, knobs, frame captions) from
[patchbay-mods](https://github.com/redtile21/patchbay-mods) `channel-strip/devices`, which that repo's
`build-devices.sh` copies into the checkout.

```sh
sh build.sh             # build/EB Soundbetterizer.bwdevice
sh build.sh --install   # also copy it into Patchbay Launcher's device folder, then restart Bitwig
```

`build/` is not committed, so a test build is never offered by the Launcher. A release copies the device into
`../Bitwig-6.1.7/` and adds it to the table in `../README.md`.

## Sources (`source/`)

| File | |
| --- | --- |
| `modes.py` | The four voicings, crossover frequencies, clipper ceiling. Edit this to retune. |
| `gen.py` | Writes `soundbetterizer.nitro` from `modes.py` (the build runs it). Don't edit the `.nitro` by hand. |
| `ref.py`, `test_dsp.py` | A Python model of the same DSP and its checks: flat crossover, transparent at Amount 0, peaks under the ceiling, Match. Run `<blueprint>/.venv/bin/python source/test_dsp.py` (about 5 minutes; `crossover` alone is quick). |
| `halfband.py` | 2x oversampling filters (copied from patchbay-mods). |
| `panel.sksl` | The display shader. |
| `spec.py`, `meta.py`, `make_project.py`, `build.py` | Controls, identity (UUID) and the build glue used by the EB unit framework. |

## License

GPL-3.0 (see `../LICENSE`).
