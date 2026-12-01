"""Graphic design layer: turns the scene config into transparent PNG layers.

Only vector-style drawing (gradients, rounded cards, pills, text) plus the
real images scraped from the website are used – nothing AI generated.

Arabic text is shaped with ``arabic-reshaper`` (connected letter forms) and
re-ordered with ``python-bidi`` (right-to-left display). Pillow's basic
layout engine is forced so that Raqm (if installed) does not shape the
text a second time and scramble it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import arabic_reshaper
from bidi.algorithm import get_display
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

import config
from src.scraper import ScrapedImage, pick_image

W, H = config.WIDTH, config.HEIGHT
C = config.COLORS


# --------------------------------------------------------------------------
# Data passed to the video builder
# --------------------------------------------------------------------------
@dataclass
class Layer:
    image: Image.Image          # RGBA
    x: int                      # top-left position on the 1080x1920 canvas
    y: int
    delay: float = 0.0          # seconds after scene start before it appears
    anim: str = "rise"          # rise | zoom | pop | pulse | none
    name: str = ""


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
def get_font(role: str, size: int) -> ImageFont.FreeTypeFont:
    candidates = [config.FONTS.get(role), *config.FALLBACK_FONTS]
    for path in candidates:
        if path and Path(path).exists():
            return ImageFont.truetype(str(path), size, layout_engine=ImageFont.Layout.BASIC)
    raise FileNotFoundError(
        "No usable font found. Put a TTF with Arabic support in assets/fonts/ "
        "and update FONTS in config.py."
    )


_reshaper = arabic_reshaper.ArabicReshaper(configuration={"delete_harakat": False, "support_ligatures": True})


def shape(text: str) -> str:
    """Connect Arabic letters and order the line for right-to-left display."""
    return get_display(_reshaper.reshape(text))


def wrap_text(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    """Greedy word-wrap in logical order (before bidi), returns logical lines."""
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        trial = f"{current} {word}".strip()
        if not current or font.getlength(shape(trial)) <= max_width:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def render_text(
    text: str,
    role: str,
    size: int,
    color=C["text"],
    max_width: int = W - 140,
    line_gap: float = 0.0,
    shadow: bool = True,
) -> Image.Image:
    """Render (possibly multi-line) centered Arabic/Latin text to an RGBA image."""
    font = get_font(role, size)
    # shrink the font if a single word is wider than the box
    while size > 24 and max(font.getlength(shape(w)) for w in text.split()) > max_width:
        size -= 4
        font = get_font(role, size)

    lines = [shape(line) for line in wrap_text(text, font, max_width)]
    ascent, descent = font.getmetrics()
    line_h = ascent + descent
    step = int(line_h * (1 + line_gap))
    width = int(max(font.getlength(l) for l in lines)) + 40
    height = step * (len(lines) - 1) + line_h + 40

    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        lw = font.getlength(line)
        draw.text(((width - lw) / 2, 20 + i * step), line, font=font, fill=(*color, 255))

    if shadow:
        alpha = img.getchannel("A").filter(ImageFilter.GaussianBlur(10))
        sh = Image.new("RGBA", img.size, (10, 0, 30, 0))
        sh.putalpha(alpha.point(lambda a: int(a * 0.55)))
        sh = ImageChops.offset(sh, 0, 6)
        img = Image.alpha_composite(sh, img)
    return img


# --------------------------------------------------------------------------
# Drawing primitives
# --------------------------------------------------------------------------
def linear_gradient(size, top, bottom, horizontal: bool = False) -> Image.Image:
    w, h = size
    steps = w if horizontal else h
    strip = Image.new("RGB", (steps, 1) if horizontal else (1, steps))
    for i in range(steps):
        t = i / max(steps - 1, 1)
        col = tuple(int(top[c] + (bottom[c] - top[c]) * t) for c in range(3))
        strip.putpixel((i, 0) if horizontal else (0, i), col)
    return strip.resize((w, h), Image.BILINEAR)


def radial_glow(diameter: int, color, strength: float = 0.6) -> Image.Image:
    glow = Image.new("RGBA", (diameter, diameter), (*color, 0))
    mask = Image.new("L", (diameter, diameter), 0)
    pad = diameter // 4
    ImageDraw.Draw(mask).ellipse((pad, pad, diameter - pad, diameter - pad), fill=int(255 * strength))
    glow.putalpha(mask.filter(ImageFilter.GaussianBlur(diameter // 8)))
    return glow


def rounded_mask(size, radius: int) -> Image.Image:
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=255)
    return mask


def with_shadow(img: Image.Image, blur: int = 30, offset: int = 18, opacity: float = 0.55,
                glow_color=None) -> tuple[Image.Image, int]:
    """Add a soft drop shadow (and optional colored glow). Returns image, padding."""
    pad = blur * 3
    canvas = Image.new("RGBA", (img.width + pad * 2, img.height + pad * 2), (0, 0, 0, 0))
    alpha = img.getchannel("A")
    if glow_color:
        g = Image.new("RGBA", img.size, (*glow_color, 0))
        g.putalpha(alpha.point(lambda a: int(a * 0.55)))
        layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        layer.paste(g, (pad, pad))
        canvas = Image.alpha_composite(canvas, layer.filter(ImageFilter.GaussianBlur(blur * 1.6)))
    sh = Image.new("RGBA", img.size, (5, 0, 20, 0))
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
    rw, rh = int(img.width * scale + 0.5), int(img.height * scale + 0.5)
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
# Components
# --------------------------------------------------------------------------
def make_background() -> Image.Image:
    bg = linear_gradient((W, H), C["bg_top"], C["bg_bottom"]).convert("RGBA")
    for diameter, color, (cx, cy), s in (
        (1500, C["glow_1"], (W * 0.95, H * 0.12), 0.55),
        (1600, C["glow_2"], (W * 0.05, H * 0.78), 0.55),
        (900, C["glow_1"], (W * 0.5, H * 1.02), 0.35),
    ):
        g = radial_glow(diameter, color, s)
        bg.alpha_composite(g, (int(cx - diameter / 2), int(cy - diameter / 2)))

    # subtle dot grid for texture
    dots = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(dots)
    for y in range(40, H, 60):
        for x in range(30, W, 60):
            d.ellipse((x - 2, y - 2, x + 2, y + 2), fill=(255, 255, 255, 18))
    bg.alpha_composite(dots)

    # thin diagonal accent lines
    lines = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lines)
    for i, off in enumerate((-300, -200, 1500, 1620)):
        d.line((off, 0, off + H * 0.6, H), fill=(255, 255, 255, 14 if i % 2 else 22), width=3)
    bg.alpha_composite(lines)
    return bg.convert("RGB")


def make_header(logo: Image.Image | None) -> Layer:
    title = render_text(config.BRAND_NAME, "bold", 50, shadow=False)
    size = 84
    parts = []
    if logo is not None:
        lg = logo.copy()
        lg.thumbnail((size, size), Image.LANCZOS)
        parts.append(lg)
    parts.append(title)
    gap = 18
    w = sum(p.width for p in parts) + gap * (len(parts) - 1)
    h = max(p.height for p in parts)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    x = 0
    for p in parts:
        img.alpha_composite(p, (x, (h - p.height) // 2))
        x += p.width + gap
    return Layer(img, (W - w) // 2, 90, anim="none", name="header")


def make_footer() -> Layer:
    pill = make_url_pill(config.WEBSITE_LABEL)
    return Layer(pill, (W - pill.width) // 2, 1745, anim="none", name="footer")


def make_url_pill(text: str, height: int = 92) -> Image.Image:
    label = render_text(text, "bold", 42, shadow=False)
    w = label.width + 70
    pill = Image.new("RGBA", (w, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(pill)
    d.rounded_rectangle((0, 0, w - 1, height - 1), radius=height // 2,
                        fill=(255, 255, 255, 26), outline=(255, 255, 255, 90), width=2)
    pill.alpha_composite(label, ((w - label.width) // 2, (height - label.height) // 2))
    return pill


def make_chip(text: str) -> Image.Image:
    label = render_text(text, "bold", 38, color=C["text"], shadow=False)
    h = 84
    w = label.width + 56
    chip = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    grad = linear_gradient((w, h), C["accent_2"], C["accent"], horizontal=True).convert("RGBA")
    grad.putalpha(rounded_mask((w, h), h // 2).point(lambda a: int(a * 0.85)))
    chip.alpha_composite(grad)
    ImageDraw.Draw(chip).rounded_rectangle((0, 0, w - 1, h - 1), radius=h // 2,
                                           outline=(255, 255, 255, 110), width=2)
    chip.alpha_composite(label, ((w - label.width) // 2, (h - label.height) // 2))
    return chip


def make_chip_row(chips: list[str], max_width: int = W - 120) -> Image.Image | None:
    if not chips:
        return None
    items = [make_chip(c) for c in chips]
    gap = 22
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
        x = (width - rw) // 2
        for it in reversed(row):  # right-to-left reading order
            img.alpha_composite(it, (x, ri * (row_h + gap)))
            x += it.width + gap
    return img


def make_card(img: Image.Image | None, size=(960, 640), focus_x: float = 0.5) -> tuple[Image.Image, int]:
    radius = 48
    if img is None:  # graceful fallback: branded gradient card
        card = linear_gradient(size, C["accent_2"], C["accent"]).convert("RGBA")
    else:
        card = cover_crop(img, size, focus_x=focus_x)
    card.putalpha(rounded_mask(size, radius))
    border = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(border).rounded_rectangle((1, 1, size[0] - 2, size[1] - 2), radius=radius,
                                             outline=(255, 255, 255, 80), width=3)
    card.alpha_composite(border)
    return with_shadow(card, blur=28, offset=20, glow_color=C["glow_1"])


def make_logo_badge(logo: Image.Image | None, size: int) -> tuple[Image.Image, int]:
    """The white logo on a glassy rounded square."""
    box = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    grad = linear_gradient((size, size), C["accent"], C["accent_2"]).convert("RGBA")
    grad.putalpha(rounded_mask((size, size), size // 4))
    box.alpha_composite(grad)
    ImageDraw.Draw(box).rounded_rectangle((2, 2, size - 3, size - 3), radius=size // 4,
                                          outline=(255, 255, 255, 120), width=4)
    if logo is not None:
        lg = logo.copy()
        lg.thumbnail((int(size * 0.68), int(size * 0.68)), Image.LANCZOS)
        box.alpha_composite(lg, ((size - lg.width) // 2, (size - lg.height) // 2))
    return with_shadow(box, blur=34, offset=22, glow_color=C["glow_1"])


def make_button(text: str, width: int = 720, height: int = 150) -> Image.Image:
    btn = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    grad = linear_gradient((width, height), C["accent"], C["accent_2"], horizontal=True).convert("RGBA")
    grad.putalpha(rounded_mask((width, height), height // 2))
    btn.alpha_composite(grad)
    # glossy highlight on the upper half
    hl = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    ImageDraw.Draw(hl).rounded_rectangle((8, 6, width - 9, height // 2), radius=height // 3,
                                         fill=(255, 255, 255, 38))
    btn.alpha_composite(hl)
    label = render_text(text, "headline", 64, shadow=True)
    btn.alpha_composite(label, ((width - label.width) // 2, (height - label.height) // 2 - 4))
    out, _ = with_shadow(btn, blur=30, offset=16, glow_color=C["glow_1"])
    return out


# --------------------------------------------------------------------------
# Scene layouts
# --------------------------------------------------------------------------
def _centered(img: Image.Image, y: int, pad: int = 0) -> tuple[int, int]:
    return (W - img.width) // 2, y - pad


def design_scene(index: int, scene: dict, images: list[ScrapedImage]) -> SceneDesign:
    kind = scene["kind"]
    sel = scene.get("image") or {}
    picture = load_image(pick_image(images, sel.get("kind", "banner"), sel.get("index", 0))) if sel else None
    sd = SceneDesign(index, kind, scene["start"], scene["end"])
    L = sd.layers.append

    if kind == "hero":
        badge, pad = make_logo_badge(picture, 440)
        L(Layer(badge, *_centered(badge, 400, pad), delay=0.0, anim="zoom", name="logo"))
        title = render_text(scene.get("title", ""), "headline", 150)
        L(Layer(title, *_centered(title, 960), delay=0.35, name="title"))
        sub = render_text(scene.get("subtitle", ""), "body", 58, color=C["text_muted"], max_width=980)
        L(Layer(sub, *_centered(sub, 960 + title.height + 10), delay=0.6, name="subtitle"))
        pill = make_url_pill(config.WEBSITE_LABEL)
        L(Layer(pill, *_centered(pill, 1680), delay=0.9, name="url"))

    elif kind == "feature":
        card, pad = make_card(picture, focus_x=scene.get("focus_x", 0.5))
        L(Layer(card, *_centered(card, 400, pad), delay=0.0, anim="zoom", name="card"))
        title = render_text(scene.get("title", ""), "headline", 92, max_width=1000)
        y = 1110
        L(Layer(title, *_centered(title, y), delay=0.25, name="title"))
        y += title.height
        sub = render_text(scene.get("subtitle", ""), "body", 54, color=C["text_muted"], max_width=900)
        L(Layer(sub, *_centered(sub, y), delay=0.45, name="subtitle"))
        y += sub.height + 40
        chips = make_chip_row(scene.get("chips", []))
        if chips is not None:
            L(Layer(chips, *_centered(chips, y), delay=0.65, anim="pop", name="chips"))

    elif kind == "cta":
        badge, pad = make_logo_badge(picture, 300)
        L(Layer(badge, *_centered(badge, 330, pad), delay=0.0, anim="zoom", name="logo"))
        y = 740
        title = render_text(scene.get("title", ""), "headline", 104, max_width=920)
        L(Layer(title, *_centered(title, y), delay=0.25, name="title"))
        y += title.height
        sub = render_text(scene.get("subtitle", ""), "body", 56, color=C["text_muted"])
        L(Layer(sub, *_centered(sub, y), delay=0.45, name="subtitle"))
        y = max(y + sub.height + 80, 1240)
        btn = make_button(scene.get("button", "اطلب الآن"))
        pad = 90  # with_shadow padding for blur=30
        L(Layer(btn, *_centered(btn, y, pad), delay=0.7, anim="pulse", name="button"))
        pill = make_url_pill(scene.get("url", config.WEBSITE_LABEL))
        L(Layer(pill, *_centered(pill, y + 150 + 90), delay=0.95, name="url"))
    else:
        raise ValueError(f"Unknown scene kind: {kind!r}")
    return sd


def design_all(images: list[ScrapedImage]) -> tuple[Image.Image, list[Layer], list[SceneDesign]]:
    """Background, persistent chrome (header + footer shown on feature scenes), scenes."""
    background = make_background()
    chrome = [make_header(load_image(pick_image(images, "logo", 0))), make_footer()]
    scenes = [design_scene(i, s, images) for i, s in enumerate(config.SCENES)]
    return background, chrome, scenes


def place(frame: Image.Image, img: Image.Image, x: int, y: int) -> None:
    """alpha_composite that also accepts negative / off-canvas positions."""
    layer = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    layer.paste(img, (x, y))
    frame.alpha_composite(layer)


def save_previews(background: Image.Image, chrome: list[Layer], scenes: list[SceneDesign]) -> list[Path]:
    """Write one still per scene (final state) to output/previews for review."""
    config.PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    paths = []
    for sd in scenes:
        frame = background.convert("RGBA")
        if sd.kind == "feature":
            for layer in chrome:
                place(frame, layer.image, layer.x, layer.y)
        for layer in sd.layers:
            place(frame, layer.image, layer.x, layer.y)
        path = config.PREVIEW_DIR / f"scene_{sd.index + 1:02d}_{sd.kind}.png"
        frame.convert("RGB").save(path)
        paths.append(path)
    return paths
