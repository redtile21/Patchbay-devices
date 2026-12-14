"""Render source/panel.sksl offline (local Skia) with the display data the device itself outputs: wavefilter.nitro run
through nitro_c (build it first: nitro_c/build.sh), on real tables.
Run: ~/dev/bitwig-devices-blueprint/.venv/bin/python render_display.py  -> build/display.png"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import skia

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "source"
sys.path.insert(0, str(HERE / "nitro_c"))
from test_nitro import device, noise  # noqa: E402
import test_dsp as td  # noqa: E402

SCALE = 3


def render(effect, data, w=256, h=96):
    W, H = w * SCALE, h * SCALE
    uni = np.array([W, H, 1.0] + list(data), dtype=np.float32)
    shader = effect.makeShader(skia.Data.MakeWithCopy(uni.tobytes()))
    surface = skia.Surface(W, H)
    c = surface.getCanvas()
    c.clear(skia.Color(16, 17, 20))
    grid = skia.Paint(Color=skia.Color(40, 44, 50), StrokeWidth=1)
    for f in (100, 1000, 10000):
        x = math.log(f / 20) / math.log(1000) * W
        c.drawLine(x, 0, x, H, grid)
    c.drawRect(skia.Rect(0, 0, W, H), skia.Paint(Shader=shader))
    return surface.makeImageSnapshot()


def main():
    text = (SRC / "panel.sksl").read_text()
    effect = skia.RuntimeEffect.MakeForShader("uniform float3 iResolution;\n" + text)
    if effect is None:
        raise SystemExit("shader did not compile")
    fat = td.FILTERS / "Classic" / "Fat Q Lowpass.wt"
    combs = sorted((td.FILTERS / "Combs").glob("*.wt"))[0]
    form = sorted((td.FILTERS / "Formants").glob("*.wt"))[0]
    cases = [
        ("Fat Q Lowpass, 200 Hz", fat, dict(freq=1 / 3)),
        ("Fat Q Lowpass, 200 Hz, Resonance 100%", fat, dict(freq=1 / 3, res=1.0)),
        ("Fat Q Lowpass, 200 Hz, Invert", fat, dict(freq=1 / 3, invert=True)),
        (f"{combs.stem}, 600 Hz, Position 30%", combs, dict(freq=td.knob(30.0), position=0.3)),
        (f"{form.stem}, 60 Hz, Resonance 50%", form, dict(freq=td.knob(3.0), position=0.6, res=0.5)),
        ("Fat Q Lowpass, 20 kHz", fat, dict(freq=1.0)),
    ]
    out = skia.Surface(256 * SCALE * 2 + 30, (96 * SCALE + 40) * 3)
    oc = out.getCanvas()
    oc.clear(skia.Color(60, 60, 60))
    font = skia.Font(None, 22)
    white = skia.Paint(Color=skia.ColorWHITE)
    x = noise(4000)
    for i, (title, path, kw) in enumerate(cases):
        _, disp = device(td.read_wt(path), x, td.params(**kw), warm=30000)
        img = render(effect, disp[-1])
        px, py = (i % 2) * (256 * SCALE + 30), (i // 2) * (96 * SCALE + 40)
        oc.drawString(title, px + 4, py + 26, font, white)
        oc.drawImage(img, px, py + 36)
    dest = HERE.parent / "build" / "display.png"
    dest.parent.mkdir(exist_ok=True)
    out.makeImageSnapshot().save(str(dest))
    print(dest)


if __name__ == "__main__":
    main()
