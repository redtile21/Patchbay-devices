# EB BlackStrip Lite: design

Status: **approved** 2026-12-21, with two changes from the user: suitable Q values, and a -0.1 dBFS ceiling.
Built, listened to and approved by the user in Bitwig (2026-12-22); 0.1.0 is prepared for release. The README describes the
device as it ships; this file keeps the reasons and the measurements, in the order they came.

## What it is

A light channel strip in one device: BlackStrip's sound and look with a fixed chain, meant to be usable on every
track. EB BlackStrip stays the choice for the tracks that need swappable units, metering or the expanded view.

- One Nitro core, no nested devices, no companion mod, no expanded view.
- A new strip is neutral: every section flat or off.
- Target: Bitwig 6.1.10. Name `EB BlackStrip Lite`, creator Elodea Blackstar, new UUID.

## Signal chain (user's choice, 2026-12-21)

    Gain, Bass Mono > HP, LP > EQ (4 bands) > Comp / Limit > [2x: Character > Clipper] > Output

Character and Clipper sit together so they share one oversampling stage.

## Controls: 22 knobs, 4 lamps, 1 chooser

| Section | Control | Identifier | Range (default) |
|---|---|---|---|
| Gain | Gain | GAIN | -24..+24 dB (0) |
| | Mono below | MONO_HZ | off, 20..500 Hz (off) |
| Filters | HP, 12 dB/oct | HP_HZ | off, 10 Hz..20 kHz (off) |
| | LP, 12 dB/oct | LP_HZ | 20 Hz..20 kHz, off (off) |
| EQ | Low shelf | LOW_GAIN, LOW_HZ | ±15 dB (0), 30..450 Hz (100) |
| | Low mid bell | LM_GAIN, LM_HZ | ±15 dB (0), 100 Hz..2 kHz (500) |
| | High mid bell | HM_GAIN, HM_HZ | ±15 dB (0), 600 Hz..8 kHz (2.5 k) |
| | High shelf | HIGH_GAIN, HIGH_HZ | ±15 dB (0), 1.5..16 kHz (8 k) |
| Dynamics | Threshold | THRESHOLD | -60..0 dB (0) |
| | Ratio | RATIO | 1..20 (4) |
| | Attack | ATTACK | 0.1..100 ms (10) |
| | Release | RELEASE | 10..2000 ms (100) |
| | Makeup | MAKEUP | 0..24 dB (0) |
| | Limit (lamp) | LIMIT | off |
| Character | Type (stepped) | CHARACTER | Off, Tube, Tape (Off) |
| | Amount | AMOUNT | 0..100 % (50) |
| Clipper | Drive | DRIVE | 0..24 dB (0) |
| | Hardness | HARDNESS | 0..100 % (70) |
| | Clip on (lamp) | CLIP_ON | off |
| | Delta (lamp) | DELTA | off |
| Output | Output | OUTPUT | -24..+24 dB (0) |
| | Target | LUFS_TARGET | -6, -8, -10, -14, -16 LUFS (-14) |
| | LUFS (lamp) | LUFS_ON | on |

Decisions made here, open to change:

- **EQ Q**: see below. No Q knobs.
- **Ceiling: -0.1 dBFS, fixed** (user, 2026-12-21: clip to zero is the standard for electronic music). It holds whenever
  Comp, Limit or Clip is on, before Output. **Drive pushes into it**, so the track gets louder until it clips.
- **Hardness** is EB Clipper's Softness turned round: 70 % here is 30 % there, its default.
- **Limit** uses an infinite ratio, no knee and an instant attack, so sample peaks stop at Threshold; Makeup then raises
  the result towards the ceiling. Ratio and Attack do nothing in Limit. There is no lookahead, so it is rougher on hard
  transients than EB Limiter, and inter-sample (true) peaks can still pass.

That was 27 inputs on the core with the audio at first, 28 with the loudness controls (limit 30) and 2 audio outputs (limit 3).

### Q values (worked out 2026-12-21)

