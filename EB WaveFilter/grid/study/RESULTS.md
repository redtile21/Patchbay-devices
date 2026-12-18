# Shared kernel bank: offline study (2026-12-16)

Question: can every voice share one precomputed bank of kernels (one per Position step and octave, built by the
device's own builder) and blend the outputs of the two nearest, instead of building its own kernel? Three checks,
decided before any Bitwig test: same sound (within 3 dB of the device), bank fill time, steady cost per voice.

## Q1: same sound? No, except on smooth tables (`bank_q1.py`, `bank_q1.tsv`)

The device blends two cached steps' *frames* and builds one kernel from the blend. A bank blends two kernels' outputs.
The builder is nonlinear in the frame (per-frame normalisation, dB shaping by Depth/Resonance/Invert, minimum phase), so
the two blends differ between steps. 96 tables (ours, `~/dev/WT Wavetables/Filters`, two Bitwig factory), magnitude at
harmonics 1..1023 where the device's filter is above -60 dB, at 1/4, 1/2, 3/4 between nodes:

| Bank nodes per cached step | plain: median p95 / worst p95 | Resonance 100% | Invert | Table phase | tables with a bin off > 3 dB |
|---|---|---|---|---|---|
| 1 (128 nodes) | 3.0 / 16.4 dB | 5.5 / 19.8 | 11.4 / 44.9 | 6.4 / 14.9 | 79 of 96 (plain) |
| 2 (255) | 1.1 / 10.0 | 2.6 / 14.1 | 7.0 / 30.5 | 4.9 / 10.4 | 74 |
| 4 (509) | 0.3 / 6.8 | 1.0 / 10.0 | 4.7 / 24.4 | 3.1 / 10.6 | 67 |

- Smooth tables match to 0.1 dB in every setting (Fat Q Lowpass, Clean to Driven LP, LP-BP-HP 12dB).
- The error tracks how much the filter changes per step: Flanger Sweep's neighbouring steps differ by 26 dB (p95), and its
  two blends by 8.5 dB (plain) and 35 dB (Invert). Formant AEIOU's difference is mostly a level offset (0 dB aligned).
- Moving tables (combs, sweeps, spectral) are what this device is for, so the bank changes the sound where it matters.

## Q2: bank fill time (`bank_q23.py`, the device's Nitro as C)

One kernel build runs 883-1628 samples (18-34 ms) at the device's 1024 work units a sample (M 64 to 65536). One writer
at that rate fills a 128-node octave in about 2.4 s (default Cutoff), 9.4 s for 509 nodes; every Depth, Resonance,
Invert, Phase or table change refills. Memory per octave at 128 nodes: 8.4 MB at M = 8192, 67 MB at M = 65536.

## Q3: steady cost per voice: fine

C, ns per sample (ratios matter, not the numbers):

| Cutoff | M | still | Position moving (rebuilding) |
|---|---|---|---|
| 20 Hz | 65536 | 247 | 1301 |
| 200 Hz | 8192 | 128 | 1178 |
| 1 kHz | 1024 | 83 | 1077 |

A bank voice is "still" plus a second convolution path: at most about 2x still. Eight such voices plus one writer cost
about 1-3x one device with Position moving, flat (no per-voice rebuilds to line up).

The same numbers explain P6: a rebuild lasts ~900 samples and starts every 512 while Position moves, so a modulated
voice is *always* rebuilding at 5-13x its still cost. Eight modulated voices are eight moving devices: an average load,
which staggering cannot spread away. Per-voice exactness costs that; the bank is cheap but changes the morph.
