"""Fano Store server/store banners, redrawn in the brand identity.

Pure Pillow vector drawing (no AI images): brand palette from config.PALETTE,
Readex Pro with arabic-reshaper + python-bidi, the real store logo scraped
from fanoscript.com.

    python -m src.banners            # writes banners/*.png

Visual language shared by every banner:
* royal-purple depth background (#240F5F → #3B158A) with a #5520A8 core glow,
* "signal rings" radiating from the focal point + faint dot grid,
* faceted gems and four-point sparkles (lilac / soft violet, never pink),
* glass panels with thin white borders,
* gem pink (#F23CD2) only for actions & highlights (buttons, active bars).
"""
from __future__ import annotations

import logging
import math
import random
import re
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config  # noqa: E402
from src import scraper  # noqa: E402
from src.designer import (  # noqa: E402
    _place, get_font, icon_star, linear_gradient, load_image, pick_image, radial_glow,
    rounded_mask, rounded_outline, shape, soft_shadow, wrap_text,
)

log = logging.getLogger(__name__)
C = config.COLORS
P = {k: config.hex_rgb(v) for k, v in config.PALETTE.items()}
OUT_DIR = config.ROOT_DIR / "banners"  # committed so the designs are downloadable
ARABIC = re.compile(r"[؀-ۿ]")


# --------------------------------------------------------------------------
# Text
# --------------------------------------------------------------------------
def _display(text: str) -> str:
    """Shape Arabic (RTL); leave pure Latin strings untouched."""
    return shape(text) if ARABIC.search(text) else text


