"""EB WaveFilter Grid, Poly engine: Python reference (DESIGN.md, "Mono and Poly"; study/RESULTS.md).

Mono is the device's own filter per voice (source/ref.py, WaveFilter). Poly shares the expensive part:

    shared cache of 128 frames (scan + LFO, as Mono)
      -> Bank: one kernel per (node, octave M), built by one writer with the device's own kernel() and partitions(),
         at WRITER_RATE work units a sample (the device's job runs at 1024; a build takes BUILD_SAMPLES[M] samples there)
      -> each voice: the device's time-warp engine (ref.Engine: resamplers, fast clock, overlap-save), but two kernel
         paths that share its input spectra. Path 0 holds the even node next to Position, path 1 the odd one; each
         block's output is their blend by Position, read per fast sample across the block. A path whose kernel changed
         (another node, or the same node rebuilt) crossfades old to new across the block.

Nodes are the cached steps (node j = step j = Position j / 127), so on a node Poly is Mono exactly; between nodes it
blends filters where Mono blends frames (study/RESULTS.md, Q1). Position and Cutoff are per voice. Depth, Resonance,
Invert and Phase are shared: the writer builds with their current values (the writer voice's), and a node built with
other values or from an older frame is stale: it plays until it is rebuilt. The writer's order: nodes the voices play
now that are missing or stale, then their neighbours (NEIGHBOURS each side), then the rest of each octave in use,
nearest first.

A voice with no node at its octave yet stays on its current octave (the engine's ratio clamps, as the device's does
while a new engine warms up); a voice with no node at all is silent (wet), as the device is before its first kernel.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "source"))
import ref  # noqa: E402

B = ref.B
S = ref.S
WRITER_RATE = 2048.0      # work units a sample (the device: 1024)
NEIGHBOURS = 2            # nodes each side of a voice's two that come next in the writer's order
# samples one build takes at 1024 units a sample (study/bank_q23.py, the device's Nitro as C), by M
BUILD_SAMPLES = {64: 883, 128: 883, 256: 883, 512: 885, 1024: 889, 2048: 905, 4096: 930, 8192: 967, 16384: 1080,
                 32768: 1246, 65536: 1628}


def n_parts(M: int) -> int:
    return M // B if M >= B else 1


class Bank:
    """The shared kernels and their writer. reader: a ref.WaveFilter whose cache, valid, version and pick() are the
    shared frame cache (only its readout is used)."""

    def __init__(self, reader: ref.WaveFilter, rate: float = WRITER_RATE):
        self.reader = reader
        self.rate = rate
        self.k = {}               # (node, M) -> (K, built-with key, serial)
        self.serial = 0
        self.job = None           # (node, M, key, samples left)
        self.params = None        # shared Depth, Resonance, Invert, Phase (the writer voice's)
        self.wants = {}           # (node, M) -> priority, collected from the voices this sample
        self.levels = set()       # octaves in use
        self.built = 0            # builds completed (statistics)

    # -- what a node should be built from now
    def key(self, node: int):
        p = self.params
        rd = self.reader
        return (round(min(max(p["depth"], 0.0), 2.0), 6), round(min(max(p["res"], 0.0), 1.0), 6), bool(p["invert"]),
                int(p.get("phase", 0)), int(rd.version[node]), bool(rd.valid[node]),
                rd.last is None, rd.vcount if not rd.valid[node] else -1)

    def get(self, node: int, M: int):
        """(K, serial) of the node at M, or of the nearest built node at M; None if M has none."""
        e = self.k.get((node, M))
        if e is not None:
            return e[0], e[2]
        best = None
        for (j, m), e in self.k.items():
            if m == M and (best is None or abs(j - node) < abs(best[0] - node)):
                best = (j, e)
        return (best[1][0], best[1][2]) if best else None

    def has_level(self, M: int) -> bool:
        return any(m == M for (_, m) in self.k)

    def want(self, node: int, M: int, priority: int):
        if 0 <= node < S:
            k = (node, M)
            self.wants[k] = min(priority, self.wants.get(k, 99))
            self.levels.add(M)

    def fresh(self, node: int, M: int) -> bool:
        e = self.k.get((node, M))
        return e is not None and e[1] == self.key(node)

    def _next(self):
        need = sorted((p, j, m) for (j, m), p in self.wants.items() if not self.fresh(j, m))
        if need:
            return need[0][1], need[0][2]
        # the rest of each octave in use, nearest a wanted node first
        wanted = [(j, m) for (j, m) in self.wants]
        best = None
        for m in sorted(self.levels):
            near = [j for (j, mm) in wanted if mm == m] or [S // 2]
            for j in range(S):
                if not self.fresh(j, m):
                    d = min(abs(j - w) for w in near)
                    if best is None or d < best[0]:
                        best = (d, j, m)
        return (best[1], best[2]) if best else None

    def tick(self):
        """One sample of the writer (after every voice has said what it wants)."""
        if self.params is None:
            return
        if self.job is None:
            nxt = self._next()
            if nxt is not None:
                j, m = nxt
                self.job = [j, m, self.key(j), BUILD_SAMPLES[m] * 1024.0 / self.rate]
        if self.job is not None:
            self.job[3] -= 1.0
            if self.job[3] <= 0:
                j, m, key, _ = self.job
                if key == self.key(j):            # still what it should be (else start again)
                    p = self.params
                    g, _ = ref.kernel(self.reader.frame(j / (S - 1)), m, min(max(p["depth"], 0.0), 2.0),
                                      min(max(p["res"], 0.0), 1.0), p["invert"], int(p.get("phase", 0)))
                    self.serial += 1
                    self.k[(j, m)] = (ref.partitions(g), key, self.serial)
                    self.built += 1
                self.job = None
        self.wants = {}

    def floats(self) -> int:
        return sum(2 * K.size for (K, _, _) in self.k.values())


class DualEngine(ref.Engine):
    """ref.Engine with two kernel paths from the bank, blended by Position per fast sample."""

    def __init__(self, M, sr, xring, n, F, bank: Bank, u: float):
        P = n_parts(M)
        super().__init__(M, sr, np.zeros((P, B + 1), complex), xring, n, F)
        self.bank = bank
        self.u = u                       # Position in nodes (0..127), set by the voice each sample
        self.u_blk = u                   # at the end of the last block
        self.last = None                 # ((nodes, builds, weights), kernels) of the last block
        self.macs = 0                    # convolutions computed (statistics: 1 a block when nothing changed, else 2)
        self.blocks = 0

    def pair(self, u):
        """The two nodes around u, path 0 the even one; their kernels; their weights at u."""
        k0 = min(max(int(math.floor(u)), 0), S - 2)
        nodes = (k0, k0 + 1) if k0 % 2 == 0 else (k0 + 1, k0)
        got = [self.bank.get(nd, self.M) for nd in nodes]
        return nodes, got

    @staticmethod
    def weights(nodes, u):
        w = [max(0.0, 1.0 - abs(u - nd)) for nd in nodes]
        t = w[0] + w[1]
        return [x / t for x in w] if t > 0 else [0.5, 0.5]

    def block(self):
        """One formula for every block: y = (1 - f) A + f B, f = (i + 1) / 256 across the block, where
        A = the input convolved with the last block's pair mixed at the last block's end weights (exactly how that
            block ended), and
        B = the input convolved with the pair around Position now, mixed at the weights now.
        Each is one convolution with a mixed kernel (w0 K0 + w1 K1, made per bin as it is read), so a block costs two
        convolutions whatever Position does, one when nothing changed (A = B), as the device's own kernel crossfade."""
        kb = self.k - B
        self.head = (self.head - 1) % self.P
        for ch in range(2):
            self.fdl[ch, self.head] = np.fft.rfft(np.concatenate([self.prev[ch], self.cur[ch]]))
            self.prev[ch] = self.cur[ch].copy()
        order = (self.head + np.arange(self.P)) % self.P
        nodes, got = self.pair(self.u)
        new = (nodes, tuple(g[1] if g else None for g in got), tuple(self.weights(nodes, self.u)))

        def conv(state, kernels):
            nds, serials, w = state
            K = sum(w[p] * kernels[p][0] for p in range(2) if kernels[p] is not None)
            if isinstance(K, int):
                return np.zeros((2, B))
            self.macs += 1
            return np.array([np.fft.irfft((self.fdl[ch, order] * K).sum(0))[B:] for ch in range(2)])

        yb = conv(new, got)
        if self.last is None or self.last[0] == new:
            ys = yb
        else:
            ya = conv(*self.last)
            f = (np.arange(B) + 1) / B
            ys = (1 - f)[None, :] * ya + f[None, :] * yb
        self.last = (new, got)
        for ch in range(2):
            self.zr[ch, (kb + np.arange(B)) % self.zr.shape[1]] = ys[ch]
        self.u_blk = self.u
        self.blocks += 1
        self.fill = 0


