# EB TableShaper as a Grid module: design

**Status:** 2026-12-17, M2 built and live-tested: works as expected (user); Tone and Bias swapped after. Built from EB WaveFilter
Grid's module as it shipped after M1 ([EB WaveFilter/grid/DESIGN.md](../../EB%20WaveFilter/grid/DESIGN.md)): the
same converters, jack and face layout, help setup and gate contract. This file covers only what differs.

## Decisions carried over from EB WaveFilter Grid

- **Monophonic** (every atom `is_polyphonic` false): FX Grid, or a Poly Grid in Mono voice mode. WaveFilter's
  polyphony probes (P2-P14) overran live in every form; TableShaper's shaper is lighter per sample, but its table
  cache (266240 floats + 266240 doubles) is built per instance, which was the start-of-note cost WaveFilter's P3/P5
  couldn't remove. A polyphony probe for TableShaper is "Later", measured in Bitwig first.
- **Converters:** EB WaveFilter Grid's `down.nitro` / `up.nitro` (and `backdrop.sksl`), copied at build time from
  `../../EB WaveFilter/grid` after its `gen_grid.py` and `test_grid.py` run. Down's Input gain port stays unwired
  (0 dB): Drive is TableShaper's gain into the curve.
- **Face** (71 x 35) after Bitwig's own modules: In, Position (purple, the Grid's phase colour) and Drive (orange)
  jacks on the left edge with amount knobs beside them; Out top right; the table view on black; Position and Drive
  large, with Drive's value readout (`DRIVE_display`); Tone and Spread small (the user swapped Tone in for Bias
  after M2's live test); captions as labels of their own.
- **Inspector:** Mix, Output, Bias; Auto Gain and Quality on their own row.
- **F1 help:** `help_grid.py` -> `help.properties`; the build writes the `resources/` sidecar, `--install` also
  `EB TableShaper Grid.help.properties` for the Framework Device Help mod (Patchbay installs).
- **Gate:** every check passes but the two known GRID001/GRID002 (no semantic probe on macOS; project-rate ports).

## What differs from EB WaveFilter's module

| | EB TableShaper (module) | Source |
|---|---|---|
| Name / file | **EB TableShaper** in Bitwig; file `EB TableShaper Grid.bwmodule`; uuid in `build.py` | |
| DSP | `../source/tableshaper.nitro`, `scan.nitro`, `mix.nitro` unchanged, at project rate between the converters. Quality (2x/4x/8x) runs as in the device; mix.nitro gets Quality too (its dry delay). | the device |
| Jacks | **Position** (0..1, added to the knob and clamped) and **Drive** (dB: knob + jack x amount, amount -24..+24 dB per unit, default 12; held to -24..+24 dB) | `ctl.nitro` |
| Scan | Position and Spread from the knobs (the table view follows the knob, as in WaveFilter Grid) | the device's wiring |
| Not in the module | the FX slot; the transfer-curve scope (eight display tiles: no room) | |
| Latency | 8 samples plus the converters (~6 samples round trip), uncompensated; Mix stays in phase | `tableshaper_document.py` `LATENCY` |
| WigTable | "Shaper" in the module's name -> Shaper tables (`EditorSession.modeFor`); to check live | `contracts.md` |

## M2 live test

`EB TableShaper Grid.bwmodule` in `~/dev/_scratch/eb-test-devices`. Restart Bitwig.

| Try | Pass |
|---|---|
| FX Grid: In -> module -> Out, next to the EB TableShaper device on the same input and settings, Auto Gain off on both; bounce both with Position and Drive fixed, then with Drive ramped | same sound (the module ~14 samples late) |
| DSP graph | as one device |
| LFOs into the Position and Drive jacks; the amount knobs | the view follows Position (knob); Drive moves |
| Spread | the right channel shaped differently |
| Quality 2x/4x/8x | no level jump or click when switching |
| Browse a table, drop a .wt, WigTable's Edit / Apply (Shaper tables offered?) | loads and plays |
| F1 over the face and the Inspector | each control's text |
| Face and Inspector screenshot | labels aligned, nothing clipped |
