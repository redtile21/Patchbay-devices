"""Offline checks of ref.py. Run: uv run --no-project --with numpy --with numba python test_dsp.py"""
import sys
import numpy as np
import ref

SR = 48000
FAILS = []


def check(name, ok, detail=""):
    print(f"  {'pass' if ok else 'FAIL'}  {name}  {detail}")
    FAILS.extend([] if ok else [name])


def at(az, el=0.0, d=1.0):
    a, e = np.radians(az), np.radians(el)
    return np.array([np.sin(a) * np.cos(e), np.cos(a) * np.cos(e), np.sin(e)]) * d


def still(x, pos, ears, **k):
    return ref.place(x, np.repeat(pos[None], len(x) // ref.BLOCK + 2, 0), ears, SR, **k)


def response(pos, ears):
    x = np.zeros(4096)
    x[64] = 1
    y = still(x, pos, ears)
    return np.fft.rfftfreq(4096, 1 / SR), np.fft.rfft(y, axis=0), y


def db(v):
    return 20 * np.log10(np.maximum(np.abs(v), 1e-9))


def lag(y):
    """Left later than right, in microseconds, below 3 kHz."""
    n = len(y) * 16
    f = np.fft.rfftfreq(len(y), 1 / SR)
    s = np.fft.rfft(y, axis=0) * (f < 3000)[:, None]
    i = np.argmax(np.fft.irfft(s[:, 0] * np.conj(s[:, 1]), n))
    return (i - n if i > n / 2 else i) / (16 * SR) * 1e6


for ears in ("classic", "measured"):
    print(ears)
    f, h, y = response(at(90), ears)
    hi = (f > 3000) & (f < 6000)
    check("right source: right ear louder and earlier", db(h[hi, 1]).mean() > db(h[hi, 0]).mean() + 6 and lag(y) > 400,
          "%.1f dB, %.0f us" % (db(h[hi, 1]).mean() - db(h[hi, 0]).mean(), lag(y)))
    _, m, _ = response(at(-90), ears)
    check("mirror symmetric", np.allclose(h, m[:, ::-1], atol=1e-6))
    _, c, _ = response(np.zeros(3), ears)
    band = (f > 50) & (f < 12000)
    check("centre of the head is flat", np.ptp(db(c[band])) < 0.6, "%.2f dB" % np.ptp(db(c[band])))
    lags = np.array([lag(response(at(a), ears)[2]) for a in (30, 60, 90)])
    r = np.radians([30, 60, 90])
    want = (0.0875 * 1.2 if ears == "classic" else ref.T["radius"]) * (np.sin(r) + r) / ref.C * 1e6
    check("time difference as a head's (measured: the dummy head's)", abs(lags - want).max() < (130 if ears == "classic" else 40),
          f"{np.round(lags)} us, want {np.round(want)}")
    fr, bk, up, dn = (db(response(at(*q), ears)[1][:, 1]) for q in ((0, 0), (180, 0), (0, 80), (0, -45)))
    w = (f > 3000) & (f < 14000)
    print("        colour, rms dB, 3-14 kHz: front/back %.1f  front/up %.1f  front/down %.1f" %
          tuple(np.sqrt(np.mean((a - b)[w] ** 2)) for a, b in ((fr, bk), (fr, up), (fr, dn))))
    near = [response(at(a, e, 0.2), ears)[1] for a in range(0, 360, 45) for e in (-60, 0, 60)]
    loud = max(10 * np.log10(np.mean(np.abs(q) ** 2, 0)).max() for q in near)
    check("closest distance: white noise rises less than 20 dB", loud < 20,
          "%.1f dB (highest narrow peak %.1f dB)" % (loud, max(db(q).max() for q in near)))
    # clicks: a tone while the source jumps across the head; what appears above 4 kHz
    n = SR
    t = np.arange(n) / SR
    x = 0.5 * np.sin(2 * np.pi * 500 * t)
    path = np.where((t < 0.5)[:, None], at(-90), at(90))
    z = ref.place(x, ref.blocks(path, n, SR), ears, SR)[SR // 2 - 2400:SR // 2 + 7200]
    s = db(np.fft.rfft(z * np.hanning(len(z))[:, None], axis=0) / (len(z) / 4))
    fz = np.fft.rfftfreq(len(z), 1 / SR)
    check("a jump across the head doesn't click", s[fz > 4000].max() < -70, "%.0f dB above 4 kHz" % s[fz > 4000].max())
    check("finite and settles", np.isfinite(y).all() and abs(y[-100:]).max() < 1e-5)

print("device")
imp = np.zeros((4096, 2))
imp[64] = 1
f = np.fft.rfftfreq(4096, 1 / SR)
band = (f > 60) & (f < 16000)
pos = dict(lr=70, fb=-40, ud=30, nf=20)
p = ref.knobs_to_path(*pos.values(), 4096, SR)
a, b = ref.device(imp, **pos), ref.place(ref.height(imp[:, 0], p, SR), p, "classic", SR)
check("tone filters before the ears equal the milestone 1 sound plus height", 20 * np.log10(abs(a - b).max() / abs(b).max()) < -100,
      "%.0f dB" % (20 * np.log10(max(abs(a - b).max(), 1e-12) / abs(b).max())))
worst = 0
for lr in (0, 30, 60, 100):
    y = ref.device(imp, lr=lr, speakers=True)
    s = db(np.fft.rfft(y.mean(1)))[band]
    far = np.ptp(s)
    worst = max(worst, far)
    print("        speakers, side %3d: mono sum varies %.2f dB, R-L %.1f dB" %
          (lr, far, db(np.sqrt((y[:, 1] ** 2).sum())) - db(np.sqrt((y[:, 0] ** 2).sum()))))
check("speakers: mono sum within +-1 dB", worst < 2, "%.2f dB in all" % worst)

print("room")
x = np.zeros((SR * 6, 2))
x[100] = 1
q = len(x) // ref.BLOCK + 3
for nf in (0, 35, 100):
    for spk in (False, True):
        for room in (0.3, 1.0):
            e, l = ref.room_sound(x[:, 0], 0 * x[:, 0], ref.knobs_to_path(30, 50, 0, nf, len(x), SR), np.full(q, ref.half_width(nf)),
                                  np.full(q, 0.5), np.full(q, room), spk, SR)
            e, l = (v * g for v, g in zip((e, l), ref.room_gains(room)))
            en = np.cumsum((l ** 2).sum(1)[::-1])[::-1]
            rt = np.argmax(en < en[0] * 1e-6) / SR
            lead = 10 * np.log10((l ** 2).sum() / (e ** 2).sum())
            corr = np.corrcoef(l.T)[0, 1]
            last = (np.nonzero(abs(e).sum(1) > 1e-4 * abs(e).max())[0][-1] - 100) / SR * 1000
            check(f"Near/Far {nf}, Room {room * 100:.0f}, {'speakers' if spk else 'phones'}: tail and echoes balanced, echoes fused",
                  0.2 < rt < 5 and abs(corr) < 0.3 and lead > (-10 if room < 1 else 3) and last < 50,
                  "60 dB in %.2f s, tail over echoes %.1f dB, last echo %.0f ms" % (rt, lead, last))
print("room and width in use")
rng = np.random.default_rng(1)
n = SR * 2
f = np.fft.rfftfreq(n, 1 / SR)
pink = np.fft.irfft(np.fft.rfft(rng.standard_normal((n, 2)), axis=0) / np.sqrt(np.maximum(f, 60))[:, None], n, axis=0)
pink *= 0.1 / pink.std()

bright = np.diff(pink, axis=0, prepend=0) * 5                  # bass bends around the head: it can't show this


def stats(y):
    e = (y[SR:] ** 2).mean(0)
    return 10 * np.log10(e[1] / e[0]), 10 * np.log10(e.mean()), np.corrcoef(y[SR:].T)[0, 1]


for nf in (0, 35, 70, 100):
    lv = [stats(ref.device(pink, nf=nf, room=r))[1] for r in (0, 30, 60, 100)]
    check(f"Room keeps the loudness, Near/Far {nf}", np.ptp(lv) < 2, " ".join("%.1f" % v for v in lv))
    side = [stats(ref.device(bright, lr=100, fb=0, nf=nf, room=r, width=30))[0] for r in (0, 30, 100)]
    check(f"a sound at your side stays there with Room up, Near/Far {nf}", min(side) > 7, " ".join("%.1f dB" % v for v in side))
wet = [np.subtract(*(10 * np.log10((v ** 2).mean()) for v in (ref.device(pink, room=r) / ref.steady(0.94, 1.57, r / 100) - ref.device(pink), ref.device(pink)))) for r in (10, 30, 50, 70, 100)]
check("Room comes in gradually", wet[1] < -9 and min(np.diff(wet)) > 2.5 and wet[-1] > -1, "wet against dry at 10/30/50/70/100: " + " ".join("%.1f" % v for v in wet))
mono = np.repeat(pink.mean(1)[:, None], 2, 1)
part = []
for a in np.radians(range(0, 360, 15)):
    k = dict(lr=80 * np.sin(a), fb=80 * np.cos(a) / 1.2)
    y, m = ref.device(pink, width=100, **k), ref.device(mono, **k)
    part.append(stats(y - m)[1] - stats(m)[1])
check("Width holds all around the head", min(part) > -9 and np.ptp(part) < 5, "difference against mono part %.1f to %.1f dB" % (min(part), max(part)))
for name, k in {"overhead": dict(fb=0, ud=100), "inside the head": dict(fb=0)}.items():
    c = stats(ref.device(pink, width=100, **k))[2]
    check(f"Width works {name}", c < 0.8, "correlation %.2f" % c)
print("ALL PASS" if not FAILS else "FAILED: " + ", ".join(FAILS))
sys.exit(bool(FAILS))
