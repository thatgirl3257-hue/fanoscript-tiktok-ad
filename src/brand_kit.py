"""Fano Store basic brand kit: logos, colours and Discord reaction emoji.

    python -m src.brand_kit          # -> brand_kit/ (+ brand_kit.zip in output/)

brand_kit/
  logos/      white logo, purple logo (for light backgrounds), app tiles 512/1024
  colors/     palette.png + palette.json (the 12 brand colours)
  images/     the store's own images from fanoscript.com
  reactions/  128x128 transparent PNG emoji in the brand style + preview sheet

Everything is drawn with Pillow (no AI images); the logo is the store's own.
"""
from __future__ import annotations

import json
import math
import shutil
import sys
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config  # noqa: E402
from src import scraper  # noqa: E402
from src.banners import logo_tile, text_img  # noqa: E402
from src.designer import linear_gradient, load_image, pick_image  # noqa: E402

P = {k: config.hex_rgb(v) for k, v in config.PALETTE.items()}
OUT = config.ROOT_DIR / "brand_kit"
S = 512                      # drawing size; emoji are saved at 128
EMOJI = 128

NAMES_AR = {
    "brand_purple": "بنفسجي الهوية", "dark_purple": "بنفسجي غامق", "magenta": "ماجنتا",
    "light_lilac": "ليلكي فاتح", "gem_pink": "وردي الجواهر", "white": "أبيض",
    "ground_deep": "أرضية عميقة", "ground_mid": "أرضية متوسطة", "light_violet": "إضاءة بنفسجية",
    "light_soft": "إضاءة ناعمة", "star_violet": "نجوم وفواصل", "star_soft": "خطوط ناعمة",
}


# --------------------------------------------------------------------------
# Badge + glyph helpers (drawn at 512, downscaled for clean edges)
# --------------------------------------------------------------------------
def badge(top=P["light_violet"], bottom=P["brand_purple"]) -> Image.Image:
    """Round gradient badge with a soft inner highlight and a thin light rim."""
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    grad = linear_gradient((S, S), top, bottom).convert("RGBA")
    m = Image.new("L", (S, S), 0)
    ImageDraw.Draw(m).ellipse((8, 8, S - 9, S - 9), fill=255)
    grad.putalpha(m)
    img.alpha_composite(grad)
    hl = Image.new("L", (S, S), 0)
    ImageDraw.Draw(hl).ellipse((60, 26, S - 60, S * 0.52), fill=38)
    shine = Image.new("RGBA", (S, S), (*P["white"], 0))
    shine.putalpha(hl)
    img.alpha_composite(shine)
    ImageDraw.Draw(img).ellipse((8, 8, S - 9, S - 9), outline=(*P["white"], 120), width=10)
    return img


def poly(d, pts, color=P["white"]):
    d.polygon([(x * S, y * S) for x, y in pts], fill=(*color, 255))


def line(d, pts, w, color=P["white"]):
    d.line([(x * S, y * S) for x, y in pts], fill=(*color, 255), width=int(w * S), joint="curve")
    r = w * S / 2
    for x, y in (pts[0], pts[-1]):     # round caps
        d.ellipse((x * S - r, y * S - r, x * S + r, y * S + r), fill=(*color, 255))


def star_pts(cx, cy, ro, ri, n=5, rot=-math.pi / 2):
    return [(cx + (ro if i % 2 == 0 else ri) * math.cos(rot + i * math.pi / n),
             cy + (ro if i % 2 == 0 else ri) * math.sin(rot + i * math.pi / n)) for i in range(2 * n)]


def heart_pts(cx=0.5, cy=0.54, s=0.27, n=120):
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((cx + s * x / 16, cy - s * y / 16))
    return pts


