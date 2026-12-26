"""Listening files for milestone 1: every scene through both ear models, loudness matched, plus a player page.
Run: uv run --no-project --with numpy --with numba python render.py <out folder>        (macOS: the voice uses `say`)"""
import html
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

import ref

SR = 48000
LABEL = {"A": "measured", "B": "classic"}            # not shown on the page; key.txt says it
rng = np.random.default_rng(7)


def t_(s):
    return np.arange(int(s * SR)) / SR


def hp(x, f):
    """One-pole high-pass, through the spectrum."""
    s, q = np.fft.rfft(x), np.fft.rfftfreq(len(x), 1 / SR)
    return np.fft.irfft(s * (1j * q) / (1j * q + f), len(x))


def drums(secs):
    out = np.zeros(int(secs * SR) + SR)
    kt, st, ht = t_(0.35), t_(0.25), t_(0.09)
    kick = np.sin(2 * np.pi * (48 * kt + 9 * (1 - np.exp(-kt * 28)))) * np.exp(-kt * 11)
    snare = (hp(rng.standard_normal(len(st)), 1500) * 0.5 + 0.5 * np.sin(2 * np.pi * 190 * st)) * np.exp(-st * 20)
    step = int(60 / 112 / 4 * SR)
    for k in range(int(secs * SR / step)):
        def add(v, g):
            out[k * step:k * step + len(v)] += v * g
        b = k % 16
        if b in (0, 6, 10):
            add(kick, 0.9)
        if b in (4, 12):
            add(snare, 0.7)
        if b % 2 == 0:
            add(hp(rng.standard_normal(len(ht)), 6000) * np.exp(-ht * (18 if b == 14 else 60)), 0.35)
    return out[:int(secs * SR)]


def bursts(secs):
    out, n = np.zeros(int(secs * SR)), int(0.18 * SR)
    env = np.minimum(1, np.minimum(np.arange(n), n - np.arange(n)) / (0.01 * SR))
    f = np.fft.rfftfreq(n, 1 / SR)
    for s in np.arange(0, secs - 0.3, 0.3):
        pink = np.fft.irfft(np.fft.rfft(rng.standard_normal(n)) / np.sqrt(np.maximum(f, 80)), n)
        i = int(s * SR)
        out[i:i + n] += pink / pink.std() * 0.2 * env
    return out


def pluck(secs):
    out = np.zeros(int(secs * SR) + SR)
    t = t_(0.7)
    for k in range(int(secs / 0.25)):
        f = 220 * 2 ** ([0, 7, 12, 15, 19, 12, 15, 7][k % 8] / 12)
        v = sum(np.sin(2 * np.pi * f * h * t) / h * np.exp(-t * (3 + 0.45 * h)) for h in range(1, int(16000 / f)))
        i = int(k * 0.25 * SR)
        out[i:i + len(t)] += v * np.minimum(1, t / 0.003) * 0.2
    return out[:int(secs * SR)]