| Boost or cut | 2 dB | 4 dB | 6 dB | 10 dB | 15 dB |
|---|---|---|---|---|---|
| Bell Q (0.5 + 0.06 per dB) | 0.62 | 0.74 | 0.86 | 1.10 | 1.40 |
| Width | 2.1 oct | 1.8 oct | 1.6 oct | 1.3 oct | 1.0 oct |

- **Bells narrow as the gain grows**: broad for tone, tighter for deep cuts. A fixed 1.0 is 1.4 octaves at every
  setting: narrow for tone, wide for a deep cut. EB EQ's Console mode uses the same idea but reaches 0.65 octave at
  15 dB, too narrow without a Q knob.
- **Shelves 0.71**: the steepest shelf without a bump or dip (0.9 already overshoots by 0.5 dB at 15 dB).
- **HP and LP 0.71** (Butterworth): flat up to the corner.

### Holding the ceiling (model, 2026-12-21)

- Clipping at -0.1 inside the 2x stage is not enough: the filter after it lets peaks back up by 2 to 4 dB at 3 to 6 dB
  of Drive on a test drum loop (over the ceiling for 0.03 to 0.4 % of samples).
- A plain clip at the base rate after it holds the ceiling, but clips every cycle of a held note again: a 587 Hz saw at
  6 dB of Drive aliased at -37 dB, hardly better than no oversampling (-31). That was the first version.
- **What is used now** (2026-12-22), two parts:
  1. **A linear-phase filter down from 2x** (19 taps, `down_fir` in gen.py). The IIR half-band shifted the harmonics'
     phase, which stacks the peaks: a clipped saw passed the ceiling by 2.6 dB; now by about 1. Flat to 16 kHz, -0.7 dB at
     18 kHz (48 kHz). Projects at 44.1 kHz get their own set of taps (since 2026-12-23): -0.8 dB at 18 kHz, where 48 kHz's
     taps gave -1.8. It also replaces the correction EQ, and the latency stays 6 samples.
  2. **A slow trim gain**, linked left and right: each over moves it 10 % of the way to where the peak would just fit;
     it recovers in 0.6 s and never goes below -6 dB. It learns the repeated overshoot of a held note, so the final clip
     only catches rare peaks.
- The cost: a held saw driven hard comes out 0.6 to 1.6 dB quieter than from a plain clip; the test music 0.1 to 0.6 dB.
- Comp on its own, with Makeup far past the ceiling and Clip off, is less clean (no 2x stage): turn Clip on for that.
- Also tried: a lookahead gain guard of 4 to 16 samples (no better, more delay), and the trim with the old filter (clean,
  but a held saw came out 2 dB quieter).
- EB Clipper made the opposite choice (clean sound, no exact ceiling).

## Where each part comes from

Sources are in `patchbay-mods/channel-strip/devices/` unless another place is named.

| Part | Reused from | What is left out |
|---|---|---|
| Gain, Bass Mono | `eb-gain/eb_gain.nitro.tmpl` | pan, width, polarity, DC filter, peak numbers |
| Filters, EQ | `eb-eq/gen.py` (SVF sections, ln(Hz) knobs) | Q, slopes, shapes, modes, Air, spectrum: 10 sections become 6 |
| Compressor | `eb-compressor/gen.py`, VCA mode, peak detector, 6 dB knee, linked stereo | other modes, RMS, sidechain HP, mix, history |
| Tube, Tape | `eb-strip/character.nitro.tmpl` (`VOICE` 2 and 3) | Analog, the input stage |
| Clipper | `eb-clipper/ref.py` (ADAA1 curve and its EQ) | tilt, ceiling, 4x, the second engine |
| Oversampling | `common/halfband.py`, `COEFS` (8 coefficients) up; a 19-tap linear-phase filter down (`gen.py` `down_fir`) | the 16-coefficient first stage |
| Panel, meters | `common/retro.py`, `edgewise()` in `eb-unit/retro.sksl` | curves, spectra |
| Project, build, F1 help | `EB Enhance/` in this repository (help through the Framework Device Help mod) | |

