"""Fano Store server/store banners, redrawn in the brand identity.

Pure Pillow vector drawing (no AI images): brand palette from config.PALETTE,
Readex Pro with arabic-reshaper + python-bidi, the real store logo scraped
from fanoscript.com.

    python -m src.banners            # writes banners/*.png

Art direction (human, editorial – faithful to the originals):
* every banner keeps the content and composition cues of its original
  (concentric rings, lockup lines, card dashes, the payment
  half-wheel, the ticket phone, the notched rules, the crystals…);
* no invented copy: only text that is in the originals (typos fixed);
* royal-purple depth (#240F5F → #3B158A) lit from one side by #5520A8,
  with a fine paper grain – no glows, sparkles or floating gems; no black;
* typography in IBM Plex Sans Arabic, matched to the reference lettering:
  thin monoline Light titles, readable Regular/Medium body copy;
* the reference's "selected text" box (soft fill, side rules, handle dots)
  marks the one key word of each title;
* hierarchy from type size and negative space, one accent per banner;
* gem pink (#F23CD2) only for buttons / active progress.
"""
from __future__ import annotations

import logging
import math
import random
import re
import sys
from pathlib import Path

from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config  # noqa: E402
from src import scraper  # noqa: E402
from src.designer import (  # noqa: E402
    _place, icon_star, linear_gradient, load_image, pick_image,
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
@lru_cache(maxsize=None)
def get_font(role: str, size: int) -> ImageFont.FreeTypeFont:
    """Banner typography (config.BANNER_FONTS – IBM Plex Sans Arabic)."""
    path = config.BANNER_FONTS.get(role, config.BANNER_FONTS["body"])
    return ImageFont.truetype(str(path), size, layout_engine=ImageFont.Layout.BASIC)


def selection_box(word: Image.Image, size: int, fill=C["glow_3"], ink=C["accent"]) -> Image.Image:
    """The reference's 'selected text' highlight: soft box, thin side rules,
    a handle dot on the top-left and the bottom-right."""
    bb = word.getchannel("A").point(lambda a: 255 if a > 60 else 0).getbbox() or (0, 0, *word.size)
    glyphs = word.crop(bb)
    px, py = int(size * 0.16), int(size * 0.06)
    bw, bh = glyphs.width + 2 * px, glyphs.height + 2 * py
    rule = max(2, size // 55)
    dot = max(6, size // 13)
    ext = int(size * 0.08)                     # rules run a little past the box
    W_, H_ = bw + 2 * dot, bh + 2 * (ext + dot)
    out = Image.new("RGBA", (W_, H_), (0, 0, 0, 0))
    x0, y0 = dot, ext + dot
    box = Image.new("RGBA", (bw, bh), (*fill, 48))
    out.alpha_composite(box, (x0, y0))
    out.alpha_composite(glyphs, (x0 + px, y0 + py))
    d = ImageDraw.Draw(out)
    d.rectangle((x0 - rule // 2, y0 - ext, x0 + rule - rule // 2, y0 + bh), fill=(*ink, 255))
    d.rectangle((x0 + bw - rule // 2, y0, x0 + bw + rule - rule // 2, y0 + bh + ext), fill=(*ink, 255))
    s = 4
    big = Image.new("RGBA", (W_ * s, H_ * s), (0, 0, 0, 0))
    bd = ImageDraw.Draw(big)
    for cx, cy in ((x0, y0 - ext), (x0 + bw, y0 + bh + ext)):
        bd.ellipse(((cx - dot) * s, (cy - dot) * s, (cx + dot) * s, (cy + dot) * s), fill=(*ink, 255))
    out.alpha_composite(big.resize((W_, H_), Image.LANCZOS))
    return out


def title(parts, size: int, color=C["text"], role: str = "display") -> Image.Image:
    """Display title in thin Plex; ``parts`` = [(text, highlighted), …] in reading order.

    Highlighted words get the selection box; words are laid out right-to-left.
    """
    pieces = []
    for text, hl in parts:
        im = text_img(text, role, size, color=color, shadow=False)
        if hl:
            im = selection_box(im, size)
        else:
            bb = im.getchannel("A").getbbox()
            im = im.crop((bb[0], 0, bb[2], im.height)) if bb else im
        pieces.append(im)
    gap = int(size * 0.24)
    w = sum(p.width for p in pieces) + gap * (len(pieces) - 1)
    h = max(p.height for p in pieces)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    x = w
    for p in pieces:
        x -= p.width
        out.alpha_composite(p, (x, (h - p.height) // 2))
        x -= gap
    return out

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
# Surfaces
# --------------------------------------------------------------------------
def grain(size, strength: int = 12, seed: int = 3) -> Image.Image:
    """Fine paper grain in lilac – a printed, hand-made texture (no sparkles)."""
    w, h = size
    rnd = random.Random(seed)
    small = Image.new("L", (w // 2 + 1, h // 2 + 1))
    small.putdata([rnd.randint(0, strength) for _ in range(small.width * small.height)])
    layer = Image.new("RGBA", (w, h), (*C["glow_3"], 0))
    layer.putalpha(small.resize((w, h), Image.NEAREST))
    return layer


def background(size, focus=(0.5, 0.5), rings: int = 6, slab: bool = False) -> Image.Image:
    """Royal-purple depth + the concentric rings of the originals + grain."""
    w, h = size
    bg = linear_gradient((w, h), C["bg_top"], C["bg_bottom"]).convert("RGBA")
    side = linear_gradient((w, h), C["bg_bottom"], C["bg_top"], horizontal=True).convert("RGBA")
    side.putalpha(80)
    bg.alpha_composite(side)
    fx, fy = int(w * focus[0]), int(h * focus[1])
    # directional light from the focal side (a lit surface, not a glowing halo)
    light = Image.new("RGBA", (w, h), (*C["bg_glow"], 0))
    ramp = Image.linear_gradient("L").rotate(90 if focus[0] < 0.5 else -90).resize((w, h))
    light.putalpha(ramp.point(lambda v: v * 150 // 255))
    bg.alpha_composite(light)

    if rings:
        ring_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(ring_layer)
        r = int(min(w, h) * 0.32)
        for i in range(rings):
            d.ellipse((fx - r, fy - r, fx + r, fy + r), outline=(*C["line"], max(14, 52 - i * 7)), width=3)
            r = int(r * 1.38 + 24)
        bg.alpha_composite(ring_layer.filter(ImageFilter.GaussianBlur(1.2)))

    if slab:  # soft angled slab, as in the original section headers
        m = Image.new("L", (w, h), 0)
        ImageDraw.Draw(m).polygon([(w * 0.42, h * 0.05), (w * 0.62, -h * 0.2), (w * 0.72, h * 0.6),
                                   (w * 0.52, h * 0.85)], fill=26)
        s = Image.new("RGBA", (w, h), (*C["glow_3"], 0))
        s.putalpha(m.filter(ImageFilter.GaussianBlur(8)))
        bg.alpha_composite(s)

    vig = Image.new("L", (w, h), 255)
    ImageDraw.Draw(vig).ellipse((-w * 0.2, -h * 0.3, w * 1.2, h * 1.3), fill=0)
    dark = Image.new("RGBA", (w, h), (*C["shadow"], 0))
    dark.putalpha(vig.filter(ImageFilter.GaussianBlur(min(w, h) // 5)).point(lambda a: int(a * 0.55)))
    bg.alpha_composite(dark)
    bg.alpha_composite(grain((w, h)))
    return bg


def glass_panel(w: int, h: int, radius: int = 36, strength: float = 0.55,
                border: int = 70) -> Image.Image:
    p = Image.new("RGBA", (w, h), (*C["panel"], 0))
    p.putalpha(rounded_mask((w, h), radius).point(lambda a: int(a * strength)))
    hl = linear_gradient((w, h), C["glow_3"], C["panel"]).convert("RGBA")
    hl.putalpha(rounded_mask((w, h), radius).point(lambda a: int(a * 0.06)))
    p.alpha_composite(hl)
    p.alpha_composite(rounded_outline((w, h), radius, 2, (*C["outline"], border)))
    return p


def logo_tile(logo: Image.Image | None, size: int, radius_ratio: float = 0.24) -> Image.Image:
    r = int(size * radius_ratio)
    tile = linear_gradient((size, size), C["glow_1"], C["bg_top"]).convert("RGBA")
    tile.putalpha(rounded_mask((size, size), r))
    tile.alpha_composite(rounded_outline((size, size), r, max(2, size // 90), (*C["outline"], 90)))
    if logo is not None:
        lg = logo.copy()
        lg.thumbnail((int(size * 0.64), int(size * 0.64)), Image.LANCZOS)
        tile.alpha_composite(lg, ((size - lg.width) // 2, (size - lg.height) // 2))
    return tile


def lockup(logo: Image.Image | None, size: int = 40) -> Image.Image:
    """Small logo + 'Fano Store' wordmark (as in the originals)."""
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
        a = {"both": math.sin(math.pi * t), "left": t, "right": 1 - t, "none": 1.0}[fade]
        ramp.putpixel((x, 0), int(255 * a))
    line.putalpha(ramp.resize((w, h)))
    return line


def dash(w: int = 56, h: int = 5, color=C["glow_2"]) -> Image.Image:
    d = Image.new("RGBA", (w, h), (*color, 0))
    d.putalpha(rounded_mask((w, h), h // 2))
    return d


# --------------------------------------------------------------------------
# Crystals (terms banner – they are in the original)
# --------------------------------------------------------------------------
def crystal(w: int, h: int) -> Image.Image:
    s = 3
    W_, H_ = w * s, h * s
    img = Image.new("RGBA", (W_, H_), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    top = (W_ * 0.5, 0); ridge = (W_ * 0.52, H_)
    lt = (0, H_ * 0.22); rt = (W_, H_ * 0.22)
    d.polygon([top, lt, (0, H_), ridge], fill=(*C["glow_2"], 215))
    d.polygon([top, rt, (W_, H_), ridge], fill=(*C["glow_1"], 225))
    d.polygon([top, (W_ * 0.3, H_ * 0.18), (W_ * 0.5, H_ * 0.45)], fill=(*C["glow_3"], 190))
    d.line([top, lt, (0, H_)], fill=(*C["outline"], 130), width=s * 2)
    d.line([top, rt, (W_, H_)], fill=(*C["outline"], 100), width=s * 2)
    d.line([top, ridge], fill=(*C["outline"], 160), width=s * 2)
    return img.resize((w, h), Image.LANCZOS)


def crystal_cluster(size: int, flip: bool = False) -> Image.Image:
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    for angle, wr, hr, xr in ((-24, 0.34, 0.92, 0.42), (14, 0.26, 0.66, 0.64), (-6, 0.2, 0.5, 0.2)):
        c = crystal(int(size * wr), int(size * hr)).rotate(angle, expand=True, resample=Image.BICUBIC)
        _place(canvas, c, int(size * xr - c.width / 2), size - c.height)
    return canvas.transpose(Image.FLIP_LEFT_RIGHT) if flip else canvas


# --------------------------------------------------------------------------
# Icons (vector)
# --------------------------------------------------------------------------
def _canvas(size, s=4):
    return Image.new("RGBA", (size * s, size * s), (0, 0, 0, 0)), s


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


def icon_media(kind: str, size: int, color=C["text"]) -> Image.Image:
    """prev / next / rewind / forward / pause / play glyphs."""
    img, s = _canvas(size)
    d = ImageDraw.Draw(img)
    S = size * s
    col = (*color, 255)
    if kind == "pause":
        d.rounded_rectangle((S * 0.2, S * 0.1, S * 0.4, S * 0.9), radius=S * 0.06, fill=col)
        d.rounded_rectangle((S * 0.6, S * 0.1, S * 0.8, S * 0.9), radius=S * 0.06, fill=col)
    elif kind in ("rewind", "forward"):
        for off in (0.0, 0.42):
            pts = [(S * (0.5 + off), S * 0.18), (S * (0.5 + off), S * 0.82), (S * (0.08 + off), S * 0.5)]
            d.polygon(pts, fill=col)
        if kind == "forward":
            img = img.transpose(Image.FLIP_LEFT_RIGHT)
    elif kind in ("prev", "next"):
        d.polygon([(S * 0.8, S * 0.15), (S * 0.8, S * 0.85), (S * 0.25, S * 0.5)], fill=col)
        d.rectangle((S * 0.16, S * 0.15, S * 0.26, S * 0.85), fill=col)
        if kind == "next":
            img = img.transpose(Image.FLIP_LEFT_RIGHT)
    return img.resize((size, size), Image.LANCZOS)


def icon_wave(w: int, h: int, color=C["text"]) -> Image.Image:
    img = Image.new("RGBA", (w * 3, h * 3), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    heights = [0.3, 0.55, 0.8, 0.45, 1.0, 0.6, 0.35, 0.75, 0.5, 0.9, 0.4, 0.65, 0.3]
    bw = img.width / (len(heights) * 2)
    for i, k in enumerate(heights):
        x = i * 2 * bw + bw / 2
        hh = img.height * k
        d.rounded_rectangle((x, (img.height - hh) / 2, x + bw, (img.height + hh) / 2), radius=bw / 2,
                            fill=(*color, 230))
    return img.resize((w, h), Image.LANCZOS)


def icon_airplay(size: int, color=C["text_muted"]) -> Image.Image:
    img, s = _canvas(size)
    d = ImageDraw.Draw(img)
    S = size * s
    w = int(S * 0.07)
    for r in (0.42, 0.28):
        d.arc((S * (0.5 - r), S * (0.45 - r), S * (0.5 + r), S * (0.45 + r)), 200, 340, fill=(*color, 255), width=w)
    d.polygon([(S * 0.5, S * 0.55), (S * 0.78, S * 0.92), (S * 0.22, S * 0.92)], fill=(*color, 255))
    return img.resize((size, size), Image.LANCZOS)


def stars_row(n: int, size: int, gap: int, color=C["glow_2"]) -> Image.Image:
    row = Image.new("RGBA", (n * size + (n - 1) * gap, size), (0, 0, 0, 0))
    for i in range(n):
        row.alpha_composite(icon_star(size, color), (i * (size + gap), 0))
    return row


# --------------------------------------------------------------------------
# Phone mock-ups (vector)
# --------------------------------------------------------------------------
def phone_body(w: int, h: int, frame=C["brand_dark"], screen_top=C["bg_glow"],
               screen_bottom=C["bg_bottom"]) -> tuple[Image.Image, int]:
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    r = int(w * 0.16)
    body = linear_gradient((w, h), frame, C["bg_top"]).convert("RGBA")
    body.putalpha(rounded_mask((w, h), r))
    img.alpha_composite(body)
    img.alpha_composite(rounded_outline((w, h), r, 4, (*C["glow_3"], 140)))
    m = int(w * 0.045)
    sw, sh = w - 2 * m, h - 2 * m
    screen = linear_gradient((sw, sh), screen_top, screen_bottom).convert("RGBA")
    screen.putalpha(rounded_mask((sw, sh), r - m))
    img.alpha_composite(screen, (m, m))
    ImageDraw.Draw(img).rounded_rectangle((w * 0.37, m + 14, w * 0.63, m + 40), radius=13,
                                          fill=(*C["bg_top"], 255))
    return img, m


def phone_about(logo, w: int = 330, h: int = 560) -> Image.Image:
    """The phone of the 'about' original: now-playing widget + app grid."""
    img, m = phone_body(w, h)
    sw = w - 2 * m
    wx, wy, ww, wh = m + 18, m + 70, sw - 36, 170
    img.alpha_composite(glass_panel(ww, wh, 26, 0.7, 60), (wx, wy))
    t = logo_tile(logo, 64)
    img.alpha_composite(t, (wx + 18, wy + 18))
    name = text_img(config.BRAND_NAME, "bold", 24, align="left", shadow=False)
    img.alpha_composite(name, (wx + 92, wy + 10))
    sub = text_img("Discord services", "light", 17, color=C["text_muted"], align="left", shadow=False)
    img.alpha_composite(sub, (wx + 92, wy + 46))
    d = ImageDraw.Draw(img)
    by = wy + 104
    d.rounded_rectangle((wx + 20, by, wx + ww - 20, by + 6), radius=3, fill=(*C["glow_3"], 70))
    d.rounded_rectangle((wx + 20, by, wx + ww * 0.62, by + 6), radius=3, fill=(*C["accent"], 255))
    cy, cx = wy + 140, wx + ww // 2
    for kind, dx in (("prev", -70), ("pause", 0), ("next", 70)):
        ic = icon_media(kind, 26)
        img.alpha_composite(ic, (cx + dx - 13, cy - 13))
    gy = wy + wh + 30
    cell = (ww - 3 * 20) // 4
    tones = [C["glow_3"], C["glow_2"], C["glow_1"], C["bg_glow"], C["glow_2"], C["glow_3"],
             C["brand_dark"], C["glow_1"], C["glow_1"], C["glow_2"], C["glow_3"], C["glow_2"]]
    for i, tone in enumerate(tones):
        gx = wx + (i % 4) * (cell + 20)
        yy = gy + (i // 4) * (cell + 20)
        if yy + cell > h - m - 40:
            break
        d.rounded_rectangle((gx, yy, gx + cell, yy + cell), radius=cell // 4, fill=(*tone, 200))
    d.rounded_rectangle((w * 0.36, h - m - 20, w * 0.64, h - m - 13), radius=4, fill=(*C["glow_3"], 160))
    return img


def phone_ticket(logo, w: int = 760, h: int = 1000) -> Image.Image:
    """The phone of the 'ticket' original, with its now-playing card the right way round."""
    img, m = phone_body(w, h, frame=C["glow_3"], screen_top=C["glow_2"], screen_bottom=C["glow_3"])
    d = ImageDraw.Draw(img)
    sw = w - 2 * m
    # blurred home-screen icons behind the card
    icons = Image.new("RGBA", img.size, (0, 0, 0, 0))
    di = ImageDraw.Draw(icons)
    cell = 120
    tones = [C["text"], C["brand_dark"], C["text"], C["glow_1"], C["glow_1"], C["text"], C["bg_glow"], C["text"]]
    for i, tone in enumerate(tones):
        gx = m + 50 + (i % 4) * (cell + 50)
        gy = m + 470 + (i // 4) * (cell + 60)
        di.rounded_rectangle((gx, gy, gx + cell, gy + cell), radius=30, fill=(*tone, 210))
    img.alpha_composite(icons.filter(ImageFilter.GaussianBlur(9)))
    # now-playing card (dark glass)
    cx0, cy0, cw, ch = m + 26, m + 60, sw - 52, 380
    card = Image.new("RGBA", (cw, ch), (*C["bg_top"], 0))
    card.putalpha(rounded_mask((cw, ch), 56).point(lambda a: int(a * 0.96)))
    img.alpha_composite(card, (cx0, cy0))
    t = logo_tile(logo, 128)
    img.alpha_composite(t, (cx0 + cw - 128 - 40, cy0 + 40))
    name = text_img(config.BRAND_NAME, "headline", 34, align="right", shadow=False)
    img.alpha_composite(name, (cx0 + cw - 128 - 56 - name.width, cy0 + 30))
    desc = text_img("Fano Store, the first Arab platform, provides you with all the digital "
                    "products you need", "light", 17, color=C["text_muted"], max_width=300,
                    align="right", shadow=False, line_gap=0.05)
    img.alpha_composite(desc, (cx0 + cw - 128 - 56 - desc.width, cy0 + 30 + name.height - 24))
    img.alpha_composite(icon_wave(90, 46), (cx0 + 40, cy0 + 70))
    by = cy0 + 225
    t1 = text_img("1:43", "body", 22, color=C["text_muted"], align="left", shadow=False)
    t2 = text_img("-0:43", "body", 22, color=C["text_muted"], align="left", shadow=False)
    img.alpha_composite(t1, (cx0 + 26, by - t1.height // 2 + 3))
    img.alpha_composite(t2, (cx0 + cw - 26 - t2.width, by - t2.height // 2 + 3))
    x0, x1 = cx0 + 26 + t1.width + 6, cx0 + cw - 26 - t2.width - 6
    d.rounded_rectangle((x0, by - 6, x1, by + 6), radius=6, fill=(*C["glow_3"], 70))
    d.rounded_rectangle((x0, by - 6, x0 + (x1 - x0) * 0.7, by + 6), radius=6, fill=(*C["text"], 235))
    cy = cy0 + 310
    mid = cx0 + cw // 2
    for kind, dx, sz in (("rewind", -130, 64), ("pause", 0, 70), ("forward", 130, 64)):
        ic = icon_media(kind, sz)
        img.alpha_composite(ic, (mid + dx - sz // 2, cy - sz // 2))
    img.alpha_composite(icon_airplay(58), (cx0 + 34, cy - 29))
    return img


# --------------------------------------------------------------------------
# Banners
# --------------------------------------------------------------------------
def about_banner(logo) -> Image.Image:
    W_, H_ = 1600, 880
    img = background((W_, H_), focus=(0.86, 0.3), rings=5)
    lk = lockup(logo, 32)
    lx = (W_ - lk.width) // 2
    img.alpha_composite(lk, (lx, 24))
    ly = 24 + lk.height // 2
    img.alpha_composite(fade_line(lx - 80, 2, C["glow_3"], "left"), (40, ly))
    img.alpha_composite(fade_line(W_ - lx - lk.width - 120, 2, C["glow_3"], "right"), (lx + lk.width + 40, ly))

    # phone on the right, as in the original
    ph = phone_about(logo)
    ph, pad = soft_shadow(ph, blur=26, offset=22, opacity=0.6)
    ph = ph.rotate(-9, expand=True, resample=Image.BICUBIC)
    ph = ph.resize((int(ph.width * 0.74), int(ph.height * 0.74)), Image.LANCZOS)
    _place(img, ph, W_ - ph.width + 34, -20)

    # text panel on the left
    px, py, pw, phh = 40, 96, 1160, 420
    img.alpha_composite(glass_panel(pw, phh, 40), (px, py))
    head = title([("من", False), ("نحن", True)], 88)
    img.alpha_composite(head, (px + pw - head.width - 56, py + 18))
    p1 = text_img("فانو ستور هو متجر متخصص في توفير جميع المنتجات الرقمية الخاصة بمنصة Discord، "
                  "حيث نقدم النيترو، البوستات، الأدوات، البوتات، والعديد من الخدمات الرقمية الأخرى "
                  "بجودة عالية وأسعار تنافسية.", "body", 27, max_width=1020, line_gap=-0.08)
    p2 = text_img("نسعى دائماً إلى تقديم تجربة شراء موثوقة وسريعة، مع ضمان جودة المنتجات "
                  "وسرعة التسليم ودعم فني متواصل لضمان رضا عملائنا.", "light", 25,
                  color=C["text_muted"], max_width=1020, line_gap=-0.08)
    tx, ty = px + pw - 70, py + 18 + head.height - 4
    img.alpha_composite(p1, (tx - p1.width, ty))
    img.alpha_composite(p2, (tx - p2.width, ty + p1.height + 2))
    rule = Image.new("RGBA", (4, p1.height + p2.height - 34), (*C["glow_2"], 255))
    img.alpha_composite(rule, (tx + 22, ty + 14))

    # policy cards: refund on the right … title card on the left (original order)
    texts = [
        ("لا يمكن استرداد أي منتج بعد استلامه أو تفعيله.", 30),
        ("يمنع السبام أو الإزعاج داخل التذاكر أو في الخاص، وقد يؤدي ذلك إلى تجاهل الطلب "
         "أو اتخاذ الإجراء المناسب.", 25),
        ("لضمان حقك في أي مطالبة تتعلق بالنيترو، يجب تصوير عملية التشغيل كاملة مع إظهار "
         "صفحة النيترو، الملف الشخصي، والبريد الإلكتروني قبل السحب. وتُطلب هذه الإثباتات "
         "فقط في الحالات النادرة.", 20),
    ]
    cw, ch, gap, cy = 362, 318, 24, 540
    for i, (text, size) in enumerate(texts):
        cx = W_ - 40 - (i + 1) * cw - i * gap
        card = glass_panel(cw, ch, 30, 0.5)
        card.alpha_composite(dash(), ((cw - 56) // 2, 22))
        body = text_img(text, "body", size, max_width=cw - 56, align="center", line_gap=0.14)
        card.alpha_composite(body, ((cw - body.width) // 2, 42 + (ch - 42 - body.height) // 2))
        img.alpha_composite(card, (cx, cy))
    # title card – "سياساتنا" selected, like the reference lettering
    tc = glass_panel(cw, ch, 30, 0.35, 90)
    word = title([("سياساتنا", True)], 78)
    tc.alpha_composite(word, ((cw - word.width) // 2, (ch - word.height) // 2))
    img.alpha_composite(tc, (40, cy))
    return img


def store_card_banner(logo) -> Image.Image:
    W_, H_ = 1920, 457
    img = background((W_, H_), focus=(0.5, 0.5), rings=7)
    cw, ch = 700, 400
    cx, cy = (W_ - cw) // 2, (H_ - ch) // 2
    card = glass_panel(cw, ch, 44, 0.9, 80)
    t = logo_tile(logo, 196)
    card.alpha_composite(t, (36, 30))
    name = text_img(config.BRAND_NAME, "headline", 50, align="left", shadow=False)
    card.alpha_composite(name, (254, 10))
    desc = text_img("Fano Store is an Arabic store that offers you all digital services", "light", 20,
                    color=C["text_muted"], max_width=330, align="left", shadow=False, line_gap=0.08)
    desc_y = 10 + name.height - 30
    card.alpha_composite(desc, (256, desc_y))
    lab = text_img("GET", "headline", 28, align="center", shadow=False)
    btn = Image.new("RGBA", (140, 56), (*C["accent"], 0))
    btn.putalpha(rounded_mask((140, 56), 28))
    btn.alpha_composite(lab, ((140 - lab.width) // 2, (56 - lab.height) // 2 - 1))
    btn_y = max(176, desc_y + desc.height - 8)
    card.alpha_composite(btn, (270, btn_y))
    card.alpha_composite(icon_share(38), (cw - 76, btn_y + 9))
    d = ImageDraw.Draw(card)
    d.line((36, 252, cw - 36, 252), fill=(*C["line"], 60), width=2)
    score = text_img("5.0", "headline", 46, align="left", shadow=False)
    card.alpha_composite(score, (24, 256))
    card.alpha_composite(stars_row(5, 30, 7), (24 + score.width - 6, 294))
    rat = text_img("100+ Ratings", "body", 21, color=C["text_muted"], align="left", shadow=False)
    card.alpha_composite(rat, (26, 256 + score.height - 34))
    age = text_img("12+", "headline", 46, align="right", shadow=False)
    card.alpha_composite(age, (cw - 24 - age.width, 256))
    agel = text_img("Age", "body", 21, color=C["text_muted"], align="right", shadow=False)
    card.alpha_composite(agel, (cw - 28 - agel.width, 256 + age.height - 34))
    sh, pad = soft_shadow(card, blur=30, offset=18, opacity=0.6)
    _place(img, sh, cx - pad, cy - pad)
    return img


def section_header(logo, number: str, heading: str) -> Image.Image:
    W_, H_ = 1920, 457
    img = background((W_, H_), focus=(0.5, 0.5), rings=6, slab=True)
    num = outline_numeral(number, 500, stroke=5)
    _place(img, num, 0, H_ - num.height + 150)        # cropped by the bottom edge, like the original
    words = heading.split()
    t = title([(w, i == len(words) - 1) for i, w in enumerate(words)], 150)
    img.alpha_composite(t, (W_ - t.width - 70, (H_ - t.height) // 2))
    lk = lockup(logo, 32)
    img.alpha_composite(fade_line(250, 3, C["text"], "left"), (0, 34 + lk.height // 2 - 1))
    img.alpha_composite(lk, (262, 34))
    img.alpha_composite(lk, (W_ - lk.width - 262, H_ - 34 - lk.height))
    img.alpha_composite(fade_line(250, 3, C["text"], "right"), (W_ - 250, H_ - 34 - lk.height // 2 - 1))
    return img


def _annular_sector(size: int, cx: float, cy: float, r0: float, r1: float, a0: float, a1: float,
                    s: int = 3) -> Image.Image:
    """Anti-aliased ring segment mask (angles in degrees, clockwise from east)."""
    m = Image.new("L", (size * s, size * s), 0)
    d = ImageDraw.Draw(m)
    pts = []
    steps = 40
    for k in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * k / steps)
        pts.append(((cx + r1 * math.cos(a)) * s, (cy + r1 * math.sin(a)) * s))
    for k in range(steps, -1, -1):
        a = math.radians(a0 + (a1 - a0) * k / steps)
        pts.append(((cx + r0 * math.cos(a)) * s, (cy + r0 * math.sin(a)) * s))
    d.polygon(pts, fill=255)
    return m.resize((size, size), Image.LANCZOS)


def payment_wheel(logo, size: int = 760) -> Image.Image:
    """Half-wheel of five segments around the logo, alternating purple / white (original layout)."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    c = size / 2
    r0, r1 = size * 0.25, size * 0.46
    methods = ["STC Pay", "Apple Pay", "مدى", "بطاقة ائتمانية", "محفظة المتجر"]
    start, span, gap = 158, 224, 3.5
    seg = (span - gap * (len(methods) - 1)) / len(methods)
    for i, name in enumerate(methods):
        a0 = start + i * (seg + gap)
        a1 = a0 + seg
        white = i % 2 == 1
        fill = C["text"] if white else C["bg_glow"]
        ink = C["bg_glow"] if white else C["text"]
        layer = Image.new("RGBA", (size, size), (*fill, 0))
        layer.putalpha(_annular_sector(size, c, c, r0, r1, a0, a1))
        img.alpha_composite(layer)
        mid = (a0 + a1) / 2
        lab = text_img(name, "headline", 25, color=ink, align="center", shadow=False)
        lab = lab.rotate(-(mid + 90), expand=True, resample=Image.BICUBIC)
        rm = (r0 + r1) / 2
        x = c + rm * math.cos(math.radians(mid)) - lab.width / 2
        y = c + rm * math.sin(math.radians(mid)) - lab.height / 2
        _place(img, lab, int(x), int(y))
    # centre disc with the logo
    dr = int(r0 * 0.9)
    disc = linear_gradient((2 * dr, 2 * dr), C["glow_1"], C["bg_top"]).convert("RGBA")
    dm = Image.new("L", (6 * dr, 6 * dr), 0)
    ImageDraw.Draw(dm).ellipse((0, 0, 6 * dr - 1, 6 * dr - 1), fill=255)
    disc.putalpha(dm.resize((2 * dr, 2 * dr), Image.LANCZOS))
    if logo is not None:
        lg = logo.copy()
        lg.thumbnail((int(dr * 1.15), int(dr * 1.15)), Image.LANCZOS)
        disc.alpha_composite(lg, (dr - lg.width // 2, dr - lg.height // 2))
    img.alpha_composite(disc, (int(c - dr), int(c - dr)))
    return img


def payments_banner(logo) -> Image.Image:
    W_, H_ = 1920, 552
    img = background((W_, H_), focus=(0.74, 0.62), rings=6)
    wheel = payment_wheel(logo, 780)
    ws, pad = soft_shadow(wheel, blur=22, offset=14, opacity=0.55)
    _place(img, ws, 1440 - wheel.width // 2 - pad, 340 - wheel.height // 2 - pad)
    t = title([("طرق", False), ("الدفع", True)], 170)
    img.alpha_composite(t, (80, (H_ - t.height) // 2))
    return img


def divider(logo) -> Image.Image:
    """Transparent long divider: tapered bar with soft light streaks and the logo in a gap."""
    W_, H_ = 6061, 120
    img = Image.new("RGBA", (W_, H_), (0, 0, 0, 0))
    mid = W_ // 2
    cy = H_ // 2
    bar_h = 22
    lg = None
    if logo is not None:
        lg = logo.copy()
        lg.thumbnail((70, 70), Image.LANCZOS)
    gap = 70
    for side in (-1, 1):
        length = mid - gap - 20
        bar = linear_gradient((length, bar_h), C["bg_glow"], C["bg_top"], horizontal=True).convert("RGBA")
        streaks = Image.new("L", (length, bar_h), 0)
        sd = ImageDraw.Draw(streaks)
        for k in range(1, 8):  # soft vertical light streaks, evenly spaced
            x = int(length * k / 8)
            sd.rectangle((x - 3, 0, x + 3, bar_h), fill=170)
        light = Image.new("RGBA", (length, bar_h), (*C["glow_3"], 0))
        light.putalpha(streaks.filter(ImageFilter.GaussianBlur(5)))
        bar.alpha_composite(light)
        taper = fade_line(length, bar_h, C["outline"], "right").getchannel("A")
        bar.putalpha(ImageChops.multiply(rounded_mask((length, bar_h), 4), taper.point(lambda a: min(255, a * 2))))
        if side == -1:
            bar = bar.transpose(Image.FLIP_LEFT_RIGHT)
            x = mid - gap - length
        else:
            x = mid + gap
        _place(img, bar, x, cy - bar_h // 2)
    if lg is not None:
        img.alpha_composite(lg, (mid - lg.width // 2, cy - lg.height // 2))
    return img


def terms_banner(logo) -> Image.Image:
    W_, H_ = 1838, 856
    img = background((W_, H_), focus=(0.27, 0.48), rings=7)
    cx, cy = int(W_ * 0.27), int(H_ * 0.47)
    # the logo as an official seal: medallion inside precise rings + ring lettering
    d = ImageDraw.Draw(img)
    for r, a, wdt in ((250, 200, 4), (276, 90, 2), (330, 120, 2)):
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(*C["glow_2"], a), width=wdt)
    _ring_text(img, "PLEASE READ ALL THE TERMS • FANO STORE • ", cx, cy, 302, 24)
    med = logo_tile(logo, 380, 0.5)
    ms, pad = soft_shadow(med, blur=34, offset=18, opacity=0.6)
    _place(img, ms, cx - 190 - pad, cy - 190 - pad)
    for x, s, flip in ((-60, 380, False), (W_ - 300, 330, True)):
        _place(img, crystal_cluster(s, flip), x, H_ - s + 30)
    # title block with notched rules, as in the original
    rx = W_ - 90
    t = title([("الشروط", False), ("والأحكام", True)], 104)
    ty = 230
    img.alpha_composite(t, (rx - t.width, ty))
    lw = t.width + 20
    lx = rx - lw
    for yy, up in ((ty - 26, True), (ty + t.height + 14, False)):
        img.alpha_composite(fade_line(lw, 3, C["glow_2"]), (lx, yy))
        mx = lx + lw // 2
        notch = [(mx - 46, yy), (mx - 34, yy + (-10 if up else 10)), (mx + 34, yy + (-10 if up else 10)), (mx + 46, yy)]
        ImageDraw.Draw(img).line(notch, fill=(*C["glow_2"], 255), width=3)
    ar = text_img("الرجاء قراءة جميع الشروط", "bold", 36, shadow=False)
    en = text_img("PLEASE READ ALL THE TERMS", "body", 21, color=C["text_muted"], align="right", shadow=False)
    pw_, ph_ = max(ar.width, en.width) + 150, 128
    pnl = glass_panel(pw_, ph_, 26, 0.75, 100)
    pnl.alpha_composite(ar, (pw_ - ar.width - 28, 14))
    pnl.alpha_composite(en, (pw_ - en.width - 28, 14 + ar.height - 18))
    pnl.alpha_composite(icon_gavel(74), (32, (ph_ - 74) // 2))
    img.alpha_composite(pnl, (lx + (lw - pw_) // 2, ty + t.height + 70))
    return img


def _ring_text(img: Image.Image, text: str, cx: int, cy: int, r: int, size: int) -> None:
    """Latin lettering set around a circle, clockwise from the top."""
    font = get_font("bold", size)
    widths = [font.getlength(ch) for ch in text]
    total = sum(widths)
    scale = (2 * math.pi * r) / total
    angle = -math.pi / 2
    for ch, w in zip(text, widths):
        step = w * scale / r
        a = angle + step / 2
        glyph = Image.new("RGBA", (size * 2, size * 2), (0, 0, 0, 0))
        ImageDraw.Draw(glyph).text((size * 0.5, size * 0.35), ch, font=font, fill=(*C["text_muted"], 235))
        glyph = glyph.rotate(-math.degrees(a) - 90, resample=Image.BICUBIC)
        _place(img, glyph, int(cx + r * math.cos(a) - size), int(cy + r * math.sin(a) - size))
        angle += step


def ticket_banner(logo) -> Image.Image:
    W_, H_ = 1920, 860
    img = background((W_, H_), focus=(0.3, 0.45), rings=6)
    # diagonal lilac band behind the phone (original)
    band = Image.new("RGBA", (W_, H_), (*C["glow_2"], 0))
    m = Image.new("L", (W_, H_), 0)
    ImageDraw.Draw(m).polygon([(1240, 0), (1560, 0), (1080, H_), (760, H_)], fill=255)
    band.putalpha(m)
    img.alpha_composite(band)
    # phone, large and cropped by the bottom edge (original framing)
    ph = phone_ticket(logo)
    ps, pad = soft_shadow(ph, blur=30, offset=24, opacity=0.6)
    ps = ps.rotate(-3, expand=True, resample=Image.BICUBIC)
    _place(img, ps, 1110 - pad, 40 - pad)
    # bottom stripes (original)
    d = ImageDraw.Draw(img)
    d.polygon([(0, H_ - 52), (1010, H_ - 52), (1030, H_), (0, H_)], fill=(*C["glow_2"], 255))
    d.polygon([(0, H_ - 24), (850, H_ - 24), (862, H_), (0, H_)], fill=(*C["text"], 255))
    # title + sentence (left, right-aligned to the band)
    rx = 1010
    t = title([("التذكرة", True)], 230)
    img.alpha_composite(t, (rx - t.width - 40, 90))
    s = text_img("عند فتحك للتذكرة فهذا يعني أنك توافق على جميع الشروط والسياسات الخاصة بخادم "
                 "Fano Store", "body", 36, color=C["text"], max_width=860)
    img.alpha_composite(s, (rx - s.width - 30, 90 + t.height + 20))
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