def voice(secs):
    text = ("I am walking slowly around you. Listen to where I am standing. "
            "Six silver spoons, sitting by the kitchen sink. Now I am still talking, and still moving.")
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["say", "-r", "170", "-o", f"{d}/v.wav", "--file-format=WAVE", f"--data-format=LEI16@{SR}", text],
                       check=True)
        with wave.open(f"{d}/v.wav") as w:
            assert w.getframerate() == SR and w.getnchannels() == 1
            v = np.frombuffer(w.readframes(w.getnframes()), "<i2") / 32768
    return np.resize(np.concatenate([v, np.zeros(SR // 3)]), int(secs * SR))


def polar(az, el, d):
    a, e = np.radians(az), np.radians(el)
    return np.stack([np.sin(a) * np.cos(e), np.cos(a) * np.cos(e), np.sin(e)], -1) * np.asarray(d)[..., None]


def circle(n, d):
    return polar(np.linspace(0, 360, n), 0 * np.arange(n), np.full(n, d))


def arc(n):
    """Low in front, up over the head to behind, and back."""
    s = 0.5 - 0.5 * np.cos(np.linspace(0, 2 * np.pi, n))
    return polar(0 * s, -40 + 200 * s, np.full(n, 1.2))


def updown(n):
    return polar(np.full(n, 0.0), 15 + 50 * np.sin(np.linspace(0, 4 * np.pi, n) - np.pi / 2), np.full(n, 1.2))


def swap(n):
    k = (np.arange(n) / SR // 2).astype(int) % 2
    return polar(180.0 * k, 0.0 * k, np.full(n, 1.2))


def nearfar(n):
    s = 0.5 - 0.5 * np.cos(np.linspace(0, 2 * np.pi, n))
    return polar(np.full(n, 40.0), 0 * s, 0.22 * (9 / 0.22) ** s)


# name, what happens, source, path, seconds, room half width (None: no room)
SCENES = [
    ("1 Circle, drums", "Starts in front, goes right, behind you, left, and back to the front.", drums, lambda n: circle(n, 1.2), 12, None),
    ("2 Circle, voice", "The same circle with a voice.", voice, lambda n: circle(n, 1.2), 12, None),
    ("3 Down and up, noise", "Straight ahead: starts low, rises above your forehead, sinks again. Twice.", bursts, updown, 12, None),
    ("4 Over the head, plucks", "Starts low in front, passes overhead to behind you, and comes back.", pluck, arc, 12, None),
    ("5 Front or behind, voice", "Jumps every 2 seconds: front, behind, front, behind...", voice, swap, 12, None),
    ("6 Near and far, voice", "Front right: from beside your head to 9 metres away and back. With the room.", voice, nearfar, 12, 8.0),
    ("7 Circle in a room, drums", "Scene 1 again, now in a room.", drums, lambda n: circle(n, 2.0), 12, 4.0),
    ("8 Down and up in a room, noise", "Scene 3 again, now in a room.", bursts, updown, 12, 4.0),
]


def loudness(y):
    """K-weighting-like: lows below 60 Hz out, +4 dB above 1.5 kHz; mean power, dB."""
    s, f = np.fft.rfft(y, axis=0), np.fft.rfftfreq(len(y), 1 / SR)
    w = (f ** 2 / (f ** 2 + 60 ** 2)) * np.sqrt((1 + 2.5 * (f / 1500) ** 4) / (1 + (f / 1500) ** 4))
    return 10 * np.log10(np.mean(np.fft.irfft(s * w[:, None], len(y), axis=0) ** 2) * 2)


def save(path, y):
    v = np.round(np.clip(y, -1, 1) * 8388607).astype("<i4")
    raw = v.reshape(-1, 1).view(np.uint8).reshape(-1, 4)[:, :3].tobytes()
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2), w.setsampwidth(3), w.setframerate(SR), w.writeframes(raw)


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, what, source, path, secs, half in SCENES:
        x = source(secs)
        fade = np.minimum(1, np.minimum(np.arange(len(x)), len(x) - np.arange(len(x))) / (0.02 * SR))
        x = x * fade
        p = ref.blocks(path(len(x)), len(x), SR)
        wet = sum(ref.room(x, p, half, SR)) * 0.6 if half else 0
        y = {k: ref.place(x, p, ears, SR) + wet for k, ears in LABEL.items()}
        gain = {k: 10 ** ((-20 - loudness(v)) / 20) for k, v in y.items()}
        top = max(np.abs(v * gain[k]).max() for k, v in y.items())
        trim = min(1, 0.89 / top)
        for k, v in y.items():
            save(out / f"{name} - {k}.wav", v * gain[k] * trim)
        lo = [loudness(v * gain[k] * trim) for k, v in y.items()]
        print(f"{name:34s} loudness A {lo[0]:.2f} B {lo[1]:.2f} dB   peak {top * trim:.2f}   trim {20 * np.log10(trim):.1f} dB")
        rows.append((name, what))
    (out / "key.txt").write_text("\n".join(f"{k} = {v} ears" for k, v in LABEL.items()) + "\n")
    page = (Path(__file__).parent / "player.html").read_text()
    items = "\n".join(f'<li data-name="{html.escape(n)}"><h2>{html.escape(n)}</h2><p>{html.escape(w)}</p></li>' for n, w in rows)
    (out / "index.html").write_text(page.replace("<!-- SCENES -->", items))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
