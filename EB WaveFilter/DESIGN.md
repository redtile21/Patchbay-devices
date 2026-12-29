# EB WaveFilter: design

**Status:** 2026-12-13. Both prototypes done (see [Prototype results](#prototype-results)); the probe settled the table
source (Bitwig's wavetable LFO, read one point per sample). **Build M1-M3 done, with the cached readout** (see
[Build](#build-m1-m3)): it builds, passes preflight and its offline checks, and waits for its first live test.

EB WaveFilter is a morphing filter whose response comes from a wavetable. Load any table: a factory one, a
`.wt` saved by WigTable, or a WAV with a `clm ` chunk (Serum or Vital). The filter takes its shape from the current
frame's harmonics. Turning **Position** moves through the table and morphs the filter with it.

It is a native (Nitro) Audio FX device in the EB family: creator Elodea Blackstar, Bitwig 6.1.10, macOS first, built
with the EB unit framework like EB Enhance.

## In one paragraph

Each frame of a wavetable is one cycle of a sound, so it *is* a list of harmonic levels: harmonic 1, 2, 3 … at
levels |X₁|, |X₂|, |X₃| …. EB WaveFilter turns that list into a **bank of 64 resonant band filters**. Band *k* sits
at *k* × **Frequency** and passes at level |X_k|. Feed it noise and you hear the table's own tone at that pitch.
Feed it a drum loop and the loop takes on the table's harmonic colour. Moving Position moves through the table, so
the band levels morph with it. The device does not read the `.wt` file itself, because Nitro can't. It embeds
**Bitwig's own wavetable oscillator** (the one inside the Grid's Wavetable module) as an analysis source. That
oscillator loads the table, so Bitwig's wavetable browser, WigTable's tables and WigTable's *Edit Wavetable…* all
work as they do on Polymer. A Nitro unit listens to the oscillator, measures the frame's harmonics as it plays, and
sets the band levels from them.

## 1. Filter approach

### The options

| Approach | What it gives | What Bitwig's format allows | Verdict |
| --- | --- | --- | --- |
| **Harmonic band bank** (comb or formant bank). Band *k* at *k* × F, gain = harmonic *k*'s level. | The frame's real harmonic spectrum as a magnitude response, tuned to a pitch. Resonant and vowel-like. Zero latency. | Plain Nitro: 64 state-variable filters per channel, runtime `sin`/`cos` for coefficients. | **Recommended.** |
| STFT spectral filter: FFT the input, multiply by the frame's spectrum stretched over the bins, inverse FFT. | An exact curve of any shape, linear phase. | An FFT written by hand in Nitro: arrays, loops, the work spread over the hop. 1024+ samples of latency, and it isn't known whether a Nitro unit can report latency to Bitwig's compensation. Smearing on transients. | Too much risk for v1. |
| The frame as an FIR (convolution with one cycle). | The frame's spectrum at a fixed spacing of sample rate / frame size (23 Hz for 2048 at 48 kHz). | 2048 multiply-adds per sample per channel in Nitro, and it can't be tuned. Bitwig's convolution atom loads IRs, not `.wt` files, and doesn't morph. | Rejected: costly and untunable. |
| All-pole (LPC) fit of the frame's spectral envelope. | A smooth formant filter: cheap and always stable (by interpolating reflection coefficients). | Plain Nitro, Levinson–Durbin once per block. | Can't make combs or notches. Kept as a possible later **Formant** mode. |

### Why the band bank

- It matches what a frame is. A frame is a set of harmonic levels. The bank plays those levels back as a
  response, tuned to Frequency. The phases of the harmonics don't matter (two frames that differ only in phase sound
  the same through the filter), which is right for a filter.
- It is tunable and fully modulatable: Frequency, Position and Resonance all move smoothly, with no latency and no
  block artefacts.
- It fits Nitro. Fixed loops of state-variable filters (Simper's TPT form, which stays well behaved under fast
  modulation), coefficients from runtime `sin`/`cos` (Nitro has no runtime `tan`), no FFT.
- It was checked: [`design/bank_check.py`](design/bank_check.py) (output in
  [`design/bank_check.out`](design/bank_check.out)) builds the bank for saw, square, flat and a two-formant "vowel"
  table. With **alternating band polarity** (band *k* times (−1)^*k*), the response at each harmonic is within
  0.0–0.4 dB of the table at narrow and medium bandwidths. At the broadest setting proposed (half the harmonic
  spacing) it is within 0.7–3.4 dB, and the bank never rises above 0 dB. Without the alternation, broad bands
  interfere: errors of up to 12–18 dB, and +3 to +7 dB peaks. The broad end of Resonance therefore stops at half the
  spacing.

### The response, exactly

For band *k* = 1 … 64:

- centre fₖ = F · k^S, where F is **Frequency** and S is **Stretch** (1 = harmonic). Bands above 0.45 × sample rate
  are switched off.
- level gₖ = (|X_k| / max |X|)^D, where D is **Depth**. The frame is normalised to its loudest harmonic, so the
  level doesn't drop as Position moves into quieter frames.
- bandwidth Bₖ = (local band spacing) × b, with b from **Resonance**: 0.5 at 0%, 1/75 at 100%, logarithmic. The
  spacing is the distance to the neighbouring band, so it follows Stretch.
- Peaks: y = Σ (−1)^k gₖ · BPₖ(x), where BPₖ is a 0 dB-peak bandpass.
- Notches (**Invert**): y = Π (1 − gₖ · BPₖ) applied in series, so the table's harmonics are cut instead of passed
  (comb-notch, phaser-like).

**Level.** A narrow bank passes much less energy from broadband input than from a tone on a harmonic. A make-up gain
fixed by the settings can't serve both. In the model it lost 9–25 dB on noise yet pushed a sine on a band 18 dB into the
limiter. So the level is matched instead (**auto gain**): the output is scaled by the ratio of the input's RMS to the
output's, both followed over 0.3 s, at most +24 dB. Broadband input keeps its loudness, and a tone sitting on a band
isn't boosted (−0.1 dBFS peak in the model). A safety saturator (exact tanh above −6 dBFS, per the field notes) sits
before Output. At low Frequency some loss remains, and that is real filtering: 64 bands at 55 Hz only reach 3.5 kHz.

## 2. Reading the table: the native oscillator as an analysis source

> **Changed after the probe:** the source is Bitwig's **wavetable LFO** (`wavetable_lfo_atom`, 4780; Phase, Table
> Index → Out), not the oscillator, which stayed silent in a Patchbay device. Nitro sets the LFO's phase and reads
> the frame directly, so there is no frequency to drive. The LFO is not band-limited, so it must read every stored
> point: in its 8x mode it gives 8 points per sample, all 2048 in 256 samples (`design/alias_check.py`; probe
> revision 6 checks the 8x lanes). The oscillator text below is kept for the record.
>
> **Revised again (probe revision 6):** the 8x mode fed to 8-wide Nitro ports crashed the audio engine, and several
> LFOs at phase offsets won't follow a browsed table (the view drives one atom). So: **one LFO, one stored point per
> sample, 2048 samples per cycle**, exact but with 43 ms (48 kHz) for a Position change to fully show in the readout.
> To make morphing instant, Nitro can instead scan the table in the background into a cache of harmonic spectra at
> a set of Position steps (for example 64 steps × 2048 samples = 2.7 s per full scan), then morph between cached
> spectra with no delay; a new table shows up within one scan. To be decided after revision 7.
>
> **Probe revision 7 confirms it:** one LFO read one point per sample gives the file's harmonic levels exactly
> (Fat Q Lowpass frame 0, harmonic 1: −17.3 dB in Bitwig and in numpy), follows Position, and picks up browsed,
> dropped and WigTable-applied tables. Open: live read (43 ms) or background cache (instant morph), and the device
> title taking the table's name after a load.

Nitro has audio, value and event inports, and no file or wavetable access. The `.bwdevice` format, however, holds a
graph of atoms, and the EB devices already embed native ones (VU meter, spectrum analyser, modulation source). The
document codec's class table lists `wavetable_oscillator_atom` (class 3867: the Grid's Wavetable module, with fields
such as `phase_mode`, `remove_dc`, `remove_f0` and `disable_index_interpolation`) and `wavetable_panel_item` (3767:
the table view, with `allow_browsing`, `use_3d_view`, `table_index` and `live_table_index`).

The device graph:

```
                      Position ─────────────────────────────┐
                                                            ▼
 Nitro "reader pitch" ──pitch──► wavetable_oscillator_atom (loads the .wt) ──audio──┐
                                                                                    ▼
 audio in ─────────────────────────────────────────────────► Nitro "WaveFilter" ──► audio out
                                                              │ sliding DFT → |X_1..64|
                                                              │ band bank (L/R)
                                                              └─► 2 display outputs → shader
```

- **Readout.** The oscillator runs at f₀ = sample rate / N, with N = 256 at 44.1/48 kHz and 512 at 88.2/96 kHz
  (f₀ ≈ 187 Hz). At that pitch the band-limited oscillator keeps more than the 64 harmonics needed. A **sliding
  DFT** over exactly one period gives all 64 harmonic magnitudes on every sample: X_k ← (X_k + x[n] − x[n−N]) ·
  e^(j2πk/N), about 64 complex multiply-adds per sample. The magnitudes follow the frame within one period (5.3 ms)
  and are smoothed a little more against zipper noise.
- **Morphing for free.** Position drives the oscillator's index. Bitwig interpolates between frames, and the readout
  measures whatever the oscillator plays, so the bank morphs continuously, with Bitwig's own interpolation.