Bitwig's own clipper (`distortion/clipper`) oversamples 8x through a 24-step FIR. Ours is 2x with ADAA, as EB Clipper.

## How it stays light

1. **Sections sleep.** A flat EQ band, an open filter, Comp off, and Character and Clipper both off skip their work.
   Changes crossfade over a few ms, as BlackStrip's Character does now.
2. **EQ coefficients are worked out only while a knob moves.** EB EQ glides five values and does a division per
   section on every sample.
3. **One oversampling stage** for two sections, with half the filter length.
4. **Delta inside that stage**: input minus output before the downsampling, instead of EB Clipper's second path.
5. **Meters only**, updated every 32 samples: input, output and gain reduction.

### Model of the shared stage (Python, 48 kHz, 2026-12-21)

Aliasing below 18 kHz relative to the tone, for a sine into the stage (clip level -1 dBFS, Softness 30, Amount 50):

| Tone | Clipper only | Tube + Clipper | Tape + Clipper | No oversampling, Tube + Clipper |
|---|---|---|---|---|
| 3 kHz, +12 dBFS | -63 dB | -55 dB | -61 dB | -26 dB |
| 5 kHz, +12 dBFS | -61 dB | -37 dB | -41 dB | -18 dB |
| 7 kHz, +6 dBFS | -68 dB | -48 dB | -53 dB | -19 dB |
| 5 kHz, +24 dBFS | -43 dB | -22 dB | -22 dB | -13 dB |

- 8 and 16 filter coefficients gave the same figures to 0.1 dB, so the shorter filter is used. These are single
  tones; EB TableShaper found the short filter worse on a very bright synth saw, so `test_dsp.py` must cover that.
- These levels are far above normal track levels. Tube and Tape are the weak point, because their curve has no ADAA.
  If it is audible, give that curve ADAA before considering 4x.
- **Latency:** 6.3 samples at low frequencies, reported as a fixed 6. While the stage sleeps, a plain 6-sample delay
  keeps it constant.

## Panel

Hardware look, about 166 grid units wide (EB BlackStrip is 166, EB EQ 192), three rows of knobs, left to right:

| Zone | Row 1 | Row 2 | Row 3 |
|---|---|---|---|
| Input needle | | | |
| Gain | Gain | Mono | |
| EQ (4 columns) | Low, Lo Mid, Hi Mid, High gain | their Freq | HP under Low, LP under High |
| Reduction needle | | | |
| Dynamics (2 columns) | Threshold, Attack | Ratio, Release | Makeup, lamps COMP and LIMIT |
| Colour (2 columns) | Character, Drive | Amount, Hardness | Output, lamps CLIP and DELTA |
| Output needle | | | |

## Risks

1. **Sleeping sections may not save CPU.** Nitro's compiler could still do the work and discard it. This is untested,
   so milestone 1 measures it.
2. **It may not be light enough.** No CPU figures exist yet for this, EB BlackStrip or Cimm's Analogue Console.
3. **The sleep delay against the filters.** The filters delay high frequencies more than 6 samples, so a switch could
   be faintly audible during its crossfade. Check by ear and in the model.
4. **26 controls on one panel** may look crowded. Judge it from a rendered picture before building the panel.

5. **The trim gain's sound.** On notes whose period is nearly a whole number of samples it breathes slowly (at worst
   about 0.2 dB). Listen for it, and for ducking after loud parts, in milestone 2.

## Milestone 1 results (offline, 2026-12-21)

`test_dsp.py` (the generated Nitro run as C): TESTS_OK. Build: BUILD_OK. Preflight: PASS; it can't check Nitro semantics
on macOS (NITRO026), so Bitwig's log is the first real check.