def text_glyph(img: Image.Image, text: str, size: int, color=P["white"]):
    t = text_img(text, "headline", size, color=color, align="center", shadow=False)
    bb = t.getchannel("A").getbbox()
    t = t.crop(bb)
    img.alpha_composite(t, ((S - t.width) // 2, (S - t.height) // 2 + int(S * 0.01)))


# --------------------------------------------------------------------------
# Reactions
# --------------------------------------------------------------------------
def r_check():
    img = badge()
    line(ImageDraw.Draw(img), [(0.28, 0.52), (0.44, 0.67), (0.73, 0.36)], 0.09)
    return img


def r_cross():
    img = badge(P["gem_pink"], P["magenta"])
    d = ImageDraw.Draw(img)
    line(d, [(0.33, 0.33), (0.67, 0.67)], 0.09)
    line(d, [(0.67, 0.33), (0.33, 0.67)], 0.09)
    return img


def r_heart():
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    m = Image.new("L", (S, S), 0)
    ImageDraw.Draw(m).polygon([(x * S, y * S) for x, y in heart_pts(0.5, 0.52, 0.44)], fill=255)
    g = linear_gradient((S, S), P["gem_pink"], P["magenta"]).convert("RGBA")
    g.putalpha(m)
    img.alpha_composite(g)
    hl = Image.new("L", (S, S), 0)
    ImageDraw.Draw(hl).ellipse((S * 0.2, S * 0.2, S * 0.4, S * 0.36), fill=90)
    sh = Image.new("RGBA", (S, S), (*P["white"], 0))
    sh.putalpha(hl)
    img.alpha_composite(sh)
    return img


def r_star():
    img = badge(P["light_soft"], P["brand_purple"])
    poly(ImageDraw.Draw(img), star_pts(0.5, 0.52, 0.3, 0.13), P["white"])
    return img


def r_gem():
    img = badge(P["gem_pink"], P["brand_purple"])
    d = ImageDraw.Draw(img)
    t = 0.4
    A, B, L, R = (0.36, 0.26), (0.64, 0.26), (0.22, t), (0.78, t)
    M1, M2, tip = (0.42, t), (0.58, t), (0.5, 0.76)
    for pts, col in (([A, B, M2, M1], P["white"]), ([L, A, M1], P["light_lilac"]),
                     ([B, R, M2], P["light_lilac"]), ([L, M1, tip], P["white"]),
                     ([M1, M2, tip], P["light_lilac"]), ([M2, R, tip], P["white"])):
        poly(d, pts, col)
    return img


def r_fire():
    img = badge(P["gem_pink"], P["magenta"])
    d = ImageDraw.Draw(img)
    outer = [(0.5, 0.18), (0.62, 0.34), (0.7, 0.3), (0.74, 0.52), (0.7, 0.68), (0.6, 0.78),
             (0.5, 0.8), (0.4, 0.78), (0.3, 0.68), (0.26, 0.52), (0.33, 0.4), (0.4, 0.46), (0.42, 0.3)]
    poly(d, outer, P["white"])
    inner = [(0.5, 0.46), (0.58, 0.58), (0.6, 0.68), (0.5, 0.76), (0.4, 0.68), (0.42, 0.58)]
    poly(d, inner, P["light_lilac"])
    return img


def r_eyes():
    img = badge()
    d = ImageDraw.Draw(img)
    for cx in (0.36, 0.64):
        d.ellipse(((cx - 0.12) * S, 0.3 * S, (cx + 0.12) * S, 0.7 * S), fill=(*P["white"], 255))
        d.ellipse(((cx - 0.02) * S, 0.44 * S, (cx + 0.1) * S, 0.62 * S), fill=(*P["ground_deep"], 255))
    return img


def r_question():
    img = badge(P["light_soft"], P["dark_purple"])
    text_glyph(img, "؟", 330)
    return img


def r_alert():
    img = badge(P["gem_pink"], P["magenta"])
    d = ImageDraw.Draw(img)
    line(d, [(0.5, 0.26), (0.5, 0.58)], 0.1)
    d.ellipse((0.44 * S, 0.66 * S, 0.56 * S, 0.78 * S), fill=(*P["white"], 255))
    return img


def r_ticket():
    img = badge()
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0.2 * S, 0.33 * S, 0.8 * S, 0.67 * S), radius=0.06 * S, fill=(*P["white"], 255))
    for cy in (0.33, 0.67):
        d.ellipse((0.56 * S, (cy - 0.05) * S, 0.66 * S, (cy + 0.05) * S), fill=(0, 0, 0, 0))
    for y in range(int(0.4 * S), int(0.62 * S), int(0.05 * S)):
        d.rectangle((0.6 * S - 4, y, 0.6 * S + 4, y + 0.025 * S), fill=(*P["light_violet"], 255))
    d.ellipse((0.3 * S, 0.44 * S, 0.42 * S, 0.56 * S), fill=(*P["gem_pink"], 255))
    return _keep_badge(img)


