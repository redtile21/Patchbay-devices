# EB Sphere: design

Status 2026-12-23: **approved.** Milestone 1 done: **the user picked B, the classic ears** (2026-12-23). Milestone 2 done: the drag pad works. Milestone 3 built, waiting for its live test. Target: Bitwig 6.1.10, macOS arm64.

## What it does

Puts a sound somewhere in a room around you. Three knobs place it (left/right, front/back, down/up); Near/Far sets
how big the room is, from arm's length to a hall. A 3D view shows you, the room and the sound, and you can drag the
sound around.

Decided with the user (2026-12-23): room position + depth (Near/Far scales the room); headphones and speakers, with a
switch; the EB hardware faceplate; the name EB Sphere.

## Controls

| Control | Range, default | What you hear |
|---|---|---|
| **Left / Right** | -100..+100, 0 | Side to side: time and level between the ears |
| **Front / Back** | -100 (back)..+100 (front), +50 | In front or behind: ear tone and wall reflections |
| **Down / Up** | -100..+100, 0 | Height: the ear's notches move, floor and ceiling reflections shift |
| **Near / Far** | 0..100 %, 35 % | Half the room's width, 0.4 to 20 m (logarithmic; 35 % is 1.6 m). Level, treble, close-up bass and room all follow |
| Room | 0..100 %, 30 % | Amount of reflections and tail |
| Width | 0..100 %, 30 % | Size of the source: 0 is a point (mono), 100 spreads the input's L and R apart |
| Fade | 0..100 %, 50 % | How much level drops with distance. 100 % is real physics (6 dB per doubling) |
| Output | -24..+12 dB, 0 | |
| **Phones / Speakers** | switch, Phones | See "Two modes" |

- Front/Back starts at +50, not 0: at 0/0/0 the sound is inside your head, where Near/Far would do almost nothing.
- Position knobs are percentages of the room, so automation keeps its shape when Near/Far changes.
- Motion comes from Bitwig's modulators on the four knobs. No built-in LFO in 0.1.0.

## Panel

