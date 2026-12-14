# EB WaveFilter Probe (prototype P2, never released)

One question: does Bitwig's own wavetable oscillator work inside a Patchbay (Nitro) device: loading a table,
following Position, and feeding Nitro? If it does, EB WaveFilter can use Bitwig's table browser and WigTable's tables
directly. See [../DESIGN.md](../DESIGN.md), section 2.

**What's in it:** `clock.nitro` sends the oscillator a frequency of sample rate / 256 (512 above 50 kHz) and the table
index from Position. The oscillator is Bitwig's `wavetable_oscillator_atom` (class 3867), with Bitwig's factory
*Standard Four* (the table reference copied from a Poly Grid preset that Bitwig 6.1.10 saved). `reader.nitro` measures
harmonics 1–6 with a sliding DFT, plus the oscillator's level and pitch. The panel has Bitwig's wavetable view (with
browsing on) above the probe's bars, a Position knob, and an *Int ports* chooser. The chooser is a fallback: it sets the
oscillator's integer inputs (ratio and unison voices), in case they need a value other than 1. Audio passes through
unchanged.

**Offline checks (2026-12-12):** builds, Bitwig's compiler accepts both Nitro units, the source-document preflight
passes (determinism, roundtrip, document lints, shaders), both Nitro sources lint clean with the recall contract, and
the display renders as expected (`skia-python`). The wiring was checked in the decoded file: 12 oscillator inputs in
Bitwig's order, and the table view linked to the oscillator and Position.

**Port order** (Bitwig 6.1.10, class `LgF`): TableIndex, Freq (Hz), Phase, Ratio Nominator, Ratio Denominator, Pitch
Offset, Detune Stereo, Detune HZ, Trigger, Unison Voice Count, Unison Detune, Unison Spread → Out.

## Build and install

```sh
sh build.sh --install    # build/EB WaveFilter Probe.bwdevice, copied to ~/dev/_scratch/eb-test-devices
```

BML must list `~/dev/_scratch/eb-test-devices` under **Tools > Device Folders** (then Load, and restart Bitwig).

## Live test results

- **Revision 1:** loads, and the table view draws Standard Four, but it showed only the first and last frame (its index
  is 0..1; Position was 0..100). The bars stayed empty: no signal from the oscillator.
- **Revision 2** (now installed): Position 0..1, a **Freq unit** chooser (what the clock sends for 187.5 Hz: Hz, kHz,
  fraction of the sample rate, MIDI note, octaves from C4), **Int ports** 0–4, and the oscillator's raw peak in dB
  in the header's middle number (−60 = silent).
- **Revision 2 result:** no bars with any Freq unit or Int ports value. Reading Bitwig's code ruled out one cause: a
  loaded document sets the oscillator's playback resource itself (`cZl` re-runs it on deserialization).
