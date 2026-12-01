"""Graphic design layer: turns the scene config into transparent PNG layers.

Only Pillow drawing (gradients, rounded cards, pills, vector icons, text)
and the real images scraped from fanoscript.com are used – nothing is
AI generated.

Arabic text is shaped with ``arabic-reshaper`` (connected letter forms) and
re-ordered with ``python-bidi`` (right-to-left display; Latin words and
digits keep their left-to-right order). Pillow's BASIC layout engine is
forced so that Raqm (if installed) does not shape the text a second time.

Every layer keeps its final position on the 1080x1920 canvas; the video
builder only adds motion (offset, scale, opacity) on top of it.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import arabic_reshaper
from bidi.algorithm import get_display
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import config
from src.scraper import ScrapedImage, pick_image

W, H = config.WIDTH, config.HEIGHT
C = config.COLORS
CONTENT_W = W - 2 * config.SAFE_SIDE      # 900 px usable width


# --------------------------------------------------------------------------
# Data passed to the video builder
# --------------------------------------------------------------------------
@dataclass
class Layer:
    image: Image.Image          # RGBA
    x: int                      # top-left position on the canvas
    y: int
    order: int = 0              # entrance order inside the scene (stagger)
    anim: str = "rise"          # rise | zoom | pop | pulse | fade
    name: str = ""
    solid: bool = True          # part of the overlap check (text, buttons…)
    ken_burns: bool = False     # slow zoom while on screen

    @property
    def box(self) -> tuple[int, int, int, int]:
        """Visible box on the canvas, ignoring soft shadows/glows."""
        alpha = self.image.getchannel("A").point(lambda a: 255 if a > 140 else 0)
        bb = alpha.getbbox() or (0, 0, 0, 0)
        return (self.x + bb[0], self.y + bb[1], self.x + bb[2], self.y + bb[3])


@dataclass
class SceneDesign:
    index: int
    kind: str
    start: float
    end: float
    layers: list[Layer] = field(default_factory=list)

    @property
    def duration(self) -> float:
        return self.end - self.start


# --------------------------------------------------------------------------
# Fonts & Arabic text
# --------------------------------------------------------------------------
@lru_cache(maxsize=None)
def font_path(role: str) -> str:
    for path in (config.FONTS.get(role), config.FONTS.get("bold"), *config.FALLBACK_FONTS):
        if path and Path(path).exists():
            return str(path)
    raise FileNotFoundError(
        "No usable font found. Put ReadexPro-*.ttf in assets/fonts/ "
        "(see README) or update FONTS in config.py."
    )


@lru_cache(maxsize=None)
def get_font(role: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(font_path(role), size, layout_engine=ImageFont.Layout.BASIC)


# "ARABIC LIGATURE ALLAH" is off: the font shapes الله from its normal letters.
_reshaper = arabic_reshaper.ArabicReshaper(
    configuration={
        "delete_harakat": False,
        "support_ligatures": True,
        "ARABIC LIGATURE ALLAH": False,
    }
)


def shape(text: str) -> str:
    """Connect Arabic letters and order the line for right-to-left display."""
    return get_display(_reshaper.reshape(text), base_dir="R")


def wrap_text(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    """Greedy word-wrap in logical order (before bidi), returns logical lines."""
    lines: list[str] = []
    current = ""
    for word in text.split():
        trial = f"{current} {word}".strip()
        if not current or font.getlength(shape(trial)) <= max_width:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def balance_lines(text: str, font, max_width: int) -> list[str]:
    """Wrap, then rebalance two-line titles so no word is left alone."""
    lines = wrap_text(text, font, max_width)
    if len(lines) == 2:
        words = text.split()
        best = lines
        best_diff = abs(font.getlength(shape(lines[0])) - font.getlength(shape(lines[1])))
        for i in range(1, len(words)):
            a, b = " ".join(words[:i]), " ".join(words[i:])
            wa, wb = font.getlength(shape(a)), font.getlength(shape(b))
            if max(wa, wb) <= max_width and abs(wa - wb) < best_diff:
                best, best_diff = [a, b], abs(wa - wb)
        lines = best
    return lines


def render_text(
    text: str,
    role: str,
    size: int,
    color=C["text"],
    max_width: int = CONTENT_W,
    max_lines: int = 2,
    line_gap: float = 0.08,
    shadow: bool = True,
) -> Image.Image:
    """Centered, wrapped Arabic/Latin text with a soft contrast shadow."""
    font = get_font(role, size)
    # shrink until it fits the box and the line limit
    while size > 24:
        lines = balance_lines(text, font, max_width)
        widest = max(font.getlength(shape(l)) for l in lines)
        if len(lines) <= max_lines and widest <= max_width:
            break
        size -= 3
        font = get_font(role, size)
    lines = [shape(l) for l in balance_lines(text, font, max_width)]

    ascent, descent = font.getmetrics()
    line_h = ascent + descent
    step = int(line_h * (1 + line_gap))
    pad = 24
    width = int(max(font.getlength(l) for l in lines)) + pad * 2
    height = step * (len(lines) - 1) + line_h + pad * 2

    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        lw = font.getlength(line)
        draw.text(((width - lw) / 2, pad + i * step), line, font=font, fill=(*color, 255))

    if shadow:
        alpha = img.getchannel("A")
        sh = Image.new("RGBA", img.size, (*C["shadow"], 0))
        sh.putalpha(alpha.filter(ImageFilter.GaussianBlur(max(4, size // 12))).point(lambda a: int(a * 0.7)))
        base = Image.new("RGBA", img.size, (0, 0, 0, 0))
        base.alpha_composite(sh, (0, max(2, size // 22)))
        img = Image.alpha_composite(base, img)
    return img


# --------------------------------------------------------------------------
# Drawing primitives
# --------------------------------------------------------------------------
def linear_gradient(size, start, end, horizontal: bool = False) -> Image.Image:
    w, h = size
    steps = w if horizontal else h
    strip = Image.new("RGB", (steps, 1) if horizontal else (1, steps))
    for i in range(steps):
        t = i / max(steps - 1, 1)
        col = tuple(int(start[c] + (end[c] - start[c]) * t) for c in range(3))
        strip.putpixel((i, 0) if horizontal else (0, i), col)
    return strip.resize((w, h), Image.BILINEAR)


def radial_glow(diameter: int, color, strength: float = 0.6) -> Image.Image:
    glow = Image.new("RGBA", (diameter, diameter), (*color, 0))
    mask = Image.new("L", (diameter, diameter), 0)
    pad = diameter // 4
    ImageDraw.Draw(mask).ellipse((pad, pad, diameter - pad, diameter - pad), fill=int(255 * strength))
    glow.putalpha(mask.filter(ImageFilter.GaussianBlur(diameter // 8)))
    return glow


def rounded_mask(size, radius: int, scale: int = 3) -> Image.Image:
    """Anti-aliased rounded-rectangle mask (drawn large, then downscaled)."""
    w, h = size
    big = Image.new("L", (w * scale, h * scale), 0)
    ImageDraw.Draw(big).rounded_rectangle((0, 0, w * scale - 1, h * scale - 1),
                                          radius=radius * scale, fill=255)
    return big.resize(size, Image.LANCZOS)


def rounded_outline(size, radius: int, width: int, color, scale: int = 3) -> Image.Image:
    w, h = size
    big = Image.new("RGBA", (w * scale, h * scale), (0, 0, 0, 0))
    ImageDraw.Draw(big).rounded_rectangle((0, 0, w * scale - 1, h * scale - 1), radius=radius * scale,
                                          outline=color, width=width * scale)
    return big.resize(size, Image.LANCZOS)


def soft_shadow(img: Image.Image, blur: int = 26, offset: int = 16, opacity: float = 0.5,
                glow_color=None, glow_opacity: float = 0.35) -> tuple[Image.Image, int]:
    """Add a soft drop shadow (and optional brand glow). Returns image, padding."""
    pad = blur * 3
    canvas = Image.new("RGBA", (img.width + pad * 2, img.height + pad * 2), (0, 0, 0, 0))
    alpha = img.getchannel("A")
    if glow_color:
        g = Image.new("RGBA", img.size, (*glow_color, 0))
        g.putalpha(alpha.point(lambda a: int(a * glow_opacity)))
        layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        layer.paste(g, (pad, pad))
        canvas = Image.alpha_composite(canvas, layer.filter(ImageFilter.GaussianBlur(blur * 1.8)))
    sh = Image.new("RGBA", img.size, (*C["shadow"], 0))
    sh.putalpha(alpha.point(lambda a: int(a * opacity)))
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    layer.paste(sh, (pad, pad + offset))
    canvas = Image.alpha_composite(canvas, layer.filter(ImageFilter.GaussianBlur(blur)))
    canvas.alpha_composite(img, (pad, pad))
    return canvas, pad


def cover_crop(img: Image.Image, size, focus_x: float = 0.5, focus_y: float = 0.5) -> Image.Image:
    """Resize & crop like CSS object-fit: cover, keeping the focus point."""
    tw, th = size
    scale = max(tw / img.width, th / img.height)
    rw, rh = round(img.width * scale), round(img.height * scale)
    img = img.resize((rw, rh), Image.LANCZOS)
    left = int(min(max(focus_x * rw - tw / 2, 0), rw - tw))
    top = int(min(max(focus_y * rh - th / 2, 0), rh - th))
    return img.crop((left, top, left + tw, top + th))


def load_image(item: ScrapedImage | None) -> Image.Image | None:
    if item is None:
        return None
    path = config.IMAGES_DIR / item.file
    return Image.open(path).convert("RGBA") if path.exists() else None


# --------------------------------------------------------------------------
# Vector icons (no emoji / font glyph needed)
# --------------------------------------------------------------------------
def icon_check(size: int, bg=C["accent"], fg=C["check"]) -> Image.Image:
    s = 4
    big = Image.new("RGBA", (size * s, size * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.ellipse((0, 0, size * s - 1, size * s - 1), fill=(*bg, 255))
    pts = [(0.28, 0.52), (0.44, 0.67), (0.73, 0.36)]
    d.line([(x * size * s, y * size * s) for x, y in pts], fill=(*fg, 255),
           width=int(size * s * 0.12), joint="curve")
    return big.resize((size, size), Image.LANCZOS)


def icon_star(size: int, color=C["star"]) -> Image.Image:
    s = 4
    big = Image.new("RGBA", (size * s, size * s), (0, 0, 0, 0))
    cx = cy = size * s / 2
    r_out, r_in = size * s / 2, size * s / 2 * 0.45
    pts = []
    for i in range(10):
        r = r_out if i % 2 == 0 else r_in
        a = -math.pi / 2 + i * math.pi / 5
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    ImageDraw.Draw(big).polygon(pts, fill=(*color, 255))
    return big.resize((size, size), Image.LANCZOS)


def icon_arrow_left(size: int, color=C["text"]) -> Image.Image:
    """Arrow pointing left = 'forward' in Arabic (RTL) reading direction."""
    s = 4
    big = Image.new("RGBA", (size * s, size * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    w = int(size * s * 0.13)
    S = size * s
    d.line([(S * 0.82, S * 0.5), (S * 0.2, S * 0.5)], fill=(*color, 255), width=w)
    d.line([(S * 0.46, S * 0.22), (S * 0.18, S * 0.5), (S * 0.46, S * 0.78)],
           fill=(*color, 255), width=w, joint="curve")
    return big.resize((size, size), Image.LANCZOS)


# --------------------------------------------------------------------------
# Components
# --------------------------------------------------------------------------
def make_background(height: int = H + 160) -> Image.Image:
    """Brand gradient + glows + texture. Taller than the frame for slow drift."""
    bg = linear_gradient((W, height), C["bg_top"], C["bg_bottom"]).convert("RGBA")
    for diameter, color, (cx, cy), s in (
        (1700, C["bg_glow"], (W * 0.50, height * 0.45), 0.70),
        (1500, C["glow_1"], (W * 0.98, height * 0.10), 0.45),
        (1600, C["glow_2"], (W * 0.02, height * 0.72), 0.30),
        (1000, C["glow_3"], (W * 0.50, height * 1.02), 0.18),
    ):
        _place(bg, radial_glow(diameter, color, s), int(cx - diameter / 2), int(cy - diameter / 2))

    tex = Image.new("RGBA", (W, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(tex)
    for y in range(40, height, 64):
        for x in range(32, W, 64):
            d.ellipse((x - 2, y - 2, x + 2, y + 2), fill=(*C["sparkle"], 22))
    for i, off in enumerate((-320, -210, 1480, 1600)):
        d.line((off, 0, off + height * 0.6, height), fill=(*C["line"], 18 if i % 2 else 28), width=3)
    bg.alpha_composite(tex)

    # vignette keeps the eye on the centre and lifts text contrast
    vig = Image.new("L", (W, height), 0)
    ImageDraw.Draw(vig).rectangle((0, 0, W, height), fill=0)
    edge = Image.new("L", (W, height), 255)
    ImageDraw.Draw(edge).ellipse((-W * 0.35, -height * 0.12, W * 1.35, height * 1.12), fill=0)
    edge = edge.filter(ImageFilter.GaussianBlur(140)).point(lambda a: int(a * 0.55))
    dark = Image.new("RGBA", (W, height), (*C["shadow"], 0))
    dark.putalpha(edge)
    bg.alpha_composite(dark)
    return bg.convert("RGB")


def make_header(logo: Image.Image | None) -> Layer:
    title = render_text(config.BRAND_NAME, "title", 46, shadow=False)
    parts = []
    if logo is not None:
        lg = logo.copy()
        lg.thumbnail((76, 76), Image.LANCZOS)
        parts.append(lg)
    parts.append(title)
    gap = 14
    w = sum(p.width for p in parts) + gap * (len(parts) - 1)
    h = max(p.height for p in parts)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    x = 0
    for p in parts:
        img.alpha_composite(p, (x, (h - p.height) // 2))
        x += p.width + gap
    return Layer(img, (W - w) // 2, config.SAFE_TOP, anim="fade", name="header")


def make_url_pill(text: str, height: int = 88) -> Image.Image:
    label = render_text(text, "bold", 40, shadow=False)
    w = label.width + 64
    pill = Image.new("RGBA", (w, height), (*C["panel"], 0))
    fill = Image.new("RGBA", (w, height), (*C["panel"], 150))
    fill.putalpha(rounded_mask((w, height), height // 2).point(lambda a: int(a * 0.6)))
    pill.alpha_composite(fill)
    pill.alpha_composite(rounded_outline((w, height), height // 2, 2, (*C["outline"], 110)))
    pill.alpha_composite(label, ((w - label.width) // 2, (height - label.height) // 2 - 2))
    return pill


def make_footer() -> Layer:
    pill = make_url_pill(config.WEBSITE_LABEL)
    return Layer(pill, (W - pill.width) // 2, config.SAFE_BOTTOM - pill.height,
                 anim="fade", name="footer")


def make_chip(text: str) -> Image.Image:
    """Selling point pill: glass background + check icon on the right (RTL)."""
    label = render_text(text, "bold", 36, shadow=False)
    h = 80
    icon = icon_check(44)
    w = label.width + icon.width + 44
    chip = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    fill = Image.new("RGBA", (w, h), (*C["outline"], 0))
    fill.putalpha(rounded_mask((w, h), h // 2).point(lambda a: int(a * 0.13)))
    chip.alpha_composite(fill)
    chip.alpha_composite(rounded_outline((w, h), h // 2, 2, (*C["outline"], 95)))
    chip.alpha_composite(icon, (w - icon.width - 18, (h - icon.height) // 2))
    chip.alpha_composite(label, (w - icon.width - 22 - label.width + 6, (h - label.height) // 2 - 2))
    return chip


def make_chip_row(chips: list[str], max_width: int = CONTENT_W) -> Image.Image | None:
    if not chips:
        return None
    items = [make_chip(c) for c in chips]
    gap = 18
    rows: list[list[Image.Image]] = [[]]
    for it in items:
        row_w = sum(i.width for i in rows[-1]) + gap * len(rows[-1]) + it.width
        if rows[-1] and row_w > max_width:
            rows.append([])
        rows[-1].append(it)
    row_h = items[0].height
    width = max(sum(i.width for i in r) + gap * (len(r) - 1) for r in rows)
    img = Image.new("RGBA", (width, row_h * len(rows) + gap * (len(rows) - 1)), (0, 0, 0, 0))
    for ri, row in enumerate(rows):
        rw = sum(i.width for i in row) + gap * (len(row) - 1)
        x = (width - rw) // 2 + rw
        for it in row:                      # first chip on the right (RTL)
            x -= it.width
            img.alpha_composite(it, (x, ri * (row_h + gap)))
            x -= gap
    return img


def make_badge(text: str) -> Image.Image:
    """Solid highlight badge pinned to a card corner."""
    h = 76
    if text == "stars":
        stars = [icon_star(40) for _ in range(5)]
        content = Image.new("RGBA", (5 * 40 + 4 * 6, 40), (0, 0, 0, 0))
        for i, st in enumerate(stars):
            content.alpha_composite(st, (i * 46, 0))
    else:
        content = render_text(text, "headline", 36, shadow=False)
    w = content.width + 56
    badge = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    stops = (C["brand"], C["brand_dark"]) if text == "stars" else (C["accent"], C["accent_2"])
    grad = linear_gradient((w, h), *stops, horizontal=True).convert("RGBA")
    grad.putalpha(rounded_mask((w, h), h // 2))
    badge.alpha_composite(grad)
    badge.alpha_composite(rounded_outline((w, h), h // 2, 2, (*C["outline"], 150)))
    badge.alpha_composite(content, ((w - content.width) // 2, (h - content.height) // 2 - (0 if text == "stars" else 2)))
    out, _ = soft_shadow(badge, blur=14, offset=8, opacity=0.55)
    return out


def make_card(img: Image.Image | None, size=(CONTENT_W + 40, 600), focus_x: float = 0.5) -> tuple[Image.Image, int]:
    radius = 44
    if img is None:  # graceful fallback: branded gradient card
        card = linear_gradient(size, C["brand"], C["accent_2"]).convert("RGBA")
    else:
        card = cover_crop(img, size, focus_x=focus_x)
    # gentle bottom shade so the card sits on the background
    shade = Image.new("RGBA", size, (*C["shadow"], 0))
    shade.putalpha(Image.linear_gradient("L").resize(size).point(lambda v: v * 90 // 255))
    card = Image.alpha_composite(card, shade)
    card.putalpha(rounded_mask(size, radius))
    card.alpha_composite(rounded_outline(size, radius, 3, (*C["outline"], 90)))
    return soft_shadow(card, blur=30, offset=22, opacity=0.6, glow_color=C["glow_1"], glow_opacity=0.3)


def make_panel(width: int, height: int) -> Image.Image:
    """Dark glass panel behind titles – keeps text contrast high on any image."""
    radius = 40
    panel = Image.new("RGBA", (width, height), (*C["panel"], 0))
    panel.putalpha(rounded_mask((width, height), radius).point(lambda a: int(a * 0.62)))
    top = linear_gradient((width, height), C["glow_3"], C["panel"]).convert("RGBA")
    top.putalpha(rounded_mask((width, height), radius).point(lambda a: int(a * 0.05)))
    panel.alpha_composite(top)
    panel.alpha_composite(rounded_outline((width, height), radius, 2, (*C["outline"], 46)))
    out, _ = soft_shadow(panel, blur=24, offset=14, opacity=0.4)
    return out


def make_logo_badge(logo: Image.Image | None, size: int) -> tuple[Image.Image, int]:
    """The white logo on a glossy rounded square."""
    box = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    grad = linear_gradient((size, size), C["accent_2"], C["brand"]).convert("RGBA")
    grad.putalpha(rounded_mask((size, size), size // 4))
    box.alpha_composite(grad)
    gloss = Image.new("RGBA", (size, size), (*C["outline"], 0))
    gm = Image.new("L", (size, size), 0)
    ImageDraw.Draw(gm).ellipse((-size * 0.3, -size * 0.75, size * 1.3, size * 0.45), fill=40)
    gloss.putalpha(Image.composite(gm, Image.new("L", (size, size), 0), rounded_mask((size, size), size // 4)))
    box.alpha_composite(gloss)
    box.alpha_composite(rounded_outline((size, size), size // 4, 4, (*C["outline"], 140)))
    if logo is not None:
        lg = logo.copy()
        lg.thumbnail((int(size * 0.66), int(size * 0.66)), Image.LANCZOS)
        box.alpha_composite(lg, ((size - lg.width) // 2, (size - lg.height) // 2))
    return soft_shadow(box, blur=32, offset=22, opacity=0.55, glow_color=C["glow_1"], glow_opacity=0.5)


def make_button(text: str, width: int = 760, height: int = 156) -> tuple[Image.Image, int]:
    """Primary CTA: gradient pill, gloss, bold label and a forward (←) arrow."""
    btn = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    grad = linear_gradient((width, height), C["accent_2"], C["accent"], horizontal=True).convert("RGBA")
    grad.putalpha(rounded_mask((width, height), height // 2))
    btn.alpha_composite(grad)
    hl = Image.new("RGBA", (width, height), (*C["outline"], 0))
    hl_mask = Image.new("L", (width, height), 0)
    ImageDraw.Draw(hl_mask).rounded_rectangle((10, 8, width - 11, height // 2), radius=height // 3, fill=46)
    hl.putalpha(hl_mask)
    btn.alpha_composite(hl)
    btn.alpha_composite(rounded_outline((width, height), height // 2, 3, (*C["outline"], 170)))

    label = render_text(text, "headline", 62, shadow=True, max_width=width - 200)
    arrow_d = 92
    circle = Image.new("RGBA", (arrow_d, arrow_d), (0, 0, 0, 0))
    ImageDraw.Draw(circle).ellipse((0, 0, arrow_d - 1, arrow_d - 1), fill=(*C["outline"], 60))
    circle = circle.resize((arrow_d, arrow_d), Image.LANCZOS)
    circle.alpha_composite(icon_arrow_left(56), ((arrow_d - 56) // 2, (arrow_d - 56) // 2))

    group_w = label.width + 16 + arrow_d
    x0 = (width - group_w) // 2
    # RTL: label on the right, arrow (forward) on the left
    btn.alpha_composite(circle, (x0, (height - arrow_d) // 2))
    btn.alpha_composite(label, (x0 + arrow_d + 16, (height - label.height) // 2 - 4))
    return soft_shadow(btn, blur=30, offset=18, opacity=0.5, glow_color=C["glow_1"], glow_opacity=0.6)


# --------------------------------------------------------------------------
# Scene layouts (all sizes are measured, positions are stacked top→bottom)
# --------------------------------------------------------------------------
def _cx(img: Image.Image) -> int:
    return (W - img.width) // 2


def _center_block(layers: list[Layer], block_top: int, block_bottom: int,
                  area_top: int, area_bottom: int) -> None:
    """Shift layers so the block [block_top, block_bottom] is centred in the area."""
    dy = (area_top + area_bottom) // 2 - (block_top + block_bottom) // 2
    for layer in layers:
        layer.y += dy


def _hero(sd: SceneDesign, scene: dict, picture) -> None:
    L = sd.layers.append
    badge, pad = make_logo_badge(picture, 380)
    y = 330
    L(Layer(badge, _cx(badge), y - pad, order=0, anim="pop", name="logo", solid=False))
    y += 380 + 70
    title = render_text(scene.get("title", ""), "headline", 136, max_lines=1)
    L(Layer(title, _cx(title), y, order=1, name="title"))
    y += title.height - 6
    sub = render_text(scene.get("subtitle", ""), "body", 50, color=C["text_muted"], max_width=880)
    L(Layer(sub, _cx(sub), y, order=2, name="subtitle"))
    y += sub.height + 50
    chips = make_chip_row(scene.get("chips", []))
    if chips is not None:
        L(Layer(chips, _cx(chips), y, order=3, anim="pop", name="chips"))
        y += chips.height
    pill = make_url_pill(config.WEBSITE_LABEL)
    _center_block(sd.layers, 330, y, config.SAFE_TOP, config.SAFE_BOTTOM - pill.height - 40)
    L(Layer(pill, _cx(pill), config.SAFE_BOTTOM - pill.height, order=4, anim="fade", name="url"))


def _feature(sd: SceneDesign, scene: dict, picture) -> None:
    L = sd.layers.append
    card, pad = make_card(picture, focus_x=scene.get("focus_x", 0.5))
    card_y = 290
    card_h = card.height - 2 * pad
    L(Layer(card, _cx(card), card_y - pad, order=0, anim="zoom", name="card", solid=False, ken_burns=True))

    if scene.get("badge"):
        b = make_badge(scene["badge"])
        bpad = 42  # soft_shadow padding for blur=14
        bx = W - config.SAFE_SIDE - (b.width - 2 * bpad) + 10 - bpad
        L(Layer(b, bx, card_y - 38 - bpad, order=1, anim="pop", name="badge", solid=False))

    # text block: measure first, then build the panel to fit
    title = render_text(scene.get("title", ""), "headline", 90, max_width=CONTENT_W - 40, max_lines=1)
    sub = render_text(scene.get("subtitle", ""), "body", 48, color=C["text_muted"], max_width=CONTENT_W - 40)
    chips = make_chip_row(scene.get("chips", []), max_width=CONTENT_W - 40)
    inner = title.height - 10 + sub.height + (chips.height + 28 if chips is not None else 0)
    panel_w, panel_h = CONTENT_W + 40, inner + 56
    panel_y = card_y + card_h + 56
    panel = make_panel(panel_w, panel_h)
    ppad = 72  # soft_shadow padding for blur=24
    L(Layer(panel, _cx(panel), panel_y - ppad, order=1, anim="rise", name="panel", solid=False))

    y = panel_y + 28
    L(Layer(title, _cx(title), y, order=2, name="title"))
    y += title.height - 10
    L(Layer(sub, _cx(sub), y, order=3, name="subtitle"))
    y += sub.height + 28
    if chips is not None:
        L(Layer(chips, _cx(chips), y, order=4, anim="pop", name="chips"))

    # centre card + panel between the header and the footer pill
    header_bottom = config.SAFE_TOP + 90
    footer_top = config.SAFE_BOTTOM - 88
    _center_block(sd.layers, card_y - 38, panel_y + panel_h, header_bottom + 30, footer_top - 30)


def _cta(sd: SceneDesign, scene: dict, picture) -> None:
    L = sd.layers.append
    badge, pad = make_logo_badge(picture, 250)
    y = config.SAFE_TOP + 110
    L(Layer(badge, _cx(badge), y - pad, order=0, anim="pop", name="logo", solid=False))
    y += 250 + 60
    title = render_text(scene.get("title", ""), "headline", 96, max_width=CONTENT_W)
    L(Layer(title, _cx(title), y, order=1, name="title"))
    y += title.height
    sub = render_text(scene.get("subtitle", ""), "body", 50, color=C["text_muted"])
    L(Layer(sub, _cx(sub), y, order=2, name="subtitle"))
    y += sub.height + 70
    btn, bpad = make_button(scene.get("button", "اطلب الآن"))
    L(Layer(btn, _cx(btn), y - bpad, order=3, anim="pulse", name="button"))
    y += btn.height - 2 * bpad + 56
    pill = make_url_pill(scene.get("url", config.WEBSITE_LABEL))
    L(Layer(pill, _cx(pill), y, order=4, anim="fade", name="url"))
    _center_block(sd.layers, config.SAFE_TOP + 110, y + pill.height, config.SAFE_TOP, config.SAFE_BOTTOM)


LAYOUTS = {"hero": _hero, "feature": _feature, "cta": _cta}


def design_scene(index: int, scene: dict, images: list[ScrapedImage]) -> SceneDesign:
    kind = scene["kind"]
    if kind not in LAYOUTS:
        raise ValueError(f"Unknown scene kind: {kind!r} (use one of {sorted(LAYOUTS)})")
    sel = scene.get("image") or {}
    picture = load_image(pick_image(images, sel.get("kind", "banner"), sel.get("index", 0))) if sel else None
    sd = SceneDesign(index, kind, float(scene["start"]), float(scene["end"]))
    LAYOUTS[kind](sd, scene, picture)
    return sd


# --------------------------------------------------------------------------
# Layout checks
# --------------------------------------------------------------------------
def _intersects(a, b, gap: int = 6) -> bool:
    return not (a[2] + gap <= b[0] or b[2] + gap <= a[0] or a[3] + gap <= b[1] or b[3] + gap <= a[1])


def check_layout(sd: SceneDesign, chrome: list[Layer]) -> list[str]:
    """Return human-readable problems: overlapping text/buttons, unsafe areas."""
    problems = []
    solid = [l for l in sd.layers if l.solid]
    if sd.kind == "feature":
        solid += chrome
    for i, a in enumerate(solid):
        for b in solid[i + 1:]:
            if _intersects(a.box, b.box):
                problems.append(f"scene {sd.index + 1}: '{a.name}' overlaps '{b.name}'")
    for l in solid:
        x0, y0, x1, y1 = l.box
        if y0 < config.SAFE_TOP - 4 or y1 > config.SAFE_BOTTOM + 4 or x0 < 40 or x1 > W - 40:
            problems.append(f"scene {sd.index + 1}: '{l.name}' leaves the safe area {l.box}")
    return problems


def design_all(images: list[ScrapedImage]) -> tuple[Image.Image, list[Layer], list[SceneDesign]]:
    """Background, persistent chrome (header + footer on feature scenes), scenes."""
    background = make_background()
    chrome = [make_header(load_image(pick_image(images, "logo", 0))), make_footer()]
    scenes = [design_scene(i, s, images) for i, s in enumerate(config.SCENES)]
    return background, chrome, scenes


# --------------------------------------------------------------------------
# Previews
# --------------------------------------------------------------------------
def _place(frame: Image.Image, img: Image.Image, x: int, y: int) -> None:
    """alpha_composite that also accepts negative / off-canvas positions."""
    sx, sy = max(0, -x), max(0, -y)
    dx, dy = max(0, x), max(0, y)
    w = min(img.width - sx, frame.width - dx)
    h = min(img.height - sy, frame.height - dy)
    if w > 0 and h > 0:
        frame.alpha_composite(img, (dx, dy), (sx, sy, sx + w, sy + h))


place = _place  # public alias


def save_previews(background: Image.Image, chrome: list[Layer], scenes: list[SceneDesign]) -> list[Path]:
    """Write one still per scene (final state) to output/previews for review."""
    config.PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    paths = []
    for sd in scenes:
        frame = background.crop((0, 0, W, H)).convert("RGBA")
        if sd.kind == "feature":
            for layer in chrome:
                _place(frame, layer.image, layer.x, layer.y)
        for layer in sd.layers:
            _place(frame, layer.image, layer.x, layer.y)
        path = config.PREVIEW_DIR / f"scene_{sd.index + 1:02d}_{sd.kind}.png"
        frame.convert("RGB").save(path)
        paths.append(path)
    return paths