def _keep_badge(img):
    """Repaint holes punched through the badge with the badge's own colours."""
    base = badge()
    base.alpha_composite(img)
    return base


def r_gift():
    img = badge(P["gem_pink"], P["brand_purple"])
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0.26 * S, 0.44 * S, 0.74 * S, 0.76 * S), radius=0.04 * S, fill=(*P["white"], 255))
    d.rounded_rectangle((0.22 * S, 0.34 * S, 0.78 * S, 0.46 * S), radius=0.04 * S, fill=(*P["light_lilac"], 255))
    d.rectangle((0.46 * S, 0.34 * S, 0.54 * S, 0.76 * S), fill=(*P["gem_pink"], 255))
    for sx in (-1, 1):
        d.ellipse(((0.5 + sx * 0.1 - 0.08) * S, 0.2 * S, (0.5 + sx * 0.1 + 0.08) * S, 0.36 * S),
                  outline=(*P["white"], 255), width=int(0.04 * S))
    return img


def r_crown():
    img = badge(P["light_soft"], P["brand_purple"])
    d = ImageDraw.Draw(img)
    poly(d, [(0.22, 0.66), (0.26, 0.34), (0.38, 0.5), (0.5, 0.28), (0.62, 0.5), (0.74, 0.34), (0.78, 0.66)])
    d.rounded_rectangle((0.22 * S, 0.66 * S, 0.78 * S, 0.74 * S), radius=0.02 * S, fill=(*P["white"], 255))
    for x in (0.26, 0.5, 0.74):
        y = 0.34 if x != 0.5 else 0.28
        d.ellipse(((x - 0.035) * S, (y - 0.035) * S, (x + 0.035) * S, (y + 0.035) * S), fill=(*P["gem_pink"], 255))
    return img


def r_hourglass():
    img = badge(P["light_violet"], P["dark_purple"])
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0.3 * S, 0.22 * S, 0.7 * S, 0.28 * S), radius=8, fill=(*P["white"], 255))
    d.rounded_rectangle((0.3 * S, 0.72 * S, 0.7 * S, 0.78 * S), radius=8, fill=(*P["white"], 255))
    poly(d, [(0.34, 0.28), (0.66, 0.28), (0.52, 0.5), (0.66, 0.72), (0.34, 0.72), (0.48, 0.5)], P["light_lilac"])
    poly(d, [(0.4, 0.33), (0.6, 0.33), (0.5, 0.46)], P["white"])
    poly(d, [(0.5, 0.58), (0.62, 0.7), (0.38, 0.7)], P["white"])
    return img


def r_rocket():
    img = badge(P["light_violet"], P["brand_purple"])
    d = ImageDraw.Draw(img)
    poly(d, [(0.44, 0.74), (0.5, 0.86), (0.56, 0.74)], P["gem_pink"])
    poly(d, [(0.4, 0.58), (0.3, 0.74), (0.43, 0.7)], P["light_lilac"])
    poly(d, [(0.6, 0.58), (0.7, 0.74), (0.57, 0.7)], P["light_lilac"])
    d.rounded_rectangle((0.41 * S, 0.34 * S, 0.59 * S, 0.74 * S), radius=0.06 * S, fill=(*P["white"], 255))
    d.ellipse((0.41 * S, 0.16 * S, 0.59 * S, 0.5 * S), fill=(*P["white"], 255))
    d.ellipse((0.45 * S, 0.38 * S, 0.55 * S, 0.48 * S), fill=(*P["brand_purple"], 255))
    return img


