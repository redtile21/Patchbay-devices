# Patchbay devices

Native (Nitro) devices for Bitwig Studio, loaded with [Patchbay](https://github.com/shaboogen-dev/Patchbay)'s
**Nitro Devices** framework. The companion mods and the source the devices are built from live in
[patchbay-mods](https://github.com/redtile21/patchbay-mods).

![EB BlackStrip](EB%20BlackStrip/images/strip.png)

## Devices

Built for Bitwig Studio 6.1.10 (folder `Bitwig-6.1.10`, EB BlackStrip 1.0.5 and EB Enhance 1.1.0) and tested on macOS; they pass Polarity's
offline device checks, including the rules for Windows, but aren't tested on Windows yet. A device is compiled for one
Bitwig version, so on Bitwig 6.1.7 to 6.1.9 the Launcher installs the 0.9.2 devices from `Bitwig-6.1.7` instead: they
work, without the 1.0 look and features. You don't have to choose: the Launcher picks the folder for your Bitwig. The
mod EB Strip Console (1.0.3 or later) works with Bitwig 6.1.7 or later and with either set. EB BlackStrip needs the mod
**Devices: EB Strip Console** for its slot dropdowns, macro knobs, A/B and expanded view; the units and EB Visualizer
work on their own. The user guide is [EB BlackStrip/README.md](EB%20BlackStrip/README.md).

**New in this update (December 2026):** less CPU at the same sound in most devices, an output knob in EB EQ, Match in EB Enhance,
23 presets for the single units, remote control pages, a stricter True Peak in EB Limiter, and A/B saved with the project. Each
device's guide says what changed and, for EB BlackStrip, which old settings can sound a little different.

**New in 1.0:** a hardware look on every EB BlackStrip device and EB Enhance (steel faceplates read from input to
output, needle meters, knobs that click between settings, lamps); every unit rebuilt so knobs don't click and any
delay is reported to Bitwig; a true-peak Limiter, always-oversampled Saturation and Clipper, lookahead in Gate and
Transient, Learn (L) on the strip, and six displays in EB Visualizer. **Projects saved
with 0.9:** update to EB BlackStrip 1.0.3 and EB Enhance 1.0.1, because the 1.0 devices before them could crash Bitwig when opening
one. The mod EB Strip Console 1.0.3 or later (for every EB device, not just the strip) gives old projects the current displays and keeps
their switch settings; without it, those switches start at their defaults and the old display stays until you insert the device again.
Details in [EB BlackStrip/README.md](EB%20BlackStrip/README.md) and
[EB Enhance/README.md](EB%20Enhance/README.md).

| Device | Type | What it does | Preview |
| --- | --- | --- | --- |
| [EB BlackStrip](Bitwig-6.1.10/EB%20BlackStrip.bwdevice) | Audio FX | Channel strip: six slots that each hold an EB unit, a character stage, A/B, strip-wide 2x oversampling, loudness metering and one-click gain match (Learn). Needs the mod EB Strip Console. | [Preview](previews/eb-blackstrip.png) |
| [EB BlackStrip Lite](Bitwig-6.1.10/EB%20BlackStrip%20Lite.bwdevice) | Audio FX | Light channel strip for every track: gain and bass mono, high-pass and low-pass, four-band EQ, compressor or limiter, Tube or Tape character and a clipper, with a fixed -0.1 dBFS ceiling. Input, output, reduction, clip and LUFS meters. Needs no mod; guide in [EB BlackStrip Lite/README.md](EB%20BlackStrip%20Lite/README.md). | [Preview](previews/eb-blackstrip-lite.png) |
| [EB Gain](Bitwig-6.1.10/EB%20Gain.bwdevice) | Audio FX | Gain, pan, width, polarity per channel, mono check, Bass Mono, DC Cut. | [Preview](previews/eb-gain.png) |
| [EB EQ](Bitwig-6.1.10/EB%20EQ.bwdevice) | Audio FX | High-pass and low-pass, four bands (shelf or bell), Clean, Console and Passive modes, Air shelf, output, warm spectrum behind the curve. | [Preview](previews/eb-eq.png) |
| [EB Compressor](Bitwig-6.1.10/EB%20Compressor.bwdevice) | Audio FX | VCA, Opto, FET and Vari-Mu modes, input, knee, makeup or Auto, mix, sidechain high-pass, stereo link, Peak or RMS detector, level history over the curve. | [Preview](previews/eb-compressor.png) |
| [EB Saturation](Bitwig-6.1.10/EB%20Saturation.bwdevice) | Audio FX | Tape, Tube, Soft and Hard Clip, Transformer, Console, Exciter and two diode types, with tone, mix, auto gain and 2x or 4x oversampling. | [Preview](previews/eb-saturation.png) |
| [EB Limiter](Bitwig-6.1.10/EB%20Limiter.bwdevice) | Audio FX | True-peak limiter: Transparent, Punchy and Loud modes, input, ceiling, lookahead, stereo link, auto release. | [Preview](previews/eb-limiter.png) |
| [EB Gate](Bitwig-6.1.10/EB%20Gate.bwdevice) | Audio FX | Gate or expander with ratio, range, hysteresis, hold, lookahead and sidechain high-pass. | [Preview](previews/eb-gate.png) |
| [EB De-esser](Bitwig-6.1.10/EB%20De-esser.bwdevice) | Audio FX | Split or wide de-essing, Relative or Absolute detection, Listen, with the spectrum and the response on top. | [Preview](previews/eb-de-esser.png) |
| [EB Transient](Bitwig-6.1.10/EB%20Transient.bwdevice) | Audio FX | Attack and sustain shaping, Fast, Medium or Slow, with ceiling, mix and output. | [Preview](previews/eb-transient.png) |
| [EB Clipper](Bitwig-6.1.10/EB%20Clipper.bwdevice) | Audio FX | Input, ceiling, softness, tilt, Delta (hear what is removed), auto gain, 2x or 4x oversampling. | [Preview](previews/eb-clipper.png) |
| [EB Visualizer](Bitwig-6.1.10/EB%20Visualizer.bwdevice) | Audio FX | Six displays, four at a time: spectrum with the strongest note, spectrogram, waveform, loudness history, goniometer and a stereo field of eight bands. | [Preview](previews/eb-visualizer.png) |
| [EB Enhance](Bitwig-6.1.10/EB%20Enhance.bwdevice) | Audio FX | One-knob enhancer: turn up Amount and the sound gets denser, warmer and louder. Multiband compression and saturation, width, master compressor and lookahead limiter; Smooth, Tone, Heavy and Mids modes, Punch for drums, 2x or 4x oversampling, Match for comparing at the same loudness. Works on its own; guide in [EB Enhance/README.md](EB%20Enhance/README.md). | [Preview](previews/eb-enhance.png) |
| [EB Sphere](Bitwig-6.1.10/EB%20Sphere.bwdevice) | Audio FX | Places a sound around you: left/right, front/back, up/down and near/far, for headphones or speakers. A 3D room view with the sound as a glowing ball and a trail, a pad to drag it in, wall reflections and reverb that follow the room's size, and width for stereo sounds. Put modulators on the four position knobs to make it move. Needs no mod; guide in [EB Sphere/README.md](EB%20Sphere/README.md). | [Preview](previews/eb-sphere.png) |
| [EB WaveFilter](Bitwig-6.1.10/EB%20WaveFilter.bwdevice) | Audio FX | Morphing filter drawn from a wavetable: each frame is a filter response and Position sweeps through them. Lowpass-bandpass-highpass by default; presets for a driven lowpass, moving notches, a flanger and vowels; any wavetable becomes a filter. Cutoff, Resonance, Depth, Invert, an FX slot and auto gain. Guide in [EB WaveFilter/README.md](EB%20WaveFilter/README.md). | [Preview](previews/eb-wavefilter.png) |
| [EB TableShaper](Bitwig-6.1.10/EB%20TableShaper.bwdevice) | Audio FX | Waveshaper whose curves come from a wavetable: each frame is a transfer curve and Position morphs between them, from soft saturation into wavefolding. Presets for tube warmth, fuzz, folds, an octave-up rectifier, harmonic morphing and bit crushing; any wavetable becomes a shaper. Drive, Bias, Spread, Tone, 2x/4x/8x oversampling, an FX slot, auto gain, and a curve display with the signal's level on it. Guide in [EB TableShaper/README.md](EB%20TableShaper/README.md). | [Preview](previews/eb-tableshaper.png) |
| [EB WaveFilter Grid](Bitwig-6.1.10/EB%20WaveFilter%20Grid.bwmodule) | Grid module | EB WaveFilter as a Grid module for the FX Grid and Poly Grid (Mono voice mode): the same filter, unchanged, with Position and Cutoff jacks and amount knobs, Input gain, Resonance, Depth, and Mix, Output, Invert, Auto Gain and Phase in the Inspector. Guide in [EB WaveFilter/grid/README.md](EB%20WaveFilter/grid/README.md). | [Preview](previews/eb-wavefilter-grid.png) |
| [EB TableShaper Grid](Bitwig-6.1.10/EB%20TableShaper%20Grid.bwmodule) | Grid module | EB TableShaper as a Grid module for the FX Grid and Poly Grid (Mono voice mode): the same waveshaper, unchanged, with Position and Drive jacks and amount knobs, Tone, Spread, and Mix, Output, Bias, Auto Gain and Quality in the Inspector. Guide in [EB TableShaper/grid/README.md](EB%20TableShaper/grid/README.md). | [Preview](previews/eb-tableshaper-grid.png) |

## Installing

**With Patchbay Launcher:** add `redtile21/Patchbay-devices` under **Sources → Devices** and install the devices from
**Devices**. The Launcher adds their folder to Patchbay's Device Folders. For EB BlackStrip, also add
`redtile21/patchbay-mods` under **Sources → Mods** and install **Devices: EB Strip Console**.

**By hand:** download [EB-BlackStrip-1.0.5.zip](releases/EB-BlackStrip-1.0.5.zip) for Bitwig 6.1.10 or later
([EB-BlackStrip-0.9.2.zip](releases/EB-BlackStrip-0.9.2.zip) for 6.1.7 to 6.1.9), or
[EB-BlackStrip-Lite-0.1.1.zip](releases/EB-BlackStrip-Lite-0.1.1.zip) or
[EB-Enhance-1.1.0.zip](releases/EB-Enhance-1.1.0.zip) or
[EB-Sphere-0.1.0.zip](releases/EB-Sphere-0.1.0.zip) or
[EB-WaveFilter-0.9.3.zip](releases/EB-WaveFilter-0.9.3.zip) or
[EB-TableShaper-0.1.2.zip](releases/EB-TableShaper-0.1.2.zip), or the Grid modules
[EB-WaveFilter-Grid-0.1.2.zip](releases/EB-WaveFilter-Grid-0.1.2.zip) and
[EB-TableShaper-Grid-0.1.2.zip](releases/EB-TableShaper-Grid-0.1.2.zip)), unpack it somewhere permanent and add its `Devices` folder in Patchbay under **Tools → Device Folders**, with the framework **Nitro Devices** ticked.
Install the mod `eb-strip-console-1.0.5.zip` from
[patchbay-mods/channel-strip/releases](https://github.com/redtile21/patchbay-mods/tree/main/channel-strip/releases)
with **Mods → Add Mod…**.

### After installing

The devices work as they are. These steps add their presets, wavetables and help; the Launcher doesn't do them. Your
**Bitwig library** is `~/Documents/Bitwig Studio/Library` unless you moved it (**Settings > Locations** in Bitwig).

1. **Presets.** Copy the folders inside the `Presets` folder of a device's ZIP into the `Presets` folder of your Bitwig
   library. They then show up in the browser with the device. Without the ZIP: the same `.bwpreset` files are in the
   folders below; put them in a folder with the device's name.

   | Device | Presets |
   |---|---|
   | EB BlackStrip | [Default, Vocal, Drum Bus, Bass, Acoustic, Mix Bus, Master](EB%20BlackStrip/Presets/EB%20BlackStrip) |
   | EB Compressor, EQ, Limiter, Saturation | [23 presets, a folder for each](EB%20BlackStrip/Presets) |
   | EB BlackStrip Lite | [Default, Vocal, Drums, Bass, Leads, Pads, Guitar, Bus](EB%20BlackStrip%20Lite/presets) |
   | EB Enhance | [Init, Drum Bus, Vocal Lift, Bass Fatten, Pad Widen, Mix Glue, Loud & Proud](EB%20Enhance/presets) |
   | EB Sphere | [Init, Whisper Close, Behind You, Overhead, Far Hall, Wide Room](EB%20Sphere/presets) |
   | EB WaveFilter | [Init and four more, with their wavetables](EB%20WaveFilter/presets) |
   | EB TableShaper | [Init and eight more, with their wavetables](EB%20TableShaper/presets) |

2. **EB WaveFilter and EB TableShaper: make Init the default.** A device can't bring its own wavetable, so a new one opens
   on a table of Bitwig's. Once for each: add the device, load its **Init** preset, right-click the device's header and
   choose **Save as Default Preset**. This replaces a default you saved yourself, so skip it if you have one you like.
3. **F1 help.** For EB BlackStrip, its units and EB Visualizer it comes with the mod **Devices: EB Strip Console**. The
   other devices need SenPi's mod **Devices: Framework Device Help** (`fchorney/sp-bitwig-mods`) and their
   `<Device>.help.properties` file in the same folder as the device. The ZIPs have it there; with the Launcher, copy it from
   [Bitwig-6.1.10](Bitwig-6.1.10).
4. **Restart Bitwig.**

To check: the device's presets are in the browser, and F1 with the device selected describes its controls.

**The Grid modules** (EB WaveFilter Grid, EB TableShaper Grid) install the same way and show up in the Grid's module
browser as **EB WaveFilter** and **EB TableShaper**. They run once for the whole Grid: use them in an FX Grid, or a
Poly Grid in Mono voice mode. Their F1 help is `EB WaveFilter Grid.help.properties` and
`EB TableShaper Grid.help.properties`, with the same mod; their ZIPs also hold the devices' wavetables as `.wt` files to
drop on the module's table view.

## License

GPL-3.0.