- **Fallback if the period can't be made exact** (if the pitch input can't take a precise value from Nitro): run the
  oscillator at a fixed pitch and use a Hann-windowed DFT over two periods. The leakage between harmonics is small,
  and the morph lags 10 ms instead of 5.
- **Nothing loaded, or a silent frame:** if the measured energy falls below a floor, the levels fall back to flat (all
  bands equal), so the device still passes sound, as a plain comb.

## 3. Morphing

- **Position** 0–100% moves through the frames, the same knob a wavetable oscillator has, and a native parameter, so
  every Bitwig modulator, automation and remote control works on it.
- Bitwig crossfades neighbouring frames in the time domain. Where two neighbouring frames have harmonics in opposite
  phase, those harmonics dip in the middle of the morph (they cancel). This is how the table sounds in Polymer too.
  Tables made with WigTable's spectral keyframe morph don't have the problem, and the README will recommend them.
- Morph speed: the readout follows within about 5 ms, so LFO and envelope sweeps are smooth. Audio-rate Position
  modulation isn't tracked (it would need the levels to change faster than a period).
- **Later (v1.1), Spread:** a second oscillator and reader for the right channel at Position ± Spread/2 gives a
  stereo morph. It doubles the readout cost, so it is not in v1.

## 4. Controls and modulation

Every knob is a normal Bitwig parameter: modulatable by any modulator, automatable, and mappable to remote controls.
Identifiers are fixed from the first build and never change.

| Control | ID | Range | Default | What it does |
| --- | --- | --- | --- | --- |
| Position | `POSITION` | 0–100 % | 0 % | Where in the table. Big knob. |
| Frequency | `FREQ` | 20 Hz–5 kHz, log | 110 Hz | Where band 1 sits; every band scales with it. The tooltip readout shows the note. |
| Resonance | `RESO` | 0–100 % | 50 % | Band width: from half the band spacing (a smooth envelope with mild combing) to 1/75 of it (ringing, pitched). |
| Stretch | `STRETCH` | 50–200 % | 100 % | Band spacing: fₖ = F · k^S. 100% is harmonic; above that it is inharmonic and bell-like and reaches higher; below, bands bunch up. |
| Depth | `DEPTH` | 0–200 % | 100 % | How much of the table's shape: 0% = all bands equal (a plain harmonic comb or resonator), 100% = the table, 200% = exaggerated contrast. |
| Mix | `MIX` | 0–100 % | 100 % | Dry/wet. No latency, so the dry path needs no delay. |
| Output | `OUTPUT` | −24 to +12 dB | 0 dB | Output gain (EB standard). |
| Invert | `INVERT` | toggle | off | Notches instead of peaks: the table's harmonics are cut. An icon toggle, orange when on. |
| Auto Gain | `AUTOGAIN` | toggle | on | Level match (section 1). Off: the bank's raw level, for sound design where the level change is wanted. |
| Table | (resource) | | a factory table | The wavetable, chosen in the table view (see below). |

Not in v1, and why:

- **Keytrack.** An Audio FX doesn't get notes by default. The document format has a note input proxy
  (`device_input_proxy_atom.is_note_proxy`), so keytracking Frequency is possible later. Until then, use Bitwig's
  Keytrack modulator through a Note Receiver.
- **Tilt.** Depth plus the table covers it. Easy to add later if presets show the need.
- **Band count.** Fixed at 64. If CPU is a problem in M2, a "Bands 32/64" option is the escape hatch.

## 5. Loading tables

1. **The native table view** (`wavetable_panel_item` with `allow_browsing`): the same view as Polymer's oscillator,
   with the table name, previous/next arrows, Bitwig's wavetable browser popup and the 2D/3D view, plus a line at
   the current Position (`live_table_index`). Bitwig's browser lists the user library's `Wavetables/`, so WigTable's
   `Wavetables/WigTable/` tables appear with the factory ones. `.wav` files with a `clm ` chunk load too, as in
   Polymer.
2. **WigTable.** WigTable finds wavetable atoms by walking a device's owner chain. Ours is the same class as the
   Grid's, so *Edit Wavetable…* and *Apply to Device* should work on EB WaveFilter without changes. Apply loads a
   fresh copy each time, which oscillator atoms pick up at once (live test 5.5.1). Its target line may need a label
   ("EB WaveFilter › Table"). That is a small WigTable release, if needed.
3. **Presets** store the table reference. The factory presets point at factory tables (the Essentials package is
   installed with Bitwig), so they need no files of ours. A device must never ship Bitwig's tables.
4. **Projects:** the table is an ordinary device resource, so saving, Save As and Collect and Save should handle it
   as they do for Polymer. This needs a check (risk 7).

The default table: **Analog/Saw Softening** (128 frames). It is a saw growing gradually darker, so Position works
like a cutoff the first time anyone turns it. The model's survey ranked it first of 199 factory tables with 8+ frames:
no mid-morph dips, the smoothest frame-to-frame change, and a wide travel overall. Runners-up: the Karplus tables
(Pluck, Mid, Upper) and *Harmonics/Sine – Saw*, good for presets.

## 6. Panel

The EB layout: header strip, a framed dark display on the left, controls in titled sections on the right, orange
section titles, metal knobs, light-blue readouts, icon toggles at the bottom. 53 grid units high; widths below are
first estimates in grid units.

```
 ┌──┬─────────────── display (64) ────────────────┬──────────── controls (3 columns × 16) ────────────┐
 │⏻ │ TABLE  Standard Four               ◀  ▶  2D │   TABLE                        FILTER              │
 │  │ ┌─────────────────────────────────────────┐ │        ╭─────────╮                ╭───╮            │
 │EB│ │ native wavetable view (Bitwig's own),   │ │        │Position │                │Frq│ 110 Hz A2  │
 │  │ │ frames stacked, Position line           │ │        ╰─────────╯                ╰───╯            │
 │W │ └─────────────────────────────────────────┘ │   Resonance    Stretch     Depth                   │
 │A │ RESPONSE                         110 Hz  A2 │      ◯           ◯           ◯                     │
 │V │ ┌─────────────────────────────────────────┐ │   OUTPUT                                           │
 │E │ │ band peaks (yellow) over the output     │ │      Mix        Output                             │
 │  │ │ spectrum (native, red), 20 Hz – 20 kHz  │ │      ◯           ◯                                 │
 │  │ └─────────────────────────────────────────┘ │   ⌁ Invert                                         │
 └──┴─────────────────────────────────────────────┴────────────────────────────────────────────────────┘
```

- **Top of the display: the table** (native `wavetable_panel_item`), framed like the other EB displays, with an
  orange TABLE caption.
- **Bottom: the response** (EB shader over the native spectrum analyser, as in EB EQ and EB De-esser): the bands as
  yellow peaks (notches when Invert is on) on a log 20 Hz–20 kHz axis, the output spectrum in red behind them, and
  Frequency as Hz plus a note name in the EB digit font.
- **Display data budget.** A shader sees only its Nitro unit's outputs. With the main stereo output taking one of
  the three, two float4 outputs are left: 8 floats × 24 bits. One float carries Frequency, Stretch and Resonance
  (for drawing). The other seven carry the first 28 band levels at 6 bits each (1 dB steps over 60 dB). Bands 29–64
  are drawn as a continuation (fading). The native spectrum shows the real result across the whole range. If 28
  bands look too few, a second small Nitro unit in series can carry more, as the field notes suggest.
- **Controls:** the EB unit framework's big knob (as Amount in EB Enhance) for Position, normal knobs for the rest,
  section labels TABLE, FILTER and OUTPUT, and Invert as an icon toggle (a Bitwig `icons/device` icon, chosen when
  building).
- **F1 help:** `help_id` and `help_location` on every control, in sections, as in the other EB devices.
- **Presets:** remote-control pages ship in the presets (Position, Frequency, Resonance, Stretch, Depth, Mix, Output,
  Invert on page 1). Proposed factory presets: *Init*, *Vowel Sweep*, *Metal Comb* (Stretch 140%), *Harmonic Phaser*
  (Invert, LFO on Position), *Drone Resonator* (Resonance 90%), *Glass Bells* (Stretch 180%).

## 7. Risks and unknowns

Highest first. The first three decide whether the design works at all; the prototype answers them.

1. **A native wavetable oscillator inside a Patchbay device has not been tried.** Unknown: the atom's ports (pitch,
   index, output) and their units, the field that holds the table reference, whether the engine loads the table and
   runs the atom without a note or voice context, and whether the source-document preflight gate accepts the class.
   The EB devices already use native atoms, which is encouraging, but the sonogram and lightweight oscilloscope items
   stayed blank in tests, so a native item working in a Patchbay device is not a given. *If it fails:* there is no
   other way to get a table into Nitro. The fallback is a WigTable feature that bakes a table into band levels at
   build or Apply time, which loses live browsing. That would be a different, smaller product.
2. **The native table view with browsing may not work in a Patchbay device**, even if the oscillator does. *If it
   fails:* tables are loaded by WigTable's *Apply to Device*, presets, or a small WigTable action "Load
   Wavetable…" for EB WaveFilter. It still works, but is less native.
3. **Driving the oscillator's pitch precisely from Nitro.** If the pitch port can't take a value from Nitro, or not
   precisely enough, the readout uses the two-period windowed DFT (section 2). That costs some morph speed, not the
   design.
4. **CPU.** About 64 × 2 state-variable filters, the sliding DFT, and coefficients refreshed every 16 samples (about
   2,000 operations per sample at 48 kHz). That's more than the other EB devices; it needs measuring in M2. Escape
   hatch: 32 bands.
