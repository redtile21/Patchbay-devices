# EB WaveFilter and EB TableShaper as Grid modules: design

**Status:** 2026-12-17. **0.1.0 is monophonic (the user: "Ship it mono")**: after P2-P14 (`probe/P2.md`) every polyphonic form overran the deadline live under Cutoff automation from 4 voices (P14: Mono 16.8 ms, Poly 21.2 ms of 10.67), and offline timings didn't predict Bitwig's peaks. The module runs the device's filter (`../source/wavefilter.nitro`, unchanged) once for the whole Grid, every atom `is_polyphonic` false (P4's form): FX Grid, or a Poly Grid in Mono voice mode (a polyphonic Poly Grid passes it no audio). Polyphony moves to "Later"; the Mono/Poly work (`gen_poly.py`, `poly_ref.py`, `study/`) stays for that. M1 built: face, Inspector, F1 help (`help_grid.py` -> `help.properties`, beside the module as Bitwig's own modules have it); gate: everything passes but the two known GRID001/GRID002. Next: live test M1, then EB TableShaper Grid.

## What it is

Both devices become **Grid modules** (`.bwmodule`) for Bitwig's FX Grid and Poly Grid. The sound is unchanged: the
modules run the devices' own Nitro files (`source/wavefilter.nitro`, `scan.nitro`, `mix.nitro`) unchanged. What's new
is everything around them: jacks, the Grid's sample rate, a small face with Bitwig's table view, and the Inspector.

- **In Bitwig** the modules are called **EB WaveFilter** and **EB TableShaper**, like the devices (decided
  2026-12-16). WigTable keeps working: it picks Filter or Shaper mode from "WaveFilter" / "Shaper" in the name
  (`contracts.md`).
- **The file names differ: `EB WaveFilter Grid.bwmodule`, `EB TableShaper Grid.bwmodule`.** The Launcher identifies a
  device by its file name: the README row's link text and `previews/<file name>.png` (`check-launcher.py` line 114,
  `kb/08`). `EB WaveFilter.bwmodule` beside `EB WaveFilter.bwdevice` would share one README name and one preview
  (`previews/eb-wavefilter.png`), so the module would show the device's description and picture. Bitwig shows the
  name inside the file (`device_name`), not the file name.
- Creator Elodea Blackstar; new UUIDs, `module:<uuid>` as the document's `device_id` (bo's notes: without the prefix
  the library indexer crashes); Bitwig 6.1.10, macOS first.

## Features

**0.1.0**
- Audio In and Out jacks. Modulation jacks with an amount knob each, as on Bitwig's own modules (Low-pass LD's small
  knobs beside its jacks): WaveFilter **Position** and **Cutoff**; TableShaper **Position** and **Drive**.
- Face: Bitwig's table view (browse, drag and drop, WigTable's *Open in WigTable*) and the main knobs.
- Inspector: everything else (WaveFilter: Invert, Phase, Auto Gain, Mix, Output; TableShaper: Tone, Quality, Auto
  Gain, Mix, Output).
- FX Grid. Poly Grid per voice **if the probe shows it's affordable** (see Polyphony); otherwise one shared instance
  (monophonic) in 0.1.0.
- F1 help on every control and jack.

**Not in the modules**
- The FX slot: in the Grid you patch modules after it instead.
- The response and transfer-curve displays: no room on a Grid face, and each is a Nitro unit of its own.

**Later**
- More jacks (Resonance, Depth; Bias, Spread), if asked.
- Polyphony (per-voice filters in a polyphonic Poly Grid): not affordable live as the device's filter per voice (`probe/P2.md`, P2-P14). A later try would measure in Bitwig first, one component per probe, and likely needs a lighter filter for Poly (e.g. a Cutoff floor).

## How it works

```
 In jack (Grid rate, 4 frames/call)
   └─► down.nitro: 4x → project rate (half-band pair x2) ─┐
                                                          ▼
 knobs + jacks × amounts ─► ctl.nitro ─► scan.nitro ─► wavetable_lfo_atom (table view)
                              │               └─ sync ─┐        │ Out
                              └─────────────────────►  wavefilter.nitro (unchanged) ─► mix.nitro (unchanged, Mix/Output)
                                                                                         └─► up.nitro: → 4x ─► Out jack
```