- Neutral: bit-exact apart from the 6-sample delay. Latency 6.0 to 6.1 samples at 44.1 to 192 kHz.
- Ceiling: never above -0.1 dBFS at 44.1, 48 and 96 kHz, in six settings with Comp, Limit, Clip, Drive and Makeup.
- Limit: sample peaks stop at Threshold. No clicks in 18 control and switch jumps on a 110 Hz sine.
- C build on this Mac, per sample at 48 kHz: neutral 20 ns, EQ + filters + mono 50, with comp 63, everything on 122
  (0.57 % of one core). Bitwig's own compiler will differ; these only show what costs what.
- **Aliasing: fixed 2026-12-22**, see "Holding the ceiling".

| 48 kHz, drive 6 / 12 dB | Aliasing now | Level against a plain clip |
|---|---|---|
| Saw 41 Hz | -55 / -51 dB | -1.0 / -1.2 dB |
| Saw 149 Hz | -57 / -53 dB | -1.1 / -1.4 dB |
| Saw 587 Hz | -62 / -57 dB | -1.3 / -1.5 dB |
| Saw 1175 Hz | -61 / -56 dB | -1.3 / -1.5 dB |
| Test music | | -0.2 / -0.6 dB |

  A 7 kHz sine at 6 dB of Drive: -70 dB (it was -20).

## Live CPU test (user, 2026-12-22)

Bitwig's DSP graph, 48 kHz, 512-sample blocks (10.667 ms deadline); 30 tracks were asked for. The figures include the
project itself: no reading without devices was taken.

| | Average | Maximum | Average, share of the deadline |
|---|---|---|---|
| Lite, untouched | 0.412 ms | 0.642 ms | 3.9 % |
| Lite, everything on | 0.680 ms | 0.968 ms | 6.4 % |
| EB BlackStrip, as it loads | 1.173 ms | 1.717 ms | 11.0 % |
| Cimm's chain (stock devices) | 2.657 ms | 3.208 ms | 24.9 % |

- Against Cimm's (at most 1.5 times): **met**, 0.26 times.
- Against BlackStrip (at most a third): **missed**, 0.58 times. Taking off the project's own load can't rescue it: that is
  at most 0.412 ms, which would still leave 0.35.

## Sound and metering upgrade (2026-12-22)

The user, after the CPU test: keep both devices, and "given the low DSP, let's ensure that Lite has excellent sound quality
and metering". Measured on the generated code at 48 kHz, before and after:

| Part | Before | Now | How |
|---|---|---|---|
| 8 kHz bell, +6 dB, against the analogue curve | up to 1.3 dB off | 0.3 | poles by impulse invariance, numerator matched at 0 Hz, Nyquist and one more point; a cut is the boost inverted |
| LP 12 kHz at 20 kHz | 13.5 dB too low | 0.9 | the same |
| High shelf 8 kHz, +6 dB | 0.4 dB off | 0.04 | the same (worst case +15 dB at 16 kHz: 2.1 dB) |
| 50 Hz through the compressor, 4:1, 10 / 100 ms | -40 dB harmonics | -151 | the detector holds each peak for 10.5 to 14 ms |
| 50 Hz through Limit, 20 ms release | -26 dB | -150 | the same |
| Attack 10 ms: time to 63 % | longer than its label | 10.6 ms | the same |
| Character 100 %, +12 dB, 587 Hz saw, aliasing | -36 tube, -38 tape | -55, -58 | first-order ADAA on tanh, Simpson's rule for small steps |
| Tube on quiet sound | 0.8 dB quieter | 0.0 | divided by the curve's slope at the bias |

- The high cut in Character moved (Tube 21 kHz, Tape 14 kHz) so its tone stays as it was with the ADAA's own dip.
- Because of the hold, Release starts 10 to 14 ms after a peak, and dense material is compressed a little more.
- **Meters:** needles as before, plus held input and output peaks (1.5 s, red above 0 dBFS), a GR ladder and a CLIP ladder
  (clipper plus ceiling), both 0 to 20 dB with held peak and number. Panel now 174 wide.