5. **Time-domain frame interpolation** (section 3): mid-morph dips on some tables. It's how Bitwig plays them, and it
   is documented rather than fixed. A true spectral morph would need the frame count, which the oscillator doesn't
   expose.
6. **Level behaviour** at the extremes (narrow bands on broadband input, a tone exactly on a band at 100% Resonance).
   The Python model sets make-up gain and the safety saturator before any build.
7. **Projects and presets referring to user tables:** Collect and Save and moving projects between machines should
   behave as for Polymer, but this needs a live check. A missing table falls back to flat bands (section 2), so the
   device never goes silent.
8. **WigTable integration** (section 5): expected to work as is; it needs one live test, maybe a label.
9. **Windows:** built `.bwdevice` files should load on any platform with the same Bitwig, but this is untested (as
   for every EB device).
10. **Display budget:** 28 bands drawn exactly (section 6). It's a cosmetic limit only.

## Prototype results

**P1, Python model** ([`design/model.py`](design/model.py), output in [`design/model.out`](design/model.out)): real
factory `.wt` files, the oscillator emulated at the readout pitch, the sliding DFT, the 64-band TPT bank, Invert,
make-up and auto gain, and the safety saturator.

- Readout: matches the frame's exact harmonics (error below 0.001 dB) and settles 256 samples (5.3 ms) after Position
  jumps across the whole table. The occasional exact recompute against float drift was checked too.
- Bank: within 0.02–0.16 dB of the table at the band centres for Invert at every Resonance, and for peaks at 50%. The
  error is about 1 dB for peaks at 100% (the measurement's resolution) and 3.4 dB at Resonance 0%, the broad end where
  neighbouring bands overlap, as the design predicted.
- Level: auto gain is in (see section 1), because a fixed make-up failed both cases.
- Morph: a full sweep of Standard Four (4 very different frames) in 0.5 s moves a band by up to 5.5 dB between
  16-sample blocks. The Nitro version must therefore ramp the band levels per sample, not step them per block.
- Cost: about 2,100 operations per sample, about 100 million per second at 48 kHz.

**P2, probe device** ([`probe/`](probe/README.md)): Bitwig's wavetable oscillator atom, Bitwig's table view, and two
Nitro units. What reading Bitwig's code settled:

- The oscillator's inputs, in order (class `LgF`): TableIndex, **Freq in Hz**, Phase, Ratio Nominator and
  Denominator (integers −100..100), Pitch Offset, Detune Stereo, Detune HZ, Trigger, Unison Voice Count (1..32),
  Unison Detune, Unison Spread → Out. Because Freq is in Hz, Nitro can set an exact period: risk 3 is resolved
  on paper.
- The table is a `wavetable_reference` (class 3843) holding a file reference. It is the same object Bitwig writes
  into presets, so the probe embeds the one from your *Wavetable Oscillator* preset (factory Standard Four).
- The table view (`wavetable_panel_item`) links to the oscillator (`data_model`) and to a decimal parameter for the
  index (`table_index`).
- Offline: builds, Bitwig's compiler accepts both units, the source-document preflight passes, the Nitro lints are
  clean with a recall contract, and the display renders as expected.

**Live test 1 (2026-12-12, revision 1):** the probe loads without errors in the log. **Bitwig's table view works
inside it:** it draws Standard Four and follows Position, so the table loads in the device. It jumped between the
first and last frame only, because the view reads its index as 0..1 and the probe's knob was 0..100. **The oscillator's
output stayed silent in Nitro:** −60 dB everywhere, no pitch. Suspects: the unit of the Freq input (187.5 may not mean
Hz), or zeros on the integer inputs. Revision 2 has choosers for both, live, plus a raw peak readout. **Revision 2:** still silent
with every setting, so it is neither. Revision 3 separates "the oscillator doesn't run" from "its output doesn't
reach Nitro" (a native meter on the oscillator, and a chooser to hear it). **Revision 3:** the oscillator plays (native meter
moves) but Nitro receives silence from it; revision 4 tries three ways of connecting it. **Revision 4:** nothing; with no
audio coming in the meter shows nothing, so the oscillator never played. **Revision 5** uses Bitwig's wavetable
LFO instead (Phase, Table Index → Out): a phase-driven table read, which suits the readout better than a free-running
oscillator, since Nitro sets the phase and reads one exact cycle.

Still open: the oscillator's audio (risk 1, half answered), browsing from the view (risk 2), WigTable's actions
(risk 8).

## Build (M1-M3)

Chosen after the probe: **cached readout**. `source/`:

- `scan.nitro`: drives the wavetable LFO through one cycle of one of 128 Position steps per 2064-sample window, one
  stored point per sample; windows alternate between the two steps around Position and a walk through all steps.
  Its third output tells the filter which step and point it is (`sync`).
- `wavefilter.nitro`: accumulates each window into a 2048-point DFT (64 harmonics) and keeps 128 spectra; every 16
  samples it interpolates the spectrum at Position, sets the 64 band levels (ramped per sample) and coefficients;
  then the bank, auto gain, safety, mix, output; and two packed display vectors (Frequency, Stretch, Resonance,
  Invert; band levels 1-28 at 6 bits).
- `ref.py` mirrors both units step for step; `test_dsp.py` checks it: readout exact (0.00000 dB, LFO latency 0 or 1),
  a Position jump lands within 32 samples, a new table reaches the current Position in 172 ms (whole cache 11 s),
  band levels within 0.07-0.76 dB (peaks) and 0.04-0.09 (Invert), levels as in the model.
- `panel.sksl`: the bank's response (64 bands' analog prototypes, exact sum or series), log 20 Hz-20 kHz, over the
  native spectrum of the output, Frequency in Hz; bands above 28 continue the slope and fade.
  `design/render_display.py` renders it from real tables (`build/display.png`).
- `wavefilter_document.py`: the framework's document plus the scan, the LFO (default table: factory Saw Softening,
  referenced by path, MD5 and size), the table view over the response, units on the knobs (percent, Hz, dB).
- `build.sh [--install]` (Bitwig 6.1.10, blueprint at `~/dev/bitwig-devices-blueprint`, test folder
  `~/dev/_scratch/eb-test-devices`).

Layout: display 64 wide (table view 26 high over the response 24 high); Position as the big knob over columns 1-2,
Frequency and Resonance beside it; Stretch, Depth, Mix; Invert and Auto Gain toggles, Output.

First live test (2026-12-13): **Bitwig's GUI froze on insert.** The spectrum display's x range is in MIDI notes
(x_domain 2 = PITCH), and I had given it Hz (20, 20000): 20000 as a note is an infinite frequency, and Bitwig's axis-tick
loop (`aSx`, decades from min to max) never ends. Fixed to notes 15.49-135.08 (as EB DeEsser). Also, `domain#294` 1 is
DECIBEL, not log (fH: 0 LINEAR, 1 DECIBEL, 2 PITCH, 7 LOG, 3 LOG10), so the log Frequency knob was wrong as well: it is
now linear 0..1 (percent) mapped to 20 Hz * 250^x in the Nitro, with Hz shown in the display. No non-linear parameter
domain has been proven live yet.

Second live test (2026-12-13): it loaded and ran, but **sounded like a comb/bandpass whatever the table**. The design
was wrong, not the build: these tables are sawtooths through a filter (the filter is |X_h| * h, i.e. relative to a saw),
and their curves span ~1000 harmonics, while the bank read harmonics 1-64 as resonant peaks at F * k.