| Part | How | Copied from |
|---|---|---|
| The module document | `generic_module` (1904) root, metadata `application/bitwig-module`, `sort_order` −9..9; jacks `audio_destination_atom` (2002) / `audio_source_atom` (2000); knobs `decimal_value_atom`, toggles, choices; Nitro atoms (1721) in `child_components`. | polarity `grid-modules/audio-buffer/build.py`, `devices/common/grid_module.py`; bo `tools/device-gen/gridmod.py` |
| The Grid's rate | The Grid runs at 4x the project rate: each call carries 4 stereo frames (`f32<2>[4]`, 8 lanes), and every path must write all 8. Our DSP is written for project rate, so a Nitro unit converts down to one frame per call, the devices' units run unchanged, and a second unit converts back up. | bo Convolution (`bo-bitwig/modules/bo-conv/source/conv_down.nitro`, `conv_up.nitro`, `build_bo_conv.py`): the same down/up around a native atom; the filters are ours: the HIIR half-band pairs of `EB Enhance/source/halfband.py` (its 4x cascade), checked in `ref.py` |
| The table | Bitwig's wavetable LFO (`wavetable_lfo_atom`, 4780) and its view (`wavetable_panel_item`, 3767), played by the device's scan unit, as in the device. In a Grid a native atom's channel mode PARENT means 8 channels, so the atom is set to STEREO (or MONO) explicitly and sits on the project-rate side. | `EB WaveFilter/source/wavefilter_document.py` (`table`); bo Convolution's `channel_count` STEREO note. **No third-party module embeds a wavetable atom: probe P1.** |
| Knob + jack | Each jack is an audio jack; Nitro adds jack × amount to the knob, once per call (left lane). Position: 0..1 added and clamped. Cutoff: the jack in Bitwig's pitch units (1.0 = 120 semitones), added to ln(Hz) as semitones. Drive: in dB (amount knob ±24 dB). An unpatched jack reads 0. | bo EQ1 (`modules/bo-eq1/source/bo_eq1.nitro`: `offs = key + freq_mod * freq_in[0][0]`); Bitwig's table index module (`grid/lfo/grid_wavetable_lfo_table_index`: knob + table × table_mod, clamped 0..1) |
| Amount knobs on the face | The port panel item's `related_attenuator` points to its amount knob, as Bitwig's modules show them. | bo EQ1 (`build_bo_eq1.py`) |
| Latency | A Grid module can't report latency: no published module does (bo's README, polarity's Sonogram "zero added latency"). WaveFilter's output is 308 samples late plus the converters (a few samples); TableShaper's 8 plus the converters. Mix stays in phase (`mix.nitro` delays the dry path, unchanged). A dry path patched around the module in the Grid will comb: the README says so. Probe P1 also tries the device's latency marker inside a module, in case Bitwig honours it. | measured in the probe |
| Polyphony | See below. | polarity Audio Buffer (`mono` state shared by all voices, rev 15) |
| Face and Inspector | Face 71 × 35 grid units (4 cells; first estimate): table view ~30 × 26, Position, Cutoff (large), Resonance, Depth, two amount knobs, jacks on the edges (`port_panel_item` 5 × 5). Inspector ≤ 39 units wide, fixed (PANEL025). | sizes from polarity Audio Buffer (71 × 35), bo modules (53/71 × 35); your screenshot's Wavetable module |
| F1 help | `help_id`, `help_location`, `tooltip_text` per item; `resources/EB WaveFilter/resources.properties` beside the `.bwmodule` (`module.x.desc`, `<key>.title`, `<key>.desc`). Texts from `source/help.py`. | polarity `Bitwig-6.1.7/resources/Sonogram/`, blueprint gate GRID004 |
| Build and gate | Blueprint project with `surface: "grid-module"`, profile `source-document`, `modulator_preflight.py --compiler-inputs`; `recallSafetyBySource` per Nitro file (the device's canaries). **Changed 2026-12-16 (P1 build):** the gate can't pass a module on macOS (GRID001 needs the semantic probe, which exists only for Windows 6.1.3/6.1.7) and accepts only Grid-rate ports (GRID002 on the converters' `f32<2>`). Widening it would mean rewriting its routing rules, not adding classes. So: every other check must pass (deterministic build, codec round trip, document lints, SkSL, Nitro recall lints), GRID001/GRID002 are reported as the two known failures, and `test_grid.py` plus the live probes stand in. The P1 build passes all the others. | blueprint `scripts/modulator_preflight.py` lines 204, 330; polarity `audio-buffer/bitwig-project.json` |

## Polyphony (you asked to investigate)

In a Poly Grid every voice runs its own copy of each polyphonic atom. Per copy today:

| | Table cache (shared-able) | Per-voice state | CPU |
|---|---|---|---|
| WaveFilter | 262144 floats (1 MB) | ~200 k floats (0.8 MB: the 98304-float input histories `xl`/`xr`, the filter) | one full device per voice: unmeasured |
| TableShaper | 266240 floats + 266240 doubles (3 MB) | small; 2x–8x oversampled shaper per voice | one full device per voice: unmeasured |

**What makes it possible:** Nitro's `mono` storage keyword shares state across all voices of one atom. polarity's
Audio Buffer (rev 15) keeps one 30-second recording in `mono` arrays and only per-voice playheads, after the per-voice
version crashed the engine. So:

- the scan unit and the wavetable LFO run once (`is_polyphonic` false), as Audio Buffer's display does;
- the table cache is `mono` (one copy, ~1–3 MB in all); each voice keeps only its filter or shaper state;
- every voice reads its own Position from the shared cache.

**What has to be true, checked before deciding:**
1. **The cache update is safe when every voice runs it.** If all voices write the same values into `mono` arrays
   (idempotent: `cache[i] = x`), it is. Counters or "step done" flags that each voice advances would run N times
   per frame. P2 reads the cache code for these; any that exist need one writer voice (Audio Buffer's writer claim).
   That is the one change to the devices' code this port might need, as a generated variant of the file, never an
   edit to `source/`.
2. **The cost per voice is acceptable.** P2 measures Bitwig's DSP load with 1, 4 and 8 voices.
3. **A voice that starts sees a warm cache.** `mono` state outlives voices in Audio Buffer (each new voice plays the
   take); the probe confirms it for ours.

**Decision rule:** if (1) needs only a writer claim and 8 voices of WaveFilter stay under ~25% DSP load on this Mac,
0.1.0 is polyphonic. Otherwise 0.1.0 is monophonic (all atoms `is_polyphonic` false: one instance after the voices
are mixed) and per-voice goes to "later".

## Mono and Poly (the user's decision, 2026-12-17)

An **Engine** chooser in the inspector: **Mono** (default) and **Poly**. The module is always polyphonic (a
non-polyphonic module is silent in a polyphonic Poly Grid, P4); the chooser picks the filter each voice runs.

- **Mono:** the device's filter per voice, unchanged and warm across notes (P6: matched the device, 2.25 dB). Exact,
  every control per voice. One voice costs one device; with Position modulated a voice is always rebuilding (5-13x its
  still cost, `study/RESULTS.md`), so many modulated voices overload.
- **Poly:** one shared bank of kernels, one per Position step (node) and octave, built by the device's own builder in
  the background by one writer voice; each voice blends the two nodes around its Position (`study/poly_ref.py`):
  - every block: `y = (1 - f) A + f B` across the block, A = the last block's pair at its weights, B = the pair now at
    the weights now, each one convolution with a mixed kernel. Two convolutions a block (one when nothing moved): the
    cost of the device's own kernel crossfade, flat. No per-voice rebuilds.
  - Position and Cutoff per voice, free to modulate. Depth, Resonance, Invert, Phase shared (the writer voice's
    values): a change rebuilds the nodes in use first (about 20 ms at 2048 units a sample), then the rest.
  - On a node Poly is Mono (-94 to -102 dB). Between nodes it blends filters where Mono blends frames: identical on
    smooth tables, different on tables that change sharply per step (Flanger Sweep 3-7 dB p95). The help says so.
  - Missing node: the nearest built one plays meanwhile (no gap); octave without nodes: stay on the current one.
- **Switching to Poly:** Mono keeps playing until Poly's nodes are built and its engines warm, then a crossfade.

Model checks (`study/poly_test.py`, all pass): on a node vs Mono; between nodes (smooth tables < 3 dB); Depth change
(matches Mono again after 20 ms, no clicks beyond Mono's); Position LFO 0.5 and 4 Hz (energy above 6 kHz within 6 dB
of Mono's once the bank is full; the first model's per-block weight step was zipper, fixed by the A/B formula); a new
note on a reused voice 60 nodes away (no gap; matches after 20 ms).

Memory: the bank's pool holds every octave (136 slots each: 128 nodes and 8 spares a replaced kernel waits in for
1024 samples): 2 x 17.9 M floats (143 MB), shared by the voices of one module. P12a/P12b (P6 plus a 64 / 256 MB
shared array) test whether Bitwig allows it.

In Nitro (`study/gen_poly.py`, generated from the device's file by `study/gen_variants.py`): two units per voice. **Mono**
(`wavefilter_grid_mono.nitro`) is P6 plus the Engine input: idle in Poly, except for 3 s after a switch from Mono; a
fresh start when it comes back. **Poly** (`wavefilter_grid_poly.nitro`) takes Mono's output as `alt` and plays it
until its own engine has run 0.9 s (its Auto Gain settled), then crosses over in 256 samples; after a switch to Mono it
keeps its own for 1 s while Mono restarts. A voice born in Poly plays dry for its first few ms (as the device before
its first kernel) and needs no Mono. The writer: one build at a time at 2048 work units a sample (cap 8192), looking
for work every 64 samples when idle.

## Risks (new, untested)

1. **The wavetable atom in a module** (P1): does it load, play, follow its view, take browsed, dropped and
   WigTable-opened tables inside a Grid? Does Position reach the view? Does WigTable see "EB WaveFilter" as a filter
   inside a Grid (`EditorSession.modeFor`)?
2. **The converters** (P1): transparent below the project's Nyquist (null test against a bypass), and no aliasing
   from the 4x side (the Grid's own output filter removes images above audio, per bo Convolution).
3. **Latency in a module** (P1): confirmed uncompensated, or a marker that works.
4. **Polyphony** (P2): above.
5. **The gate**: it can't fully pass a module on macOS or with project-rate ports (see "Build and gate"); the two
   known failures are reported with every build, everything else must pass.

## Contracts

- WigTable ↔ EB WaveFilter / EB TableShaper (`contracts.md`): unchanged tables, unchanged reading. Add: the modules'
  names keep "WaveFilter" / "Shaper"; P1 checks WigTable's *Open* and *Apply* on a module's view.

## Milestones (probes first; one live test each)

| | What | Offline checks | Live test (what to try, what to send) |
|---|---|---|---|
| **P1** | Throwaway `EB Grid Probe.bwmodule`: In → down → (pass-through) → up → Out; scan + wavetable LFO + view; Position knob and jack; a `mono` 262144-float array; a latency marker. | builds, gate passes (widened), `ref.py` null test of the converters | FX Grid and Poly Grid: load the module, browse a table, drop a `.wt`, *Open in WigTable*; Position knob and an LFO into its jack (view moves?); null test against a dry path (screenshot of a Grid scope / spectrum); `BitwigStudio.log` |
| **P2** | Polyphony: the WaveFilter core in the probe, polyphonic with the `mono` cache. | the cache code read for non-idempotent state; voice-safe variant if needed | Poly Grid, 1/4/8 held notes: DSP meter screenshots; first note after loading sounds filtered at once? → **poly or mono decided** |
| **M1** | EB WaveFilter (module): full face, jacks, Inspector, help. | `BUILD_OK`, gate PASS, `test_dsp.py` (unchanged) + converter tests | a fresh module next to the device on the same input and settings: same sound (polarity-flip null with the device, delays matched); every jack; F1 |
| **M2** | EB TableShaper (module), the same way (its own design file). | as M1 | as M1 |
| **M3** | Release: previews, README rows, the manual ZIPs, `RELEASING.md`. | `check-launcher.py --github` | Launcher Check |

## Where the files go

```
EB WaveFilter/grid/
  DESIGN.md          this file
  build.sh           builds EB WaveFilter Grid.bwmodule from ../source/*.nitro (unchanged) + the files here
  module_document.py the module graph (copied structure: polarity audio-buffer build.py, bo gridmod.py)
  down.nitro up.nitro ctl.nitro
  ref_grid.py        the converters in NumPy; test_grid.py
  probe/             P1/P2 (throwaway)
```
Built files: `Bitwig-6.1.10/EB WaveFilter Grid.bwmodule` and `Bitwig-6.1.10/resources/EB WaveFilter/`.

## M1 live test (2026-12-17)

`EB WaveFilter Grid.bwmodule` and its `resources/EB WaveFilter Grid/resources.properties` in
`~/dev/_scratch/eb-test-devices`. Restart Bitwig if it doesn't show.

| Try | Pass |
|---|---|
| FX Grid: In -> module -> Out, next to the EB WaveFilter device on the same input and settings (Driven Lowpass, the Cutoff automation) | same sound: bounce both |
| DSP graph with the Cutoff automation | as one device (no overruns) |
| Position and Cutoff jacks with an LFO each; their amount knobs | the view follows Position; Cutoff moves |
| Browse a table, drop a .wt, WigTable's Edit / Apply | loads and plays |
| F1 (help) over the face and the Inspector | each control's text |
| Poly Grid in Mono voice mode | plays |

### M1 live test 1 result (2026-12-17)

DSP max 3.1 ms (deadline 10.7), higher at low Cutoff as in the device. Against a dry bounce of the chord: Cutoff
matches the device while it holds still; while it moves, the module's -12 dB point sits ~4 semitones higher, whether
Cutoff rises or falls (coarse estimate: 1/3-octave smoothing, ±0.4 octave scatter). Level isn't comparable (the
device's Output was turned down, the module's level set by a mixer after it). Face reworked to Bitwig's own filter
layout (jacks on the left edge with orange amount knobs beside them, Out top right, Position and Cutoff large).

### M1 live test 2 result (2026-12-17): the filter matches

Same chord, module (FX Grid) vs device, Auto Gain off on the device only. **Cutoff fixed:** the same response within
0.05 dB at every moment; the module is 4.6 dB louder at all frequencies (its Auto Gain on); 314 samples late
(308 + the converters). **Cutoff ramped:** no time offset between the two (best match at 0 ms, 21 ms steps); the same
response except for short windows in the first 2.5 s, where one narrow band just above the cutoff is 4-15 dB louder in
the module, moving up with the ramp (600 Hz, 1.2 kHz, 2.4 kHz, 4.8 kHz). These look like the device's octave
handovers (old engine until the new one is ready) landing at slightly different moments, which depends on when the
Cutoff value arrives, not a different filter. The earlier "4 semitones brighter while moving" estimate (test 1) was
these windows read through a coarse cutoff tracker.

### M1 live test 3 result (2026-12-17): same sound

Ramped Cutoff, Auto Gain off on both: module vs device within ±0.6 dB at every frequency and moment, same level
(-0.02 dB), 315 samples late. The bright windows of test 2 came from the module's Auto Gain being on (module with Auto
Gain on vs off differs exactly there), not from the Grid. The device repeats itself to -48.6 dB between two bounces.
The residual against the device (-42 dB at the start, -20 dB when open) is the converters' fractional-sample delay
(round trip ~6.3 samples), not the filter. **Sound: pass.** Still to try: the jacks, browse/drop/WigTable, F1, a Poly
Grid in Mono voice mode, and the reworked face.

### M1 live test 4 (2026-12-17): jacks and table editing work

LFOs into the Position and Cutoff jacks work; table editing works. Face: Position purple (the Grid's phase colour),
Cutoff orange, Bitwig's resonance icon under Resonance, Cutoff's value under its knob (FREQ_display), black behind
the table, an Input gain knob beside the In jack (down.nitro, -24..+24 dB, smoothed as Output). Captions are now
labels of their own on shared baselines (the knobs' own titles sat lower and were clipped); the Inspector's toggles
have a row of their own ("Auto Gain" was cut short). Still to try: F1, a Poly Grid in Mono voice mode.

### M1 live test 5 (2026-12-17): F1 showed raw keys

The help view showed `ebwavefilter.<id>.desc` for every item. Bitwig reads a module's help from
`resources/<file name>/resources.properties` beside the module, but the Patchbay registrar copies the module into
Bitwig's `modules/` registry (log: `registryPath=modules/EB WaveFilter Grid.bwmodule`), so the sidecar is never seen.
`build.sh --install` now also writes the same texts as `EB WaveFilter Grid.help.properties`, which the Framework
Device Help mod serves from the device folders (as for `EB WaveFilter.bwdevice`). The release must ship both: the
`resources/` sidecar for a module installed by hand, the `.help.properties` for Patchbay. Also: the In jack no longer
names Input as its attenuator (Bitwig read -24..+24 dB as a factor: "Attenuator range: +-27.6 dB").