Hardware faceplate, about 45 grid units high (Bitwig's device height), about 170 wide. Left to right:

1. **3D room** (about 60 x 41, glass): the room in perspective, seen from above and behind; your head in the
   middle; the sound as a glowing sphere that grows when near; a drop line to the floor and a shadow, because height
   can't be read in perspective without them; a fading trail; faint dots for the wall reflections. Two spheres when
   Width is up. Readout: distance, angle, height ("2.1 m  40 L  15 up").
2. **Top-view pad** (41 x 41): drag left/right and front/back.
3. **Height strip** (8 x 41): drag down/up.
4. The four position knobs, large, in a 2 x 2 block.
5. Room, Width, Fade, Output; the Phones/Speakers lamp switch.

The drag handle marks where the knobs are set. The glowing sphere marks where the sound is now, modulation included.

## How it works

```
in (L, R) -> Width -> two point sources, each:
     position -> distance, angle to each ear
     distance: level (Fade) + air absorption
     per ear: delay (ITD) + head shadow + near-field shelf + ear-shape filter (up/down, front/back)
mid of the input -> 6 wall reflections (mirror images of the source), each with delay, level, simple panning
                 -> small late reverb whose size and decay follow the room
direct + Room x (reflections + reverb) -> Output -> out
```

| Part | Approach | Source |
|---|---|---|
| Head: ITD and shadow | Delay plus one-pole/one-zero filter per ear, 8.75 cm head | Brown & Duda 1998, eq. 2-5 |
| Close-up bass and ear difference | Gain plus first-order shelf per ear by distance and angle | Spagnol et al. 2012 structure, **our own table** (below) |
| Up/down | Moving notches from short ear echoes | Brown & Duda 1998, eq. 8 and table I |
| Front/back | Their model covers only the front half. Behind: less treble, plus Blauert's bands (4 kHz front, 1 kHz back, 8 kHz above) | Fitted against the SADIE II measurements (Apache 2.0, credit required) |
| Distance | Level, air loss, and direct-to-room ratio, which needs no known loudness | Zahorik; review in PMC4744263 |
| Reflections | First-order image sources: 6 delays computed from the same room the display draws. Brown & Duda found a single echo at 15 ms, -15 dB already "greatly" improved externalization | bo Reverb `er_g/er_t` taps for the Nitro shape |
| Late reverb | 8-line feedback delay network | bo Reverb (`bo_verb.nitro`). Check its licence before copying any code |
| Fractional delay | 4-point Hermite read with an end-of-buffer guard | `lineRead` in `bo_verb.nitro:174`; polarity `orbit_v1.nitro:150` |
| Tables | Flat arrays filled in `init` (Nitro has no array literals) | animatek `CLAUDE.md:92` |
| Fixed delay | About 2 samples for the interpolator, reported with a latency marker | EB Limiter 1.0 |
| Moving sources | All coefficients glide; delays limited in speed so jumps don't click | EB Enhance glide; TableShaper on automation steps |

### Two modes

- **Phones:** everything above.
- **Speakers:** no time difference between channels, so mono stays clean: level panning, a gentle far-side shelf, tone
  hints for height and front/back, and the same room. Up/down and behind are suggestions here, and the guide says so.

Checked offline (NumPy, spherical head): panned to the side in Phones mode, the mono sum has dips of **-12 dB at 30
degrees and -15 dB at 90 degrees**, the first at 0.6 to 1.4 kHz. That is inherent in time-difference panning, and the
reason for the switch. Target for Speakers: direct sound within 1 dB of flat in mono.

### What the offline check found

- Spagnol's gain table matches the exact sphere solution within 0.1 dB, except 90 degrees: q11 reads -0.13 in the PDF
  text, and +0.13 cuts the error from 0.76 to 0.008 dB. Its shelf table has a pole near 17 cm at 120 degrees (a jump
  of about 2 dB). So we compute our own table from the exact solution instead of copying theirs.
- Brown & Duda's one-pole head shadow is up to 5 dB too dark at 90 degrees and 10 dB at 180 (8 kHz). Refit it to the
  same exact solution.
- Close-up gain at the near ear is +7 dB at 20 cm and +10 dB at 15 cm. **The closest distance is held at 20 cm**;
  inside that, the ear filters fade out so passing through the head is smooth.

## What to expect

- Left/right and near/far will be convincing. Up/down and front/back depend on the listener's own ears, on
  headphones, and on energy above about 4 kHz: a bass won't go up. Movement and Room help.
- Generic ears cause front/back mix-ups for some people. No static filter fixes that for everyone.

## Displays: how

- **Dragging:** a native display (1804) with one draggable point (1806), `component_x#6512` = Left/Right and
  `component_y#6513` = Front/Back; the height strip is the same with only Y. Pattern: polarity's Spurlauf
  (`devices/spurlauf/build.py:330`), which uses one axis. The blueprint's `is_display_handle` accepts two. Needs
  layout class 1803 and `is_interactive#6499`.
- **The 3D scene:** one SkSL drawing fed by a small display Nitro unit (position, distance, width, mode in 24-bit
  lanes). The unit gets the modulated values, so the sphere should follow modulation.
- **Trail:** EB Visualizer's `trail.nitro` / `trail*.sksl` (chained units, age fade).
- **Not asleep:** `prevent_parent_from_sleeping#11002` on the scene, or it freezes while nothing plays. The DSP then
  runs in silence: measure the CPU.
- One drawing's code starts with `// EB ` (EB Strip Console's restore needs it).

Gotchas that apply: at most three audio outputs per Nitro unit; no runtime `tan`/`tanh`/`acos` (use `atan`, `sin/cos`);
audio inports before value inports; guard state arrays with the canary; check every glyph of the stroke font; parameter
identifiers can never change type once released.

## Risks

