"""The panel without Bitwig: view.nitro's numbers for a movement, the display code, faceplate, knobs and handles.
uv run --no-project --with skia-python --with numpy --with pillow python render_panel.py out.png [scale]  -> a sheet of positions"""
import io, math, os, sys
from pathlib import Path
import skia
from PIL import Image, ImageDraw
HERE = Path(__file__).resolve().parent
BP = Path(os.environ.get("BLUEPRINT", Path.home() / "dev/bitwig-devices-blueprint"))
sys.path[:0] = [str(HERE), str(BP), str(BP / "tools/nitro_ast/src")]
from devices.common import retro
from spec import RETRO as conf
RANGE = {"POS_X": (-100, 100), "POS_Y": (-100, 100), "POS_Z": (-100, 100), "NEAR_FAR": (0, 100), "OUTPUT": (-24, 12), "ROOM": (0, 100), "WIDTH": (0, 100), "FADE": (0, 100)}
DEFAULT = {"POS_X": 0, "POS_Y": 50, "POS_Z": 0, "NEAR_FAR": 35, "OUTPUT": 0, "ROOM": 30, "WIDTH": 30, "FADE": 50, "SPEAKERS": 0}


def shader():
    unit = BP / "devices/eb-unit"
    src = "uniform float3 iResolution;\n" + "".join(p.read_text() for p in (unit / "frame.sksl", unit / "retro.sksl", HERE / "panel.sksl"))
    e = skia.RuntimeEffect.MakeForShader(src)
    return e[0] if isinstance(e, tuple) else e


def feed(path, level, width, nf, room, phase=.4):
    """view.nitro's three outputs. path(age in seconds) -> x, y, z in -1..1."""
    w = lambda v, top: math.floor(max(0, min(1, v)) * top + .5)
    x, y, z = path(0)
    now = [w(x / 2.4 + .5, 4094) + 4096 * w(phase, 255), w(y / 2.4 + .5, 4094) + 4096 * w(level, 255),
           w(z / 2.4 + .5, 4094) + 4096 * w(width / 100, 255), w(nf / 100, 4094) + 4096 * w(room / 100, 255)]
    t = [sum(w(v / 2.4 + .5, 254) * 256 ** i for i, v in enumerate(path((k + phase) * .075))) for k in range(8)]
    return now, t[:4], t[4:]


def panel(eff, u, path=None, level=.8, stereo=1, **knobs):
    k = {**DEFAULT, **knobs}
    path = path or (lambda age: (k["POS_X"] / 100, k["POS_Y"] / 100, k["POS_Z"] / 100))
    img = Image.new("RGBA", (round(conf["width"] * u), round(53 * u)), (10, 12, 13, 255))
    data = feed(path, level, k["WIDTH"] * stereo, k["NEAR_FAR"], k["ROOM"])
    for x, y, w, h in (conf["window"], *conf["extra_windows"]):
        b, pw, ph = skia.RuntimeShaderBuilder(eff), round(w * u), round(h * u)
        b.setUniform("iResolution", skia.V3(pw, ph, 1))
        for name, v in zip(("audioLow", "audioMedium", "audioHigh"), data):
            b.setUniform(name, [float(q) for q in v])
        surf, p = skia.Surface(pw, ph), skia.Paint()
        p.setShader(b.makeShader()); surf.getCanvas().drawRect(skia.Rect.MakeWH(pw, ph), p)
        img.paste(Image.fromarray(surf.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)), (round(x * u), round(y * u)))
    d = ImageDraw.Draw(img)
    (px, py, pw, ph), (sx, sy, sw, sh) = conf["extra_windows"]          # Bitwig's drag handles, roughly
    for hx, hy in ((px + pw * (k["POS_X"] + 110) / 220, py + ph * (110 - k["POS_Y"]) / 220), (sx + sw / 2, sy + sh * (110 - k["POS_Z"]) / 220)):
        d.ellipse((hx * u - u, hy * u - u, hx * u + u, hy * u + u), outline=(235, 235, 235, 255), width=max(1, round(u / 4)))
    for ident, q in conf["knobs"].items():
        g, (lo, hi) = retro.KNOBS[q["size"]], RANGE[ident]
        t, t0 = (k[ident] - lo) / (hi - lo), .5 if lo < 0 < hi else 0
        cx, cy, r = (q["x"] + g["cx"]) * u, (q["y"] + g["cy"]) * u, g["arc"][1] * u
        d.arc((cx - r, cy - r, cx + r, cy + r), 135, 405, fill=(38, 38, 38, 255), width=round(.5 * u))
        a, b_ = sorted((t0, t))
        if b_ > a:
            d.arc((cx - r, cy - r, cx + r, cy + r), 135 + 270 * a, 135 + 270 * b_, fill=(245, 128, 35, 255), width=round(.5 * u))

    def over(png, x, y, w, h):
        im = Image.open(io.BytesIO(png)).convert("RGBA").resize((round(w * u), round(h * u)), Image.Resampling.LANCZOS)
        full = Image.new("RGBA", img.size); full.paste(im, (round(x * u), round(y * u))); img.alpha_composite(full)
    over(FACE, 0, 0, conf["width"], 53)
    d = ImageDraw.Draw(img)
    for ident, q in conf["knobs"].items():
        g, (lo, hi) = retro.KNOBS[q["size"]], RANGE[ident]
        over(retro._knob_png(q["size"]), q["x"], q["y"], g["w"], g["h"])
        for x0, y0, x1, y1, w, c in retro.pointer_lines(q["size"], round((k[ident] - lo) / (hi - lo) * (retro.STEPS - 1))):
            d.line([(q["x"] + x0) * u, (q["y"] + y0) * u, (q["x"] + x1) * u, (q["y"] + y1) * u], fill=c, width=max(1, round(w * u)))
    if k["SPEAKERS"]:
        at = conf["lamps"]["SPEAKERS"]["at"]; over(retro._lit_png(), at[0] - 4.5, at[1] - 4.5, 9, 9)
    return img.convert("RGB")


def circle(r, z, period, start):
    return lambda age: (r * math.sin(start - 2 * math.pi * age / period), r * math.cos(start - 2 * math.pi * age / period), z)


if __name__ == "__main__":
    out, u = sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 8
    eff, FACE = shader(), retro._face(conf)
    a = circle(.9, .5, 2.8, 2.3); b = circle(.9, 0, 2.8, 5.6)
    shots = [panel(eff, u), panel(eff, u, a, POS_X=round(100 * a(0)[0]), POS_Y=round(100 * a(0)[1]), POS_Z=50, WIDTH=0, ROOM=80, NEAR_FAR=70),
             panel(eff, u, b, POS_X=round(100 * b(0)[0]), POS_Y=round(100 * b(0)[1]), NEAR_FAR=0, stereo=0, SPEAKERS=1),
             panel(eff, u, POS_X=0, POS_Y=0, POS_Z=100, WIDTH=100, ROOM=100, NEAR_FAR=100, level=.2)]
    sheet = Image.new("RGB", (shots[0].width, sum(s.height + 8 for s in shots)))
    y = 0
    for s in shots:
        sheet.paste(s, (0, y)); y += s.height + 8
    sheet.save(out); print("rendered", sheet.size, "faceplate", len(FACE) // 1024, "KB")
