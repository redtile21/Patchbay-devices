"""The Grid module's two filter units, generated from the device's Nitro (DESIGN.md, "Mono and Poly"):

    wavefilter_grid_mono.nitro   Mono: P6 (the device's filter per voice, warm across notes) plus the Engine chooser:
                                 idle in Poly once Poly has had MONO_GRACE to take over; a fresh start on coming back
    wavefilter_grid_poly.nitro   Poly: poly_ref.py in Nitro. The device's frame cache, kernel job, engines and
                                 resamplers, with the kernels in one shared bank (a pool of slots per octave, a slot
                                 per node and spares) built by the writer voice, and a block that blends two of them

Signal: Mono's output is Poly's `alt` input. Poly plays `alt` (Mono) until its own engine runs, then crosses to its own
output; after a switch back to Mono it keeps its own for POLY_HOLD while Mono starts fresh, then crosses to `alt`.
Both units see the same Engine value every sample and count the same time from it, so they agree on which one plays.
"""
from __future__ import annotations

import re

LEVELS = 11                   # M = 64 .. 65536
PARTS = [max(1, (64 << L) // 256) for L in range(LEVELS)]    # partitions per kernel: 1 1 1 2 4 ... 256
SLOTS = 136                   # per octave: 128 nodes and 8 spares (a replaced slot waits QUARANTINE before reuse)
POOL = 257 * SLOTS * sum(PARTS)
QUARANTINE = 1024             # samples: longer than one block at the slowest fast rate (285)
WANT_RECENT = 2048            # a want older than this (samples) no longer counts
LEVEL_RECENT = 192000         # an octave wanted within this (4 s) keeps filling in the background
WRITER_RATE, WRITER_CAP = 2048.0, 8192.0
MONO_GRACE = 3.0              # seconds Mono keeps playing after a switch to Poly (not for a voice born in Poly)
POLY_HOLD = 1.0               # seconds Poly keeps its own output after a switch to Mono (Mono restarts, and its Auto
                              # Gain settles: three of its 0.3 s time constants)
POLY_OFF = 1.1                # seconds after a switch to Mono that Poly stops its engines
POLY_SETTLE = 0.9             # seconds Poly's own engine runs (its Auto Gain settling) before it takes over

# the kernel job's state, shared (one writer builds for every voice): poly_ref.Bank
JOB_SHARED = ("bdep binv bph bres cdb cpi cpr csum ddb dsil dsl dv fbits fi flen fn fsg fst haslast hcv hgi hgr jgd "
              "jhn jmax jmin jmp jon jpk jpos jsil jsl jst laststep pfb pnone ps0 ps1 pw redq sdb wki wkr zi64 zr64 "
              "jbank jm jpurp jcr since hasbuilt bpos bv0 bv1 blast bvc").split()


def _once(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise SystemExit(f"gen_poly: expected once: {old.strip()[:70]!r}")
    return source.replace(old, new)


def _between(source: str, start: str, end: str, new: str) -> str:
    """Replace source[start, end) (start included, end kept)."""
    if source.count(start) != 1:
        raise SystemExit(f"gen_poly: expected once: {start.strip()[:70]!r}")
    a = source.index(start)
    b = source.index(end, a)
    return source[:a] + new + source[b:]


HISTORY_PACE = 16             # Poly: fast samples of a new engine's history per sample (the device: 64). A Cutoff sweep in
                              # the bass hands every voice to the next octave at once; filling at 64 cost 4.5 of 8 ms per
                              # 512 samples with 8 voices (study/cutoff_rt.py). At 16 a handover takes up to 3x longer
                              # (M = 4096: 272 samples instead of 68), with the same filter. Not in Mono: there a longer
                              # handover delays rebuilds (the device builds none during one) and changes the sound.
STAGGER = 0.012               # Poly: voice r switches octaves at rr = 1 + STAGGER r (down), 2 (1 + STAGGER r) + 0.01 (up)
DSLOTS = 8                    # Mono: shared kernel slots (one per distinct build in flight or kept)
FOLLOW_COPY = 4096            # floats a follower copies per sample
STALE = 2048                  # samples (writer clock) without its builder's heartbeat: a building slot is abandoned


def pace_history(s: str) -> str:
    """Poly: a new engine's history at HISTORY_PACE fast samples per sample; at the device's 64 once the engine playing
    has left its range (0.9 .. 2.2) by some margin, as in a fast sweep. The margin matters: hurrying at 0.95 / 2.15
    undid most of the gain (study, 2026-12-17: 8 voices, 0.25 Hz full-range sweep, worst 64-sample buffer 95% vs 62%)
    and the fast sweeps still match Mono (2 Hz full range: 0.27 dB p95)."""
    s = _once(s, "        while (n < 64 && hdone[e] == 0)\n", "        while (n < hpace && hdone[e] == 0)   // grid: HISTORY_PACE\n")
    s = _once(s, "    mono i32 hcv = 0;\n", f"    mono i32 hcv = 0;\n    i32 hpace = {HISTORY_PACE};       // grid: history fill rate (pace_history)\n")
    return _once(s, "            if (nxt >= 0 && hdone[nxt] == 0)\n            {\n                history(nxt);\n",
                 "            if (nxt >= 0 && hdone[nxt] == 0)\n            {\n"
                 f"                hpace = {HISTORY_PACE};\n                if (eng >= 0)\n                {{\n"
                 "                    f32 rh = cast(em[eng], f32) * fq / sr;\n"
                 "                    if (rh < 0.85 || rh > 2.3)\n                    {\n                        hpace = 64;\n"
                 "                    }\n                }\n                history(nxt);\n")


def share_builds(s: str) -> str:
    """Mono: voices that start the same build (same key) do it once. The first builds as the device does and writes
    each kernel partition to a shared slot as well; the others follow: they copy the partitions as they appear and
    switch to the kernel when the builder's build took as long in their own samples (so a follower switches when it
    would have, had it built). A follower falls back to building itself if the slot is taken over or its builder
    stops (a voice that ends mid-build)."""
    N = DSLOTS
    s = _once(s, "    i32 hcv = 0;\n", f"""    i32 hcv = 0;
    // grid: shared builds (share_builds in gen_poly.py)
    mono i32 dclock = 0;              // the cache writer's sample count
    mono i32[{N}] dst;                 // 0 free, 1 building, 2 done
    mono i32[{N}] dser;                // changes whenever a slot is (re)claimed
    mono i32[{N}] dbeat;               // dclock at the builder's last sample
    mono i32[{N}] dstamp;              // dclock when claimed or last followed
    mono i32[{N}] dprog;               // partitions written
    mono i32[{N}] ddur;                // the build's length, builder's samples
    mono i32[{N}] dkm;
    mono f32[{N}] dkpos;
    mono f32[{N}] dkdep;
    mono f32[{N}] dkres;
    mono i32[{N}] dkinv;
    mono i32[{N}] dkph;
    mono f32[{N}] dkv0;
    mono f32[{N}] dkv1;
    mono i32[{N}] dklast;
    mono i32[{N}] dkls;
    mono i32[{N}] dkvc;
    mono i32[{N}] dkfb;
    mono i32[{N}] dsil2;
    mono f32[{N}] dsl2;
    mono f32[{N * 65792}] dkr;
    mono f32[{N * 65792}] dki;
    mono f32[{N * 1023}] dsdb;
    mono i32[{N}] d15;                 // the build was a handover from the stored grid (jst 15)
    mono i32[{N}] dhcv;                // the builder's hcv after the build
    mono i32[{N}] dhg;                 // 1: the build computed the minimum-phase grid, kept here
    mono f32[{N * 32768}] dhgr;
    mono f32[{N * 32768}] dhgi;
    i32 hslot = -1;                   // hcv's grid: -1 this voice's own (hgr, hgi), else this slot's
    i32 hser = 0;
    i32 fol15 = 0;
    i32 own = -1;                     // the slot this voice builds into
    i32 ownser = 0;
    i32 jdur = 0;
    i32 fol = -1;                     // the slot this voice follows
    i32 folser = 0;
    i32 fwait = 0;
    i32 fcp = 0;                      // floats copied
""")
    # the cache writer's clock
    s = _once(s, "        if (owns_writer && m >= 8 && m < 2056)\n",
              "        if (owns_writer)\n        {\n            dclock = dclock + 1;\n        }\n"
              "        if (owns_writer && m >= 8 && m < 2056)\n")
    # init: a fresh start drops any slot
    s = _once(s, "            jst = 0;\n            jcr = 0.0;\n            since = 512;\n",
              "            jst = 0;\n            jcr = 0.0;\n            since = 512;\n            own = -1;\n            fol = -1;\n")
    # job start: follow a matching slot, or claim one
    s = _once(s, """                    bvc = vcnt;
                    if (start == 2 && differ == 0 && hcv == 1 && wph == 0)
                    {
                        jst = 15;
                    }
                    else
                    {
                        hcv = 0;
                    }
""", f"""                    bvc = vcnt;
                    if (hslot >= 0 && dser[hslot] != hser)
                    {{
                        hcv = 0;      // the slot holding this voice's grid was taken
                        hslot = -1;
                    }}
                    if (start == 2 && differ == 0 && hcv == 1 && wph == 0)
                    {{
                        jst = 15;
                    }}
                    else
                    {{
                        hcv = 0;
                    }}
                    i32 is15 = 0;
                    if (jst == 15)
                    {{
                        is15 = 1;
                    }}
                    // grid: the same build under way or done in another voice? follow it; else claim a slot
                    own = -1;
                    fol = -1;
                    jdur = 0;
                    i32 ds = 0;
                    i32 victim = -1;
                    i32 vage = -1;
                    while (ds < {N})
                    {{
                        i32 alive = 0;
                        if (dst[ds] == 2 || (dst[ds] == 1 && dclock - dbeat[ds] < {STALE}))
                        {{
                            alive = 1;
                        }}
                        if (alive == 1 && fol < 0 && dkm[ds] == jm && dkpos[ds] == bpos && dkdep[ds] == bdep && dkres[ds] == bres && dkinv[ds] == binv && dkph[ds] == bph && dkv0[ds] == bv0 && dkv1[ds] == bv1 && dklast[ds] == blast && dkls[ds] == laststep && dkvc[ds] == bvc && dkfb[ds] == fbnow && d15[ds] == is15)
                        {{
                            fol = ds;
                        }}
                        i32 age = 1000000000;
                        if (alive == 1)
                        {{
                            age = dclock - dstamp[ds];
                            if (dst[ds] == 1)
                            {{
                                age = -1;    // never take a live build
                            }}
                        }}
                        if (age > vage)
                        {{
                            vage = age;
                            victim = ds;
                        }}
                        ds = ds + 1;
                    }}
                    if (fol >= 0)
                    {{
                        folser = dser[fol];
                        dstamp[fol] = dclock;
                        fwait = 0;
                        fcp = 0;
                        fol15 = is15;
                        jst = 30;
                    }}
                    else if (victim >= 0 && vage >= 0)
                    {{
                        own = victim;
                        dser[own] = dser[own] + 1;
                        ownser = dser[own];
                        dst[own] = 1;
                        dbeat[own] = dclock;
                        dstamp[own] = dclock;
                        dprog[own] = 0;
                        dkm[own] = jm;
                        dkpos[own] = bpos;
                        dkdep[own] = bdep;
                        dkres[own] = bres;
                        dkinv[own] = binv;
                        dkph[own] = bph;
                        dkv0[own] = bv0;
                        dkv1[own] = bv1;
                        dklast[own] = blast;
                        dkls[own] = laststep;
                        dkvc[own] = bvc;
                        dkfb[own] = fbnow;
                        d15[own] = is15;
                        dhg[own] = 0;
                    }}
""")
    # builder: heartbeat and length; follower: copy, wait, publish (or fall back to building)
    s = _once(s, """            if (jst > 0)
            {
                jcr = fmin(jcr + 1024.0, 4096.0);
""", f"""            if (own >= 0)
            {{
                if (dser[own] != ownser)
                {{
                    own = -1;
                }}
                else
                {{
                    dbeat[own] = dclock;
                }}
            }}
            if (jst > 0 && jst < 20)
            {{
                jdur = jdur + 1;
            }}
            if (jst == 30)
            {{
                fwait = fwait + 1;
                i32 lost = 0;
                if (dser[fol] != folser || (dst[fol] == 1 && dclock - dbeat[fol] >= {STALE}))
                {{
                    lost = 1;
                }}
                if (lost == 1)
                {{
                    // build it after all, from the start
                    fol = -1;
                    jst = 1;
                    if (fol15 == 1)
                    {{
                        jst = 15;
                    }}
                    jpos = 0;
                    jpk = 0.0;
                    jcr = 0.0;
                    jdur = 0;
                }}
                else
                {{
                    i32 np2 = jm / 256;
                    if (np2 < 1)
                    {{
                        np2 = 1;
                    }}
                    i32 avail = dprog[fol];
                    if (avail > np2)
                    {{
                        avail = np2;
                    }}
                    avail = avail * 257;
                    i32 lim = fcp + {FOLLOW_COPY // 2};
                    i32 sb = fol * 65792;
                    i32 kbk = jbank * 65792;
                    while (fcp < avail && fcp < lim)
                    {{
                        kr[kbk + fcp] = dkr[sb + fcp];
                        ki[kbk + fcp] = dki[sb + fcp];
                        fcp = fcp + 1;
                    }}
                    if (dst[fol] == 2 && fcp >= np2 * 257 && fwait >= ddur[fol])
                    {{
                        i32 di2 = 0;
                        while (di2 < 1023)
                        {{
                            sdb[di2] = dsdb[fol * 1023 + di2];
                            di2 = di2 + 1;
                        }}
                        jsil = dsil2[fol];
                        jsl = dsl2[fol];
                        if (fol15 == 0)
                        {{
                            hcv = dhcv[fol];
                            hslot = -1;
                            if (dhg[fol] == 1)
                            {{
                                hslot = fol;
                                hser = folser;
                            }}
                        }}
                        fol = -1;
                        jst = 20;
                        if (jag == 1 && jsil == 0)
                        {{
                            jagj = 20;    // a new table: this voice's own Auto Gain level first
                            jst = 16;
                            jpos = 0;
                        }}
                    }}
                }}
            }}
            if (jst > 0)
            {{
                jcr = fmin(jcr + 1024.0, 4096.0);
""")
    # builder: finished
    s = _once(s, """                if (jst == 20)
                {
                    jst = 0;
                    jcr = 0.0;
                    showjob();
""", """                if (jst == 20)
                {
                    if (own >= 0)
                    {
                        i32 di3 = 0;
                        while (di3 < 1023)
                        {
                            dsdb[own * 1023 + di3] = sdb[di3];
                            di3 = di3 + 1;
                        }
                        dsil2[own] = jsil;
                        dsl2[own] = jsl;
                        ddur[own] = jdur;
                        dhcv[own] = hcv;
                        dprog[own] = 100000;
                        dst[own] = 2;
                        own = -1;
                    }
                    jst = 0;
                    jcr = 0.0;
                    showjob();
""")
    # builder: each partition pair also into the slot
    s = _once(s, """                kr[bp + k_4] = 0.5 * (ar_3 + br_2) * sc;
                ki[bp + k_4] = 0.5 * (ai_3 + bi_2) * sc;
                if (q < np)
                {
                    kr[bq + k_4] = 0.5 * (ai_3 - bi_2) * sc;
                    ki[bq + k_4] = 0.5 * (br_2 - ar_3) * sc;
                }
""", """                kr[bp + k_4] = 0.5 * (ar_3 + br_2) * sc;
                ki[bp + k_4] = 0.5 * (ai_3 + bi_2) * sc;
                if (q < np)
                {
                    kr[bq + k_4] = 0.5 * (ai_3 - bi_2) * sc;
                    ki[bq + k_4] = 0.5 * (br_2 - ar_3) * sc;
                }
                if (own >= 0)
                {
                    i32 ob = own * 65792 + p * 257;
                    dkr[ob + k_4] = kr[bp + k_4];
                    dki[ob + k_4] = ki[bp + k_4];
                    if (q < np)
                    {
                        dkr[ob + 257 + k_4] = kr[bq + k_4];
                        dki[ob + 257 + k_4] = ki[bq + k_4];
                    }
                }
""")
    s = _once(s, """            jpos = jpos + 2;
            if (jpos >= np)
            {
                jst = 20;
            }
            return 3300.0;
""", """            jpos = jpos + 2;
            if (own >= 0)
            {
                dprog[own] = jpos;
            }
            if (jpos >= np)
            {
                jst = 20;
            }
            return 3300.0;
""")
    # the grid: the builder keeps a copy in its slot; a follower whose grid is a slot's reads it from there
    s = _once(s, "                    hgr[0] = wkr[0];\n                    hgi[0] = 0.0;\n",
              "                    hgr[0] = wkr[0];\n                    hgi[0] = 0.0;\n"
              "                    if (own >= 0)\n                    {\n                        dhgr[own * 32768] = wkr[0];\n"
              "                        dhgi[own * 32768] = 0.0;\n                    }\n")
    s = _once(s, "                    hgr[k_6] = wkr[k_6];\n                    hgi[k_6] = wki[k_6];\n",
              "                    hgr[k_6] = wkr[k_6];\n                    hgi[k_6] = wki[k_6];\n"
              "                    if (own >= 0)\n                    {\n                        dhgr[own * 32768 + k_6] = wkr[k_6];\n"
              "                        dhgi[own * 32768 + k_6] = wki[k_6];\n                    }\n")
    s = _once(s, "                        hgr[kc_3] = wkr[kc_3];\n                        hgi[kc_3] = wki[kc_3];\n",
              "                        hgr[kc_3] = wkr[kc_3];\n                        hgi[kc_3] = wki[kc_3];\n"
              "                        if (own >= 0)\n                        {\n"
              "                            dhgr[own * 32768 + kc_3] = wkr[kc_3];\n"
              "                            dhgi[own * 32768 + kc_3] = wki[kc_3];\n                        }\n")
    s = _once(s, "                hcv = 1;\n                jmp = 0;\n",
              "                hcv = 1;\n                hslot = -1;\n                if (own >= 0)\n                {\n"
              "                    dhg[own] = 1;\n                }\n                jmp = 0;\n")
    s = _once(s, "                wkr[k_7] = hgr[k_7];\n                wki[k_7] = hgi[k_7];\n",
              "                if (hslot >= 0)\n                {\n                    wkr[k_7] = dhgr[hslot * 32768 + k_7];\n"
              "                    wki[k_7] = dhgi[hslot * 32768 + k_7];\n                }\n                else\n"
              "                {\n                    wkr[k_7] = hgr[k_7];\n                    wki[k_7] = hgi[k_7];\n"
              "                }\n")
    # the cache's last read step belongs with the cache (shared, written by the cache writer): per voice, only the
    # writer had it, so the others' fallback picks (and build keys) differed from the device's
    s = _once(s, "    i32 laststep = 0;\n    i32 haslast = 0;\n",
              "    mono i32 laststep = 0;     // grid: shared with the cache\n    mono i32 haslast = 0;\n")
    s = _once(s, "                vcnt = 0;\n                shared = 714;\n",
              "                vcnt = 0;\n                haslast = 0;\n                laststep = 0;\n                shared = 714;\n")
    s = _once(s, "            hasbuilt = 0;\n            haslast = 0;\n", "            hasbuilt = 0;\n")
    # a slot that holds a voice's grid stays recent while used
    s = _once(s, "                        hslot = -1;\n                    }\n                    if (start == 2 && differ == 0",
              "                        hslot = -1;\n                    }\n                    if (hslot >= 0)\n                    {\n"
              "                        dstamp[hslot] = dclock;\n                    }\n                    if (start == 2 && differ == 0")
    return s


def mono_unit(noreset: str) -> str:
    """P6 plus the Engine chooser, its builds shared between voices (share_builds)."""
    s = share_builds(noreset)
    s = _once(s, "    audio_inport f32<2> sync;\n",
              "    audio_inport f32<2> sync;\n    value_inport i32 mode;       // grid: Engine (0 Mono, 1 Poly)\n")
    s = _once(s, "    i32 magic = 0;\n",
              "    i32 magic = 0;\n    i32 pp = 0;           // grid: samples since Engine became Poly\n"
              "    i32 midle = 0;        // grid: 1 while idle (Poly plays)\n"
              "    i32 msw = 0;          // grid: 1 once Engine has been Mono in this voice's life\n")
    if not s.endswith("    }\n}\n"):
        raise SystemExit("gen_poly: wavefilter.nitro no longer ends with process")
    s = _once(s, "        f32<2> x = in;\n",
              "        // grid: Engine. Mono plays in Mono, and for MONO_GRACE after a switch to Poly (Poly takes over as soon\n"
              "        // as its own engine runs); then idle. Coming back it starts fresh (its state is stale).\n"
              "        if (mode == 1)\n        {\n            if (pp < 100000000)\n            {\n                pp = pp + 1;\n"
              "            }\n        }\n        else\n        {\n            pp = 0;\n            msw = 1;\n        }\n"
              f"        if (mode == 1 && (msw == 0 || cast(pp, f32) > {MONO_GRACE} * sr))\n        {{\n            midle = 1;\n"
              "            out = <0.0, 0.0>;\n            display = <0.0, 0.0, 0.0, 0.0>;\n"
              "            display2 = <0.0, 0.0, 0.0, 0.0>;\n        }\n"
              "        else if (midle == 1)\n        {\n            midle = 0;\n            magic = 0;      // start fresh next sample\n"
              "            out = <0.0, 0.0>;\n            display = <0.0, 0.0, 0.0, 0.0>;\n"
              "            display2 = <0.0, 0.0, 0.0, 0.0>;\n        }\n        else\n        {\n"
              "        f32<2> x = in;\n")
    s = s[:-len("    }\n}\n")] + "        }\n    }\n}\n"
    return s.replace("DIAGNOSTIC P6, no reset.", "Mono engine (the device's filter per voice, warm across notes) "
                     "with the Engine chooser.", 1)


BLOCK = '''    // one 256-sample block of engine e (poly_ref.DualEngine.block): history in; then y = (1 - f) A + f B across the
    // block, f = (i + 1) / 256: A the last block's pair of kernels at its weights (exactly how that block ended), B
    // the pair around Position now at the weights now, each one convolution with the mixed kernel w0 K0 + w1 K1. One
    // convolution when nothing changed.
    void block(i32 e)
    {
        i32 np = ep[e];
        i32 h = eh[e] - 1;
        if (h < 0)
        {
            h = np - 1;
        }
        eh[e] = h;
        i32 o = e * 256;
        i32 i = 0;
        while (i < 256)
        {
            wre[i] = pl[o + i];
            wim[i] = pr[o + i];
            wre[256 + i] = cl[o + i];
            wim[256 + i] = cr[o + i];
            pl[o + i] = cl[o + i];
            pr[o + i] = cr[o + i];
            i = i + 1;
        }
        fft512(-1.0);
        i32 base = (eb[e] + h) * 257;
        i32 k = 0;
        while (k < 257)
        {
            i32 kc = 512 - k;
            if (kc >= 512)
            {
                kc = 0;
            }
            f32 ar = wre[k];
            f32 ai = wim[k];
            f32 br = wre[kc];
            f32 bi = 0.0 - wim[kc];
            flr[base + k] = 0.5 * (ar + br);
            fli[base + k] = 0.5 * (ai + bi);
            frr[base + k] = 0.5 * (ai - bi);
            fri[base + k] = 0.5 * (br - ar);
            alr[k] = 0.0;
            ali[k] = 0.0;
            arr[k] = 0.0;
            ari[k] = 0.0;
            blr[k] = 0.0;
            bli[k] = 0.0;
            brr[k] = 0.0;
            bri[k] = 0.0;
            k = k + 1;
        }
        // the pair now: path 0 the even node next to Position, path 1 the odd one
        i32 lv = elv[e];
        f32 u = bound(pu, 0.0, 127.0);
        i32 k0 = cast(floor(u), i32);
        if (k0 > 126)
        {
            k0 = 126;
        }
        i32 n0 = k0;
        i32 n1 = k0 + 1;
        if (k0 % 2 == 1)
        {
            n0 = k0 + 1;
            n1 = k0;
        }
        f32 w0 = fmax(0.0, 1.0 - fabs(u - cast(n0, f32)));
        f32 w1 = fmax(0.0, 1.0 - fabs(u - cast(n1, f32)));
        f32 wt = w0 + w1;
        if (wt > 0.0)
        {
            w0 = w0 / wt;
            w1 = w1 / wt;
        }
        else
        {
            w0 = 0.5;
            w1 = 0.5;
        }
        lookup(n0, lv);
        i32 b0 = lka;
        i32 s0 = lks;
        lookup(n1, lv);
        i32 b1 = lka;
        i32 s1 = lks;
        i32 fading = 1;
        if (pfirst[e] == 1)
        {
            fading = 0;
        }
        if (b0 == pa0[e] && b1 == pa1[e] && s0 == sa0[e] && s1 == sa1[e] && w0 == qa0[e] && w1 == qa1[e])
        {
            fading = 0;
        }
        // weights of absent kernels are 0 (their address reads slot 0, harmlessly)
        f32 v0 = w0;
        f32 v1 = w1;
        i32 c0 = b0;
        i32 c1 = b1;
        if (c0 < 0)
        {
            v0 = 0.0;
            c0 = 0;
        }
        if (c1 < 0)
        {
            v1 = 0.0;
            c1 = 0;
        }
        f32 x0 = qa0[e];
        f32 x1 = qa1[e];
        i32 d0 = pa0[e];
        i32 d1 = pa1[e];
        if (d0 < 0)
        {
            x0 = 0.0;
            d0 = 0;
        }
        if (d1 < 0)
        {
            x1 = 0.0;
            d1 = 0;
        }
        i32 p = 0;
        while (p < np)
        {
            i32 slot = h + p;
            if (slot >= np)
            {
                slot = slot - np;
            }
            i32 xb = (eb[e] + slot) * 257;
            i32 ka = c0 + p * 257;
            i32 kb2 = c1 + p * 257;
            k = 0;
            while (k < 257)
            {
                f32 hr = v0 * kr[ka + k] + v1 * kr[kb2 + k];
                f32 hi = v0 * ki[ka + k] + v1 * ki[kb2 + k];
                f32 a1 = flr[xb + k];
                f32 b1x = fli[xb + k];
                f32 a2 = frr[xb + k];
                f32 b2 = fri[xb + k];
                alr[k] = alr[k] + a1 * hr - b1x * hi;
                ali[k] = ali[k] + a1 * hi + b1x * hr;
                arr[k] = arr[k] + a2 * hr - b2 * hi;
                ari[k] = ari[k] + a2 * hi + b2 * hr;
                k = k + 1;
            }
            if (fading == 1)
            {
                ka = d0 + p * 257;
                kb2 = d1 + p * 257;
                k = 0;
                while (k < 257)
                {
                    f32 hr2 = x0 * kr[ka + k] + x1 * kr[kb2 + k];
                    f32 hi2 = x0 * ki[ka + k] + x1 * ki[kb2 + k];
                    f32 c1x = flr[xb + k];
                    f32 d1x = fli[xb + k];
                    f32 c2 = frr[xb + k];
                    f32 d2 = fri[xb + k];
                    blr[k] = blr[k] + c1x * hr2 - d1x * hi2;
                    bli[k] = bli[k] + c1x * hi2 + d1x * hr2;
                    brr[k] = brr[k] + c2 * hr2 - d2 * hi2;
                    bri[k] = bri[k] + c2 * hi2 + d2 * hr2;
                    k = k + 1;
                }
            }
            p = p + 1;
        }
        pa0[e] = b0;
        pa1[e] = b1;
        sa0[e] = s0;
        sa1[e] = s1;
        qa0[e] = w0;
        qa1[e] = w1;
        pfirst[e] = 0;
        // B: Z = YL + j YR on 0..256 and its mirror, inverse FFT
        k = 0;
        while (k < 257)
        {
            wre[k] = alr[k] - ari[k];
            wim[k] = ali[k] + arr[k];
            if (k > 0 && k < 256)
            {
                wre[512 - k] = alr[k] + ari[k];
                wim[512 - k] = arr[k] - ali[k];
            }
            k = k + 1;
        }
        fft512(1.0);
        i = 0;
        while (i < 256)
        {
            ynl[i] = wre[256 + i];
            ynr[i] = wim[256 + i];
            i = i + 1;
        }
        i32 kb0 = ek[e] - 256;
        if (kb0 < 0)
        {
            kb0 = kb0 + 2048;
        }
        i32 zb = e * 2048;
        if (fading == 1)
        {
            k = 0;
            while (k < 257)
            {
                wre[k] = blr[k] - bri[k];
                wim[k] = bli[k] + brr[k];
                if (k > 0 && k < 256)
                {
                    wre[512 - k] = blr[k] + bri[k];
                    wim[512 - k] = brr[k] - bli[k];
                }
                k = k + 1;
            }
            fft512(1.0);
            i = 0;
            while (i < 256)
            {
                f32 w = cast(i + 1, f32) / 256.0;
                i32 zi2 = kb0 + i;
                if (zi2 >= 2048)
                {
                    zi2 = zi2 - 2048;
                }
                zl[zb + zi2] = wre[256 + i] + w * (ynl[i] - wre[256 + i]);
                zq[zb + zi2] = wim[256 + i] + w * (ynr[i] - wim[256 + i]);
                i = i + 1;
            }
        }
        else
        {
            i = 0;
            while (i < 256)
            {
                i32 zi3 = kb0 + i;
                if (zi3 >= 2048)
                {
                    zi3 = zi3 - 2048;
                }
                zl[zb + zi3] = ynl[i];
                zq[zb + zi3] = ynr[i];
                i = i + 1;
            }
        }
        efill[e] = 0;
        if (elw[e] < 100000)
        {
            elw[e] = elw[e] + 1;
        }
    }

'''

NEWENGINE = '''    // start an engine at kernel length m (octave index lv); returns its slot
    i32 newengine(i32 m, i32 lv, f32 f, f32 sr)
    {
        i32 e = 0;
        if (eng == 0)
        {
            e = 1;
        }
        eon[e] = 1;
        em[e] = m;
        elv[e] = lv;
        ep[e] = m / 256;
        if (ep[e] < 1)
        {
            ep[e] = 1;
        }
        // history partitions: at the other end of the 384 from the engine playing (as the device)
        eb[e] = 0;
        if (eng >= 0)
        {
            if (eb[eng] == 0)
            {
                eb[e] = 384 - ep[e];
            }
        }
        eh[e] = 0;
        ek[e] = 0;
        efill[e] = 0;
        pfirst[e] = 1;
        pa0[e] = -1;
        pa1[e] = -1;
        elw[e] = 0;
        etr[e] = -12.0;
        f32 rho = ratio(e, f, sr);
        estep[e] = 1.0 / rho;
        hq[e] = 0;
        hfill[e] = 0;
        hdone[e] = 0;
        hsince[e] = 0;
        ht[e] = -12.0;
        hrho[e] = rho;
        return e;
    }

    // ---- the bank (poly_ref.Bank)

    // node j's kernel at octave lv: lka its address in the pool, lks its build; the nearest published node stands in
    // for a missing one; lka = -1 if the octave has none
    void lookup(i32 j, i32 lv)
    {
        lka = -1;
        lks = 0;
        i32 d = 0;
        while (d < 128 && lka < 0)
        {
            i32 a = j - d;
            i32 b = j + d;
            i32 take = -1;
            if (a >= 0)
            {
                if (nslot[lv * 128 + a] >= 0)
                {
                    take = a;
                }
            }
            if (take < 0 && b < 128)
            {
                if (nslot[lv * 128 + b] >= 0)
                {
                    take = b;
                }
            }
            if (take >= 0)
            {
                lka = lbase[lv] + nslot[lv * 128 + take] * lparts[lv] * 257;
                lks = kser[lv * 128 + take];
            }
            d = d + 1;
        }
    }

    i32 levelindex(i32 m)
    {
        i32 lv = 0;
        i32 x = 64;
        while (x < m)
        {
            x = x * 2;
            lv = lv + 1;
        }
        return lv;
    }

    // a voice plays node j at octave lv (pri 0), or has it next door (pri 1)
    void want(i32 j, i32 lv, i32 pri)
    {
        if (j >= 0 && j < 128)
        {
            if (pri == 0)
            {
                wantt[lv * 128 + j] = clock;
            }
            else
            {
                wantn[lv * 128 + j] = clock;
            }
            luse[lv] = clock;
            lwj[lv] = j;
        }
    }

    // is node j at octave lv built from what it should be built from now
    i32 fresh(i32 j, i32 lv)
    {
        i32 x = lv * 128 + j;
        if (nslot[x] < 0)
        {
            return 0;
        }
        if (fabs(kdep[x] - cdep) > 0.000001 || fabs(kres[x] - cres) > 0.000001 || kinv[x] != cinv || kph[x] != cph)
        {
            return 0;
        }
        if (kver[x] != version[j] || klast[x] != haslast)
        {
            return 0;
        }
        i32 vd = 0;
        if (valid[j] > 0.9)
        {
            vd = 1;
        }
        if (kval[x] != vd)
        {
            return 0;
        }
        if (vd == 0 && kvc[x] != vcnt)
        {
            return 0;
        }
        return 1;
    }

    // the writer's next build -> jnode, jlev (-1: none): played nodes that are missing or stale, then their
    // neighbours, then the rest of each octave in use, nearest the last played node first
    void nextjob()
    {
        jnode = -1;
        jlev = -1;
        i32 best = 1000000;
        i32 lv = 0;
        while (lv < 11)
        {
            if (clock - luse[lv] < LEVEL_RECENT)
            {
                i32 j = 0;
                while (j < 128)
                {
                    i32 x = lv * 128 + j;
                    i32 score = 1000000;
                    if (clock - wantt[x] < WANT_RECENT)
                    {
                        score = 0;
                    }
                    else if (clock - wantn[x] < WANT_RECENT)
                    {
                        score = 1000;
                    }
                    else
                    {
                        i32 dj = j - lwj[lv];
                        if (dj < 0)
                        {
                            dj = 0 - dj;
                        }
                        score = 2000 + dj;
                    }
                    if (score < best)
                    {
                        if (fresh(j, lv) == 0)
                        {
                            best = score;
                            jnode = j;
                            jlev = lv;
                        }
                    }
                    j = j + 1;
                }
            }
            lv = lv + 1;
        }
    }

    // a free slot at octave lv (not holding a node, retired long enough ago that no block still reads it); -1: none
    i32 freeslot(i32 lv)
    {
        i32 s = 0;
        while (s < SLOTS)
        {
            i32 x = lv * SLOTS + s;
            if (sown[x] < 0 && clock - sret[x] > QUARANTINE)
            {
                return s;
            }
            s = s + 1;
        }
        return -1;
    }

'''

DECLS = f'''
    // ---- grid Poly: the bank (poly_ref.Bank), shared by the voices, written by the writer voice
    mono f32[{POOL}] kr;   // kernels: per octave {SLOTS} slots of P x 257 (P: 1 1 1 2 4 .. 256 partitions)
    mono f32[{POOL}] ki;
    mono i32[11] lbase;   // each octave's first slot
    mono i32[11] lparts;
    mono i32[1408] nslot;   // node j at octave lv (lv * 128 + j): its slot, -1 none
    mono i32[1408] kser;    // its build number
    mono f32[1408] kdep;    // what it was built from
    mono f32[1408] kres;
    mono i32[1408] kinv;
    mono i32[1408] kph;
    mono f32[1408] kver;
    mono i32[1408] kval;
    mono i32[1408] kvc;
    mono i32[1408] klast;
    mono i32[1408] wantt;   // clock when a voice last played it
    mono i32[1408] wantn;   // ... last had it next door
    mono i32[{11 * SLOTS}] sown;   // slot (lv * {SLOTS} + s): its node, -1 free
    mono i32[{11 * SLOTS}] sret;   // clock when it was freed
    mono i32[11] luse;      // clock when a voice last played the octave
    mono i32[11] lwj;       // the node it played
    mono i32[11] lcount;    // nodes published at the octave
    mono i32 kserial = 0;
    mono i32 clock = 0;
    mono f32 cdep = 1.0;    // Depth, Resonance, Invert, Phase now (the writer voice's)
    mono f32 cres = 0.0;
    mono i32 cinv = 0;
    mono i32 cph = 0;
    mono i32 jnode = -1;    // the build under way
    mono i32 jlev = -1;
    mono i32 jslot = -1;
    mono i32 jbase = 0;
    mono i32 jval = 0;
    mono i32 jvc = 0;
    i32 lka = -1;
    i32 lks = 0;
    // per engine: the pair of kernels its last block read (A)
    i32[2] elv;
    i32[2] pa0;
    i32[2] pa1;
    i32[2] sa0;
    i32[2] sa1;
    f32[2] qa0;
    f32[2] qa1;
    i32[2] pfirst;
    f32 pu = 0.0;           // Position in nodes, this sample
    // Engine handover
    i32 pp = 0;             // samples since Engine became Poly
    i32 pm = 0;             // samples since Engine became Mono
    f32 pg = 0.0;           // share of Poly's own output (0: Mono's or dry)
    mono i32 vnext = 0;     // voices numbered as they first run
    i32 vrank = -1;         // this voice's number, 0 .. 7: where it switches octaves
    i32 prun = 0;           // samples its engine has run
    i32 msw = 0;            // 1 once Engine has been Mono in this voice's life (Mono's unit plays its grace)
'''

CONTROL = '''            if (vrank < 0)
            {
                vrank = vnext % 8;
                vnext = vnext + 1;
            }
            // ---- grid Poly: Engine handover. pact: this unit runs (Poly, or its hold after a switch to Mono)
            if (mode == 1)
            {
                pm = 0;
                if (pp < 100000000)
                {
                    pp = pp + 1;
                }
            }
            else
            {
                pp = 0;
                msw = 1;
                if (pm < 100000000)
                {
                    pm = pm + 1;
                }
            }
            i32 pact = 1;
            if (mode == 0 && cast(pm, f32) > POLY_OFF * sr)
            {
                pact = 0;
            }
            if (pact == 0)
            {
                eon[0] = 0;
                eon[1] = 0;
                eng = -1;
                nxt = -1;
            }
            else
            {
                // the octave this voice wants and the one it plays: the nodes around Position at both
                i32 mw = level(fq, sr);
                i32 lw = levelindex(mw);
                pu = wpos * 127.0;
                i32 kk = cast(floor(pu), i32);
                if (kk > 126)
                {
                    kk = 126;
                }
                i32 d = -2;
                while (d <= 3)
                {
                    i32 pri = 1;
                    if (d == 0 || d == 1)
                    {
                        pri = 0;
                    }
                    want(kk + d, lw, pri);
                    if (eng >= 0)
                    {
                        if (elv[eng] != lw)
                        {
                            want(kk + d, elv[eng], pri);
                        }
                    }
                    d = d + 1;
                }
                // a first engine, or the next octave's, once the bank has a node there
                if (eng < 0 && nxt < 0 && lcount[lw] > 0)
                {
                    nxt = newengine(mw, lw, fq, sr);
                    xf = 0;
                }
                // the next octave's engine: each voice switches at its own point (vrank), so voices following the
                // same Cutoff don't all hand over in the same samples (a handover runs two engines and fills a
                // history). Down at rr < 1 + 0.012 r (new ratio <= 2.17), up at rr > 2 (1 + 0.012 r) + 0.01 (new
                // ratio >= 1.005): both inside the engines' range (0.9 .. 2.2), and each a switch the other won't undo.
                if (eng >= 0 && nxt < 0)
                {
                    f32 rr = cast(em[eng], f32) * fq / sr;
                    f32 dth = 1.0 + STAGGER * cast(vrank, f32);
                    i32 tm = -1;
                    if (rr < dth && em[eng] < 65536)
                    {
                        tm = em[eng] * 2;
                    }
                    if (rr > 2.0 * dth + 0.01 && em[eng] > 64)
                    {
                        tm = em[eng] / 2;
                    }
                    if (tm > 0)
                    {
                        i32 tl = levelindex(tm);
                        if (tl != lw)
                        {
                            i32 d2 = 0;
                            while (d2 <= 1)
                            {
                                want(kk + d2, tl, 0);
                                d2 = d2 + 1;
                            }
                        }
                        if (lcount[tl] > 0)
                        {
                            nxt = newengine(tm, tl, fq, sr);
                            xf = 0;
                        }
                    }
                }
            }

            // ---- grid Poly: the writer builds the bank (in Poly only)
            if (owns_writer && mode == 1)
            {
                clock = clock + 1;
                cdep = wdep;
                cres = wres;
                cinv = winv;
                cph = wph;
                if (jst == 0 && clock % 64 == 0)    // idle: look for work every 64 samples (a scan of 1408 nodes)
                {
                    nextjob();
                    if (jnode >= 0)
                    {
                        jslot = freeslot(jlev);
                        if (jslot >= 0)
                        {
                            jm = level64(jlev);
                            jbase = lbase[jlev] + jslot * lparts[jlev] * 257;
                            sown[jlev * SLOTS + jslot] = 1000 + jnode;   // reserved while it is built
                            jst = 1;
                            jpos = 0;
                            jpk = 0.0;
                            bpos = cast(jnode, f32) / 127.0;
                            bdep = cdep;
                            bres = cres;
                            binv = cinv;
                            bph = cph;
                            bv0 = version[jnode];
                            bv1 = bv0;
                            blast = haslast;
                            jval = 0;
                            if (valid[jnode] > 0.9)
                            {
                                jval = 1;
                            }
                            jvc = vcnt;
                            pick(bpos);
                            bvc = vcnt;
                            // the stored minimum-phase grid serves another octave of the same node and inputs
                            if (cph == 0 && hcv == 1 && hnode == jnode && fabs(hdep - cdep) < 0.000001 && fabs(hres - cres) < 0.000001 && hinv == cinv && hver == bv0 && hval == jval && hlast == blast && hvc == jvc)
                            {
                                jst = 15;
                            }
                            else
                            {
                                hcv = 0;
                                hnode = jnode;
                                hdep = cdep;
                                hres = cres;
                                hinv = cinv;
                                hver = bv0;
                                hval = jval;
                                hlast = blast;
                                hvc = jvc;
                            }
                        }
                    }
                }
                if (jst > 0)
                {
                    jcr = fmin(jcr + WRITER_RATE, WRITER_CAP);
                    while (jst > 0 && jst < 20 && jcr > 0.0)
                    {
                        jcr = jcr - jobstep();
                    }
                    if (jst == 20)
                    {
                        // publish: the node points at its new slot; the old one waits QUARANTINE, then is free
                        i32 x = jlev * 128 + jnode;
                        i32 old = nslot[x];
                        if (old >= 0)
                        {
                            sown[jlev * SLOTS + old] = -1;
                            sret[jlev * SLOTS + old] = clock;
                        }
                        else
                        {
                            lcount[jlev] = lcount[jlev] + 1;
                        }
                        nslot[x] = jslot;
                        sown[jlev * SLOTS + jslot] = jnode;
                        kserial = kserial + 1;
                        kser[x] = kserial;
                        kdep[x] = bdep;
                        kres[x] = bres;
                        kinv[x] = binv;
                        kph[x] = bph;
                        kver[x] = bv0;
                        kval[x] = jval;
                        kvc[x] = jvc;
                        klast[x] = blast;
                        jst = 0;
                        jcr = 0.0;
                    }
                }
            }

'''


def poly_unit(noreset: str) -> str:
    s = noreset
    for name in JOB_SHARED:
        pat = re.compile(r"^(    )((?:f32|f64|i32)(?:\[\d+\])?\s+%s\s*(?:=[^;]*)?;)" % name, re.M)
        if len(pat.findall(s)) != 1:
            raise SystemExit(f"gen_poly: wavefilter.nitro: {name} not declared once")
        s = pat.sub(r"\1mono \2", s, count=1)
    s = _once(s, "    audio_inport f32<2> sync;\n",
              "    audio_inport f32<2> sync;\n    value_inport i32 mode;       // grid: Engine (0 Mono, 1 Poly)\n"
              "    audio_inport alt;             // grid: the Mono unit's output\n")
    s = _once(s, "    f32[131584] kr;\n    f32[131584] ki;\n", "")
    s = _once(s, "    i32[2] ekc;\n    i32[2] efp;           // kernel crossfade progress (fast samples), -1: none\n", "")
    s = _once(s, "    mono i32 hcv = 0;\n", "    mono i32 hcv = 0;\n    mono i32 hnode = -1;  // grid: what the grid was built from\n"
              "    mono f32 hdep = 0.0;\n    mono f32 hres = 0.0;\n    mono i32 hinv = 0;\n    mono f32 hver = -1.0;\n"
              "    mono i32 hval = 0;\n    mono i32 hlast = 0;\n    mono i32 hvc = 0;\n")
    s = _once(s, "    i32 magic = 0;\n", "    i32 magic = 0;\n" + DECLS)
    # the job writes its partitions into the slot being built
    s = _once(s, "            i32 bp = jbank * 65792 + p * 257;\n", "            i32 bp = jbase + p * 257;\n")
    s = _between(s, "    // one 256-sample block of engine e", "    // generate engine e's fast samples", BLOCK)
    s = _between(s, "    // start an engine at the job's level", "    // the filter's dB at harmonic position h", NEWENGINE)
    s = _once(s, "    i32 level(f32 f, f32 sr)\n",
              "    i32 level64(i32 lv)\n    {\n        i32 m = 64;\n        i32 i = 0;\n        while (i < lv)\n        {\n"
              "            m = m * 2;\n            i = i + 1;\n        }\n        return m;\n    }\n\n    i32 level(f32 f, f32 sr)\n")
    # per-voice init: the shared job state is reset once, with the bank
    s = _once(s, "            eon[0] = 0;\n            eon[1] = 0;\n            hcv = 0;\n            eng = -1;\n            nxt = -1;\n"
              "            jst = 0;\n            jcr = 0.0;\n            since = 512;\n            hasbuilt = 0;\n"
              "            haslast = 0;\n            rcount = 0;\n            rstep = -1;\n            dsil = 1;\n",
              "            eon[0] = 0;\n            eon[1] = 0;\n            eng = -1;\n            nxt = -1;\n"
              "            rcount = 0;\n            rstep = -1;\n            pp = 0;\n            pm = 0;\n            pg = 0.0;\n"
              "            prun = 0;\n")
    bank_init = ("                hcv = 0;\n                hnode = -1;\n                jst = 0;\n                jcr = 0.0;\n"
                 "                haslast = 0;\n                dsil = 1;\n                kserial = 0;\n                clock = 0;\n"
                 "                jnode = -1;\n                i32 lb = 0;\n                i32 lv0 = 0;\n                while (lv0 < 11)\n"
                 "                {\n                    lparts[lv0] = level64(lv0) / 256;\n                    if (lparts[lv0] < 1)\n"
                 "                    {\n                        lparts[lv0] = 1;\n                    }\n                    lbase[lv0] = lb;\n"
                 f"                    lb = lb + SLOTS * lparts[lv0] * 257;\n                    luse[lv0] = -{2 * LEVEL_RECENT};\n"
                 "                    lwj[lv0] = 64;\n                    lcount[lv0] = 0;\n                    lv0 = lv0 + 1;\n                }\n"
                 "                i32 q = 0;\n                while (q < 1408)\n                {\n                    nslot[q] = -1;\n"
                 f"                    wantt[q] = -{2 * WANT_RECENT};\n                    wantn[q] = -{2 * WANT_RECENT};\n"
                 "                    q = q + 1;\n                }\n                q = 0;\n"
                 f"                while (q < {11 * SLOTS})\n                {{\n                    sown[q] = -1;\n"
                 f"                    sret[q] = -{2 * QUARANTINE};\n                    q = q + 1;\n                }}\n")
    s = _once(s, "                vcnt = 0;\n                shared = 714;\n", "                vcnt = 0;\n" + bank_init + "                shared = 714;\n")
    # jobs: the device's single-filter scheduling becomes the bank's (CONTROL)
    s = _between(s, "            // ---- jobs: a first engine", "            // ---- engines\n", CONTROL)
    # engines: in Poly only; before its first engine a voice has no output of its own
    s = _once(s, "            if (nxt >= 0 && hdone[nxt] == 0)\n            {\n                history(nxt);\n            }\n",
              "            if (nxt >= 0 && hdone[nxt] == 0)\n            {\n                history(nxt);\n            }\n")
    # before its first engine a voice's own path is dry, as the device's (Auto Gain then tracks something real); the
    # handover below doesn't play it
    s = _once(s, "            if (eng >= 0)\n            {\n                advance(eng, fq, sr);\n",
              "            if (eng >= 0)\n            {\n                if (prun < 100000000)\n                {\n"
              "                    prun = prun + 1;\n                }\n                advance(eng, fq, sr);\n")
    # output: auto gain and safety on its own output, then the handover: Mono's (alt) while Mono plays, else dry
    s = _once(s, "            wl = safety(wl);\n            wr = safety(wr);\n            out = <wl, wr>;\n",
              "            wl = safety(wl);\n            wr = safety(wr);\n"
              "            f32<2> av = alt;\n            f32 fbl = dryl;\n            f32 fbr = dryr;\n"
              f"            i32 monoon = 0;   // Mono's unit plays (the same rule as its own)\n"
              f"            if (mode == 0 || (msw == 1 && cast(pp, f32) <= {MONO_GRACE} * sr))\n            {{\n"
              "                monoon = 1;\n                fbl = av[0];\n                fbr = av[1];\n            }\n"
              "            if (eng < 0)\n            {\n                prun = 0;\n            }\n"
              "            // from Mono: wait for its own Auto Gain to settle; a voice born in Poly takes its engine at once\n"
              f"            f32 tg = 0.0;\n            if (eng >= 0 && (monoon == 0 || cast(prun, f32) > {POLY_SETTLE} * sr))\n            {{\n"
              f"                if (mode == 1 || cast(pm, f32) < {POLY_HOLD} * sr)\n                {{\n                    tg = 1.0;\n"
              "                }\n            }\n            if (tg > pg)\n            {\n                pg = fmin(tg, pg + 1.0 / 256.0);\n"
              "            }\n            else\n            {\n                pg = fmax(tg, pg - 1.0 / 256.0);\n            }\n"
              "            out = <fbl + pg * (wl - fbl), fbr + pg * (wr - fbr)>;\n")
    for k, v in {"SLOTS": SLOTS, "QUARANTINE": QUARANTINE, "WANT_RECENT": WANT_RECENT, "LEVEL_RECENT": LEVEL_RECENT,
                 "WRITER_RATE": f"{WRITER_RATE}", "WRITER_CAP": f"{WRITER_CAP}", "POLY_OFF": f"{POLY_OFF}", "STAGGER": f"{STAGGER}"}.items():
        s = re.sub(r"\b%s\b" % k, str(v), s)
    for gone in ("ekc[", "efp[", "jbank * 65792"):
        if gone in s:
            raise SystemExit(f"gen_poly: {gone} still used")
    s = pace_history(s)
    return s.replace("DIAGNOSTIC P6, no reset.", "Poly engine (DESIGN.md, \"Mono and Poly\"; poly_ref.py).", 1)
