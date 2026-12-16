"""Render the display (curve, marker, scope) from the device's own output: tableshaper.nitro and the eight tile units, run as C (nitro_c; build it
first: sh ../nitro_c/build.sh), drawn by the generated source/scope<n>.sksl with local Skia, side by side as on the panel.
Run: ~/dev/bitwig-devices-blueprint/.venv/bin/python render_scope.py  -> scope.png"""
import sys
from pathlib import Path

import numpy as np
import skia

HERE = Path(__file__).resolve().parent
SRC = HERE.parent.parent / "source"
sys.path.insert(0, str(HERE.parent / "nitro_c"))
import test_nitro as tn  # noqa: E402
import ref  # noqa: E402

PX = 6.36            # pixels per grid unit in a 100 % screenshot of the panel
W, H = 64, 24        # the scope, in grid units (eight tiles of 8)
TILES = 8
TABLES = "/Users/scott/dev/WT Wavetables/Waveshaping/"
SAW = "saw"         # a 130.8 Hz saw (C3); "music": test_nitro's music; "idle": music then 2.5 s of silence
CASES = [("Distortion/Simple Sym", 0.3, 0.0, 0.0, SAW), ("Distortion/Beef 2", 0.5, 3.0, 0.0, SAW),
         ("Folding/Foldback", 0.6, 0.0, 0.15, SAW), ("Folding/Brutalism", 0.5, 3.0, 0.0, "music"),
         ("Folding/Foldback", 0.6, 0.0, 0.0, "idle")]


def signal(kind):
    if kind == SAW:
        t = np.arange(24000) / 48000.0
        s = 0.5 * (2.0 * ((t * 130.813) % 1.0) - 1.0)
        return np.stack([s, s], 1)
    if kind == "music":
        return tn.music(0.5)
    return np.concatenate([tn.music(0.5), np.zeros((120000, 2))])


def render(raw, scale):
    tw, th = round(W / TILES * PX * scale), round(H * PX * scale)
    surf = skia.Surface(tw * TILES, th)
    c = surf.getCanvas()
    c.clear(skia.Color(37, 37, 37))
    for t in range(TILES):
        eff = skia.RuntimeEffect.MakeForShader("uniform float3 iResolution;\n" + (SRC / f"scope{t}.sksl").read_text())
        assert eff, t
        uni = np.array([tw, th, 1.0] + list(raw[12 * t:12 * t + 12]), dtype=np.float32)
        c.save()
        c.translate(t * tw, 0)
        c.drawRect(skia.Rect.MakeWH(tw, th), skia.Paint(Shader=eff.makeShader(skia.Data.MakeWithCopy(uni.tobytes()))))
        c.restore()
    return surf.makeImageSnapshot()


def main():
    shots = []
    for name, pos, drive, bias, kind in CASES:
        fr = ref.read_wt(TABLES + name + ".wt")
        tn.device(fr, signal(kind), {**ref.DEFAULTS, "position": pos, "drive": drive, "bias": bias}, warm=12 * 48000)
        raw = np.zeros(12 * TILES, np.float32)
        tn.LIB.scope(tn.p32(raw))
        shots.append(raw)
    for scale, out in ((1, "scope.png"), (2, "scope@2x.png")):
        imgs = [render(r, scale) for r in shots]
        sheet = skia.Surface(imgs[0].width(), sum(i.height() + 8 for i in imgs))
        c = sheet.getCanvas()
        c.clear(skia.Color(70, 70, 70))
        for k, img in enumerate(imgs):
            c.drawImage(img, 0, k * (img.height() + 8))
        sheet.makeImageSnapshot().save(str(HERE / out), skia.kPNG)
    print(HERE / "scope.png")


if __name__ == "__main__":
    main()