def text_img(text: str, role: str, size: int, color=C["text"], max_width: int | None = None,
             align: str = "right", line_gap: float = 0.18, shadow: bool = True) -> Image.Image:
    """Multi-line text block (right-aligned for Arabic by default)."""
    font = get_font(role, size)
    lines = wrap_text(text, font, max_width) if max_width else [text]
    shown = [_display(l) for l in lines]
    asc, desc = font.getmetrics()
    lh = asc + desc
    step = int(lh * (1 + line_gap))
    pad = 16
    w = int(max(font.getlength(s) for s in shown)) + 2 * pad
    h = step * (len(shown) - 1) + lh + 2 * pad
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for i, s in enumerate(shown):
        lw = font.getlength(s)
        x = {"right": w - pad - lw, "left": pad, "center": (w - lw) / 2}[align]
        d.text((x, pad + i * step), s, font=font, fill=(*color, 255))
    if shadow:
        sh = Image.new("RGBA", img.size, (*C["shadow"], 0))
        sh.putalpha(img.getchannel("A").filter(ImageFilter.GaussianBlur(max(3, size // 14)))
                    .point(lambda a: int(a * 0.75)))
        base = Image.new("RGBA", img.size, (0, 0, 0, 0))
        base.alpha_composite(sh, (0, max(2, size // 24)))
        img = Image.alpha_composite(base, img)
    return img


def gradient_text(text: str, role: str, size: int, top=C["text"], bottom=C["text_muted"],
                  glow=None) -> Image.Image:
    """Single-line headline filled with a vertical brand gradient."""
    raw = text_img(text, role, size, shadow=False).getchannel("A")
    m = size // 3  # margin so glow/shadow blur never gets clipped into a box
    mask = Image.new("L", (raw.width + 2 * m, raw.height + 2 * m), 0)
    mask.paste(raw, (m, m))
    fill = linear_gradient(mask.size, top, bottom).convert("RGBA")
    fill.putalpha(mask)
    if glow:
        g = Image.new("RGBA", mask.size, (*glow, 0))
        g.putalpha(mask.filter(ImageFilter.GaussianBlur(size // 6)).point(lambda a: int(a * 0.8)))
        fill = Image.alpha_composite(g, fill)
    sh = Image.new("RGBA", mask.size, (*C["shadow"], 0))
    sh.putalpha(mask.filter(ImageFilter.GaussianBlur(size // 16)).point(lambda a: int(a * 0.7)))
    base = Image.new("RGBA", mask.size, (0, 0, 0, 0))
    base.alpha_composite(sh, (0, size // 28))
    return Image.alpha_composite(base, fill)


def alpha_ramp(size, top: int, bottom: int) -> Image.Image:
    """Vertical opacity mask (L mode) from ``top`` to ``bottom`` (0-255)."""
    ramp = Image.linear_gradient("L").resize(size)
    return ramp.point(lambda v: top + (bottom - top) * v // 255)


def outline_numeral(text: str, size: int, stroke: int = 5) -> Image.Image:
    """Huge outlined number with a soft lilac fill that fades downward."""
    font = get_font("headline", size)
    pad = stroke * 4
    w = int(font.getlength(text)) + 2 * pad
    asc, desc = font.getmetrics()
    h = asc + desc + 2 * pad
    full = Image.new("L", (w, h), 0)
    inner = Image.new("L", (w, h), 0)
    ImageDraw.Draw(full).text((pad, pad), text, font=font, fill=255, stroke_width=stroke, stroke_fill=255)
    ImageDraw.Draw(inner).text((pad, pad), text, font=font, fill=255)
    ring = ImageChops.subtract(full, inner)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    fill = linear_gradient((w, h), C["glow_3"], C["bg_glow"]).convert("RGBA")
    fill.putalpha(ImageChops.multiply(inner, alpha_ramp((w, h), 90, 0)))
    out.alpha_composite(fill)
    line = linear_gradient((w, h), C["glow_3"], C["line"]).convert("RGBA")
    line.putalpha(ImageChops.multiply(ring, alpha_ramp((w, h), 230, 60)))
    out.alpha_composite(line)
    return out


# --------------------------------------------------------------------------
# Shapes & ornaments
# --------------------------------------------------------------------------
def sparkle(d: ImageDraw.ImageDraw, x: float, y: float, r: float, color, alpha: int = 230) -> None:
    """Four-point star."""
    k = r * 0.22
    pts = [(x, y - r), (x + k, y - k), (x + r, y), (x + k, y + k),
           (x, y + r), (x - k, y + k), (x - r, y), (x - k, y - k)]
    d.polygon(pts, fill=(*color, alpha))


def gem(w: int, h: int) -> Image.Image:
    """Brilliant-cut gem seen from the side: table, crown and pavilion facets."""
    s = 3
    W_, H_ = w * s, h * s
    img = Image.new("RGBA", (W_, H_), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    t = H_ * 0.32
    A = (W_ * 0.28, 0); B = (W_ * 0.72, 0)
    L = (0, t); R = (W_, t)
    M1 = (W_ * 0.36, t); M2 = (W_ * 0.64, t)
    tip = (W_ * 0.5, H_)
    facets = [
        ([A, B, M2, M1], C["glow_3"], 235),
        ([L, A, M1], C["glow_2"], 225),
        ([B, R, M2], C["glow_1"], 225),
        ([L, M1, tip], C["glow_1"], 220),
        ([M1, M2, tip], C["glow_2"], 230),
        ([M2, R, tip], C["bg_glow"], 235),
    ]
    for pts, col, a in facets:
        d.polygon(pts, fill=(*col, a))
    edge = (*C["outline"], 150)
    for seg in ([A, B, R, tip, L, A], [L, R], [M1, tip], [M2, tip], [A, M1], [B, M2]):
        d.line(seg, fill=edge, width=max(2, s * 2), joint="curve")
    d.polygon([(W_ * 0.33, H_ * 0.05), (W_ * 0.45, H_ * 0.05), (W_ * 0.4, t * 0.9)], fill=(*C["outline"], 120))
    return img.resize((w, h), Image.LANCZOS)


def crystal(w: int, h: int) -> Image.Image:
    """Tall crystal shard: pointed top, two faces and a centre ridge."""
    s = 3
    W_, H_ = w * s, h * s
    img = Image.new("RGBA", (W_, H_), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    top = (W_ * 0.5, 0); ridge = (W_ * 0.52, H_)
    lt = (0, H_ * 0.22); rt = (W_, H_ * 0.22)
    d.polygon([top, lt, (0, H_), ridge], fill=(*C["glow_2"], 215))
    d.polygon([top, rt, (W_, H_), ridge], fill=(*C["glow_1"], 225))
    d.polygon([top, (W_ * 0.3, H_ * 0.18), (W_ * 0.5, H_ * 0.45)], fill=(*C["glow_3"], 200))
    d.line([top, lt, (0, H_)], fill=(*C["outline"], 140), width=s * 2)
    d.line([top, rt, (W_, H_)], fill=(*C["outline"], 110), width=s * 2)
    d.line([top, ridge], fill=(*C["outline"], 170), width=s * 2)
    return img.resize((w, h), Image.LANCZOS)


def crystal_cluster(size: int, flip: bool = False) -> Image.Image:
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    spec = [(-28, 0.36, 0.95, 0.40), (12, 0.28, 0.70, 0.62), (-8, 0.22, 0.55, 0.18),
            (30, 0.18, 0.42, 0.80)]
    for angle, wr, hr, xr in spec:
        c = crystal(int(size * wr), int(size * hr)).rotate(angle, expand=True, resample=Image.BICUBIC)
        _place(canvas, c, int(size * xr - c.width / 2), size - c.height)
    glow = radial_glow(size, C["glow_1"], 0.55)
    base = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    _place(base, glow, 0, int(size * 0.45))
    base.alpha_composite(canvas)
    return base.transpose(Image.FLIP_LEFT_RIGHT) if flip else base


def glass_panel(w: int, h: int, radius: int = 36, strength: float = 0.55,
                border: int = 70) -> Image.Image:
    p = Image.new("RGBA", (w, h), (*C["panel"], 0))
    p.putalpha(rounded_mask((w, h), radius).point(lambda a: int(a * strength)))
    hl = linear_gradient((w, h), C["glow_3"], C["panel"]).convert("RGBA")
    hl.putalpha(rounded_mask((w, h), radius).point(lambda a: int(a * 0.07)))
    p.alpha_composite(hl)
    p.alpha_composite(rounded_outline((w, h), radius, 2, (*C["outline"], border)))
    return p


def logo_tile(logo: Image.Image | None, size: int, radius_ratio: float = 0.24) -> Image.Image:
    r = int(size * radius_ratio)
    tile = linear_gradient((size, size), C["glow_1"], C["bg_top"]).convert("RGBA")
    tile.putalpha(rounded_mask((size, size), r))
    shine = Image.new("RGBA", (size, size), (*C["outline"], 0))
    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).ellipse((-size * 0.4, -size * 0.9, size * 1.4, size * 0.42), fill=36)
    shine.putalpha(ImageChops.multiply(m, rounded_mask((size, size), r)))
    tile.alpha_composite(shine)
    tile.alpha_composite(rounded_outline((size, size), r, max(2, size // 90), (*C["outline"], 110)))
    if logo is not None:
        lg = logo.copy()
        lg.thumbnail((int(size * 0.64), int(size * 0.64)), Image.LANCZOS)
        tile.alpha_composite(lg, ((size - lg.width) // 2, (size - lg.height) // 2))
    return tile


def lockup(logo: Image.Image | None, size: int = 40) -> Image.Image:
    """Small logo + 'Fano Store' wordmark."""
    word = text_img(config.BRAND_NAME, "bold", size, align="left", shadow=False)
    parts = []
    if logo is not None:
        lg = logo.copy()
        lg.thumbnail((int(size * 1.5), int(size * 1.5)), Image.LANCZOS)
        parts.append(lg)
    parts.append(word)
    w = sum(p.width for p in parts) + 8
    h = max(p.height for p in parts)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    x = 0
    for p in parts:
        img.alpha_composite(p, (x, (h - p.height) // 2))
        x += p.width + 8
    return img


def fade_line(w: int, h: int = 3, color=C["line"], fade: str = "both") -> Image.Image:
    line = Image.new("RGBA", (w, h), (*color, 0))
    ramp = Image.new("L", (w, 1))
    for x in range(w):
        t = x / max(w - 1, 1)
        a = {"both": math.sin(math.pi * t), "left": t, "right": 1 - t}[fade]
        ramp.putpixel((x, 0), int(255 * a))
    line.putalpha(ramp.resize((w, h)))
    return line


def background(size, focus=(0.5, 0.5), rings: bool = True, beam: bool = True) -> Image.Image:
    w, h = size
    bg = linear_gradient((w, h), C["bg_top"], C["bg_bottom"]).convert("RGBA")
    diag = linear_gradient((w, h), C["bg_bottom"], C["bg_top"], horizontal=True).convert("RGBA")
    diag.putalpha(90)
    bg.alpha_composite(diag)
    fx, fy = int(w * focus[0]), int(h * focus[1])
    d0 = int(max(w, h) * 0.9)
    _place(bg, radial_glow(d0, C["bg_glow"], 0.85), fx - d0 // 2, fy - d0 // 2)
    d1 = int(max(w, h) * 0.45)
    _place(bg, radial_glow(d1, C["glow_1"], 0.45), fx - d1 // 2, fy - d1 // 2)

    deco = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(deco)
    if rings:  # signal rings radiating from the focal point
        r = int(min(w, h) * 0.28)
        i = 0
        while r < max(w, h) * 1.2:
            a = max(10, 46 - i * 5)
            d.ellipse((fx - r, fy - r, fx + r, fy + r), outline=(*C["line"], a), width=3)
            r = int(r * 1.32 + 30)
            i += 1
    for y in range(24, h, 44):      # dot grid
        for x in range(24, w, 44):
            d.ellipse((x - 1.5, y - 1.5, x + 1.5, y + 1.5), fill=(*C["sparkle"], 14))
    bg.alpha_composite(deco.filter(ImageFilter.GaussianBlur(0.6)))

    if beam:  # diagonal light beam
        b = Image.new("RGBA", (w, h), (*C["glow_2"], 0))
        m = Image.new("L", (w, h), 0)
        ImageDraw.Draw(m).polygon([(w * 0.55, 0), (w * 0.72, 0), (w * 0.45, h), (w * 0.28, h)], fill=34)
        b.putalpha(m.filter(ImageFilter.GaussianBlur(min(w, h) // 12)))
        bg.alpha_composite(b)

    sp = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ds = ImageDraw.Draw(sp)
    rnd = random.Random(w * 7 + h)  # deterministic, evenly scattered sparkles
    for k in range(int(w * h / 70000) + 6):
        x, y = rnd.uniform(20, w - 20), rnd.uniform(20, h - 20)
        r = rnd.uniform(4, 12)
        sparkle(ds, x, y, r, C["sparkle"] if k % 3 else C["glow_2"], rnd.randint(120, 230))
    bg.alpha_composite(sp)

    # deep-purple vignette (never black)
    vig = Image.new("L", (w, h), 255)
    ImageDraw.Draw(vig).ellipse((-w * 0.25, -h * 0.35, w * 1.25, h * 1.35), fill=0)
    dark = Image.new("RGBA", (w, h), (*C["shadow"], 0))
    dark.putalpha(vig.filter(ImageFilter.GaussianBlur(min(w, h) // 5)).point(lambda a: int(a * 0.6)))
    bg.alpha_composite(dark)
    return bg


# --------------------------------------------------------------------------
# Icons (vector)
# --------------------------------------------------------------------------
def _canvas(size, s=4):
    return Image.new("RGBA", (size * s, size * s), (0, 0, 0, 0)), s


def icon_ban(size: int, color=C["glow_3"]) -> Image.Image:
    img, s = _canvas(size)
    d = ImageDraw.Draw(img)
    S = size * s
    w = int(S * 0.09)
    d.ellipse((w, w, S - w, S - w), outline=(*color, 255), width=w)
    d.line((S * 0.25, S * 0.25, S * 0.75, S * 0.75), fill=(*color, 255), width=w)
    return img.resize((size, size), Image.LANCZOS)


def icon_chat_off(size: int, color=C["glow_3"]) -> Image.Image:
    img, s = _canvas(size)
    d = ImageDraw.Draw(img)
    S = size * s
    w = int(S * 0.08)
    d.rounded_rectangle((S * 0.08, S * 0.12, S * 0.92, S * 0.7), radius=S * 0.16, outline=(*color, 255), width=w)
    d.polygon([(S * 0.25, S * 0.66), (S * 0.45, S * 0.66), (S * 0.22, S * 0.9)], fill=(*color, 255))
    for x in (0.32, 0.5, 0.68):
        d.ellipse((S * x - w * 0.7, S * 0.41 - w * 0.7, S * x + w * 0.7, S * 0.41 + w * 0.7), fill=(*color, 255))
    d.line((S * 0.12, S * 0.9, S * 0.9, S * 0.08), fill=(*C["accent"], 255), width=int(w * 1.1))
    return img.resize((size, size), Image.LANCZOS)


def icon_camera(size: int, color=C["glow_3"]) -> Image.Image:
    img, s = _canvas(size)
    d = ImageDraw.Draw(img)
    S = size * s
    w = int(S * 0.08)
    d.rounded_rectangle((S * 0.06, S * 0.26, S * 0.68, S * 0.78), radius=S * 0.1, outline=(*color, 255), width=w)
    d.polygon([(S * 0.72, S * 0.44), (S * 0.95, S * 0.3), (S * 0.95, S * 0.74), (S * 0.72, S * 0.6)],
              fill=(*color, 255))
    d.ellipse((S * 0.2, S * 0.4, S * 0.32, S * 0.52), fill=(*C["accent"], 255))
    return img.resize((size, size), Image.LANCZOS)


def icon_gavel(size: int, color=C["glow_2"]) -> Image.Image:
    img, s = _canvas(size)
    d = ImageDraw.Draw(img)
    S = size * s
    d.rounded_rectangle((S * 0.30, S * 0.06, S * 0.78, S * 0.30), radius=S * 0.04, fill=(*color, 255))
    d.rounded_rectangle((S * 0.24, S * 0.0, S * 0.36, S * 0.36), radius=S * 0.03, fill=(*color, 255))
    d.rounded_rectangle((S * 0.72, S * 0.0, S * 0.84, S * 0.36), radius=S * 0.03, fill=(*color, 255))
    d.rounded_rectangle((S * 0.49, S * 0.28, S * 0.59, S * 0.92), radius=S * 0.04, fill=(*color, 255))
    img = img.rotate(40, resample=Image.BICUBIC, center=(S * 0.54, S * 0.4))
    ImageDraw.Draw(img).rounded_rectangle((S * 0.08, S * 0.84, S * 0.6, S * 0.96), radius=S * 0.04,
                                          fill=(*color, 255))
    return img.resize((size, size), Image.LANCZOS)


def icon_share(size: int, color=C["text"]) -> Image.Image:
    img, s = _canvas(size)
    d = ImageDraw.Draw(img)
    S = size * s
    w = int(S * 0.08)
    d.line([(S * 0.36, S * 0.38), (S * 0.18, S * 0.38), (S * 0.18, S * 0.94), (S * 0.82, S * 0.94),
            (S * 0.82, S * 0.38), (S * 0.64, S * 0.38)], fill=(*color, 255), width=w, joint="curve")
    d.line([(S * 0.5, S * 0.62), (S * 0.5, S * 0.06)], fill=(*color, 255), width=w)
    d.line([(S * 0.32, S * 0.22), (S * 0.5, S * 0.05), (S * 0.68, S * 0.22)], fill=(*color, 255), width=w,
           joint="curve")
    return img.resize((size, size), Image.LANCZOS)


def stars_row(n: int, size: int, gap: int, color=C["glow_2"]) -> Image.Image:
    row = Image.new("RGBA", (n * size + (n - 1) * gap, size), (0, 0, 0, 0))
    for i in range(n):
        row.alpha_composite(icon_star(size, color), (i * (size + gap), 0))
    return row


def pill(text_im: Image.Image, h: int, fill, fill_alpha: int = 255, border: int = 110,
         pad_x: int = 40) -> Image.Image:
    w = text_im.width + 2 * pad_x
    p = Image.new("RGBA", (w, h), (*fill, 0))
    p.putalpha(rounded_mask((w, h), h // 2).point(lambda a: a * fill_alpha // 255))
    p.alpha_composite(rounded_outline((w, h), h // 2, 2, (*C["outline"], border)))
    p.alpha_composite(text_im, ((w - text_im.width) // 2, (h - text_im.height) // 2))
    return p


# --------------------------------------------------------------------------
# Phone mock-up (vector)
# --------------------------------------------------------------------------
def phone(logo, w: int = 330, h: int = 640, tilt: float = 0.0) -> Image.Image:
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    r = int(w * 0.17)
    body = linear_gradient((w, h), C["brand_dark"], C["bg_top"]).convert("RGBA")
    body.putalpha(rounded_mask((w, h), r))
    img.alpha_composite(body)
    img.alpha_composite(rounded_outline((w, h), r, 4, (*C["glow_3"], 150)))
    m = int(w * 0.045)
    sw, sh = w - 2 * m, h - 2 * m
    screen = linear_gradient((sw, sh), C["bg_glow"], C["bg_bottom"]).convert("RGBA")
    screen.putalpha(rounded_mask((sw, sh), r - m))
    img.alpha_composite(screen, (m, m))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((w * 0.36, m + 14, w * 0.64, m + 40), radius=13, fill=(*C["bg_top"], 255))

    # now-playing widget
    wx, wy, ww, wh = m + 18, m + 70, sw - 36, int(sh * 0.3)
    img.alpha_composite(glass_panel(ww, wh, 26, 0.7, 60), (wx, wy))
    t = logo_tile(logo, int(wh * 0.38))
    img.alpha_composite(t, (wx + ww - t.width - 18, wy + 18))
    name = text_img(config.BRAND_NAME, "bold", 22, align="right", shadow=False)
    img.alpha_composite(name, (wx + ww - t.width - 26 - name.width, wy + 16))
    sub = text_img("Discord services", "light", 15, color=C["text_muted"], align="right", shadow=False)
    img.alpha_composite(sub, (wx + ww - t.width - 26 - sub.width, wy + 16 + name.height - 18))
    by = wy + int(wh * 0.7)
    d.rounded_rectangle((wx + 20, by, wx + ww - 20, by + 6), radius=3, fill=(*C["glow_3"], 70))
    d.rounded_rectangle((wx + ww * 0.45, by, wx + ww - 20, by + 6), radius=3, fill=(*C["accent"], 255))
    cy, cx = wy + int(wh * 0.87), wx + ww // 2
    d.polygon([(cx - 60, cy), (cx - 44, cy - 10), (cx - 44, cy + 10)], fill=(*C["text"], 255))
    d.rectangle((cx - 9, cy - 11, cx - 3, cy + 11), fill=(*C["text"], 255))
    d.rectangle((cx + 3, cy - 11, cx + 9, cy + 11), fill=(*C["text"], 255))
    d.polygon([(cx + 60, cy), (cx + 44, cy - 10), (cx + 44, cy + 10)], fill=(*C["text"], 255))

    # app grid
    gy = wy + wh + 40
    cell = (sw - 36 - 3 * 22) // 4
    tones = [C["glow_3"], C["glow_2"], C["glow_1"], C["bg_glow"], C["glow_2"], C["glow_3"],
             C["brand_dark"], C["glow_1"], C["glow_1"], C["glow_2"], C["glow_3"], C["glow_2"]]
    for i, tone in enumerate(tones):
        gx = wx + (i % 4) * (cell + 22)
        yy = gy + (i // 4) * (cell + 22)
        if yy + cell > m + sh - 30:
            break
        d.rounded_rectangle((gx, yy, gx + cell, yy + cell), radius=cell // 4, fill=(*tone, 200))
    d.rounded_rectangle((w * 0.36, h - m - 22, w * 0.64, h - m - 15), radius=4, fill=(*C["glow_3"], 160))
    out, _ = soft_shadow(img, blur=26, offset=22, opacity=0.6, glow_color=C["glow_1"], glow_opacity=0.45)
    return out.rotate(tilt, expand=True, resample=Image.BICUBIC) if tilt else out


# --------------------------------------------------------------------------
# Banners
# --------------------------------------------------------------------------
def about_banner(logo) -> Image.Image:
    W_, H_ = 1600, 880
    img = background((W_, H_), focus=(0.15, 0.32))
    # header lockup with lines
    lk = lockup(logo, 34)
    img.alpha_composite(lk, ((W_ - lk.width) // 2, 26))
    ly = 26 + lk.height // 2
    img.alpha_composite(fade_line(560, 2, fade="left"), ((W_ - lk.width) // 2 - 590, ly))
    img.alpha_composite(fade_line(560, 2, fade="right"), ((W_ + lk.width) // 2 + 30, ly))

    # phone on the left
    ph = phone(logo, 330, 528, tilt=7)          # drawn at full size, then scaled
    ph = ph.resize((int(ph.width * 0.76), int(ph.height * 0.76)), Image.LANCZOS)
    _place(img, ph, 0, 40)

    # main panel on the right
    px, py, pw, ph_ = 420, 100, 1140, 428
    img.alpha_composite(glass_panel(pw, ph_, 40), (px, py))
    title = gradient_text("من نحن", "headline", 128, glow=C["glow_1"])
    img.alpha_composite(title, (px + pw - title.width + 14, py - 66))
    p1 = text_img("فانو ستور هو متجر متخصص في توفير جميع المنتجات الرقمية الخاصة بمنصة Discord، "
                  "حيث نقدم النيترو، البوستات، الأدوات، البوتات، والعديد من الخدمات الرقمية الأخرى "
                  "بجودة عالية وأسعار تنافسية.", "body", 30, max_width=990)
    p2 = text_img("نسعى دائماً إلى تقديم تجربة شراء موثوقة وسريعة، مع ضمان جودة المنتجات "
                  "وسرعة التسليم ودعم فني متواصل لضمان رضا عملائنا.", "light", 28,
                  color=C["text_muted"], max_width=990)
    tx = px + pw - 70
    ty = py + 146
    img.alpha_composite(p1, (tx - p1.width, ty))
    img.alpha_composite(p2, (tx - p2.width, ty + p1.height + 4))
    bar = linear_gradient((6, p1.height + p2.height - 20), C["accent"], C["glow_1"]).convert("RGBA")
    bar.putalpha(rounded_mask(bar.size, 3))
    img.alpha_composite(bar, (tx + 18, ty + 10))

    # policy cards row (RTL: title card on the right)
    cards = [
        ("title", None, None),
        ("لا يمكن استرداد أي منتج بعد استلامه أو تفعيله.", icon_ban, 27),
        ("يمنع السبام أو الإزعاج داخل التذاكر أو في الخاص، وقد يؤدي ذلك إلى تجاهل الطلب "
         "أو اتخاذ الإجراء المناسب.", icon_chat_off, 23),
        ("لضمان حقك في أي مطالبة تتعلق بالنيترو، يجب تصوير عملية التشغيل كاملة مع إظهار "
         "صفحة النيترو، الملف الشخصي، والبريد الإلكتروني قبل السحب. وتُطلب هذه الإثباتات "
         "فقط في الحالات النادرة.", icon_camera, 19),
    ]
    cw, ch, gap, cy = 362, 300, 24, 552
    for i, (text, icon, size) in enumerate(cards):
        cx = W_ - 40 - (i + 1) * cw - i * gap
        if text == "title":
            card = linear_gradient((cw, ch), C["bg_glow"], C["brand_dark"]).convert("RGBA")
            card.putalpha(rounded_mask((cw, ch), 32))
            card.alpha_composite(rounded_outline((cw, ch), 32, 2, (*C["outline"], 110)))
            g = gem(120, 96)
            card.alpha_composite(g, ((cw - g.width) // 2, 40))
            t = gradient_text("سياساتنا", "headline", 74)
            card.alpha_composite(t, ((cw - t.width) // 2, 140))
            s = text_img("اقرأها قبل الطلب", "body", 24, color=C["text_muted"], align="center", shadow=False)
            card.alpha_composite(s, ((cw - s.width) // 2, 150 + t.height - 30))
        else:
            card = glass_panel(cw, ch, 32, 0.6)
            tile = Image.new("RGBA", (70, 70), (*C["bg_glow"], 0))
            tile.putalpha(rounded_mask((70, 70), 20))
            tile.alpha_composite(rounded_outline((70, 70), 20, 2, (*C["outline"], 90)))
            tile.alpha_composite(icon(42), (14, 14))
            card.alpha_composite(tile, (cw - 70 - 26, 24))
            num = text_img(f"0{i}", "headline", 30, color=C["line"], align="left", shadow=False)
            card.alpha_composite(num, (22, 30))
            body = text_img(text, "body", size, max_width=cw - 52, line_gap=0.12)
            card.alpha_composite(body, (cw - body.width - 10, 106))
        sh, pad = soft_shadow(card, blur=20, offset=14, opacity=0.5)
        _place(img, sh, cx - pad, cy - pad)
    return img


def store_card_banner(logo) -> Image.Image:
    W_, H_ = 1920, 457
    img = background((W_, H_), focus=(0.5, 0.5), beam=False)
    cw, ch = 760, 400
    cx, cy = (W_ - cw) // 2, (H_ - ch) // 2
    card = glass_panel(cw, ch, 44, 0.82, 90)
    t = logo_tile(logo, 196)
    tile, _ = soft_shadow(t, blur=16, offset=10, opacity=0.5, glow_color=C["glow_1"], glow_opacity=0.5)
    card.alpha_composite(tile, (36 - 48, 30 - 48))
    name = text_img(config.BRAND_NAME, "headline", 58, align="left", shadow=False)
    card.alpha_composite(name, (254, 14))
    desc = text_img("Fano Store is an Arabic store that offers you all digital services", "light", 21,
                    color=C["text_muted"], max_width=420, align="left", shadow=False, line_gap=0.1)
    card.alpha_composite(desc, (256, 14 + name.height - 24))
    btn_label = text_img("GET", "headline", 30, align="center", shadow=False)
    btn = linear_gradient((150, 58), C["accent"], C["accent_2"], horizontal=True).convert("RGBA")
    btn.putalpha(rounded_mask((150, 58), 29))
    btn.alpha_composite(btn_label, ((150 - btn_label.width) // 2, (58 - btn_label.height) // 2 - 1))
    card.alpha_composite(btn, (270, 172))
    card.alpha_composite(icon_share(40), (cw - 80, 180))
    d = ImageDraw.Draw(card)
    d.line((36, 252, cw - 36, 252), fill=(*C["line"], 70), width=2)
    score = text_img("5.0", "headline", 46, align="left", shadow=False)
    card.alpha_composite(score, (24, 256))
    card.alpha_composite(stars_row(5, 32, 8), (24 + score.width - 6, 278))
    rat = text_img("100+ Ratings", "body", 22, color=C["text_muted"], align="left", shadow=False)
    card.alpha_composite(rat, (26, 256 + score.height - 34))
    age = text_img("12+", "headline", 46, align="right", shadow=False)
    card.alpha_composite(age, (cw - 24 - age.width, 256))
    agel = text_img("Age", "body", 22, color=C["text_muted"], align="right", shadow=False)
    card.alpha_composite(agel, (cw - 28 - agel.width, 256 + age.height - 34))
    sh, pad = soft_shadow(card, blur=30, offset=18, opacity=0.6, glow_color=C["glow_1"], glow_opacity=0.35)
    _place(img, sh, cx - pad, cy - pad)
    # gems either side
    for x, s, a in ((360, 150, -14), (1440, 120, 12), (250, 70, 20), (1600, 80, -18)):
        g = gem(s, int(s * 0.8)).rotate(a, expand=True, resample=Image.BICUBIC)
        _place(img, g, x, H_ // 2 - g.height // 2 + (40 if s < 100 else -10))
    return img


def section_header(logo, number: str, title: str) -> Image.Image:
    W_, H_ = 1920, 457
    img = background((W_, H_), focus=(0.22, 0.6))
    num = outline_numeral(number, 470, stroke=6)
    _place(img, num, 10, H_ - num.height + 120)
    g = gem(150, 120).rotate(-12, expand=True, resample=Image.BICUBIC)
    _place(img, g, 520, 250)
    t = gradient_text(title, "headline", 150, glow=C["glow_1"])
    ty = (H_ - t.height) // 2 - 40
    img.alpha_composite(t, (W_ - t.width - 70, ty))
    acc = linear_gradient((260, 8), C["glow_1"], C["accent"], horizontal=True).convert("RGBA")
    acc.putalpha(rounded_mask((260, 8), 4))
    img.alpha_composite(acc, (W_ - 70 - 260 - 30, ty + t.height - 46))
    lk = lockup(logo, 32)
    img.alpha_composite(fade_line(320, 3, fade="left"), (0, 30 + lk.height // 2))
    img.alpha_composite(lk, (330, 30))
    img.alpha_composite(lk, (W_ - lk.width - 330, H_ - 30 - lk.height))
    img.alpha_composite(fade_line(320, 3, fade="right"), (W_ - 320, H_ - 30 - lk.height // 2))
    return img


def payments_banner(logo) -> Image.Image:
    W_, H_ = 1920, 552
    img = background((W_, H_), focus=(0.245, 0.55))
    cx, cy = 470, 300
    rx, ry = 350, 205
    # elliptical orbit
    d = ImageDraw.Draw(img)
    for k, a in ((1.0, 80), (0.78, 40)):
        d.ellipse((cx - rx * k, cy - ry * k, cx + rx * k, cy + ry * k), outline=(*C["line"], a), width=3)
    methods = ["مدى", "Apple Pay", "STC Pay", "بطاقة ائتمانية", "محفظة المتجر"]
    angles = [160, 215, 270, 325, 20]
    for name, deg in zip(methods, angles):
        ang = math.radians(deg)
        x, y = cx + rx * math.cos(ang), cy + ry * math.sin(ang)
        lab = text_img(name, "headline" if ARABIC.search(name) is None else "bold", 30,
                       align="center", shadow=False)
        p = pill(lab, 70, C["brand_dark"], 235, 130, pad_x=30)
        ps, pad = soft_shadow(p, blur=14, offset=8, opacity=0.5, glow_color=C["glow_1"], glow_opacity=0.4)
        _place(img, ps, int(x - p.width / 2 - pad), int(y - p.height / 2 - pad))
        sparkle(d, cx + rx * 0.78 * math.cos(ang + 0.35), cy + ry * 0.78 * math.sin(ang + 0.35), 9, C["glow_3"])
    # medallion
    md = 230
    med = Image.new("RGBA", (md, md), (0, 0, 0, 0))
    circ = linear_gradient((md, md), C["glow_1"], C["bg_top"]).convert("RGBA")
    mask = Image.new("L", (md * 3, md * 3), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, md * 3 - 1, md * 3 - 1), fill=255)
    circ.putalpha(mask.resize((md, md), Image.LANCZOS))
    med.alpha_composite(circ)
    ring = Image.new("RGBA", (md * 3, md * 3), (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse((6, 6, md * 3 - 7, md * 3 - 7), outline=(*C["outline"], 150), width=9)
    med.alpha_composite(ring.resize((md, md), Image.LANCZOS))
    if logo is not None:
        lg = logo.copy()
        lg.thumbnail((int(md * 0.56), int(md * 0.56)), Image.LANCZOS)
        med.alpha_composite(lg, ((md - lg.width) // 2, (md - lg.height) // 2))
    ms, pad = soft_shadow(med, blur=30, offset=16, opacity=0.6, glow_color=C["glow_1"], glow_opacity=0.8)
    _place(img, ms, cx - md // 2 - pad, cy - md // 2 - pad)
    # title (right)
    t = gradient_text("طرق الدفع", "headline", 160, glow=C["glow_1"])
    img.alpha_composite(t, (W_ - t.width - 90, 110))
    s = text_img("ادفع بالطريقة اللي تناسبك — بأمان وبتفعيل فوري", "body", 38, color=C["text_muted"])
    img.alpha_composite(s, (W_ - s.width - 96, 110 + t.height - 10))
    acc = linear_gradient((220, 8), C["glow_1"], C["accent"], horizontal=True).convert("RGBA")
    acc.putalpha(rounded_mask((220, 8), 4))
    img.alpha_composite(acc, (W_ - 96 - 220 - 14, 110 + t.height + s.height + 6))
    return img


def divider(logo) -> Image.Image:
    W_, H_ = 6061, 120
    img = Image.new("RGBA", (W_, H_), (0, 0, 0, 0))
    mid = W_ // 2
    cy = H_ // 2
    lk = lockup(logo, 40)
    gap = lk.width // 2 + 90
    for side in (-1, 1):
        length = mid - gap - 40
        line = Image.new("RGBA", (length, 10), (0, 0, 0, 0))
        grad = linear_gradient((length, 10), C["glow_2"], C["bg_glow"], horizontal=True).convert("RGBA")
        grad.putalpha(rounded_mask((length, 10), 5))
        line.alpha_composite(grad)
        fade = fade_line(length, 10, C["outline"], "right")
        a = ImageChops.multiply(line.getchannel("A"), fade.getchannel("A"))
        line.putalpha(a)
        if side == -1:
            line = line.transpose(Image.FLIP_LEFT_RIGHT)
            x = mid - gap - length
        else:
            x = mid + gap
        glow = line.filter(ImageFilter.GaussianBlur(10))
        _place(img, glow, x, cy - 5)
        _place(img, line, x, cy - 5)
        d = ImageDraw.Draw(img)
        for k in range(1, 7):  # glints along the line
            gx = mid + side * (gap + k * length / 7)
            sparkle(d, gx, cy, 16 - k, C["glow_3"], 220 - k * 20)
        dx = mid + side * (gap - 36)
        d.polygon([(dx, cy - 14), (dx + 14, cy), (dx, cy + 14), (dx - 14, cy)], fill=(*C["accent"], 255))
    img.alpha_composite(lk, (mid - lk.width // 2, cy - lk.height // 2))
    return img


def terms_banner(logo) -> Image.Image:
    W_, H_ = 1838, 856
    img = background((W_, H_), focus=(0.27, 0.48))
    cx, cy = int(W_ * 0.27), int(H_ * 0.48)
    # halo rings + medallion
    d = ImageDraw.Draw(img)
    for r, a, wdt in ((300, 160, 5), (270, 90, 2), (340, 60, 2)):
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(*C["glow_2"], a), width=wdt)
    halo = radial_glow(760, C["glow_1"], 0.7)
    _place(img, halo, cx - 380, cy - 380)
    for k in range(18):  # orbiting sparkles
        ang = k * (2 * math.pi / 18) + 0.3
        rr = 300 + (k % 3) * 22
        sparkle(d, cx + rr * math.cos(ang), cy + rr * math.sin(ang), 6 + k % 4 * 3, C["glow_3"], 210)
    med = logo_tile(logo, 330, 0.5)
    ms, pad = soft_shadow(med, blur=36, offset=18, opacity=0.6, glow_color=C["glow_2"], glow_opacity=0.7)
    _place(img, ms, cx - 165 - pad, cy - 165 - pad)
    # floor reflection line
    fl = fade_line(900, 3, C["glow_2"])
    img.alpha_composite(fl, (cx - 450, cy + 360))
    # crystals
    for x, s, flip in ((-40, 360, False), (W_ - 330, 360, True), (700, 220, False)):
        cc = crystal_cluster(s, flip)
        _place(img, cc, x, H_ - s + 20)
    # title block (right)
    rx = W_ - 110
    t = gradient_text("الشروط والأحكام", "headline", 112, glow=C["glow_1"])
    ty = 250
    img.alpha_composite(t, (rx - t.width, ty))
    lw = t.width + 40
    for yy in (ty - 20, ty + t.height + 6):
        img.alpha_composite(fade_line(lw, 3, C["glow_2"]), (rx - lw + 20, yy))
        dd = ImageDraw.Draw(img)
        mx = rx - lw // 2 + 20
        dd.rounded_rectangle((mx - 40, yy - 2, mx + 40, yy + 5), radius=3, fill=(*C["accent"], 255))
    # info pill
    ar = text_img("الرجاء قراءة جميع الشروط", "bold", 36, shadow=False)
    en = text_img("PLEASE READ ALL THE TERMS", "body", 22, color=C["text_muted"], align="right", shadow=False)
    pw_, ph_ = max(ar.width, en.width) + 160, 130
    pnl = glass_panel(pw_, ph_, 26, 0.75, 110)
    pnl.alpha_composite(ar, (pw_ - ar.width - 30, 14))
    pnl.alpha_composite(en, (pw_ - en.width - 30, 14 + ar.height - 18))
    pnl.alpha_composite(icon_gavel(78), (30, (ph_ - 78) // 2))
    ps, pad = soft_shadow(pnl, blur=18, offset=10, opacity=0.5, glow_color=C["glow_1"], glow_opacity=0.3)
    _place(img, ps, rx - lw // 2 + 20 - pw_ // 2 - pad, ty + t.height + 60 - pad)
    return img


def ticket_shape(logo, w: int = 640, h: int = 300) -> Image.Image:
    """Stylised support ticket with a perforated stub."""
    s = 2
    W_, H_ = w * s, h * s
    body = linear_gradient((W_, H_), C["bg_glow"], C["bg_top"], horizontal=True).convert("RGBA")
    mask = rounded_mask((W_, H_), 40 * s)
    md = ImageDraw.Draw(mask)
    stub = int(W_ * 0.3)
    nr = 26 * s
    for yy in (0, H_):  # side notches
        md.ellipse((stub - nr, yy - nr, stub + nr, yy + nr), fill=0)
    body.putalpha(mask)
    d = ImageDraw.Draw(body)
    for yy in range(nr + 14, H_ - nr - 10, 26):  # perforation
        d.ellipse((stub - 5, yy, stub + 5, yy + 10), fill=(*C["glow_3"], 150))
    body = body.resize((w, h), Image.LANCZOS)
    edge = mask.resize((w, h), Image.LANCZOS)
    inner = edge.filter(ImageFilter.MinFilter(5))
    outline_m = ImageChops.subtract(edge, inner)
    o = Image.new("RGBA", (w, h), (*C["glow_3"], 0))
    o.putalpha(outline_m.point(lambda a: int(a * 0.7)))
    body.alpha_composite(o)
    st = stub // s
    tile = logo_tile(logo, 120)
    body.alpha_composite(tile, ((st - 120) // 2, 40))
    dd = ImageDraw.Draw(body)
    x = 34
    for k in range(22):  # decorative barcode
        bw = 2 + (k * 7 % 4)
        dd.rectangle((x, 200, x + bw, 262), fill=(*C["glow_3"], 210))
        x += bw + 3
    lab = text_img("TICKET", "headline", 44, align="left", shadow=False)
    body.alpha_composite(lab, (st + 36, 34))
    sub = text_img("Fano Store • Support", "body", 24, color=C["text_muted"], align="left", shadow=False)
    body.alpha_composite(sub, (st + 38, 34 + lab.height - 20))
    open_lbl = text_img("افتح تذكرة", "bold", 28, align="center", shadow=False)
    btn = pill(open_lbl, 62, C["accent"], 255, 0, pad_x=34)
    body.alpha_composite(btn, (st + 38, h - 62 - 40))
    star = stars_row(3, 24, 8, C["glow_3"])
    body.alpha_composite(star, (w - star.width - 34, 44))
    return body


def ticket_banner(logo) -> Image.Image:
    W_, H_ = 1920, 860
    img = background((W_, H_), focus=(0.72, 0.45))
    # diagonal lilac band
    band = Image.new("RGBA", (W_, H_), (*C["glow_2"], 0))
    m = Image.new("L", (W_, H_), 0)
    ImageDraw.Draw(m).polygon([(1250, 0), (1500, 0), (1060, H_), (810, H_)], fill=70)
    band.putalpha(m.filter(ImageFilter.GaussianBlur(2)))
    img.alpha_composite(band)
    d = ImageDraw.Draw(img)
    d.polygon([(0, H_ - 46), (1000, H_ - 46), (1022, H_), (0, H_)], fill=(*C["glow_2"], 255))
    d.polygon([(0, H_ - 22), (860, H_ - 22), (872, H_), (0, H_)], fill=(*C["text"], 255))
    # ticket on the right, tilted
    tk = ticket_shape(logo)
    ts, pad = soft_shadow(tk, blur=30, offset=24, opacity=0.6, glow_color=C["glow_1"], glow_opacity=0.6)
    ts = ts.rotate(-9, expand=True, resample=Image.BICUBIC)
    _place(img, ts, 1050, 200)
    for x, y, s, a in ((1180, 120, 120, -16), (1760, 600, 90, 18), (1720, 120, 60, 10)):
        g = gem(s, int(s * 0.8)).rotate(a, expand=True, resample=Image.BICUBIC)
        _place(img, g, x, y)
    # big title (left side, RTL text block right-aligned to x=1040)
    rx = 1040
    t = gradient_text("التذكرة", "headline", 270, top=C["glow_3"], bottom=C["glow_2"], glow=C["glow_1"])
    img.alpha_composite(t, (rx - t.width, 90))
    s = text_img("عند فتحك للتذكرة فهذا يعني أنك توافق على جميع الشروط والسياسات الخاصة بخادم "
                 "Fano Store", "body", 38, color=C["text"], max_width=900)
    img.alpha_composite(s, (rx - s.width + 10, 90 + t.height - 40))
    acc = linear_gradient((240, 8), C["glow_1"], C["accent"], horizontal=True).convert("RGBA")
    acc.putalpha(rounded_mask((240, 8), 4))
    img.alpha_composite(acc, (rx - 250, 90 + t.height - 40 + s.height + 14))
    return img


BANNERS = {
    "about_us.png": about_banner,
    "store_card.png": store_card_banner,
    "section_01_about.png": lambda logo: section_header(logo, "01", "من نحن؟"),
    "section_02_payments.png": lambda logo: section_header(logo, "02", "طرق الدفع"),
    "payment_methods.png": payments_banner,
    "divider.png": divider,
    "terms.png": terms_banner,
    "ticket.png": ticket_banner,
}

EXPECTED_SIZES = {
    "about_us.png": (1600, 880),
    "store_card.png": (1920, 457),
    "section_01_about.png": (1920, 457),
    "section_02_payments.png": (1920, 457),
    "payment_methods.png": (1920, 552),
    "divider.png": (6061, 120),
    "terms.png": (1838, 856),
    "ticket.png": (1920, 860),
}


def build_all(out_dir: Path = OUT_DIR) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    images = scraper.load_manifest()
    logo = load_image(pick_image(images, "logo", 0)) if images else None
    if logo is None:
        log.warning("No scraped logo found – run `python main.py --refresh` first for the real logo")
    paths = []
    for name, fn in BANNERS.items():
        im = fn(logo)
        if name != "divider.png":
            im = im.convert("RGB")
        path = out_dir / name
        im.save(path, optimize=True)
        log.info("Saved %s %s", path.relative_to(config.ROOT_DIR), im.size)
        paths.append(path)
    return paths


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    build_all()
