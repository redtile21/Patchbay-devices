# EB BlackStrip

![EB BlackStrip](images/logo.png)

A channel strip for Bitwig Studio, built from native (Nitro) devices: six slots that each hold one of nine processing
units, a character stage, loudness metering and automatic gain match, all on one device face. A companion mod,
**EB Strip Console**, swaps the units when you change a slot's dropdown and links the strip's knobs to them.

![EB BlackStrip on a track](images/strip.png)

Devices and mod 1.0.5. Works with **Bitwig Studio 6.1.7 or later** on macOS and Windows, with Patchbay (BML) loader 0.36 or
later. Built and tested with Bitwig 6.1.10 on macOS; Windows is not yet tested much (see [Limits](#limits)).

**Which version you get:** on Bitwig 6.1.10 or later, the 1.0 devices described here. On Bitwig 6.1.7 to 6.1.9 the
Launcher installs the 0.9.2 devices instead (the devices are built for one Bitwig version at a time); they work the
same way with this mod but don't have the 1.0 look and features. Update Bitwig to 6.1.10 to get them.

**New in 1.0.5** (every device, the mod and the presets; for Bitwig 6.1.10 or later):
- **Less CPU, same sound:** Saturation and Clipper most, and the EQ when bands are flat.
- **EB EQ:** an **OUTPUT** knob, the selected band's values as numbers, and captions that say Shelf or Bell.
- **Spectrums stay on the display** in the EQ, De-esser and Visualizer: loud sounds used to run off the top.
- **EB Limiter:** True Peak now holds the ceiling on bright material too. Masters come out about 0.1 dB quieter with it on.
- **Presets for single units:** 23 for EB Compressor, EQ, Saturation and Limiter.
- **Remote control pages** for the EB devices (EB Sphere not yet), so a controller has the main knobs on page one.
- **A/B and what each slot remembers** are saved with the project.
- **The strip's knobs and dropdowns** work right away in a project you open again; before, some or all of them could stay
  unlinked. Changing a slot only ever replaces EB units, never a device you put there yourself.
- **The strip:** decimal points you can read, and the whole FREQ label. Meters fall at the same speed at every sample rate.
- **F1 help** names the right colors for the history displays.

**Old projects can sound a little different** in two cases:
- **Compressor and Limiter with Link below 100 %:** each channel now gets its own gain reduction, as the help always said, and the
  Limiter's ceiling holds there too.
- **Gate with SC HPF:** the filter now works on left and right separately, so sounds that are out of phase open the gate too.

Update the mod and the devices together.

**New in the mod 1.0.4:** A/B, swapping slots and the settings a slot remembers for each unit now include the knobs that
click between settings (Compressor Mode and Detector, the EQ's slopes, and so on). They used to be left out.

**New in 1.0.3** (the mod, and EB EQ, Compressor, Limiter, Gate, De-esser, Transient and the presets):
- **Projects saved with 0.9 open again.** With devices 1.0.0 to 1.0.2 these units loaded empty in such a project, and
  Bitwig could crash while opening it.
- **Old projects show the current devices** (mod): every EB device in a project or preset saved with an earlier version comes up
  with its current display. You no longer have to delete it and add it again. This works for all EB devices, not just the
  strip's, so EB Strip Console is worth installing even if you only use one of them.
- **Update the mod and the devices together.** To fix the crash, the knobs that click between settings had to become new
  parameters: the EQ's Mode, Air, slopes and band shapes, the Compressor's Mode and Detector, the Mode of the Limiter, Gate
  and De-esser, the De-esser's Detect and the Transient's Speed. The mod carries their old settings over (0.9's Compressor detector RMS
  becomes RMS 10 ms). Without the mod they start at their defaults once. Automation of them has to be drawn again either way.

**New in 1.0.2** (EB BlackStrip and its presets; for Bitwig 6.1.10 or later):
- The values under the slot knobs follow the knobs when nothing is playing. They used to stand still until sound came
  through. For this the strip no longer goes to sleep in silence, so it uses a little CPU there.
- Five values are now shown on the unit's real scale: Saturation Drive, Limiter Input, Clipper Input, the EQ's HPF and
  the De-esser's Freq. The sound was right before; only the numbers were wrong.
- Projects and presets saved with an older version keep the old display code, unless the mod is 1.0.3 or later.

**New in 1.0.1:** the mod works with the 0.9.2 devices too, so the strip's knobs, A/B and F1 help work on Bitwig 6.1.7
to 6.1.9 as well.

**New in 1.0:**
- **A hardware look** on every device: steel faceplates read left to right from input to output, needle meters for
  in and out, knobs that click between settings instead of dropdowns, and lamps for switches. The EQ and De-esser show
  EB Visualizer's spectrum in warm tones.
- **Every unit rebuilt:** knobs and switches move without clicks, and units that delay the signal tell Bitwig, which
  compensates (the strip adds up its slots' delays).
  - EB Limiter: true-peak limiting with a fixed lookahead delay of 320 samples (6.7 ms at 48 kHz).
  - EB Saturation and EB Clipper: always oversampled (2x, or 4x with the 4X lamp) and anti-aliased.
  - EB Compressor: Input, Auto makeup, a Peak/RMS detector, and level and gain-reduction history over the curve.
  - EB Gate: lookahead and an expander Ratio. EB Transient: lookahead, Ceiling, Mix and Output.
  - EB De-esser: Relative detection (works the same at any level) and Listen.
  - EB Gain: Bass Mono and DC Cut. EB EQ: cleaner bands and smoother frequency knobs.
- **The strip:** **L** (Learn) replaces Match and sets Out once; exact loudness windows and true peak; loudness targets
  -6 to -16 LUFS; Character changes no longer click.
- **EB Visualizer:** six displays, four at a time, with a spectrogram and a goniometer.
- **Presets** rebuilt for 1.0.

**Updating from 0.9:** use 1.0.3 or later of the devices and the mod: devices 1.0.0 to 1.0.2 could crash Bitwig when
opening a 0.9 project. The EQ's frequency knobs, the Gate's SC HPF and the De-esser's Freq are new parameters in 1.0, so
those settings go back to their defaults in old projects.

## What you get

**EB BlackStrip** (Container): six slots, left to right. Each slot shows its unit's input and output levels, gain
reduction on dynamics units, and three macro knobs linked to the unit's main controls.

- **Slot dropdown**: Gain, EQ, Compressor, Saturation, Limiter, Gate, De-esser, Transient, Clipper, Visualizer, or
  Bypass. A new strip starts as Gain, EQ, Compressor, Saturation, Limiter.
- **Arrows** beside each slot's top knob swap it with its neighbour, units and settings together.
- **Character** (left column): Clean, Analog, Tube or Tape, after the slots; **Amount** sets how strong; **Input**
  adds it before the slots as well, like a console's input and output stages.
- **A/B**: two complete versions of the strip. The first flip makes B a copy of A. Both are saved with the project.
- **2x**: oversampling for the Character stage and every Saturation and Clipper unit in the strip.
- **Out** and **L** (Learn, right column): click **L** while the music plays. It measures about five seconds of sound, then
  sets Out so the output is as loud as the input, and you hear the processing, not a level change. L is orange while it
  learns; click it again to cancel. The gain is an ordinary Out setting, saved with the project. After changing
  settings, learn again.
- **Output meter**: peak, short-term loudness (LUFS), integrated loudness (INT, against a target of -6, -8, -10,
  -14 or -16 LUFS, with a reset button), true peak, match gain and stereo correlation.
- **Expanded view**: the window icon in the device header opens all six units at full size, one slot to a row.

![The expanded view](images/expanded.png)

**The nine units**, each also usable on its own:

| Unit | What it does |
|---|---|
| EB Gain | Gain, pan, width, polarity per channel, mono check, Bass Mono (mono below a frequency), DC Cut. |
| EB EQ | High-pass and low-pass (6/12/24 dB), four bands (low and high shelf or bell), Clean, Console and Passive modes, Air shelf, spectrum behind the curve. |
| EB Compressor | VCA, Opto, FET and Vari-Mu modes; input, threshold, ratio, attack, release, knee, makeup (or Auto), mix, sidechain high-pass, stereo link, Peak or RMS detector; level history over the curve. |
| EB Saturation | Tape, Tube, Soft Clip, Hard Clip, Transformer, Console, Exciter, Diode Si, Diode Ge; drive, bias, tone, mix, output, auto gain, 2x or 4x oversampling. |
| EB Limiter | Transparent, Punchy and Loud modes; input, ceiling, release, lookahead, stereo link, auto release, true peak. |
| EB Gate | Gate or expander (with ratio); threshold, range, hysteresis, attack, hold, release, sidechain high-pass, lookahead. |
| EB De-esser | Split (only the band above the frequency) or Wide; Relative or Absolute detection, Listen; spectrum with the response on top. |
| EB Transient | Attack and sustain, Fast, Medium or Slow; ceiling, mix, output. |
| EB Clipper | Input, tilt, ceiling, softness, Delta (hear what is removed), auto gain, 2x or 4x oversampling. |

![The nine units](images/units.png)

**EB Visualizer**: six displays, four on screen at a time, chosen with the buttons on its left: spectrum (with the
strongest tone's note), spectrogram, waveform, level history (momentary LUFS and peak), goniometer, and a stereo field in
eight bands. Colour carries information: level runs from blue (quiet) to red (loud), the waveform is red, green or blue
for low, mid or high pitch, and the stereo displays go from green (mono) to red (out of phase).

![EB Visualizer](images/visualizer.png)

**F1 help**: select any EB device and press F1 for Bitwig's help view, with a description of every control and
display.

![F1 help for EB Compressor](images/help.png)

**Presets** (in the browser under EB BlackStrip): Default, Vocal, Drum Bus, Bass, Acoustic, Mix Bus, Master. They
also set up the strip's remote control pages. Four units have their own:

| Unit | Presets |
|---|---|
| EB Compressor | Vocal Leveler, Drum Punch, Parallel Smash, Bass Control, Mix Glue, Warm Bus |
| EB EQ | Vocal Presence, Low End Weight, Drum Crack, Mud Cut, Mix Polish, Telephone |
| EB Saturation | Tape Warmth, Tube Vocal, Drum Crunch, Bass Growl, Console Bus, Top Shine |
| EB Limiter | Clean Master, Loud Master, Punchy Drums, Peak Catcher, Safety Net |

The first three units' presets come out about as loud as the sound went in, so you compare the sound. They are made for tracks
peaking around -6 dBFS: with quieter or louder tracks, move the Threshold, Drive or Input.

**Remote controls**: every EB device you add (except EB Sphere for now) opens with its main controls on remote-control pages. To use your own,
change the pages and save them as the device's default.

## Install

You need Bitwig Studio 6.1.7 or later (macOS or Windows) and Patchbay with loader 0.36 or later. The Launcher picks
the devices for your Bitwig by itself: 1.0 on 6.1.10 or later, 0.9.2 on 6.1.7 to 6.1.9. Installing by hand, use
`EB-BlackStrip-1.0.5.zip` for 6.1.10 or later and `EB-BlackStrip-0.9.2.zip` for 6.1.7 to 6.1.9; the mod is the same.

### With Patchbay Launcher

1. **The mod.** In **Sources → Mods**, add `redtile21/patchbay-mods`. In **Mods**, install
   **Devices: EB Strip Console**. The Launcher also installs the frameworks it needs (Actions and Menus,
   Notifications, Nitro Devices).
2. **The devices.** In **Sources → Devices**, add `redtile21/Patchbay-devices`. In **Devices**, install the eleven EB
   devices. The Launcher adds their folder to Patchbay's Device Folders.
3. **The presets.** The Launcher doesn't handle presets. Download `EB-BlackStrip-1.0.5.zip` (step 2 below) and copy
   the folders inside its `Presets` folder into your Bitwig library's presets folder.
4. Press **Load**. In Bitwig, find **EB BlackStrip** in the device browser and drop it on a track.

### By hand

Two downloads, from [patchbay-mods/channel-strip/releases](https://github.com/redtile21/patchbay-mods/tree/main/channel-strip/releases):

- `eb-strip-console-1.0.5.zip`: the mod.
- `EB-BlackStrip-1.0.5.zip`: the devices and presets for Bitwig 6.1.10 or later (`EB-BlackStrip-0.9.2.zip` for 6.1.7
  to 6.1.9).

1. **The mod.** In the Patchbay window, go to **Mods**, click **Add Mod…** and pick `eb-strip-console-1.0.5.zip`
   (don't unpack it). Tick **Devices: EB Strip Console**. Ticking it also ticks the frameworks it needs (Actions and
   Menus, Notifications, Nitro Devices), which come with Patchbay.
2. **The devices.** Unpack `EB-BlackStrip-1.0.5.zip` somewhere permanent, for example your Documents folder. In
   Patchbay, open **Device Folders** under Tools and add its `Devices` folder.
3. **The presets.** Copy the folders inside `Presets` into your Bitwig library's presets folder
   (`~/Documents/Bitwig Studio/Library/Presets/` by default; Bitwig's Settings > Locations shows yours).
4. Press **Load** in Patchbay. In Bitwig, find **EB BlackStrip** in the device browser and drop it on a track.

To update by hand, add the newer mod ZIP the same way (Patchbay keeps your tick), replace the devices folder's
contents, and restart Bitwig.

## Using it

- Change a slot's unit with its dropdown. The strip remembers each slot's last settings per unit type,
  also in the saved project, so switching Compressor → Limiter → Compressor brings your compressor settings back.
- A device of your own (a plug-in, a Bitwig device) in a slot stays there: the dropdown only swaps the strip's own units.
  With a unit and your device in one slot, the new unit takes the old one's place. A second EB unit in a slot is still
  removed: a slot holds one.
- Turn the slot's three knobs, or open the unit itself (click the slot in the device chain, or use the expanded view)
  for all its controls.
- Click **L** (Learn) after a change so louder doesn't sound better, then set **Out** for the level you want.
- Put a **Visualizer** in the last slot to watch the strip's output, or on its own on a bus.
- Right-click a track: **EB Strip: Open Expanded View** opens the selected track's strip in the expanded view.

## Limits

- **Bitwig versions, tested on macOS.** The mod is written against 6.1.10 on macOS and shipped with Windows 6.1.4
  names (`retarget-mod.py`), so Patchbay translates it for any Bitwig it has a map for, on macOS or Windows. The
  devices can't be translated: they are compiled for one Bitwig version. The 1.0 devices are compiled for 6.1.10, the
  0.9.2 devices for 6.1.7, and both pass Polarity's offline device checks (bitwig-devices-blueprint), including the
  rules for Windows; neither is tested on Windows yet.
- **Strip knobs and automation.** Each unit is the master of its own settings; the strip's knobs follow the units
  (turn either one). Automating a strip knob moves its unit in real time through a modulation mapping the mod sets
  up, while the unit's own value stays as it is; the unit's knob shows this as a modulation ring. Bitwig lists the
  strip's hidden "Slot n Knob k Anchor" parameters too; they can't be automated and are managed by the mod.
- **Without the mod**, the strip still processes audio and its units still work, but the slot dropdowns, macro
  knobs, swap arrows, A/B, the 2x switch for the slots, the expanded view and the F1 text don't.
- **Undoing a slot swap takes a few steps:** the units and the strip's knobs are separate undo steps. Clicking the swap arrow
  again also puts the slots back.
- **A/B and slot memory are saved inside the strip**, so they go with projects, presets and copies of the strip. This needs the
  strip device that came with mod 1.0.5; with an older one they last until Bitwig quits. Flipping A/B or changing units with
  the mod off doesn't update them.
- **Saved projects keep their own copy of each device's display.** The mod (1.0.3 or later) replaces it when the project
  opens. Without the mod, a project saved before an update shows the old display until you delete the device and add it again
  from the browser (note your settings first).
- **Delay.** The Limiter (320 samples), Gate and Transient (96 samples), Saturation and Clipper (8 samples) and the
  strip's 2x delay the signal; Bitwig compensates it, as for any plug-in with latency.

## Build from source

The source is in [patchbay-mods](https://github.com/redtile21/patchbay-mods). `channel-strip/` holds the devices,
built with [bitwig-devices-blueprint](https://github.com/polarity/bitwig-devices-blueprint) (Nitro DSP, SkSL display
shaders, Python document builders), the presets and the F1 help text; `eb-strip-console/` holds the mod, built with
Patchbay's mod kit (`build.sh`, JDK 25). `eb-strip-console/release.sh` makes both ZIPs.

License: GPL-3.0, like the rest of the repository.