- Not included: true peak; EB BlackStrip has it. (Loudness was added later, see below.)
- The live CPU figures above are from before this. Offline (C build), everything on now takes about 134 to 140 ns a sample against 122: 10 to 15 % more. Neutral and
  EQ-only are about the same.

**Listening list** (milestone 2): see the hand-off message of 2026-12-22; each item names what to try.

1. Trim: a loud held saw into Clip, Drive 12, then a quiet part. Any ducking or wobble?
2. Limit on drums: Threshold -9, Release 50 and 200. Punch, pumping.
3. Comp on bass: Attack 10, Release 50. Clean and even? Does the hold make release feel late?
4. Drive and Hardness on a drum bus: 3, 6, 12 dB at Hardness 30, 70, 100.
5. Bells: broad enough at 2 to 3 dB, tight enough at -10?
6. Tube and Tape at 50 and 100 %. Level and tone against off.

## Panel layout (user, 2026-12-22)

Every section is titled. Left to right: input meter, Input, EQ, Compressor, GR and CLIP meters, Clipper, Character, Output,
output meter; 192 wide. **Only the panel is in this order**: the sound still goes through Character before the clipper.
This replaces the earlier panel descriptions in this document.

**No Comp switch** (user, 2026-12-22): the compressor is always on; LIMIT turns it into the limiter. So that a new strip stays
neutral, Threshold now starts at 0 dB. At 0, with no Makeup and Limit off, the section rests: it is skipped, and so is its part
of the -0.1 dB ceiling. `COMP_ON` is gone; the device has not been released, so no saved projects depend on it.

**Loudness** (user, 2026-12-22: "LUFS target and LUFS value like the original Black Strip"). Under Output's knob: short-term
LUFS (3 s) and INT (gated, BS.1770), measured after Output; TARGET -6, -8, -10, -14 (default) or -16. INT is green within
1 LU of it and orange above, as in EB BlackStrip, whose filters and gating it uses. The LUFS lamp (`LUFS_ON`, on by
default) switches the meter; off and on restarts INT, in place of BlackStrip's reset button. Cost: about 2 ns a sample (C
build). It passes EBU Tech 3341 cases 3, 4 and 5 (first three seconds and true peak not covered). Panel now 195 wide.
NITRO007 (state arrays) is back as an advisory; `runtime_magic` resets the arrays, as in EB TableShaper.

**Second live reading** (user, 2026-12-22, build with LUFS): over 90 instances, 48 kHz, 512 samples: 0.812 ms average, 1.426 ms
maximum (8 % and 13 % of the deadline). The strips' settings weren't noted, so it doesn't compare directly with the 30-track test.

## Presets (2026-12-22)

The user's list. `presets/make_presets.py` sets them from the Init the user saved and stops if Init doesn't match the build.
`presets/test_presets.py` plays the built files through the generated code on synthetic material peaking at -6 dBFS: all are
within 0.5 LU of the strip bypassed, reduce 2.3 to 8 dB at most, and hold the ceiling with 8 dB more input. Output stays at 0
so the ceiling stays at -0.1 dBFS. They were set by these figures, not by ear.

## Milestones

Each ends with one live test.

1. **CPU test, before any panel work.** The full DSP, with `test_dsp.py` running the generated Nitro itself as C (as EB
   Enhance), then a device with a draft panel. Same project, same audio, 30 copies each of: Lite all off, Lite all on, EB BlackStrip default,
   Cimm's console. Read Bitwig's DSP meter.
   **Go on only if** Lite all on takes at most a third of BlackStrip and at most 1.5 times Cimm's.
2. **Sound.** Null test with everything neutral, latency check, no clicks when switching, tuning of Limit and Drive.
3. **Panel**, in the hardware look, from an approved rendering.
4. **Finish.** F1 help, presets (Default, Vocal, Drums, Bass, Leads, Pads, Guitar, Bus), README, release when asked.

Not in 0.1.0: a mixer mod. Its fixed controls would make one simpler later, and the identifiers above would then
become a contract (`patchbay-mods/docs/contracts.md`).