**Redesign (rev 2, the user's go-ahead): the table's curve is the filter's response.**
- Readout: 48 points log-spaced in harmonic number 1..1000 (two DFT bins each, the louder taken, so waveforms with
  missing harmonics give their envelope), floored 60 dB under the peak, smoothed twice with [1/4 1/2 1/4]; cached per
  Position step as before (same scan, LFO, cache, timings).
- Mapping: harmonic h at F * h^Stretch; Frequency = F, 2 Hz to 2 kHz (default 20 Hz: harmonic 1000 at 20 kHz).
  Depth scales the dB; Invert flips the curve; the loudest point is 0 dB. Resonance is gone.
- Filter: 30 targets at 1/3-octave centres (20 Hz-20 kHz, floor -48 dB) -> a gain and 29 high shelves (TPT SVF, Q 2)
  at the band edges, gains from a ridge-regularised fit P = (M'M + 0.3 I)^-1 M' of the shelves' own responses (built
  by the Nitro at the sample rate, Gauss-Jordan in f32). Prototype: `design/curve_eq.py`. Bells with a one-step
  graphic-EQ correction failed (6-9 dB error at deep cuts); shelves fit, since each adds only a small step.
- Checks (`source/test_dsp.py`): readout exact; response vs the smoothed curve 25 Hz-16 kHz: 90th-percentile error
  median 0.30 dB, worst 0.62 dB; morph within a block; swap 172 ms; noise within 0.2 dB, a -6 dBFS sine at -6.0 dBFS.
- Display: the 30 targets (6-bit -dB codes) drawn as a Catmull-Rom curve, Frequency's Hz top left.
- Trade-off: detail finer than 1/3 octave (Filters/Combs tables) is smoothed away.

Third live test (2026-12-13, bounces of a C major saw scale with the cutoff swept, against another wavetable filter on
the same table, Fat Q Lowpass at 0): same sweep and slope, but the other kept falling past -100 dB while this stopped at
the -48 dB floor (the display confirmed the readout was right; a float32 emulation confirmed the Nitro matches ref.py),
and Auto Gain held the level up as it closed. Rev 3: points floored 110 dB under the peak (was 60), the curve continued
past harmonic 1000 at its last slope, targets floored at -96 dB (was -48; the fit holds: 0.2 dB median), Auto Gain off
by default, display codes in 2 dB steps on a 0 to -72 dB axis. Then the Frequency readout moved up a decade at the
user's request (20 Hz-20 kHz, like the other device): it names where harmonic 10 sits; the sound per knob position is
unchanged.

Open for the live test: CPU, the device title taking the table's name after a load (seen on the probe), units and
digits on the knobs, presets and projects keeping the table, WigTable's Apply to Device.

## Prototype plan (as proposed)

The core technique rests on risk 1, which a design can't settle. I propose two prototype steps before the real
build. **Both need your go-ahead.**

- **P1, offline Python model (no Bitwig):** render factory tables to frames, run the sliding-DFT readout at N = 256,
  then the 64-band TPT bank with alternating polarity, Stretch, Depth, Invert, make-up gain and the safety saturator.
  Check: level error at the harmonics, peaks at the extremes, morph smoothness across a whole table, and the
  operation count. Also pick the default table. `design/bank_check.py` is the first slice of this.
- **P2, Bitwig probe (one live test):** first, learn the wavetable atom's ports and fields from a document Bitwig
  wrote. I would ask you to save a Poly Grid preset with one Wavetable module, then read it with the blueprint's
  `bwmodule-parser to-json` (your own preset, not a factory file). Then build an unreleased probe device, *EB
  WaveFilter Probe*: the wavetable oscillator atom, the native table view, and a small Nitro unit that shows the
  first 8 measured harmonic levels on a shader display. The live test: insert it fresh, see whether the table view
  shows and browses, load a WigTable table, move Position, and watch the 8 bars follow.

If P2 works, the build follows the EB Enhance pattern:

| Step | What | Checks |
| --- | --- | --- |
| M1 | Project skeleton: `source/` (`spec.py`, `meta.py` with a new UUID, `gen.py` generating the bank's Nitro code, `ref.py` + `test_dsp.py`, `panel.sksl`, `build.py`, `make_project.py`), `build.sh` (Bitwig 6.1.10, blueprint at `~/dev/bitwig-devices-blueprint`) | Builds, preflight (source-document gate) passes, Nitro lints clean |
| M2 | DSP: readout + bank in Nitro, generated from the model | Nitro output matches `ref.py`; CPU measured in Bitwig |
| M3 | Panel: table view, response display, knobs, F1 help | Shader rendered offline to PNG first |
| M4 | Presets, README, preview, WigTable live check | Live test |
| M5 | Release 0.9.0 per RELEASING.md "Releasing a device" | `check-launcher.py --devices-only --github` |

## Files (planned)

```
EB WaveFilter/
  DESIGN.md        this document
  README.md        user-facing, at M4
  build.sh         as EB Enhance's, for Bitwig 6.1.10
  design/          bank_check.py (+ .out): design-stage checks
  source/          spec.py, meta.py, gen.py, ref.py, test_dsp.py, panel.sksl, build.py, make_project.py
  presets/         make_presets.py, templates/Init.bwpreset, factory presets
```

Fourth bounce comparison (Fat Q Lowpass, Position 0, the same sweep in both): the resonant peak sat exactly one octave
(2.0x, median of 63 frames) above the other device's at every point, with the same sweep rate and a similar peak height
(about 6.5 vs 8 dB over harmonic 1). Harmonic 1 now sits at 1 Hz * 1000^x (was 2 Hz); the Frequency readout names
harmonic 20, so it still reads 20 Hz-20 kHz (200 Hz by default) and now matches the other device's numbers and sound.
The other device's deep stopband levels off about 60-75 dB under the fundamental; ours keeps falling (floor -96 dB).

## Engine investigation: following every harmonic (2026-12-13, no code changed)

### Why the shelf engine has to go
I measured the shelf engine against all 104 tables in WT Wavetables/Filters (true |X_h|·h, harmonics within 60 dB of the
peak). RMS error:

| Tables | Error |
|---|---|
| Classic | 1-5 dB |
| Sweeping | 2-28 dB |
| Combs, Formants, Spectral, Chaotic | 10-28 dB |
| Color | 6-37 dB |
| Steps Odd, Steps Even, Bloom | over 50 dB |

These tables are written one harmonic at a time. The engine's 48 smoothed points and 1/3-octave shelves can't represent them.

### The filter, from the frame
- **Construction.** Take one period of the frame's derivative (spectrum X_h·jh, with the table's own phase) and play it as an FIR. Its length is L = sr/F samples, F being harmonic 1's Hz.
- **Accuracy.**
  - At every harmonic: 0.0 dB on every table type.
  - Between harmonics: 0.1 dB (Fat Q) to about 2 dB (combs, formants).
- **Rejected variants.**
  - Minimum phase: up to 8 dB off on sparse tables.
  - Truncating to 1-2k taps: 5-22 dB off. The full period is needed: 4800 taps at F = 10 Hz, 48000 at 1 Hz.
- **Build route.**
  - Cache the 128 Position frames. Build a band-limited period of 8192 points (one inverse FFT) and read it at L points with Catmull-Rom.
  - Error: 0.0-0.3 dB median, against the exact construction.
  - Weighting the last tap by the fractional part of L cuts the notch error at F 37 Hz from 12 dB to 2.5 dB.
- **Known errors.**
  - At F of about 1 kHz (L about 50 samples), notches are still up to about 20 dB shallow. An exact least-squares design for short L would fix that cheaply.
  - Below harmonic 1, at F 1 kHz, there's a dip of up to 10 dB (DC versus harmonic 1's phase).
- **Above harmonic 1023.** Continue the last 32 harmonics' slope and group delay, so highpass tables stay open at low F.

### Resonance as contrast
db + r·(db − mean over ±0.5-1 octave), then renormalize:
- **Fat Q at 50%:** the corner rises about 5 dB over the passband (-3 dB width 43 → 26 harmonics).
- **Combs and formants:** teeth stand out by another 20-60 dB.
- **Tilt (smooth):** unchanged.

Open choice: renormalize to 0 dB, or let peaks rise above the passband the way synth resonance does.

### Engines considered
Costs are flops per sample per channel, at F = 10 Hz (default) / 1 Hz. The current engine is about 400.

| Engine | Latency | Still | While Frequency sweeps | Notes |
|---|---|---|---|---|
| Direct FIR | 0 | 9.6k / 96k | same | too heavy below F ~ 100 Hz |
| Frequency-sampling bank (sliding DFT + comb) | 0 | 8k / 8k | same; any modulation is free | cost scales with the number of harmonics; marginally stable; rejected |
| STFT multiply | ≥ 85 ms | ~150 | ~150 | latency rejected |
| Uniform partitioned (UPOLS), B 256, rebuild + crossfade every 512 | 256 | 243 / 1.6k | ~1.5k / 7k | simplest; cost jumps while sweeping |
| Non-uniform partitioned (128/512/2048) | 128 | 380 / 550 | ~1.1k / 4k | as UPOLS with a cheaper tail |
| Time-warp: fixed period of M points convolved at rate M·F, input and output resampled | ~150-256 | ~760 / ~1.1k | same: F sweeps need no rebuild | M per octave; mip switch is a benign crossfade |

### Sweep check (F 6 → 19.5 Hz in 1 s, saw at 220 Hz)
- **Held after the sweep:** both engines match the static filter (0.03-0.16 dB).
- **During the sweep:** both drift 4-10 dB from the momentary static response. That's inherent: the filter's ~100 ms memory spans part of the sweep.
- **Loudness steps between 85 ms frames:**
  - Fat Q: 0.3 dB for every option.
  - Combs and formants: 1.6-2.8 dB with time-warp or rebuilds every 256-512; 2.1-4.1 dB with rebuilds every 1024. So rebuilds every ≤ 512 are needed.
- **Instant rebuilds.** Comparing harmonic levels with a filter rebuilt every 4 samples: 256-sample rebuilds were off by a median of 3-5 dB, 1024 by 9-13 dB with loudness dips.

### Platform notes
- Nitro has SIMD vectors (VectorType, ShuffleVector, Add/MulReduce), so 4-wide multiply-adds are available.
- Nitro has no FFT, so I would write a real radix-2/4 FFT. Bitwig's nitro-std includes fft/stfft but is encrypted (not used).
- The Nitro atom has an fft_order setting with no known source-level use. It would need a probe.
- Bitwig has a fixed-latency component (processing_delay_placeholder_component: delay_in_samples, include_block_size). EB Strip carries it with delay 0; a nonzero delay is unproven.
- Memory: 128 frames × 2048 = 262k floats (the cache now is 6144). Large Nitro arrays are unproven.

## Rev 4: time-warp engine, Python reference (2026-12-13; the user chose time-warp; Stretch dropped)

`source/ref.py` and `source/test_dsp.py` now hold the new engine. The shelf version is backed up in the session
scratchpad (shelf-engine/). The Nitro, spec, panel and build are unchanged: the installed device is still rev 3.

### The engine
- **Readout.** The cache holds the 128 frames themselves (128 × 2048 points), stored by the point the scan asked for.
  - A late LFO shifts a frame by one point: a delay of 1/(2048 F), 49 µs at the default.
  - A re-read frame counts as changed only if some point moved by more than 1e-6. That bumps the step's version, which triggers a rebuild.
