# EB Sphere

Places a sound in the space around you, by Elodea Blackstar: left or right, in front or behind, above or below, near or far,
with a 3D view of where it is. It is one native (Nitro) Audio FX device for Bitwig Studio, loaded with Patchbay's **Nitro
Devices** framework. It needs no companion mod.

![EB Sphere](images/panel.png)

Version 0.1.0, built for Bitwig Studio 6.1.10 and tested on macOS (not yet on Windows).

**Use headphones** for the full effect: height and front/back only work there. For music people will hear on speakers, turn on
**Speakers**.

## Installing

1. **The device:** install it from Patchbay Launcher, or unpack [EB-Sphere-0.1.0.zip](../releases/EB-Sphere-0.1.0.zip)
   somewhere permanent and add its `Devices` folder in Patchbay under **Tools > Device Folders**, with the framework **Nitro
   Devices** ticked. Restart Bitwig.
2. **The presets:** copy the ZIP's `Presets/EB Sphere` folder (the same `.bwpreset` files are in [presets](presets)) into your
   Bitwig library's `Presets` folder (**Settings > Locations** in Bitwig shows where the library is).
3. **F1 help (optional):** the texts are in `EB Sphere.help.properties`, shown by the **Devices: Framework Device Help** mod
   (by SenPi, `fchorney/sp-bitwig-mods`). The file must sit in the same folder as the device, as in the ZIP.

## Moving the sound

- **Drag** in the view from above to move it left, right, forward and back, and in the strip beside it for up and down. Or turn
  the four large knobs.
- **Make it move by itself:** put any Bitwig modulator on those knobs. For a circle around your head, use two LFOs (sine) at the
  same speed, one on Left/Right and one on Back/Front, a quarter turn apart.
- The handles show where the knobs are set. The glowing ball shows where the sound is now, modulation included.

## Controls

| Control | What it does |
| --- | --- |
| Left/Right, Back/Front, Down/Up | The place in the room, from -100 to 100. With all three at 0 the sound is inside your head. |
| Near/Far | The size of the room, and with it the distance. Half the room's width is 0.4 m at 0, 1.6 m at 35 and 20 m at 100. |
| Room | Wall reflections and reverb. A little helps the sound leave your head; a lot pushes it away. The reverb gets longer as Near/Far goes up. The loudness stays about the same. |
| Width | How far apart the left and right of a stereo sound are placed. At 0 it comes from one point; a mono sound always does. |
| Fade | How much quieter the sound gets with distance: not at all at 0, as in the open air at 100. |
| Output | -24 to +12 dB. |
| Speakers | Off: 3D for headphones. On: panning and tone that hold up on speakers and in mono. |

**The room view** shows the room from behind and above you, with your head in the middle. The ball glows with the level going
in and leaves a short trail. The dotted line leads to the spot on the floor below it, and small dots mark where the sound
bounces off the walls and the floor. Width adds two more balls while the sound is stereo. The numbers are the distance in
metres, the angle to the side (0 is straight ahead, 180 behind) and the angle up or down. Your head isn't drawn to scale.

## Presets

Starting points, each about as loud as the sound going in.

| Preset | Where the sound is |
| --- | --- |
| Init | In front of you, just under a metre away, in a small room. |
| Whisper Close | Right beside your right ear, about 15 cm away, almost dry. |
| Behind You | Just over a metre behind you. |
| Overhead | Above you and a little to the front. |
| Far Hall | Over ten metres ahead in a large hall. |
| Wide Room | In front of you, with left and right spread as far as they go. |

## Good to know

- **Height needs treble.** The ear hears "up" above about 4 kHz, so a dull pad or a sub bass won't rise. Voices, percussion and
  bright synths work best.
- **Front and back are easy to mix up** on headphones, because everyone's ears differ. Movement and a little Room help.
- **Very close sounds get louder** in the nearer ear. Turn Output down if they peak.
- **Mono:** check a mix in mono if you use this on headphone settings; the delay between the ears colours it there. Speakers mode
  avoids that.
- **Latency** is 2 samples and is reported to Bitwig.
- **It keeps running in silence** so the display can follow your modulators.

## Building

Needs a checkout of [bitwig-devices-blueprint](https://github.com/polarity/bitwig-devices-blueprint) at
`~/dev/bitwig-devices-blueprint` (or `$BLUEPRINT`) with its `.venv` and the Bitwig 6.1.10 compiler inputs, and the EB unit
framework from [patchbay-mods](https://github.com/redtile21/patchbay-mods) `channel-strip/devices`, which that repository's
`build-devices.sh` copies into it. Also `uv` and `clang`.

```sh
sh build.sh                        # tests the code offline, then writes build/EB Sphere.bwdevice and its help
python3 presets/make_presets.py    # the presets, from the built device and presets/presets.py
cd presets && uv run --no-project --with numpy --with numba python test_presets.py                # their loudness and peaks
cd source && uv run --no-project --with numpy --with numba python test_dsp.py                     # the sound model
cd source && uv run --no-project --with skia-python --with numpy --with pillow python render_panel.py out.png
```

`source/gen.py` writes `sphere.nitro` from `sphere.nitro.tmpl`: edit the template. How it works, and why, is in
[DESIGN.md](DESIGN.md).

## Credits

- The height cue follows measurements from the **SADIE II** database (University of York, Apache License 2.0), simplified and
  made stronger.
- The ear model follows Brown and Duda, *A structural model for binaural sound synthesis* (1998).
- The delay lines' interpolation follows bo Verb in [bo-bitwig](https://github.com/bo3k/bo-bitwig) (MIT).
- The drag areas follow Spurlauf in polarity's [bitwig-devices](https://github.com/polarity/bitwig-devices).

## License

GPL-3.0 (see [LICENSE](../LICENSE)).
