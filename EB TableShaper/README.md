# EB TableShaper

A waveshaper drawn from a wavetable, by Elodea Blackstar. Each frame of the table is a transfer curve, and Position
morphs from curve to curve, so the distortion changes character as it moves. **In development** (milestone 2:
all the sound controls work, with second-order anti-aliasing (ADAA2) on top of the oversampling; the curve display, presets and
the final help come next). See [DESIGN.md](DESIGN.md).

## Controls (planned for 0.1.0)

| Control | What it does |
|---|---|
| Position | Which frame of the table is the curve. |
| Drive | Gain into the curve, 0 to +36 dB. |
| Bias | Shifts the signal along the curve: asymmetry, even harmonics. |
| Spread | The right channel reads the table at Position + Spread. |
| Tone | Tilt before the curve, undone after: brighter or darker distortion. |
| Quality | Oversampling 2x / 4x / 8x. |
| FX | An effects chain on the shaped signal, before Mix. |
| Mix, Output, Auto Gain | Dry/wet, level, loudness match. |

## Tables

Any `.wt` table: point *i* of a frame is the output for input −1 + 2*i*/(*n* − 1). WigTable's Shaper mode makes them
(it opens this device's tables as Shaper tables because the name contains "Shaper").

## Build

```sh
sh build.sh             # build/EB TableShaper.bwdevice
sh build.sh --install   # also copies it into ~/dev/_scratch/eb-test-devices
cd source && uv run --with numpy python test_dsp.py all           # the DSP model
sh design/nitro_c/build.sh && uv run --with numpy python design/nitro_c/test_nitro.py all   # the Nitro vs the model
```
