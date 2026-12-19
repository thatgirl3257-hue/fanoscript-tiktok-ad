"""'Live design' TikTok ad – bright, light take on the Fano Store brand.

Concept: the ad is designed live on a white canvas. A collaborator cursor
named "Fano Store" drags the selection box (soft lilac fill, pink side rules
and handle dots – the reference style the user supplied) over the key phrase
of every scene, and finally clicks the «اطلب الآن» button.

* bright & light: white → light-lilac canvas, deep-purple ink, gem-pink
  accents, soft-violet flat shapes drifting slowly (all from PALETTE);
* IBM Plex Sans Arabic (same as the banners), arabic-reshaper + python-bidi;
* real store images and the store's own customer reviews (no names);
* same content.mp3 and scene timings; every frame drawn with Pillow.

    python main.py --concept light      # -> output/tiktok_ad_light.mp4
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field, replace

import numpy as np
from PIL import Image, ImageDraw

import config
from src.banners import logo_tile, text_img
from src.designer import (
    _place, cover_crop, icon_arrow_left, icon_check, icon_star, linear_gradient, load_image,
    pick_image, rounded_mask, rounded_outline, soft_shadow,
)
from src.scraper import ScrapedImage
from src.video_builder import (
    _alpha_lut, audio_duration, clamp, ease_in_cubic, ease_in_out_sine, ease_out_back,
    ease_out_cubic, write_video,
)

log = logging.getLogger(__name__)
W, H = config.WIDTH, config.HEIGHT
L = config.LIGHT_COLORS
ENTER = 0.5
EXIT = 0.3
SWIPE = 0.5
SAFE_TOP, SAFE_BOTTOM = config.SAFE_TOP, config.SAFE_BOTTOM


# --------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------
@dataclass
class Item:
    image: Image.Image
    x: int
    y: int
    t_in: float = 0.0                 # seconds after scene start
    anim: str = "rise"                # rise | pop | slide | fade | wipe | pulse
    name: str = ""
    solid: bool = True                # part of the overlap check
    wipe: tuple[float, float] | None = None   # reveal window for the selection box
    bob: bool = False                 # gentle float while on screen

    @property
    def box(self):
        a = self.image.getchannel("A").point(lambda v: 255 if v > 140 else 0)
        bb = a.getbbox() or (0, 0, 0, 0)
        return (self.x + bb[0], self.y + bb[1], self.x + bb[2], self.y + bb[3])


@dataclass
class Scene:
    index: int
    kind: str
    start: float
    end: float
    items: list[Item] = field(default_factory=list)
    cursor: list[tuple[float, float, float, bool]] = field(default_factory=list)  # (t, x, y, click)

    @property
    def duration(self) -> float:
        return self.end - self.start


# --------------------------------------------------------------------------
# Components
# --------------------------------------------------------------------------
def ink_text(text: str, role: str, size: int, color=L["ink"], max_width: int | None = None,
             align: str = "center") -> Image.Image:
    """Flat text (no shadow) cropped tight to its glyphs horizontally."""
    im = text_img(text, role, size, color=color, max_width=max_width, align=align, shadow=False)
    bb = im.getchannel("A").getbbox()
    return im.crop((max(0, bb[0] - 4), 0, min(im.width, bb[2] + 4), im.height)) if bb else im


def selection_frame(bw: int, bh: int, size: int) -> tuple[Image.Image, int, int]:
    """Selection box of the reference: lilac fill, pink side rules, two handle dots.

    Returns (image, x_offset, y_offset) of the box's top-left inside the image.
    """
    rule = max(3, size // 40)
    dot = max(8, size // 11)
    ext = int(size * 0.1)
    w_, h_ = bw + 2 * dot, bh + 2 * (ext + dot)
    out = Image.new("RGBA", (w_, h_), (0, 0, 0, 0))
    x0, y0 = dot, ext + dot
    fill = Image.new("RGBA", (bw, bh), (*L["lilac"], 150))
    out.alpha_composite(fill, (x0, y0))
    d = ImageDraw.Draw(out)
    d.rectangle((x0 - rule // 2, y0 - ext, x0 + rule - rule // 2, y0 + bh), fill=(*L["accent"], 255))
    d.rectangle((x0 + bw - rule // 2, y0, x0 + bw + rule - rule // 2, y0 + bh + ext), fill=(*L["accent"], 255))
    s = 4
    big = Image.new("RGBA", (w_ * s, h_ * s), (0, 0, 0, 0))
    bd = ImageDraw.Draw(big)
    for cx, cy in ((x0, y0 - ext), (x0 + bw, y0 + bh + ext)):
        bd.ellipse(((cx - dot) * s, (cy - dot) * s, (cx + dot) * s, (cy + dot) * s), fill=(*L["accent"], 255))
    out.alpha_composite(big.resize((w_, h_), Image.LANCZOS))
    return out, x0, y0


def chip(text: str) -> Image.Image:
    lab = ink_text(text, "bold", 36)
    ic = icon_check(42, bg=L["accent"], fg=L["on_accent"])
    h = 78
    w = lab.width + ic.width + 56
    c = Image.new("RGBA", (w, h), (*L["card"], 0))
    c.putalpha(rounded_mask((w, h), h // 2))
    c.alpha_composite(rounded_outline((w, h), h // 2, 2, (*L["violet"], 200)))
    c.alpha_composite(ic, (w - ic.width - 16, (h - ic.height) // 2))
    c.alpha_composite(lab, (w - ic.width - 26 - lab.width, (h - lab.height) // 2 - 2))
    out, _ = soft_shadow(c, blur=12, offset=6, opacity=0.18)
    return out


def chip_row(chips: list[str]) -> Image.Image | None:
    if not chips:
        return None
    items = [chip(c) for c in chips]
    gap = -20          # chips carry shadow padding; overlap the padding
    w = sum(i.width for i in items) + gap * (len(items) - 1)
    h = max(i.height for i in items)
    row = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    x = w
    for it in items:   # first chip on the right (RTL)
        x -= it.width
        row.alpha_composite(it, (x, 0))
        x -= gap
    return row


def photo_card(img: Image.Image | None, focus_x: float, tilt: float, badge: str | None) -> Image.Image:
    """Store image in a white frame, tilted like a print pinned on the canvas."""
    iw, ih, border, r = 820, 420, 18, 40
    w, h = iw + 2 * border, ih + 2 * border
    card = Image.new("RGBA", (w, h), (*L["card"], 0))
    card.putalpha(rounded_mask((w, h), r))
    if img is None:
        pic = linear_gradient((iw, ih), L["violet"], L["brand"]).convert("RGBA")
    else:
        pic = cover_crop(img, (iw, ih), focus_x=focus_x)
    pic.putalpha(rounded_mask((iw, ih), r - border))
    card.alpha_composite(pic, (border, border))
    if badge:
        lab = ink_text(badge, "headline", 34, color=L["on_accent"])
        bw, bh = lab.width + 48, 70
        b = linear_gradient((bw, bh), L["accent"], L["accent_2"], horizontal=True).convert("RGBA")
        b.putalpha(rounded_mask((bw, bh), bh // 2))
        b.alpha_composite(lab, ((bw - lab.width) // 2, (bh - lab.height) // 2 - 2))
        b = b.rotate(6, expand=True, resample=Image.BICUBIC)
        canvas = Image.new("RGBA", (w + 40, h + 50), (0, 0, 0, 0))
        canvas.alpha_composite(card, (0, 50))
        canvas.alpha_composite(b, (w + 40 - b.width, 0))
        card = canvas
    out, _ = soft_shadow(card, blur=26, offset=20, opacity=0.25)
    return out.rotate(tilt, expand=True, resample=Image.BICUBIC)


def review_bubble(text: str) -> Image.Image:
    body = ink_text(text, "body", 44, max_width=740, align="right")
    stars = Image.new("RGBA", (5 * 30 + 4 * 6, 30), (0, 0, 0, 0))
    for i in range(5):
        stars.alpha_composite(icon_star(30, L["star"]), (i * 36, 0))
    pad = 34
    w = max(body.width, stars.width) + 2 * pad
    h = stars.height + body.height + pad + 10
    tail = 26
    b = Image.new("RGBA", (w + tail, h), (0, 0, 0, 0))
    shape = Image.new("L", ((w + tail) * 3, h * 3), 0)
    sd = ImageDraw.Draw(shape)
    sd.rounded_rectangle((0, 0, w * 3, h * 3), radius=38 * 3, fill=255)
    sd.polygon([(w * 3 - 60, h * 3 - 3), ((w + tail) * 3, h * 3), (w * 3 - 10, h * 3 - 120)], fill=255)
    mask = shape.resize((w + tail, h), Image.LANCZOS)
    fill = Image.new("RGBA", (w + tail, h), (*L["card"], 0))
    fill.putalpha(mask)
    b.alpha_composite(fill)
    b.alpha_composite(stars, (w - pad - stars.width, pad - 6))
    b.alpha_composite(body, (w - pad - body.width + 4, pad + stars.height - 4))
    out, _ = soft_shadow(b, blur=18, offset=10, opacity=0.2)
    return out


def cta_button(text: str) -> Image.Image:
    w, h = 760, 150
    btn = linear_gradient((w, h), L["accent_2"], L["accent"], horizontal=True).convert("RGBA")
    btn.putalpha(rounded_mask((w, h), h // 2))
    lab = ink_text(text, "headline", 62, color=L["on_accent"])
    circle = Image.new("RGBA", (88, 88), (*L["on_accent"], 0))
    cm = Image.new("L", (264, 264), 0)
    ImageDraw.Draw(cm).ellipse((0, 0, 263, 263), fill=70)
    circle.putalpha(cm.resize((88, 88), Image.LANCZOS))
    circle.alpha_composite(icon_arrow_left(54, L["on_accent"]), (17, 17))
    gw = lab.width + 20 + 88
    x0 = (w - gw) // 2
    btn.alpha_composite(circle, (x0, (h - 88) // 2))
    btn.alpha_composite(lab, (x0 + 108, (h - lab.height) // 2 - 4))
    out, _ = soft_shadow(btn, blur=24, offset=16, opacity=0.3)
    return out


def url_pill(text: str = config.WEBSITE_LABEL) -> Image.Image:
    lab = ink_text(text, "bold", 38, color=L["ink"])
    w, h = lab.width + 64, 84
    p = Image.new("RGBA", (w, h), (*L["card"], 0))
    p.putalpha(rounded_mask((w, h), h // 2))
    p.alpha_composite(rounded_outline((w, h), h // 2, 2, (*L["violet"], 200)))
    p.alpha_composite(lab, ((w - lab.width) // 2, (h - lab.height) // 2 - 2))
    return p


def header(logo) -> Image.Image:
    tile = logo_tile(logo, 70)
    word = ink_text(config.BRAND_NAME, "headline", 40, color=L["ink"])
    w = tile.width + 16 + word.width
    h = max(tile.height, word.height)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out.alpha_composite(tile, (0, (h - tile.height) // 2))
    out.alpha_composite(word, (tile.width + 16, (h - word.height) // 2))
    return out


def cursor_image() -> tuple[Image.Image, int, int]:
    """Collaborator cursor: arrow pointer + pink name tag. Returns (img, tip_x, tip_y)."""
    s = 4
    pts = [(0, 0), (0, 46), (12, 35), (20, 54), (29, 50), (21, 32), (37, 32)]
    w_, h_ = 300, 120
    big = Image.new("RGBA", (w_ * s, h_ * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    off, k = 8, 1.3
    poly = [((x + off) * s * k, (y + off) * s * k) for x, y in pts]
    d.polygon(poly, fill=(*L["ink"], 255))                       # dark outline
    cx = sum(p[0] for p in poly) / len(poly)
    cy = sum(p[1] for p in poly) / len(poly)
    d.polygon([(cx + (x - cx) * 0.78, cy + (y - cy) * 0.82) for x, y in poly], fill=(*L["card"], 255))
    img = big.resize((w_, h_), Image.LANCZOS)
    lab = ink_text(config.BRAND_NAME, "bold", 24, color=L["on_accent"])
    tw, th = lab.width + 28, 44
    tag = Image.new("RGBA", (tw, th), (*L["accent"], 0))
    tag.putalpha(rounded_mask((tw, th), 14))
    tag.alpha_composite(lab, ((tw - lab.width) // 2, (th - lab.height) // 2 - 1))
    img.alpha_composite(tag, (int(42 * 1.3) + 4, int(54 * 1.0) + 6))
    shadow, pad = soft_shadow(img, blur=6, offset=4, opacity=0.25)
    return shadow, int(off * 1.3) + pad, int(off * 1.3) + pad


# --------------------------------------------------------------------------
# Layouts
# --------------------------------------------------------------------------
def _cx(im: Image.Image) -> int:
    return (W - im.width) // 2


def _selected_title(sc: Scene, text: str, size: int, y: int, t_in: float, wipe: tuple[float, float]) -> int:
    """Add a title + its selection box; plan the cursor drag. Returns the bottom y."""
    word = ink_text(text, "headline", size, color=L["ink"])
    gb = word.getchannel("A").point(lambda v: 255 if v > 60 else 0).getbbox()
    px, py = int(size * 0.18), int(size * 0.08)
    bw, bh = gb[2] - gb[0] + 2 * px, gb[3] - gb[1] + 2 * py
    frame, ox, oy = selection_frame(bw, bh, size)
    wx = _cx(word)
    box_x, box_y = wx + gb[0] - px, y + gb[1] - py
    sc.items.append(Item(frame, box_x - ox, box_y - oy, t_in=wipe[0], anim="wipe", name="selection",
                         solid=False, wipe=wipe))
    sc.items.append(Item(word, wx, y, t_in=t_in, anim="rise", name="title"))
    # cursor: arrive at the top-right corner, drag to the bottom-left corner, rest
    right, left, top, bottom = box_x + bw, box_x, box_y, box_y + bh
    sc.cursor += [(max(0.0, wipe[0] - 0.45), right + 140, top - 120, False),
                  (wipe[0], right, top, False),
                  (wipe[1], left, bottom, False),
                  (wipe[1] + 0.9, -220, bottom + 260, False)]   # then glide off-screen
    return box_y + bh + oy


def design_scene(i: int, spec: dict, images: list[ScrapedImage], logo) -> Scene:
    sc = Scene(i, spec["kind"], float(spec["start"]), float(spec["end"]))
    add = sc.items.append
    kind = sc.kind
    if kind == "hero":
        tile = logo_tile(logo, 320)
        tile, pad = soft_shadow(tile, blur=26, offset=18, opacity=0.3)
        y = 470
        add(Item(tile, _cx(tile), y - pad, t_in=0.0, anim="pop", name="logo", solid=False, bob=True))
        y += 320 + 80
        bottom = _selected_title(sc, spec["title"], 140, y, 0.15, (0.55, 1.15))
        sub = ink_text(spec["subtitle"], "body", 48, color=L["ink_soft"], max_width=900)
        y = bottom + 20
        add(Item(sub, _cx(sub), y, t_in=0.35, name="subtitle"))
        y += sub.height + 30
        row = chip_row(spec.get("chips", []))
        if row is not None:
            add(Item(row, _cx(row), y, t_in=0.55, anim="pop", name="chips"))
    elif kind == "feature":
        sel = spec.get("image") or {}
        pic = load_image(pick_image(images, sel.get("kind", "banner"), sel.get("index", 0)))
        card = photo_card(pic, spec.get("focus_x", 0.5), spec.get("tilt", 0), spec.get("badge"))
        add(Item(card, _cx(card), 230, t_in=0.0, anim="slide", name="card", solid=False, bob=True))
        y = 230 + card.height - 50
        kick = ink_text(spec["kicker"], "light", 64, color=L["ink_soft"])
        add(Item(kick, _cx(kick), y, t_in=0.15, name="kicker"))
        y += kick.height - 8
        y = _selected_title(sc, spec["title"], 104, y, 0.25, (0.6, 1.2))
        sub = ink_text(spec["subtitle"], "body", 46, color=L["ink"])
        y += 6
        add(Item(sub, _cx(sub), y, t_in=0.45, name="subtitle"))
        y += sub.height + 18
        row = chip_row(spec.get("chips", []))
        if row is not None:
            add(Item(row, _cx(row), y, t_in=0.65, anim="pop", name="chips"))
    elif kind == "reviews":
        y = 250
        kick = ink_text(spec["kicker"], "light", 72, color=L["ink_soft"])
        add(Item(kick, _cx(kick), y, t_in=0.0, name="kicker"))
        y += kick.height - 10
        y = _selected_title(sc, spec["title"], 110, y, 0.15, (0.5, 1.0)) + 10
        xs = [W - 70, W - 130, W - 70]
        for k, quote in enumerate(spec.get("reviews", [])):
            bub = review_bubble(quote)
            x = xs[k % 3] - bub.width + 40
            add(Item(bub, x, y, t_in=1.3 + k * 1.7, anim="pop", name=f"review{k}"))
            y += bub.height - 34
        row = chip_row(spec.get("chips", []))
        if row is not None:
            add(Item(row, _cx(row), y + 10, t_in=1.3 + len(spec.get("reviews", [])) * 1.7, anim="pop",
                     name="chips"))
    elif kind == "cta":
        tile = logo_tile(logo, 230)
        tile, pad = soft_shadow(tile, blur=22, offset=14, opacity=0.3)
        y = 400
        add(Item(tile, _cx(tile), y - pad, t_in=0.0, anim="pop", name="logo", solid=False, bob=True))
        y += 230 + 60
        kick = ink_text(spec["kicker"], "light", 84, color=L["ink_soft"])
        add(Item(kick, _cx(kick), y, t_in=0.08, name="kicker"))
        y += kick.height - 10
        y = _selected_title(sc, spec["title"], 116, y, 0.15, (0.3, 0.7)) + 40
        btn = cta_button(spec.get("button", "اطلب الآن"))
        bpad = 72
        bx, by = _cx(btn), y - bpad
        add(Item(btn, bx, by, t_in=0.35, anim="pulse", name="button"))
        bc = (bx + btn.width // 2, by + btn.height // 2 - 8)
        y += 150 + 50
        pill = url_pill(spec.get("url", config.WEBSITE_LABEL))
        add(Item(pill, _cx(pill), y, t_in=0.5, anim="fade", name="url"))
        # replace the resting point of the title drag with a click on the button
        sc.cursor = sc.cursor[:3] + [(1.05, bc[0] + 120, bc[1] + 30, False), (1.25, bc[0] + 120, bc[1] + 30, True),
                                     (2.0, bc[0] + 150, bc[1] + 70, False)]
    else:
        raise ValueError(f"unknown scene kind {kind!r}")
    return sc


def check_layout(sc: Scene, chrome: list[Item]) -> list[str]:
    problems = []
    solid = [it for it in sc.items if it.solid]
    if sc.kind != "hero" and sc.kind != "cta":
        solid += chrome
    for a_i, a in enumerate(solid):
        for b in solid[a_i + 1:]:
            A, B = a.box, b.box
            if not (A[2] <= B[0] or B[2] <= A[0] or A[3] <= B[1] or B[3] <= A[1]):
                problems.append(f"scene {sc.index + 1}: {a.name} overlaps {b.name}")
    for it in solid:
        x0, y0, x1, y1 = it.box
        if y0 < SAFE_TOP - 4 or y1 > SAFE_BOTTOM + 4 or x0 < 30 or x1 > W - 30:
            problems.append(f"scene {sc.index + 1}: {it.name} outside the safe area {it.box}")
    return problems


def design_all(images: list[ScrapedImage]):
    logo = load_image(pick_image(images, "logo", 0)) if images else None
    hdr = header(logo)
    pill = url_pill()
    chrome = [Item(hdr, _cx(hdr), SAFE_TOP, anim="fade", name="header"),
              Item(pill, _cx(pill), SAFE_BOTTOM - pill.height, anim="fade", name="footer")]
    scenes = [design_scene(i, s, images, logo) for i, s in enumerate(config.LIGHT_SCENES)]
    return chrome, scenes


# --------------------------------------------------------------------------
# Renderer
# --------------------------------------------------------------------------
def _bg_static() -> Image.Image:
    bg = linear_gradient((W, H), L["bg_top"], L["bg_bottom"]).convert("RGBA")
    grid = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(grid)
    for x in range(0, W, 90):
        d.line((x, 0, x, H), fill=(*L["grid"], 34), width=2)
    for y in range(0, H, 90):
        d.line((0, y, W, y), fill=(*L["grid"], 34), width=2)
    bg.alpha_composite(grid)
    return bg


def _disc(d: int, color, alpha: int) -> Image.Image:
    m = Image.new("L", (d * 3, d * 3), 0)
    ImageDraw.Draw(m).ellipse((0, 0, d * 3 - 1, d * 3 - 1), fill=alpha)
    im = Image.new("RGBA", (d, d), (*color, 0))
    im.putalpha(m.resize((d, d), Image.LANCZOS))
    return im


def _ring(d: int, color, alpha: int, width: int) -> Image.Image:
    m = Image.new("L", (d * 3, d * 3), 0)
    ImageDraw.Draw(m).ellipse((0, 0, d * 3 - 1, d * 3 - 1), outline=alpha, width=width * 3)
    im = Image.new("RGBA", (d, d), (*color, 0))
    im.putalpha(m.resize((d, d), Image.LANCZOS))
    return im


def _pill_shape(w: int, h: int, color, alpha: int, angle: float) -> Image.Image:
    im = Image.new("RGBA", (w, h), (*color, 0))
    im.putalpha(rounded_mask((w, h), h // 2).point(lambda a: a * alpha // 255))
    return im.rotate(angle, expand=True, resample=Image.BICUBIC)


class LightRenderer:
    def __init__(self, chrome: list[Item], scenes: list[Scene], duration: float):
        self.chrome = chrome
        self.scenes = scenes
        self.duration = duration
        self.bg = _bg_static()
        # bright flat shapes (x, y, drift_x, drift_y, speed, phase)
        self.shapes = [
            (_disc(760, L["lilac"], 170), 560, -260, 30, 40, 0.11, 0.0),
            (_pill_shape(560, 200, L["violet"], 110, -24), -180, 1380, 40, 26, 0.09, 1.2),
            (_ring(300, L["violet"], 150, 5), 840, 1180, 24, 34, 0.13, 2.1),
            (_disc(110, L["accent"], 235), 90, 330, 18, 22, 0.17, 0.6),
            (_disc(56, L["violet"], 220), 930, 860, 14, 20, 0.2, 2.8),
        ]
        cur, tx, ty = cursor_image()
        self.cursor, self.tip = cur, (tx, ty)
        self.swipe = self._make_swipe()
        self.feature_span = self._span()

    def _span(self):
        feats = [s for s in self.scenes if s.kind in ("feature", "reviews")]
        return (feats[0].start, feats[-1].end) if feats else None

    @staticmethod
    def _make_swipe() -> Image.Image:
        h = int(H * 1.25)
        band = Image.new("RGBA", (760, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(band)
        d.polygon([(220, 0), (500, 0), (280, h), (0, h)], fill=(*L["violet"], 255))
        d.polygon([(470, 0), (760, 0), (540, h), (250, h)], fill=(*L["accent"], 255))
        return band

    # -- pieces ----------------------------------------------------------------
    def _background(self, t: float) -> Image.Image:
        frame = self.bg.copy()
        for img, x, y, dx, dy, sp, ph in self.shapes:
            ox = dx * math.sin(2 * math.pi * sp * t + ph)
            oy = dy * math.cos(2 * math.pi * sp * t + ph)
            _place(frame, img, int(x + ox), int(y + oy))
        return frame

    @staticmethod
    def _pose(it: Item, t: float, dur: float, last: bool):
        dx = dy = 0.0
        scale = 1.0
        alpha = 1.0
        reveal = 1.0
        if it.anim == "wipe" and it.wipe:
            reveal = ease_in_out_sine((t - it.wipe[0]) / max(it.wipe[1] - it.wipe[0], 0.01))
            if reveal <= 0:
                return None
        else:
            p = (t - it.t_in) / ENTER
            if p <= 0:
                return None
            e = ease_out_cubic(p)
            alpha = clamp(p * 1.7)
            if it.anim == "rise":
                dy = 60 * (1 - e)
            elif it.anim == "slide":
                dx = 220 * (1 - e)          # enters from the right (RTL)
                alpha = clamp(p * 2.2)
            elif it.anim in ("pop", "pulse"):
                scale = 0.6 + 0.4 * ease_out_back(p)
            elif it.anim == "fade":
                dy = 14 * (1 - e)
        if it.bob:
            dy += 8 * math.sin(2 * math.pi * 0.45 * t)
        if it.anim == "pulse" and t > it.t_in + ENTER:
            scale *= 1 + 0.03 * math.sin(2 * math.pi * 1.3 * (t - it.t_in - ENTER))
        if not last:
            q = clamp((t - (dur - EXIT)) / EXIT)
            if q > 0:
                e = ease_in_cubic(q)
                alpha *= 1 - q
                dx -= 160 * e               # leaves to the left, like turning a page
        return dx, dy, scale, alpha, reveal

    @staticmethod
    def _draw(frame: Image.Image, it: Item, pose) -> None:
        dx, dy, scale, alpha, reveal = pose
        img = it.image
        x, y = it.x + dx, it.y + dy
        if reveal < 0.999:              # selection box grows from right to left
            rw = max(1, int(img.width * reveal))
            img = img.crop((img.width - rw, 0, img.width, img.height))
            x += it.image.width - rw
        if abs(scale - 1) > 0.002:
            w, h = max(1, round(img.width * scale)), max(1, round(img.height * scale))
            x += (img.width - w) / 2
            y += (img.height - h) / 2
            img = img.resize((w, h), Image.BILINEAR)
        if alpha < 0.995:
            img = img.copy()
            img.putalpha(img.getchannel("A").point(_alpha_lut(round(alpha * 255))))
        _place(frame, img, round(x), round(y))

    def _chrome(self, frame: Image.Image, t: float) -> None:
        if not self.feature_span:
            return
        s, e = self.feature_span
        if not (s <= t < e):
            return
        a = min(ease_out_cubic((t - s) / ENTER), 1 - ease_in_cubic((t - (e - EXIT)) / EXIT))
        for it in self.chrome:
            self._draw(frame, it, (0.0, 0.0, 1.0, a, 1.0))

    def _cursor(self, frame: Image.Image, sc: Scene, local: float) -> None:
        keys = sc.cursor
        if not keys or local < keys[0][0] - 0.2:
            return
        # position
        if local <= keys[0][0]:
            x, y = keys[0][1], keys[0][2]
        elif local >= keys[-1][0]:
            x, y = keys[-1][1], keys[-1][2]
        else:
            for a, b in zip(keys, keys[1:]):
                if a[0] <= local <= b[0]:
                    p = ease_in_out_sine((local - a[0]) / max(b[0] - a[0], 0.01))
                    x, y = a[1] + (b[1] - a[1]) * p, a[2] + (b[2] - a[2]) * p
                    break
        alpha = clamp((local - (keys[0][0] - 0.2)) / 0.25)
        if sc.index != len(self.scenes) - 1:
            alpha *= 1 - clamp((local - (sc.duration - EXIT)) / EXIT)
        scale = 1.0
        for k in keys:
            if k[3]:                                   # click: press + ripple ring
                dt = local - k[0]
                if 0 <= dt <= 0.18:
                    scale = 1 - 0.18 * math.sin(math.pi * dt / 0.18)
                if 0 <= dt <= 0.6:
                    r = int(30 + 140 * ease_out_cubic(dt / 0.6))
                    ring = _ring(2 * r, L["accent"], int(230 * (1 - dt / 0.6)), 4)
                    _place(frame, ring, int(x - r), int(y - r))
        img = self.cursor
        if scale != 1.0:
            img = img.resize((int(img.width * scale), int(img.height * scale)), Image.BILINEAR)
        if alpha < 0.995:
            img = img.copy()
            img.putalpha(img.getchannel("A").point(_alpha_lut(round(alpha * 255))))
        _place(frame, img, int(x - self.tip[0] * scale), int(y - self.tip[1] * scale))

    def _swipe(self, frame: Image.Image, t: float) -> None:
        for sc in self.scenes[1:]:
            p = (t - (sc.start - SWIPE / 2)) / SWIPE
            if 0 <= p <= 1:                                # right -> left
                x = W + 40 - (W + self.swipe.width + 80) * ease_in_out_sine(p)
                _place(frame, self.swipe, int(x), (H - self.swipe.height) // 2)

    def _progress(self, frame: Image.Image, t: float) -> None:
        bw, bh = 860, 10
        x, y = (W - bw) // 2, H - 54
        track = Image.new("RGBA", (bw, bh), (*L["violet"], 0))
        track.putalpha(rounded_mask((bw, bh), bh // 2).point(lambda a: a * 70 // 255))
        frame.alpha_composite(track, (x, y))
        filled = round(bw * clamp(t / self.duration))
        if filled:
            fill = Image.new("RGBA", (filled, bh), (*L["accent"], 0))
            fill.putalpha(rounded_mask((filled, bh), bh // 2) if filled > bh else Image.new("L", (filled, bh), 255))
            frame.alpha_composite(fill, (x + bw - filled, y))

    def frame_at(self, t: float) -> Image.Image:
        frame = self._background(t)
        self._chrome(frame, t)
        last_i = len(self.scenes) - 1
        active = None
        for i, sc in enumerate(self.scenes):
            if not (sc.start <= t < sc.end or (i == last_i and t >= sc.end)):
                continue
            active = sc
            local = t - sc.start
            for it in sc.items:
                pose = self._pose(it, local, sc.duration, i == last_i)
                if pose is not None and pose[3] > 0.01:
                    self._draw(frame, it, pose)
        if active is not None:
            self._cursor(frame, active, t - active.start)
        self._swipe(frame, t)
        self._progress(frame, t)
        return frame

    def make_frame(self, t: float) -> np.ndarray:
        return np.asarray(self.frame_at(min(t, self.duration - 1e-3)).convert("RGB"))


# --------------------------------------------------------------------------
# Build
# --------------------------------------------------------------------------
def sync(scenes: list[Scene], audio_len: float | None) -> tuple[list[Scene], float]:
    end = scenes[-1].end
    if not audio_len:
        return scenes, end
    if config.FIT_TIMINGS_TO_AUDIO:
        k = audio_len / end
        return [replace(s, start=s.start * k, end=s.end * k) for s in scenes], audio_len
    return scenes[:-1] + [replace(scenes[-1], end=audio_len)], audio_len


def save_previews(chrome: list[Item], scenes: list[Scene], duration: float) -> list:
    config.LIGHT_PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    r = LightRenderer(chrome, scenes, duration)
    paths = []
    for sc in scenes:
        t = sc.start + min(sc.duration - EXIT - 0.05, max(2.2, sc.duration * 0.6))
        p = config.LIGHT_PREVIEW_DIR / f"scene_{sc.index + 1:02d}_{sc.kind}.png"
        r.frame_at(t).convert("RGB").save(p)
        paths.append(p)
    return paths


def build_light_video(images: list[ScrapedImage], audio_path=config.AUDIO_PATH,
                      output_path=config.LIGHT_OUTPUT_VIDEO, preview_seconds: float | None = None,
                      previews_only: bool = False) -> str | None:
    chrome, scenes = design_all(images)
    for sc in scenes:
        for problem in check_layout(sc, chrome):
            log.warning(problem)
    audio_len = audio_duration(audio_path)
    if not audio_len:
        log.warning("No audio found at %s – rendering a silent video", audio_path)
    scenes, duration = sync(scenes, audio_len)
    for p in save_previews(chrome, scenes, duration):
        log.info("Preview: %s", p.relative_to(config.ROOT_DIR))
    if previews_only:
        return None
    renderer = LightRenderer(chrome, scenes, duration)
    render_len = min(duration, preview_seconds) if preview_seconds else duration
    return write_video(renderer.make_frame, render_len, audio_path, audio_len, output_path)