def r_controller():
    img = badge()
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0.2 * S, 0.38 * S, 0.8 * S, 0.62 * S), radius=0.12 * S, fill=(*P["white"], 255))
    d.ellipse((0.17 * S, 0.46 * S, 0.43 * S, 0.74 * S), fill=(*P["white"], 255))
    d.ellipse((0.57 * S, 0.46 * S, 0.83 * S, 0.74 * S), fill=(*P["white"], 255))
    w = 0.035
    d.rectangle(((0.33 - w) * S, 0.44 * S, (0.33 + w) * S, 0.6 * S), fill=(*P["brand_purple"], 255))
    d.rectangle((0.25 * S, (0.52 - w) * S, 0.41 * S, (0.52 + w) * S), fill=(*P["brand_purple"], 255))
    for x, y, c in ((0.67, 0.46, P["gem_pink"]), (0.73, 0.52, P["light_violet"]),
                    (0.61, 0.52, P["light_violet"]), (0.67, 0.58, P["gem_pink"])):
        d.ellipse(((x - w) * S, (y - w) * S, (x + w) * S, (y + w) * S), fill=(*c, 255))
    return img


def r_text(word: str, top, bottom, size=220):
    def make():
        img = badge(top, bottom)
        text_glyph(img, word, size)
        return img
    return make


def r_logo(logo):
    def make():
        return logo_tile(logo, S, 0.5) if logo is not None else badge()
    return make


REACTIONS = {
    "fano_done": r_check, "fano_no": r_cross, "fano_heart": r_heart, "fano_star": r_star,
    "fano_gem": r_gem, "fano_fire": r_fire, "fano_eyes": r_eyes, "fano_question": r_question,
    "fano_alert": r_alert, "fano_ticket": r_ticket, "fano_gift": r_gift, "fano_crown": r_crown,
    "fano_wait": r_hourglass, "fano_boost": r_rocket, "fano_games": r_controller,
    "fano_tm": r_text("تم", P["light_violet"], P["brand_purple"], 230),
    "fano_thanks": r_text("شكرًا", P["gem_pink"], P["magenta"], 150),
    "fano_soon": r_text("قريبًا", P["light_soft"], P["dark_purple"], 140),
    "fano_new": r_text("جديد", P["gem_pink"], P["brand_purple"], 165),
}