- **Kernel.** Built from the frame at Position (linear between the two cached steps):
  1. X = FFT; C_h = X_h · j h for h 1..1023.
  2. dB with the loudest at 0, floored at -110.
  3. Invert (quietest at 0), then Depth (scale).
  4. Resonance: contrast t + 2·res·(t − mean over ±0.75 oct). Peaks rise above 0, like synth resonance.
  5. Clip to -96..+24 dB.
  6. Keep the table's phase.
  7. Past 1023: the last 32 harmonics' slope (falling only) and mean phase step.
  8. DC = |H_1|.
  9. irfft at M, then partitioned in blocks of B = 256 (rfft of 2B with B zeros).
- **Fast rate.** M = the smallest power of two ≥ sr/F, from 64 to 65536. The fast rate is M·F, between 1× and 2× sr.
  - In: 24-tap Kaiser-windowed sinc, cutoff 0.88 of Nyquist, 512 phases (linear between them).
  - Out: 16-tap sinc at the fast rate.
  - Each output time crossed between two fast samples records its fast position, so the way back retraces the way in exactly.
- **Convolution.** Uniform overlap-save with a frequency-domain delay line.
  - A rebuild (at most every 512 samples, when Position, Depth, Resonance, Invert or a step's version changes) crossfades old to new kernel over 2B fast samples.
- **Octaves.** When M·F/sr leaves 1.03..1.97, a second engine at the new M starts. Its history comes from the input ring (P FFTs), it runs for LATENCY samples, then crossfades in over 256 samples.
  - The old engine's ratio is held within 0.9..2.2 meanwhile.
- **Fixed latency.** 24/2 + ceil((B + 8)/0.9) + 2 = 308 samples (6.4 ms at 48 kHz) at every Frequency. The dry path is delayed to match.
- **Unchanged:** Frequency is smoothed on its log over 10 ms; auto gain, safety saturator, mix and output work as before.

### Checks (test_dsp.py, all pass)
- **readout:** cache = frame (exact, LFO latency 0 and 1).
- **swap:** new table within 4 windows, versions bumped.
- **morph:** after a Position jump and one rebuild, the response is the new frame's (0.00 dB).
- **passthrough:** a silent table returns the input delayed by exactly 308 samples. With band-limited noise: -73 dB at F 1, 10 and 700 Hz, and while sweeping 3 → 300 Hz in 0.19 s through six engine switches.
- **response:** impulse at -60 dBFS, harmonics h·F up to 16 kHz with targets above -50 dB:
  - Tables: Fat Q LP and HP, Mega Comb, Bright Vowels, Steps Odd, Tilt.
  - Settings: F 2, 10, 37 (Resonance 0.5), 180 (Invert), 900 Hz (Depth 0.5).
  - Median error 0.00-0.43 dB. The worst single harmonics (up to 10 dB) are notches next to +24 dB Resonance peaks, about 70 dB under them.
- **levels:** auto gain keeps noise within 0.3 dB.

### Findings along the way
- **Aliasing.** A 16-tap input interpolator cut at Nyquist leaks its transition band above 24 kHz into the fast rate. Bright tables (Steps Odd: 100 harmonics at 0 dB up to 1023) then fold it back about 55 dB down.
  - Cutting at 0.88 with 24 taps fixes it, at -2.5 dB at 20 kHz.
- **Position quantisation.** The 128-step cache blends steps linearly. On 256-frame tables with hard steps (Steps Odd), Position 50% plays a blend of frames 127 and 129, not frame 127.5. This was already so in rev 1-3.

### CPU model (flops per output sample, stereo, scalar; the shelf engine was about 800)

| F (display) | M | still | knobs moving |
|---|---|---|---|
| 1 Hz (20) | 65536 | 6.2k | 23k |
| 1.5 (30) | 32768 | 2.6k | 10k |
| 10 (200, default) | 8192 | 1.6k | 4.1k |
| 50 (1 k) | 1024 | 570 | 1.1k |
| 1000 (20 k) | 64 | 600 | 1.0k |

- Frequency sweeps cost only the "still" column.
- Nitro's 4-wide vectors should cut the multiply-adds about 3×.
- Non-uniform partitions would cut the low-F end most.

### Open for the Nitro port
- **FFT:** a real FFT in Nitro (none exists there).
- **Memory:** about 1.3 M floats at M = 65536. Large Nitro arrays are unproven.
- **Latency:** reporting 308 samples through the placeholder component; a nonzero delay is unproven.
- **Display:** Resonance peaks above 0 dB can't show yet (codes cover 0 to -126). The display could show the true per-harmonic curve.
- **Spec:** drop Stretch; add Resonance.

## Rev 4 in Nitro (2026-12-13)

`source/wavefilter.nitro` is now the time-warp engine of `ref.py`. Stretch is gone and Resonance is added. The device
reports its 308-sample delay through a `processing_delay_placeholder_component`; probe 2 showed that Bitwig
compensates it to the sample.

**How the work is spread.** Nothing heavy runs in a single sample:
- **Kernel rebuilds** are a job: frame, curve, shape, H, the M-point inverse FFT, then the partition FFTs. The job
  gets 1024 work units a sample, where a unit is about one butterfly. A rebuild takes about 20 ms at M = 65536 and a
  few ms at the default Frequency.
- **A new engine** (next octave) fills its convolution history in the background, newest block first, 32 fast
  samples a sample. It starts crossfading in 324 samples after that history is complete.
- **The input ring** is cleared over 12 samples after a reset.

**Memory**, in floats (about 1.26 M, against the 1.05 M probe 2 ran):

| Item | Size |
|---|---|
| Frame cache | 262144 |
| Input ring | 2 × 98304 |
| Convolution history | 4 × 98688 (384 partitions) |
| Kernels | 2 banks × 2 × 65792 |
| FFT work | 2 × 32768 |

Engines at even log2 M use history partitions 0–255 and odd ones 256–383. Neighbouring octaves never collide.

**64-bit where it matters.** The frame's FFT and the curve's phasors are f64. In f32, the phase slope measured at
harmonics 992–1023 is noisy. Extrapolated to M/2, that noise cost 27 dB of accuracy at F = 1 Hz (−46 vs −73 dB).

**Two changes, in `ref.py` as well:**
- The kernel's Nyquist bin continues the last bin, as its magnitude made real, instead of being 0. A zero there put a
  −38 dB ripple between the harmonics at M = 64.
- `latency()` is 308 at every sample rate. The engine never runs slower than RHO_MIN. Above 59 kHz, the lowest
  Frequencies are clamped.

**Readout fix.** A step counts as read only if all 2048 points arrived in order in one window. Before this, a window
cut by a reset was marked valid with holes in it, and the test harness caught a wrong kernel from such a frame.

**Testing the Nitro itself.** `design/nitro_c` translates the device's Nitro to C (`../common/nitro2c.py`), builds it with a
harness that stands in for the scan and the LFO (`build.sh`), and runs `test_nitro.py`:

| Test | Result |
|---|---|
| Flat table (band-limited saw), F 1 Hz to 1 kHz | −72 to −74 dB from a pure 308-sample delay |
| Every knob moving for 6 s (octave switches, rebuilds, crossfades, Invert flips) | −72.5 dB worst half second |
| Real tables vs `ref.py` (Fat Q Lowpass at 10 Hz and at 1.2 Hz with Resonance 100%, a comb, a formant) | −75 to −105 dB |

The C build also ran clean under AddressSanitizer. `design/render_display.py` now draws the panel from the device's
own display output.

**Not yet known:**
- CPU and behaviour in Bitwig: the burst when a block lands at M = 65536 while a kernel crossfades; rebuild cost at
  low Frequency.
- Whether 1.26 M floats load as well as probe 2's 1.05 M.

**First live test: no audio.** Bitwig's log showed `Undeclared identifier: "atan2"`, so the Nitro never compiled. The
local compile check only parses, so it passed. `angle()` now does the same job with `atan`.
`../common/check_calls.py` checks every call against the runtime's math builtins, read from Bitwig 6.1.10's
`com.bitwig.nitro.CallExpression`:

`acos asin atan cbrt ceil cos cosh exp exp10 exp2 floor fmax fmin fmod hypot log log10 log2 pow round sin sinh sqrt
tan tanh` and `fabs`.

Bitwig's own compile errors are in `~/Library/Logs/Bitwig/BitwigStudio.log`, under `Error compiling nitro atom code`.

**Second live test: still no audio.** This time the log said `Undeclared identifier: "atan"`. The patchbay-mods docs
list `atan` as safe at runtime, but no shipped device calls it. Bitwig declares it unlike the maths functions that do
work.

The device now calls only built-ins that shipped devices use, on f32 values: `fmax fmin fabs exp log log10 sqrt sin cos
floor`. Everything else is in arithmetic:
- f64 `sin64`, `cos64` and `atan01` (Taylor series with range reduction, about 1e-16);
- `lg2(x) = log(x) / ln 2`;
- f64 square root as an f32 `sqrt` plus one Newton step.

Following the docs' other traps:
- the 24 local names that were declared twice in one function are renamed (`check_locals.py`);
- the `freq` port is read once.

Offline results are unchanged.

## Rev 5: Phase chooser (2026-12-13)

**The phasing in the first live bounce.** With Fat Q Lowpass the device worked, but the filter used the frame's own
phase. That table's sawtooth jumps mid-cycle (point ~1025 of 2048), so the impulse response came half a period late,
and Bitwig was never told:

| Frequency | Extra delay |
|---|---|
| 1 Hz | 500 ms |
| 10 Hz | 50 ms |
| 1 kHz | 0.5 ms |

Mixed with the dry signal (Mix, and the first engine's fade-in) it combed. While Frequency moved, the delay moved
with it. The offline tests missed it: their sawtooth jumped at point 0.

**Phase chooser** (`PHASE`, value_inport i32 `phase`, beside Invert and Auto Gain):

- **Min Phase** (default): the shaped curve with its minimum phase, the phase a normal filter with that curve has.
  - The real cepstrum is taken on the full 65536-point grid (the curve plus its extension past harmonic 1023): log
    magnitude, the existing inverse FFT, fold, a forward FFT, exp.
  - Every kernel size takes its bins from that grid. Neighbouring octaves' engines therefore have the same phases, and
    their crossfade can't notch. Computed at each kernel's own size, the phases differed between octaves.
  - Computed on the 2048-point table grid instead, it went acausal at large kernels: Tilt peaked at the end of the
    period.
  - Cost: two 32768-point FFTs per rebuild, about 14 ms of job time at 1024 units a sample.
- **Table Phase**: the frame's own phase, shifted so its response starts at 0 (`ref.onset`).
  - From the frame's biggest step, walk back over steps above 30% of it, then over the rise (same sign, above 1%), at
    most 64 points.
  - If it never moves, refine the peak with a parabola. A band-limited jump rings with alternating signs, so it stays
    put and comes out exact.
  - A causal filter's rise (Fat Q Lowpass, about 20 points) is walked over, so it doesn't wrap round.
  - Whatever the table has before the start wraps to the end of the period (Fat Q Lowpass: −21 dB of the energy sits
    past half a period).

**Tests:**

| Test | Checks |
|---|---|
| `test_dsp.py flat` | A sawtooth with its jump mid-cycle passes as a pure 308-sample delay in both modes |
| `test_dsp.py onset` | The response peaks within 3% of the period after the delay; with Min, under −20 dB of the energy past half the period |
| `test_nitro.py pass` | Both sawtooths, both modes, 1 Hz to 1 kHz: −72 to −74 dB |
| `test_nitro.py sweep` | Every knob and Phase flipping: −71.9 dB in the worst half second |
| `test_nitro.py ref` | Device vs `ref.py` on Fat Q Lowpass, Highpass, a comb, a formant and Tilt, both modes: −73 to −97 dB |

- `measured()` now starts 48 samples before the delay. A response that starts at once has the resamplers' symmetric
  ringing just before it, and cutting that off read as a 13 dB error at the bottom of a highpass.
- AddressSanitizer is clean with every knob and Phase moving, at 48 and 44.1 kHz.

## Rev 6: fast sweeps and table loads (2026-12-14)

Two problems from the AutoRave bounces: Screaming LP with fast Frequency automation, and loading a new table.

**Noise and clicks on fast Frequency moves.**
- **Cause:** each engine's convolution history went by the parity of log2 M: even sizes in partitions 0–255, odd
  in 256–383. A one-octave switch always changes parity. A fast sweep jumps several octaves at once (4096 → 1024,
  1024 → 256), so the new engine filled its history over the one still playing. The result was bursts and clicks
  at −25 dB above 12 kHz, at every such handover.
- **Fix:** a new engine takes the other end of the 384 partitions from the engine playing. At most one of the two is
  65536 (256 partitions); the other is at most 128, so they always fit.
- **Why the tests missed it:** `test_nitro.py sweep` uses a flat table, whose kernel has only its newest partition
  nonzero, so corrupted history never shows. The new `test_nitro.py jump` uses Screaming LP: rev 5 −41 dB, rev 6
  −85 dB above 12 kHz.
- **What's left:** extreme sweeps (6 octaves in 50 ms) still put about −45 to −57 dB above 12 kHz. `ref.py`, which
  hands over instantly, has as much (−45 dB). It is the resonance gliding with the filter: it belongs to the
  time-warp engine, not the Nitro.
- **Still true:** while a sweep outruns the handovers (each needs a kernel build), the engine playing is held at
  ratio 2.2 (or 0.9), so the filter lags. Tested clean at those ratios.

**Artifacts after loading a table.**
- **Cause:** the cache kept the old table's 128 steps, all marked read, until the background walk reached each one
  again: about 11 s. Moving Position into those steps played the old table's frames.
- **Fix (`ref.py` and Nitro):**
  - A step already read that comes back more than 0.01 different is a new table. The comparison also tries a
    one-point shift either way, so a late LFO never triggers it. Every other step is then marked unread, though its
    data stays.
  - A frame needs both steps around Position. Until both are read again, it blends the nearest read step below and
    the nearest above, by distance (`pick`). Failing that it uses the one there is, then the last read.
  - A kernel built from such stand-ins is rebuilt as each step arrives (`vcnt`).
  - The steps are chosen when the job starts, so a step read mid-job can't mix two choices.
- **Result (C build, Standard Four → Screaming LP, Position sweeping 0–100% in 3 s):** harmonic levels 4–6 dB from
  the settled filter while the cache refills, against 10–19 dB in rev 5, which drifted to the old table's levels.
- **Test:** `test_dsp.py stale`.
- **Unchanged:** the walk still takes about 11 s to reach every step; until then, Positions away from the steps
  already read are approximate.

**Checks:**
- `test_dsp.py all`: pass.
- `test_nitro.py`: pass, sweep, jump and ref all pass; ref is unchanged (−73 to −97 dB).
- AddressSanitizer: clean, including a run with a table swap and 6-octave jumps.
- Preflight: PASS.

## Rev 7: faster octave handovers (2026-12-14)

The rev 6 bounce matched the comparator in noise, but its loudness curve trailed by about 30 ms on fast Frequency
automation.

**Where a handover's time went** (rev 6, one octave up from 10 Hz):
- Frequency smoothing until the ratio leaves 1.03..1.97: a few ms, up to 16 ms.
- The kernel job: about 20 ms, of which the minimum-phase cepstrum (two 32768-point FFTs) was about 18 ms.
- History fill: M / 32 samples (5 ms at M = 8192, 43 ms at 65536).
- Warm-up plus crossfade: 324 + 256 samples (12 ms).

**Changes:**
- **The minimum-phase grid is kept.** H on the 65536-point grid (bins 0..32767, `hgr`/`hgi`, 65536 floats) is stored
  by every full Min Phase build. It doesn't depend on M, so a handover with nothing else changed (Position, Depth,
  Resonance, Invert, Phase and the cache steps as built) copies the new kernel's M/2 bins from it (stage 15).
  Otherwise it builds in full, as before. The copied kernel is identical to a full build, to the bit.
- **History fill:** 64 fast samples a sample (was 32).
- **Frequency smoothing:** 3 ms (was 10), in `ref.py` too. Stepped automation (steps of 128 and 512 samples) is as
  clean at 3 ms as at 10.

**Handover time** (from the Frequency step to the new engine fully in):

| Step | Rev 6 | Rev 7 |
|---|---|---|
| 10 → 22 Hz (M 8192 → 4096) | 36 ms | 15 ms |
| 2 → 4 Hz (M 32768 → 16384) | 51 ms | 23 ms |
| 200 → 440 Hz (M 256 → 128) | 47 ms | 17 ms |

On 6-octave triangle sweeps, the level error against `ref.py` (which hands over at once) fell from 1.2–2.5 dB to
0.3–1.0 dB.

**What a faster engine shows.** On the fastest triangle (6 octaves in 0.125 s), rev 7 puts −57 dB above 12 kHz, as
`ref.py` does: the resonance gliding with the filter. Rev 6 measured −85 dB there only because it lagged so far that
its filter nearly stood still. `test_nitro.py jump` now holds that case to within 3 dB of `ref.py`. The 6-octave jumps
case still needs −70 dB (rev 7: −86.5).

**Memory:** about 1.33 M floats (was 1.26 M).

**Checks:**
- `test_dsp.py all`: pass.
- `test_nitro.py all`: pass.
- AddressSanitizer: clean, with a table swap and 6-octave jumps.
- Preflight: PASS.

## Rev 8: the panel (2026-12-14)

Asked for after rev 7 was heard: Cutoff as the big knob in Hz, the knobs regrouped on cards, Auto Gain on by default,
the 3D table view, an FX slot.

- **Layout.** Two cards beside the display, each with its own fill (wavefilter_document.card_shader, the framework's
  backdrop with a colour per section): the filter (Cutoff big, Resonance and Depth below, Invert and Phase under
  them) and the table and output (Position, Mix, Output, Auto Gain).
- **Cutoff in Hz.** FREQ (identifier kept, so automation and presets still find it) is now 20..20000 Hz, unit 4 (HERTZ)
  on domain 7 (LOG): the ids of Bitwig's NumericUnit and NumericDomain enums, read from bitwig.jar with javap
  (classes fJ and fH in 6.1.10: unit NONE 0, PERCENT 1, DECIBEL 2, SECONDS 3, HERTZ 4, ...; domain LINEAR 0, DECIBEL 1,
  PITCH 2, LOG10 3, RECIPROCAL 4, CUBE_ROOT 5, PITCH_RELATIVE 6, LOG 7). The framework's log_domain default (1) is
  DECIBEL, not a log. Not yet proven live. wavefilter.nitro takes ln(Hz / 20) where it took freq * ln 1000. The
  display's Hz readout is gone (it overlapped the axis labels; the knob shows the value).
- **Auto Gain** defaults on.
- **3D table view:** use_3d_view on the wavetable panel item.
- **FX slot.** A nested_device_chain_slot (EB BlackStrip's recipe) after the filter, before Mix. Mix and Output moved
  to a new unit, mix.nitro, after the slot; it delays the dry input 308 samples itself (a fourth output on
  wavefilter.nitro is preflight's NITRO014 risk). Both branches go through a 308-sample latency placeholder, so they
  report the same latency; whether Bitwig pads the dry branch for a latent device in the slot is untested. Auto Gain
  is measured before the slot.
- **Test rig:** harness.c chains mix.nitro (an empty slot) and still takes freq as 0..1 (it hands the filter ln of
  20 * 1000^freq). With a flat table, Mix 0 matches the input 308 samples late to -152 dB.
- **Load fix.** The first rev 8 build failed to load ("Index 824 out of bounds for length 122"): Bitwig resolves
  object references in file order, and the slot referred to the note proxy, owned later in proxy_in_ports. The proxy
  is now owned inside the slot's connection, as the input proxy is.
- **PDC fix (attempt).** The second build loaded but Bitwig's PDC looped ("Graph keeps rewinding with changing delay
  100 times ... Aborting", "Delay = 0 (expected 31416)"): the only delay_compensation atom was the input's, shared by
  both branches. Each branch now has its own before mix.nitro. Untested live; the fallback is no parallel branches
  (the slot after Mix, mix.nitro removed).
- **PDC fix.** The per-branch attempt was replaced by polarity's Multiband FX-4 wiring (github.com/polarity/bitwig-devices,
  devices/multiband-fx-4): a 0-sample latency marker as the slot's input, the chain return straight into mix.nitro, the
  dry branch through one delay_compensation atom, and the 308-sample marker once, after the mixer.
- **Live test 2 (opened cleanly).** Cutoff showed infinity and moved nothing: a LOG-domain value is stored as ln(Hz)
  and shown as e^value, so 20..20000 stored as Hz overflowed. Now ln 20..ln 20000 (default ln 200), engine_domain LOG
  too (atek303, github.com/animatek/animatek-bitwig, documents engine_domain as what the Nitro receives); the Nitro
  takes freq - ln 20. The slot had no box: a component_display_panel_item (class 1704, Multiband FX-4's) bound to
  it now fills a fourth card on the right (extra_w 16, panel 131 wide).
- **Layout 2 (after live test 3).** Filter card: Position, Cutoff, Resonance, Depth as four NORMAL knobs (2 x 2),
  Invert and Phase below. Output card: the FX box at the top, Mix and Output small, Auto Gain as its icon only. build.py's
  place() moves every control to SPEC["rects"] and resizes knobs in SPEC["knob_sizes"] (replaces big_knob). Panel
  knob sizes (bitwig.jar enum qke): SMALL 1, NORMAL 0, LARGE 2, HUGE 3. The NORMAL cap (5.0, 3.4) is an estimate
  between SMALL (3.66, 2.17) and HUGE (7.57, 5.75): calibrate from a screenshot. Also fixed: a comment had swallowed
  "revision": 8, so the previous builds had device revision 1.
- **Layout 3: native look (after live test 4, beside V0 HAT).** The panel is now built as Bitwig's own devices and
  animatek's atek303 build theirs (wavefilter_document.native_panel; the framework's main_panel, the painted backdrop
  and build.place are gone): three framed sections (grid_panel_item, border 1, brightness 0; root brightness 1),
  controls relative to their section, titled knobs at LARGE size (2) 19 x 15 with knob style 2 and pie colour 999, a
  19 x 6 FX chain box at the top of the output column. The metal caps stay (asked for), at (9.5, 5.9) r 3.9, measured
  on V0 HAT's LARGE knobs in the screenshot.
- **Live test 5.** Nested in the display section, the table view no longer followed Position in 3D (its links were
  unchanged: data model the LFO, table_index the POSITION atom); it is back on the panel itself (spec panel["loose"]),
  over the section, as when it worked. Cap centre corrected to (9.3, 5.45) from the arc centre fitted in the screenshot.
  FX box 19 x 8 (V0 HAT's measures 8 units tall).
- **Live test 6.** Back on the panel, the 3D view still stood still while Position changed the sound. What every
  working build had and layout 3 dropped: the full-panel backdrop drawing (redrawn continuously). It is back as a
  transparent shader behind the sections, and the 3D view follows Position again (confirmed live): Bitwig redraws
  the table view only when something under it repaints. Keep a continuously drawn item behind it.

## Rev 9: own tables, presets, F1 help (2026-12-14)

- **Tables** (`source/tables.py` → `tables/*.wt`, float32, 128 × 2048). A frame is a saw through the wanted filter,
  X_h = H(h / 20) / (j h), minimum phase, so the device (which reads |X_h| h, harmonic 20 at Cutoff) sees exactly H.
  Read back through `ref.curve_db`: within 0.02 dB. Through the compiled Nitro at Cutoff 1 kHz the default table is
  lowpass −3.1 dB at 1 kHz then 12 dB/oct, bandpass centred at 1 kHz, highpass mirrored.
  - *LP-BP-HP 12dB* (the new default): the 2-pole state-variable morph, Q 0.707, numerator 1 → s/Q → s².
  - *Clean to Driven LP*: 12 dB Butterworth → 24 dB with +9 dB resonance, a little bass loss and a low-mid bump.
  - *Neuro Notches*: six −36 dB notches, spreading as they sweep 2.5 octaves up from 0.3 × Cutoff.
  - *Flanger Sweep*: a feedback comb, delay 2.5 → 0.4 ms at Cutoff 400 Hz.
  - *Formant AEIOU*: four cascaded formants (Peterson & Barney), true at Cutoff 400 Hz.
- **Table references** are name, path, MD5 (`#1299`) and size (`#23`): checked against factory Saw Softening.wt.
- **Tables travel inside presets.** A Poly Grid preset Bitwig saved with user tables showed how: the document is
  followed by a ZIP (the header's resources offset, hex characters 24-40, points at it) holding
  `wavetables/<file>.wt`; the file reference names that entry in `#3386`, leaves the package path `#3284` empty, and
  keeps an origin record in `#3387` (machine, user, original path: left out of ours). Nothing to install.
- **Presets:** `presets/make_presets.py` takes `templates/Init.bwpreset` (saved in Bitwig from rev 9), sets values
  and the embedded table, encodes, and appends the ZIP: Init (LP-BP-HP 12dB), Clean to Driven LP (800 Hz, Res 15%),
  Neuro Bass (250 Hz, Res 30%, Position 25%), Morphing Flanger (400 Hz, Res 20%, Position 30%), Formant Filter
  (400 Hz, Res 20%). All decode; each embedded table matches its reference's MD5 and size. Not yet loaded in Bitwig.
- **The device can't carry its own table** (rev 10 live test, with the user default moved aside): LP-BP-HP 12dB
  embedded in the `.bwdevice` the same way was ignored, with no log line, and the table came up as Bitwig's default,
  Standard Four. Only presets get their files unpacked. Rev 11 drops the embedding; the device's table is factory
  Saw Softening again (it loads anywhere and sweeps like a lowpass), and Init as the user default (or picked from the
  presets) gives LP-BP-HP 12dB.
- **Default Cutoff** 1 kHz (was 200 Hz: a lowpass default sounded closed).
- **F1 help (rev 10): the device brings its own.** `source/help.py` holds the texts; build.py writes
  `EB WaveFilter.help.properties` next to the device (and stops if a help ID has no text), and `build.sh --install`
  copies it beside the installed device. SenPi's *Devices: Framework Device Help* mod (fchorney/sp-bitwig-mods,
  needs Framework: Nitro Devices) reads `*.help.properties` from the framework's device folders, so the help no longer
  depends on eb-strip-console. Bitwig shows a callout only inside a group with a help ID below the root, which
  eb-strip-console used to supply by offering the root: the three sections now carry `eb.wavefilter.display`,
  `.filter` and `.out` (no callout of their own), and the table view is back inside the display section (rev 8 moved it
  out while chasing the 3D view standing still; the backdrop drawing was the fix). The table view and FX box carry
  `.table` and `.fx`; the spectrum's ID is empty so the display has one callout; callout sides go by section
  (`callout_sides`).
- **Live test 1 (rev 9 presets):** the presets loaded but the table wasn't found: Bitwig looks for
  `wavetables/<file>.wt` in the project's temp folder, and nothing had been unpacked there. In bitwig.jar, `TOd`
  unpacks a document's ZIP only when field `byo` or `Nr` is set; those are the preset body's `#5155` / `#5386`, True in
  Bitwig's own preset with user tables and False in ours (copied from a template without). `Xh` then unpacks each
  entry whose name matches a file reference's `#3386`, checking size and MD5. make_presets.py now sets both.
- **Default preset on insert** (bitwig.jar `OMF`): Bitwig first loads the user default,
  `<user library>/.settings/devices/<device UUID>/Default.bwpreset`, then a factory `Default.bwpreset` under the
  app's own `device-settings/<id>/` (part of Bitwig's install; not ours to touch). Its absence logs "Default factory
  preset missing for device …". So Init opens automatically once it's the user default; a release could ship it at
  that path inside the library layout of the zip.
- **Framework Device Help on this Mac (2026-12-14).** SenPi's mod has no release (so it isn't in the Launcher's
  catalog), and its source names Bitwig macOS 6.1.4. Built locally in `~/dev/_scratch/thirdparty/framework-device-help-6.1.10`
  (outside every repo): `zgD.cfM` → 6.1.10 `mtq.sxw(String, Object[])` from Patchbay's macos-6.1.4__macos-6.1.10
  remap. As written its return wrapper read the key argument, which fails Patchbay's deep verification on 6.1.10
  (`DEEP_VERIFY_FAIL mtq … Bad local variable type`: the method's last branch target has a frame without that local;
  Bitwig wouldn't start). Split into an ENTRY hook that keeps the key in a ThreadLocal and a return wrapper that reads
  it: `PREPARE_OK` with all 15 of the Launcher's enabled mods (checked on a copy of the install). Installed by hand into
  the Launcher's install. Worth offering the fix upstream.

## Rev 12: lessons from EB TableShaper, and its look (2026-12-16)

EB TableShaper's DSP work is mostly against aliasing in a nonlinear curve (oversampling, Quality, ADAA, steeper
half-bands, DC blocker, a scan window that doesn't wrap): none of it applies to a linear filter. Three things did:

- **Safety knee +6 dBFS** (was −6 dBFS). The old tanh coloured every clean signal above −6 dBFS, which resonant
  presets and Auto Gain reach easily. Now TableShaper's: untouched to +6 dBFS, then KNEE + KNEE tanh((|v| − KNEE) /
  KNEE) towards +12 dBFS, slope 1 at the knee. `test_dsp.py headroom`: a flat table passes 0 and +5.5 dBFS sines as the
  input delayed (−101 dB); `levels` unchanged.
- **Cutoff smoothing: three 4 ms one-poles on its log** (was one of 3 ms; `ref.F_POLES`, `F_TIME`). A saw at 110 Hz
  through LP-BP-HP 12dB, Cutoff 300 Hz → 3 kHz in 0.5 s, energy off the harmonics (TableShaper's measure):

  | Smoothing | smooth sweep | 512-sample steps | 128-sample steps | follows to (−3 dB) |
  |---|---|---|---|---|
  | 1 × 3 ms (rev 11) | −64.5 dB | −52.0 dB | −64.1 dB | 53 Hz |
  | 3 × 2 ms | −64.5 | −56.8 | −64.5 | 41 Hz |
  | 3 × 4 ms (rev 12) | −64.6 | −63.8 | −64.6 | 20 Hz |
  | 3 × 7 ms (TableShaper) | −64.6 | −64.6 | −64.7 | 12 Hz |

  About 9 ms more lag on an octave handover than rev 7's 3 ms.
- **Mix and Output smoothed** (found comparing; TableShaper has the same gap): three 2 ms one-poles each in
  mix.nitro, and in `ref.py`. `test_nitro.py steps`: Output in 0.5 dB steps every 512 samples, the largest one-sample
  change is 0.003 of a step (it was the whole step).

**Look** (TableShaper's): black under the 3D table view and under the response display (`ground.sksl`, one opaque
drawing, `GROUND`, shown by two panel items; their help IDs are cleared after help_ids); the response curve a white
line with a faint glow and no fill, the 0 dB line dark grey (0.22); Bitwig's spectrum of the output purple
(`color#6577` 5: the display colour enum `Lpr` in 6.1.10 stores RED 0, ORANGE 1, YELLOW 2, GREEN 3, BLUE 4, PURPLE 5,
WHITE 6, BLACK 7 by id). Unproven: whether the native display paints its own grey over the black (its brightness 3 is
`DISPLAY`; the enum `SmY` has no transparent value), and whether 5 is purple (the id) rather than the 6th entry.

Checks: `test_dsp.py all`, `test_nitro.py all` (pass, sweep, jump, ref −73…−97 dB as before, steps) pass;
`check_calls`, `check_locals` OK; `BUILD_OK`; preflight PASS (NITRO007, NITRO026 advisory as before).

**Live test (rev 12):** the black grounds and the purple spectrum (colour 5 is PURPLE) showed, but the curve was still
yellow with its fill. A preset carries its own copy of the device's drawings, shaders included, and Bitwig uses the
preset's for the drawings it has (PANEL_DRAWING: rev 10's yellow) and the device's for new ones (GROUND). Every
preset, and the Init default, came from the rev 10 template. The user saved a new Init from a fresh rev 12 device
(the default moved aside meanwhile); `presets/templates/Init.bwpreset` is that, and the five presets are rebuilt from
it. So: **any change to a shader needs a new template and rebuilt presets** (RELEASING.md's step 3 says so for panel
changes). Also seen: two "failed to compile skia shader: missing 'main' function" per insert with the old presets.

## Rev 13: robustness and Auto Gain, from the EB 1.0 lessons (2026-12-21)

Sound fixes only: same controls, panel and shaders, so presets and saved projects need nothing. Checked in Bitwig 6.1.10 by ear (2026-12-21).

- **A NaN or infinite input sample** becomes silence (the EB 1.0 units' guard, in wavefilter.nitro and on both of
  mix.nitro's inputs). Rev 12's filter recovered, but Auto Gain's followers kept the NaN and left the device about 20 dB
  too loud for good.
- **Auto Gain's followers always run.** Stopped while it was off, they came back with an old level: 12 dB off after a
  Cutoff move, still 2 dB off after 0.6 s.
- **The Auto Gain button glides** over 30 ms (it jumped by the whole make-up, 18 dB on a 200 Hz lowpass).

Tests: `test_nitro.py finite` and `autogain` (both fail on rev 12); everything else as before. The Grid module (rev 2)
uses the same Nitro.

## Rev 14: dB knobs showed NaN (2026-12-21)

Bitwig showed NaN on dB knobs below 0 (live, 2026-12-21; released versions too). They had unit DECIBEL on the LINEAR
domain, where Bitwig appears to take the value for a gain and show 20 log10 of it. Now domain and engine domain are both
DECIBEL (1), as Filar's Output (polarity/bitwig-devices, tests/test_filar.py): `decibels()` in the document builders.
Stored values and what the Nitro receives stay in dB. Origin 3: the knob's arc starts at the default, 0 dB.
Here: Output, and the Grid module's (rev 3) Input. No change to the sound. Tried in Bitwig 6.1.10 (2026-12-21): works.

## Rev 15: loading a table while playing (2026-12-21)

Tried in Bitwig 6.1.10 (2026-12-21): sounds good. No new controls; presets and saved projects need nothing. Two faults, measured in the C build with music
playing, five pairs of our tables, many scan positions:

**1. A click, Auto Gain on or off.** Clean to Driven LP -> Formant AEIOU: -21 dBFS above 5 kHz, as loud as the music, in
half the runs; the tables have -80 there. Bitwig switches tables in the middle of a pass, and the pass, half old and
half new, was written over the step being played: the break between the halves is a filter that is wide open. (With the
load exactly between two passes: no click.) Now, as EB TableShaper:
- a pass is read into a spare buffer (`rbuf`) and copied to the cache only when complete, never while the kernel job
  reads a frame;
- the pass that finds a new table is dropped, and all steps become stale (valid 0.6). The old table's frame plays until
  a new step within 8 of Position is read, or three steps are; it never goes back to the old table after that.
  The new table comes in one or two passes later than before (`test_dsp.py swap`: six windows, was four).

What's left above 5 kHz: -68 dBFS.

**2. Auto Gain kept the old table's gain** until its 0.3 s follower caught up. When a kernel is built from or to a frame
standing in after a change, the job now also takes a spectrum of the last 16384 input samples (jst 16-18, about 200 samples
more) and works out how much of it the new curve passes; the output follower goes there, timed with the kernel's
crossfade as it comes out (308 samples after its input).

Output level against the input's, 0.7 s after a load, Position still / sweeping:

| Load | Rev 14 | Rev 15 |
|---|---|---|
| LP-BP-HP 12dB -> Neuro Notches | -2.2 to +4.6 / -4.9 to +5.9 dB | -0.6 to +1.3 / -0.7 to +4.4 |
| Neuro Notches -> LP-BP-HP 12dB | -6.0 to +1.8 / -6.3 to +2.9 | -0.9 to +0.6 / -2.8 to +0.3 |
| Clean to Driven LP -> Formant AEIOU | -21.2 to +0.1 / -21.4 to +1.5 | -0.8 to +0.9 / -2.0 to +2.3 |
| Formant AEIOU -> Flanger Sweep | -0.2 to +11.7 / -4.0 to +12.1 | -0.8 to +1.6 / -2.7 to +1.1 |
| Flanger Sweep -> Clean to Driven LP | -2.5 to +6.0 / -3.9 to +5.6 | -0.4 to +0.8 / -1.8 to +0.3 |

ref.py has the new step choice but not the level move (its Auto Gain follows only). Tests: `test_nitro.py loadclick`,
`loadlevel`; the harness starts the scan at a chosen place. Address and undefined-behaviour sanitizers: clean over 14
table changes.

Grid module (rev 4): the module that ships runs this file unchanged, so it has both fixes. In the Mono/Poly study
variants (not shipped) both engines get the click fix and Mono the level fix; Poly doesn't (its kernels come from a
shared bank, not a job per voice), so there Auto Gain still takes up to 0.7 s after a load.

Released as 0.9.2 (revs 13-15), Grid module 0.1.1 (rev 4), 2026-12-21.

## Rev 17: constants once, display every 16 samples (2026-12-29)

No change to the sound: bit for bit the same as rev 16 at 44.1, 48 and 96 kHz, standing still and with Cutoff, Position, Mix, Output
and Auto Gain moving (C build). The smoothers' rates are worked out at init and when the sample rate changes; the exponentials of
Cutoff and Output only while those move. The response display works out one of its 30 bands every 16 samples instead of every sample,
so a whole new curve takes 10 ms at 48 kHz (was under 1). C build: 89 ns a sample became 81 standing still, 154 became 148 with
Cutoff moving. Grid module rev 5: the same Nitro.