| Risk | Handling |
|---|---|
| **Two-axis drag: nobody has shipped it**, and even Spurlauf's one-axis drag is marked unverified in Bitwig | Probe first. Fallback: two draggable lines crossing (1807, as Stutter), or knobs only |
| Drag point over or under our drawing (visibility, clicks) | Same probe |
| Up/down and front/back not convincing | Listening test from Python before any Nitro (milestone 1) |
| CPU: 2 sources x 2 ears, 6 reflections, reverb | Measure at milestone 3; coefficients at control rate |
| Clicks or pitch wobble on fast moves | Test sweeps in `ref.py`; glides |

## Milestones

1. **Listen before building.** `ref.py` renders WAVs (drums, voice, synth; circles, up/down sweeps, near/far) with two
   ear models: Brown & Duda, and one fitted to SADIE II. You pick by ear. No Bitwig needed.
   **Rendered 2026-12-23.** `source/fit_ears.py` (tables, `ears.json`), `ref.py` (the DSP), `test_dsp.py` (all pass),
   `render.py` (16 files and a player page in `build/listening`, not committed). Findings:
   - Measured ears: 11 bells per ear follow the KU100 within 0.8 dB rms on average (worst direction 1.7), so no FIR
     tables are needed and it works at any sample rate. Total time difference within about 15 us of the dummy head.
   - The exact sphere focuses sound at the point opposite the source, which left only 8 dB between the ears: the
     shadow is held at its 150 degree value beyond that (12 dB now; the dummy head has 24 dB, 3-6 kHz, at 90 degrees).
   - The classic ears' echoes add a fixed lift of 2-4 dB at 2-8 kHz in every direction. Removed with a fixed EQ, or
     the comparison would be about brightness.
   - The measured ears change little between front and low front (2.5 dB rms): expect "down" to be the weak direction.
   - Not in these files: Width, Speakers mode.
   - **Result: B (classic: Brown & Duda echoes, sphere shadow, darker behind) sounds better to the user.** The device
     uses `ref.py`'s "classic" path. The measured bells and radius in `ears.json` are not needed, so no SADIE II data
     ships and no credit is required; the sphere tables are our own.
2. **Drag probe.** A tiny device: one pad, one point, two knobs. Try: drag it, watch both knobs, undo, automate and
   modulate; send a screenshot.
   **Result 2026-12-23: pad 1 works in Bitwig 6.1.10** (native display over the drawing, one 1806 point with both
   axes bound; `probe/`). The device uses it. The user didn't report on the probe's other rows (undo, modulation glow,
   pads 2 and 3), so check those again in milestone 3.
3. **Sound in Bitwig.** Direct sound only, four knobs, both modes, plain panel. Try: a mono loop circling your head.
   **Built 2026-12-23** (`source/sphere.nitro`, from `gen.py`). Input is summed to mono until Width arrives; Fade is
   fixed at 50 %. Decided on the way:
   - Tone EQ, behind and air run once before the ears instead of per ear: the same sound (-237 dB), about half the work.
   - Elevation cues fade out straight to the side, where "elevation" has no meaning and the echoes would jump.
   - **Speakers: Left/Right is the pan itself.** By angle, a source level with the head is hard right at Left/Right 30.
     Mono sum within +-1 dB.
   - `test_nitro.py` runs the Nitro as C: within -106 dB of `ref.py` at 44.1-192 kHz, -94 dB while moving; no clicks;
     83 ns a sample (0.4 % of a core at 48 kHz).
   **First live test, 2026-12-24: no sound.** Bitwig's log: `Undeclared identifier: "atan"`, so the Nitro never compiled.
   EB WaveFilter hit the same thing; the shared notes still listed `atan` as safe. Now `arctan()` in plain arithmetic, and
   `test_nitro.py` fails on any function that isn't proven in Bitwig, and on reused local names.
   **Second live test, 2026-12-24: works.** Panning and distance good; up/down "isn't necessarily accurate". Causes:
   the classic echoes cut 8 kHz going up (-4 dB at 60 degrees), where a measured head lifts it 7-8 dB; and Down/Up 100 only
   reaches 45 degrees at Back/Front 50 (27 at 100). Compared by ear
   (`source/render_height.py`): **the stronger cue, Z, picked and built in** (`ref.height`, three bells by elevation at 1.6x
   the measured size, Phones only). Down/Up now reaches 1.2x the half-width instead of 0.6x (63 and 45 degrees): give the
   milestone 4 room its own ceiling, or it follows `ref.BOX`. Pending: its live test.
   The bells' shape follows SADIE II measurements (Apache 2.0): credit it in the README.
   **Third live test, 2026-12-24: height works.**