def reactions_sheet(images: dict[str, Image.Image]) -> Image.Image:
    cols, cell = 5, 200
    rows = math.ceil(len(images) / cols)
    W = cols * cell + 80
    sheet = Image.new("RGBA", (W, rows * (cell + 40) + 200), (*P["white"], 255))
    title = text_img("رياكشنات Fano Store", "headline", 52, color=P["ground_deep"], align="right", shadow=False)
    sheet.alpha_composite(title, (W - 40 - title.width, 40))
    for i, (name, im) in enumerate(images.items()):
        c, r = i % cols, i // cols
        x = W - 40 - (c + 1) * cell
        y = 160 + r * (cell + 40)
        big = im.resize((128, 128), Image.LANCZOS)
        sheet.alpha_composite(big, (x + (cell - 128) // 2, y))
        lab = text_img(f":{name}:", "body", 20, color=P["brand_purple"], align="center", shadow=False)
        sheet.alpha_composite(lab, (x + (cell - lab.width) // 2, y + 128))
    return sheet


# --------------------------------------------------------------------------
# Kit
# --------------------------------------------------------------------------
def palette_card() -> Image.Image:
    W, H = 1080, 1500
    img = Image.new("RGBA", (W, H), (*P["white"], 255))

    def t(s, role, size, color, align="right"):
        im = text_img(s, role, size, color=color, align=align, shadow=False)
        bb = im.getchannel("A").getbbox()
        return im.crop((bb[0], 0, bb[2], im.height))
    h = t("ألوان هوية Fano Store", "headline", 56, P["ground_deep"])
    img.alpha_composite(h, (W - 70 - h.width, 60))
    s = t("الألوان المعتمدة فقط — بدون أسود طاغٍ، وبدون أزرق أو سماوي", "body", 28, P["brand_purple"])
    img.alpha_composite(s, (W - 70 - s.width, 150))
    cw, ch, gx, gy = 290, 240, 30, 30
    for i, k in enumerate(config.PALETTE):
        c, r = i % 3, i // 3
        x, y = W - 70 - (c + 1) * cw - c * gx, 240 + r * (ch + gy)
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((x, y, x + cw, y + 150), radius=22, fill=(*P[k], 255),
                            outline=(*P["star_soft"], 255) if k == "white" else None, width=2)
        n = t(NAMES_AR[k], "headline", 30, P["ground_deep"])
        img.alpha_composite(n, (x + cw - n.width, y + 160))
        hx = t(config.PALETTE[k], "body", 26, P["brand_purple"], align="left")
        img.alpha_composite(hx, (x, y + 200))
    return img


def recolor(logo: Image.Image, color) -> Image.Image:
    out = Image.new("RGBA", logo.size, (*color, 255))
    out.putalpha(logo.getchannel("A"))
    return out


def build(out: Path = OUT) -> Path:
    if out.exists():
        shutil.rmtree(out)
    for sub in ("logos", "colors", "images", "reactions"):
        (out / sub).mkdir(parents=True)
    images = scraper.load_manifest()
    logo = load_image(pick_image(images, "logo", 0)) if images else None

    # logos
    if logo is not None:
        big = logo.resize((logo.width * 3, logo.height * 3), Image.LANCZOS)
        big.save(out / "logos/logo_white.png")
        recolor(big, P["brand_purple"]).save(out / "logos/logo_purple.png")
        recolor(big, P["ground_deep"]).save(out / "logos/logo_dark.png")
    for size in (512, 1024):
        logo_tile(logo, size).save(out / f"logos/app_icon_{size}.png")
        logo_tile(logo, size, 0.5).save(out / f"logos/round_icon_{size}.png")
    sq = pick_image(images, "square", 0) if images else None
    if sq:
        shutil.copy(config.IMAGES_DIR / sq.file, out / "logos/logo_on_background.png")

    # colours
    palette_card().convert("RGB").save(out / "colors/palette.png")
    (out / "colors/palette.json").write_text(json.dumps(
        {k: {"name_ar": NAMES_AR[k], "hex": v} for k, v in config.PALETTE.items()},
        ensure_ascii=False, indent=2), encoding="utf-8")

    # store images (banners from fanoscript.com)
    for i, im in enumerate([x for x in images if x.kind == "banner"], 1):
        shutil.copy(config.IMAGES_DIR / im.file, out / f"images/store_banner_{i}.png")

    # reactions
    drawn = {}
    for name, fn in REACTIONS.items():
        im = fn()
        drawn[name] = im
        im.resize((EMOJI, EMOJI), Image.LANCZOS).save(out / f"reactions/{name}.png", optimize=True)
    for name, fn in (("fano_logo", r_logo(logo)),):
        im = fn()
        drawn[name] = im
        im.resize((EMOJI, EMOJI), Image.LANCZOS).save(out / f"reactions/{name}.png", optimize=True)
    reactions_sheet(drawn).convert("RGB").save(out / "reactions_preview.png")

    zpath = config.OUTPUT_DIR / "fano_store_basics.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(out.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(out.parent))
    return zpath


if __name__ == "__main__":
    print(build())
