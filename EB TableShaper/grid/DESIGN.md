# EB TableShaper as a Grid module: design

**Status:** 2026-12-16, design for approval. The shared design (rate conversion, table, jacks, polyphony, gate,
probes, milestones) is in [EB WaveFilter/grid/DESIGN.md](../../EB%20WaveFilter/grid/DESIGN.md). This file covers
only what differs. Built as milestone M2, after EB WaveFilter's module.

## What differs from EB WaveFilter's module

| | EB TableShaper (module) | Source |
|---|---|---|
| Name / file | **EB TableShaper** in Bitwig; file `EB TableShaper Grid.bwmodule` (Launcher name clash, see the shared design) | |
| DSP | `../source/tableshaper.nitro`, `scan.nitro`, `mix.nitro` unchanged, at project rate between the same down/up converters. Its own Quality (2x/4x/8x) runs as in the device, on the project-rate signal. | the device |
| Jacks | In, Out; **Position** (0..1, added to the knob and clamped) and **Drive** (dB, amount ±24 dB) with amount knobs | bo EQ1's knob + jack × amount; Bitwig's table index module for Position |
| Face (71 × 35, first estimate) | table view, Position, Drive, Bias, Spread, two amount knobs | the shared design's sizes |
| Inspector | Tone, Quality, Auto Gain, Mix, Output | |
| Not in the module | FX slot; the transfer-curve scope (8 display tiles: no room, and 8 extra Nitro units) | |
| Latency | 8 samples plus the converters, uncompensated (Mix stays in phase) | `tableshaper_document.py` `LATENCY` |
| Polyphony | Cache 266240 floats + 266240 doubles (3 MB) as `mono`; per voice only the oversampled shaper state. Same decision rule as WaveFilter (P2), checked again for this core: its cache has stale/version logic and a Spread window cycle to read for non-idempotent state. | `source/tableshaper.nitro` lines 36–66 |
| WigTable | "Shaper" in the module's name → Shaper tables (`EditorSession.modeFor`); checked live in M2 | `contracts.md` |

## Risks beyond the shared ones

- **The 3 MB cache**: one copy per module if `mono` works for it (P2 tests a 262144-float `mono` array; the `f64`
  one is checked in M2's first build).
- **Spread** reads two Positions; with per-voice Position in a Poly Grid, each voice reads the shared cache at its
  own two Positions: only the steps the scan refreshes are warm. Voices far from the knob's Position get stand-ins
  until the walk reaches them (as in the device when Position jumps).

## Files

```
EB TableShaper/grid/
  DESIGN.md  build.sh  module_document.py   (down/up/ctl Nitro shared with EB WaveFilter/grid via a common copy step)
```
Built: `Bitwig-6.1.10/EB TableShaper Grid.bwmodule`, `Bitwig-6.1.10/resources/EB TableShaper/`.