- **Revision 3** (now installed): a Bitwig peak meter wired straight to the oscillator (left of the display, no
  Nitro in between); **Read** (bars analyse the oscillator or the track's audio, to check the display chain); and
  **Listen** (output the track's audio or the oscillator, to hear it).
- **Revision 3 result:** the native meter on the oscillator moves, so the oscillator plays. The Nitro reader still
  reads silence (−60 / −60 / 0) from it, but reads the track's audio fine. The fault is the oscillator → Nitro hop.
- **Revision 4** (now installed): the Read chooser picks between three taps of the oscillator: A, a stereo input
  as before; B, a mono `f32` input (the form every working EB device uses for extra inputs); C, a stereo input
  fed through a delay-compensation atom (the same route as the track's audio); or the track's audio.
- **Revision 4 result:** no tap works, and the native meter shows no level when no audio comes in: the oscillator
  never played (its meter's earlier movement is unexplained, possibly how a meter reads an input that carries
  nothing). Standard Four's first frame is a sine, which is 0 at phase 0, so an oscillator whose Freq never arrives
  is silent too.
- **Revision 5** (now installed): Bitwig's **wavetable LFO** (`wavetable_lfo_atom`, 4780; ports Phase, Table Index
  → Out, all mono) replaces it as the test source. It plays the table at whatever phase it is given, so there is no
  frequency to get right, and it reads exactly one cycle of a frame. Two copies: one with its phase swept by Nitro
  (one cycle per 256 samples), and one with Position wired straight to its phase, with no Nitro on the way in and
  the native meter on its output.
- **Revision 5 result: the LFO works.** Knob phase moves the meter and the header (no pitch, as expected: the phase
  only moves when the knob does). Code phase gives 18.8 (187.5 Hz) and full bars on every whole frame. Between
  frames the pitch reading can differ: a blend of two frames can cross zero more than once per cycle, which fools
  the zero-crossing counter, not the harmonic readout.
- **Revision 6** (now installed): reading 256 points of a 2048-sample frame folds harmonics above 128 onto the 64
  the filter uses (`design/alias_check.py`: over 10% of factory frames are off by more than 8.6 dB on some harmonic).
  The LFO's 8x mode (`module_oversampling`) makes every port carry 8 values per sample, so Nitro can send 8 phases
  and read all 2048 points in the same 256 samples. *LFO: 8 lanes* checks that at Position 0 (an exact sine frame):
  the middle number is the worst lane error (−60 = exact), the right number says whether the lanes answer this
  sample's phases (1.0) or last sample's (2.0).
- **Revision 6 first try:** −60 / −60 / 0 and no bars: Bitwig refused to compile the reader
  (`Type mismatch: lfo8 // f32<2>` in `BitwigStudio.log`). `f32<>` means two channels, so an 8-lane port needs
  `f32<8>`. The offline build accepted it, so check Bitwig's log after each change of port width. Fixed and
  reinstalled.
- **Test tables:** `~/dev/WT Wavetables/Filters/Classic/` (11 tables, 256 frames × 2048). Their harmonic levels are
  filter curves (Tilt, Fat Q Lowpass, Peakdrop, Band Reject, …), which is exactly what WaveFilter turns into a
  filter, so they make good targets once the 8 lanes check out.
- **Revision 6 second try: the audio engine crashed** (exit code 139, about 1 s after insertion). The run before,
  with the reader failing to compile, did not crash with the same 8x LFO and 8-wide clock output, so the likely
  cause is the reader's 8-wide inputs. Avoid Nitro ports wider than 4 (the blueprint already blocks four or more
  audio outputs on Windows for a similar JIT fault).
- **Eight plain LFOs instead won't do:** the table view drives one atom, so browsing or Apply to Device would
  change one LFO of the eight.
- **Revision 7** (now installed): one LFO, swept by Nitro through one cycle every 2048 samples (one stored point per
  sample, nothing folds), the table view bound to it, and the oscillator, its choosers and the 8x test removed. The
  header's right number is now the pitch in Hz: 23.4 at 48 kHz (21.5 at 44.1 kHz).
- **Revision 7 first look:** no bars or numbers, because the audio engine had not restarted after the crash
  (`BitwigStudio.log`: no engine-ready line after 06:08); a full Bitwig restart is needed after an engine crash.
  The table view also covered the bars (`main_panel` sizes it to the whole display); now set back to the top part.
- **Revision 7 result: it works.** After a restart: Standard Four's sine gives harmonic 1 at 0.0 dB, nothing above it,
  and 23.4 Hz. Fat Q Lowpass (dragged or browsed in) gives harmonic 1 at −17.3 dB, exactly what the file holds
  (`design/` numpy read of frame 0: −17.3, −23.2, −26.7, −29.1, −30.9, −32.3 dB), and a peak of −7.0 dB (file −6.7;
  the display's peak hold fades about 0.4 dB per cycle). WigTable's editor and Apply to Device also reach it.
  One thing to handle in the real device: after loading a table, the device's title showed the table's name
  ("Fat Q Lowpass") instead of the device name.

## The live test

1. Insert **EB WaveFilter Probe** on any audio track, fresh from the browser.
2. **Does it load?** If it doesn't, or the panel is empty, send `~/Library/Logs/Bitwig/BitwigStudio.log`.
3. **Table view:** does the top half show *Standard Four*? Does clicking the name open Bitwig's wavetable browser?
4. **Bars:** yellow bar 1 should be full and 2–6 empty (Standard Four starts on a sine). The header should read
   `18.8` (187.5 Hz at 48 kHz) and the blue level bar should be about 2/3 full.
5. **Position:** turn it slowly to 100%. Do the yellow bars change (Standard Four is sine, triangle, square, saw: more
   bars as you go)? Does the table view's position marker follow?
6. **Another table:** pick a different table in the view, for example one of yours from `Wavetables/WigTable/`. Do the
   bars change? Then try WigTable's *Edit Wavetable…* from the device's header menu, and *Apply to Device*.
7. If the bars stay empty: set *Int ports* to 0, then 2, and say what changes.

A screenshot of the panel at steps 4 and 5 says the most.
