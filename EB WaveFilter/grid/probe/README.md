# P1 probe: EB Grid Probe (throwaway)

Built 2026-12-16 by `sh build_probe.sh --install` (into `~/dev/_scratch/eb-test-devices`). Three modules:

| Module | Polyphony | Extra |
|---|---|---|
| EB Grid Probe | scan and wavetable LFO once, the rest per voice (the design) | |
| EB Grid Probe Mono | everything once | fallback if the first doesn't load |
| EB Grid Probe Lat | as EB Grid Probe | a 1000-sample latency marker before Out |

Face: In and Position jacks (left), the Amt knob for the Position jack, Bitwig's table view, Position, Mode
(Thru / Table / Cache), Out (right).

## Offline (2026-12-16)

- `test_grid.py`: TEST_GRID_OK (converters flat to 23 kHz, images and aliases < −95 dB, 6.3 samples round trip).
- Blueprint preflight on EB Grid Probe: deterministic build, codec round trip, document lints, SkSL and Nitro recall
  lints pass; GRID001 (no semantic probe on macOS) and GRID002 (project-rate ports) fail, as expected.

## Live test 1

1. FX Grid (on an audio track with a loop playing): add **EB Grid Probe**. Does it load? Log
   (`~/Library/Logs/Bitwig/BitwigStudio.log`) lines with "nitro", "Grid", "EB Grid" or exceptions.
2. Mode **Thru**, In ← Grid audio in, Out → audio out: does it sound like bypass? Flip one path's polarity against a
   dry path in the Grid: near silence apart from the converters' ~6 samples?
3. Mode **Table**: a slow ~23 Hz waveform on a Grid scope? Turn Position: does the table view move and the waveform
   change? Browse a table (click its name), drop a `.wt`, *Open in WigTable*: does each reach the view and the sound?
4. Mode **Cache**, after ~10 s: the frame at Position (the same shape as Table, steadier). Patch an LFO into the
   Position jack with Amt: does the shape follow?
5. Poly Grid (an instrument track): the same module with 1, 4 and 8 held notes in mode Cache: does it load, and does
   every voice output the frame? Screenshot of the DSP meter.
6. **EB Grid Probe Lat** in an FX Grid with a dry path around it: is the 1000-sample delay compensated (no comb), or
   not (a clear comb / 21 ms echo at 48 kHz)? Does the track's latency readout change?
7. If EB Grid Probe doesn't load: the same with **EB Grid Probe Mono**.

Screenshots: the module face in the Grid, the scope in Table mode, the DSP meter in the Poly Grid.

## Live test 1 result (2026-12-16, macOS, Bitwig 6.1.10, 48 kHz, block 512)

- **EB Grid Probe loads** in an FX Grid and a Poly Grid. Thru sounds like bypass; Table plays the table; browsed
  tables load; an LFO on the Position jack works. So: the wavetable LFO (STEREO) and its view work in a module, a
  mono atom feeds per-voice atoms, and `mono` state compiles and runs.
- **DSP, Poly Grid, 1 / 4 / 8 voices:** Load (AVG) 0.409 ms of a 10.667 ms deadline at the highest (~4%), small steps
  between 1, 4 and 8 voices. That is the converters and the probe's light core; the filter's cost is P2's question.
- **EB Grid Probe Lat does not load**: the latency marker in a module makes Bitwig's delay compensation loop
  (log: "Graph keeps rewinding with changing delay 100 times ... Aborting", "Incorrect delay ... expected 101012",
  "Latency Compensation Overflow"). A module can't report latency this way: the modules run uncompensated.
- Not reported yet: the null test against a dry path, *Open in WigTable* on the module's view.