4. **Room.** Reflections, late reverb, Fade, Width.
   **Built 2026-12-24**, waiting for its live test. Decided on the way:
   - **Width moves only the left-right difference.** The mono part stays one point: two points 27 degrees apart comb a mono
     sound (first notch about 4 kHz) and spoil the height cue. Width 100 is 45 degrees either side.
   - **The room's delays are whole samples and crossfade** to new positions every 21 ms: moves never bend pitch.
   - **Far is wetter:** reflections and tail gain half-width^0.3. By geometry alone Near/Far keeps one dry/wet ratio.
     Direct over room at Room 30: 14 dB near, 11 dB at the default, 3 dB far. 60 dB decay 0.35 / 0.54 / 1.8 s.
   - Tail lines stop growing at 1.8x (longer is too sparse) with three allpasses in front.
   - The room takes the mono part only. The device doesn't sleep (the drawing keeps it awake), so far echoes aren't cut.
   - CPU about 230 ns a sample, 1.1 % of a core at 48 kHz (C). Room at 0 costs the same.
   **Live test, 2026-12-24: "more like a short delay than a reverb"** (Room and Width 100). Measured: the six echoes held
   10-13 dB more energy than the tail, and came as late as 175 ms. Now (this replaces the tail numbers above):
   - Echo delays saturate (`FUSE`, 45 ms): the last one comes 37 ms after the direct sound, so they fuse with it.
   - The tail is normalised for its length and leads the echoes by 6 dB at Room 100, 1 dB at Room 30 (`room_gains`).
   - 60 dB decay at Room 100: 0.5 s near, 1.1 s at the default, 4.4 s far; Room lengthens it. The highs decay in 45 % of it.
   - The left-right difference feeds the tail too, scaled by Width.
   **Bounces, 2026-12-24** (Room and Width up, moving): a reverb now, no clicks. Three things changed after measuring them:
   - **The tail leans to the sound's side** (`LEAN` 0.8). A bright sound at your side with Room 100 kept 3.6 of its 13.7 dB
     between the ears; now 8.9.
   - **Room keeps the loudness** (`steady`): it was +6 to +11 dB from 0 to 100. Now within 2 dB for pink noise; very bright
     sounds get a little quieter, as the tail is darker than they are.
   - **Width: left stays left all around**, and next to an ear both points move inwards (`spread`). Turned around the head
     they cancelled at the side and overhead. Inside the head Width is plain left and right.
   **Live test, 2026-12-24, passed by measurement:** a dry drum loop and the same circle at Room 30/60/90. Bitwig's output
   follows the model within about 1 dB (best at Near/Far 70, full circle); the ears differ by about 7 dB either way at all
   three; loudness changes 0.4 dB from Room 30 to 90. The user's verdict by ear is still open.
   - **Room was too strong low down:** at 30 only 37 of the loop's 97 hits still stood out. The tail's gain is now 2 x
     Room^2.2 (was 2 x Room), the reflections' Room^0.9. In the model at Near/Far 70, clear hits at Room 10/30/45/60/80/100:
     95/88/66/41/16/2 (was 86/50/24/17/6/2). Room 100 is unchanged.