class PolyVoice:
    """One voice of the Poly engine: the device's signal path (input ring, Frequency smoothing, octave engines,
    safety, Mix and Output) around DualEngines."""

    def __init__(self, bank: Bank, sr: float = 48000.0):
        self.bank = bank
        self.sr = sr
        self.D = ref.latency(sr)
        self.xring = np.zeros((2, 1 << 17))
        self.dry = np.zeros((2, 1 << 12))
        self.n = 0
        self.lfs = None
        self.eng = None
        self.nxt = None
        self.nxt_at = 0

    def tick(self, x, p):
        n = self.n
        x = np.asarray(x, dtype=float)
        self.xring[:, n % self.xring.shape[1]] = x
        self.dry[:, n % self.dry.shape[1]] = x
        lf = math.log(ref.freq_hz(p["freq"]))
        if self.lfs is None:
            self.lfs = [lf] * ref.F_POLES
        else:
            v = lf
            for i in range(ref.F_POLES):
                self.lfs[i] += (1 - math.exp(-1 / (ref.F_TIME * self.sr))) * (v - self.lfs[i])
                v = self.lfs[i]
        F = math.exp(self.lfs[-1])
        u = min(max(p["position"], 0.0), 1.0) * (S - 1)
        M = ref.level_for(F, self.sr)
        k0 = min(max(int(math.floor(u)), 0), S - 2)
        for d in range(-NEIGHBOURS, NEIGHBOURS + 2):
            self.bank.want(k0 + d, M, 0 if d in (0, 1) else 1)
        if self.eng is None and self.bank.has_level(M):
            self.eng = DualEngine(M, self.sr, self.xring, n, F, self.bank, u)
        if self.eng is not None and self.nxt is None:
            r = self.eng.M * F / self.sr
            if ((r < ref.RHO_LO and self.eng.M < ref.M_MAX) or (r > ref.RHO_HI and self.eng.M > ref.M_MIN)) \
                    and M != self.eng.M and self.bank.has_level(M):
                self.nxt = DualEngine(M, self.sr, self.xring, n, F, self.bank, u)
                self.nxt_at = n + self.D
        wet = np.zeros(2)
        if self.eng is not None:
            self.eng.u = u
            self.eng.advance(n, self.xring, F)
            wet = self.eng.out(n, self.D)
            if self.nxt is not None:
                self.nxt.u = u
                self.nxt.advance(n, self.xring, F)
                if n >= self.nxt_at:
                    w = min((n - self.nxt_at + 1) / ref.SWITCH_FADE, 1.0)
                    wet = (1 - w) * wet + w * self.nxt.out(n, self.D)
                    if w >= 1.0:
                        self.eng, self.nxt = self.nxt, None
        self.n += 1
        dry = self.dry[:, (n - self.D) % self.dry.shape[1]]
        wet = np.array([ref.safety(v) for v in wet])
        mx = min(max(p["mix"], 0.0), 1.0)
        return ((1 - mx) * dry + mx * wet) * 10 ** (min(max(p["output"], -24.0), 12.0) / 20)


def run(reader: ref.WaveFilter, xs, params, rate: float = WRITER_RATE, bank: Bank | None = None):
    """Voices over inputs xs (list of n x 2, all from sample 0). params: per voice, a function of the sample index -> dict. Voice 0 is the writer voice (shared parameters).
    Returns (outputs, bank)."""
    bank = bank or Bank(reader, rate)
    voices = [PolyVoice(bank) for _ in xs]
    n = len(xs[0])
    out = [np.zeros_like(x) for x in xs]
    for i in range(n):
        bank.params = params[0](i)
        for v, x, pf, o in zip(voices, xs, params, out):
            o[i] = v.tick(x[i], pf(i))
        bank.tick()
    return out, bank, voices
