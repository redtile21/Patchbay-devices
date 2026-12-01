# EB Soundbetterizer

A one-knob enhancer for Bitwig Studio: turn up **Amount** and the sound gets denser, warmer and louder in one
move. Native (Nitro) Audio FX device, loaded with Patchbay's **Nitro Devices** framework.

Status: in development, not released yet (not in `../Bitwig-6.1.7/`).

## Controls

| Control | What it does |
| --- | --- |
| Amount | How much. Compression, saturation, width, band levels and limiting all rise together. 60% is the mode as voiced; above that it pushes harder. |
| Drive | Saturation and the drive into the limiter. 40% is the voicing as designed, 80% doubles it, 100% goes further. |
| Mix | Dry/wet. The dry path is delayed (including the limiter's 1 ms lookahead) to stay in phase with the processed sound. |
| Output | Output gain, -24 to +12 dB. |
| Mode | **Smooth** every band compressed, lows lifted and narrowed, mids widened; **Tone** a gain lift per band (mids most) into a soft master compressor; **Heavy** every band driven hard, lower high crossover; **Mids** only the mids, driven, into a limiter. Voiced after the A-D presets of FL Studio's Soundgoodizer. |
| Match | On by default: keeps the output as loud as the input (within -24 to +12 dB), so you hear the change and not just more level. |

The display shows input and output meters, gain reduction per band (L, M, H), how hard the master compressor and limiter work (MSTR), the
Match gain (GAIN: blue above the line is a boost, amber below a cut) and the mode's name.

## How it works

```
in -> 3-band Linkwitz-Riley crossover (frequencies per mode; the bands add back up flat)
        low / mid / high: pre gain -> compressor curve -> stereo width -> 2x oversampled saturation -> post gain
   -> sum at 2x -> mix with the dry (LMH mix) -> master compressor -> back to 1x
   -> Match -> lookahead limiter (1 ms, ceiling -0.3 dBFS, no clipping) -> Mix with the dry signal -> Output -> out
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