5. **The panel.** 3D scene, trail, pad, height strip, faceplate.
   Room confirmed live by the user on 2026-12-24 ("Room works now"). **Built 2026-12-24 (revision 7), not yet seen in Bitwig:**
   - `source/spec.py` (faceplate layout, 183 x 53), `view.nitro` (display feed: place, eight-point trail over 0.6 s, input level,
     whether the input is stereo), `panel.sksl` (one drawing in three windows, told apart by their shape).
   - The 3D room is ray cast: walls where ref.py's reflect (WALL x BOX), floor lines every 0.25, 1 or 5 m, the sound lights
     walls and head, a drop line and ring on the floor, a dot where each reflection bounces (left, right, front, floor).
     Width shows as two more balls, only while the input is stereo. Readout: metres, side angle, height angle.
   - The head shrinks as Near / Far grows (not to scale: it would vanish).
   - `render_panel.py` draws the whole panel offline; `test_view.py` checks view.nitro against the same numbers.
   - Trap: `sdseg` of a line with no length divides by zero and blacks the window out (a trail standing still).
6. **0.1.0.** Panel confirmed live by the user on 2026-12-24. Presets, F1 help and README made the same day (revision 8 adds the
   help IDs). Confirmed live by the user the same day:
   - Presets: Init, Whisper Close, Behind You, Overhead, Far Hall, Wide Room (`presets/presets.py`), within 0.6 dB of the input's
     loudness on average over a voice, drums and a pad (`test_presets.py`).
   - `make_presets.py` makes Init from the built device and EB Enhance's saved Init, and proves the method each run on EB
     BlackStrip Lite. So no template has to be saved from Bitwig after a change.
   - Release files placed 2026-12-24: `../Bitwig-6.1.10/`, `../releases/EB-Sphere-0.1.0.zip`, `../previews/eb-sphere.png`.
   - 2026-12-25: the user confirmed that a saved project reopens as expected, and supplied the panel screenshot. Not tested
     yet: Speakers mode on real speakers; Windows.

Later: Doppler; a head-size control; front/back "ear type" choices; a built-in orbit; several EB Spheres in one view
(needs a companion mod).

## Other work compared

- No spatial, binaural or 3D panner device exists in the Launcher catalog or the repositories in `docs/sources.json`.
- dearVR Pro: users praise its reflections and complain that older versions only took mono input. Hence Room as a main
  feature, and stereo input with Width from the start.
- Almudio 3D Panner and Psypan 2 sell motion shapes; Bitwig's modulators already cover that.
- Not looked at: how Bitwig's own XY FX and Dual Pan are wired. Their files are encrypted, and the local toolkit's
  key opens Bitwig's DSP modules only.

No other project reads this device's parameters. No contract needed.

## Sources

- Brown & Duda, "A Structural Model for Binaural Sound Synthesis", IEEE TSAP 6(5), 1998:
  https://escholarship.org/content/qt0cr9d23p/qt0cr9d23p_noSplash_c6f0ae8be6c4003ba4f479c6ef3d369b.pdf
- Brown & Duda, "An Efficient HRTF Model for 3-D Sound" (the single-echo room): https://escholarship.org/uc/item/0d117850
- Spagnol, Geronazzo, Avanzini, "Hearing distance", EUSIPCO 2012:
  https://new.eurasip.org/Proceedings/Eusipco/Eusipco2012/Conference/papers/1569583163.pdf
- Distance perception review: https://pmc.ncbi.nlm.nih.gov/articles/PMC4744263
- Externalization review (Best et al. 2020): https://pmc.ncbi.nlm.nih.gov/articles/PMC7488874
- Directional bands: https://acris.aalto.fi/ws/portalfiles/portal/91320765/Directional_Band_ICA2022.pdf
- SADIE II database and licence: https://york.ac.uk/sadie-project/database.html

To add to `patchbay-mods/docs/solved-problems.md` on the project's branch: the drag point (1806), fractional delays and
reflection taps in Nitro, tables filled in `init`.
