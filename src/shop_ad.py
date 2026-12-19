"""'Your order in 26 seconds' – a shopping journey inside a phone.

Story (follows content.mp3): the app opens → Nitro is added to the cart →
the screen scrolls to Boosts (+1) → Steam (+1) → the reviews screen scrolls
real customer reviews → checkout with the store's real payment methods and
a tap on «اطلب الآن» → success.

Look: vivid gem-pink → soft-violet gradient, big white headlines above a
white phone, IBM Plex Sans Arabic. Colors from PALETTE (SHOP_COLORS).

TikTok-safe: no third-party brand names or logos (product visuals are drawn
icons), original background music (tools/make_shop_audio.py), copy without
absolute claims. Soundtrack: audio/content_shop.mp3.

    python main.py --concept shop      # -> output/tiktok_ad_shop.mp4
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field, replace

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

import config
from src.banners import logo_tile, text_img
from src.designer import (
    _place, cover_crop, icon_check, icon_star, linear_gradient, load_image, pick_image,
    rounded_mask, rounded_outline, soft_shadow,
)
from src.scraper import ScrapedImage
from src.video_builder import (
    _alpha_lut, audio_duration, clamp, ease_in_cubic, ease_in_out_sine, ease_out_cubic, write_video,
)

log = logging.getLogger(__name__)
W, H = config.WIDTH, config.HEIGHT
K = config.SHOP_COLORS

# phone geometry (canvas coordinates)
PW, PH = 660, 1330
PX, PY = (W - PW) // 2, 560
BEZEL = 22
SW, SH = PW - 2 * BEZEL, PH - 2 * BEZEL
SX, SY = PX + BEZEL, PY + BEZEL
SCREEN_R = 66
TOPBAR = 118
SCROLL = 0.45          # screen scroll between scenes
TAP_FLY = 0.55         # "+1" flight to the cart icon


def txt(text: str, role: str, size: int, color=K["ink"], max_width: int | None = None,
        align: str = "right") -> Image.Image:
    im = text_img(text, role, size, color=color, max_width=max_width, align=align, shadow=False)
    bb = im.getchannel("A").getbbox()
    return im.crop((max(0, bb[0] - 3), 0, min(im.width, bb[2] + 3), im.height)) if bb else im


# --------------------------------------------------------------------------
# Screen pieces (all in screen coordinates, SW x SH)
# --------------------------------------------------------------------------
def _screen_base(height: int = SH) -> Image.Image:
    return linear_gradient((SW, height), K["screen"], K["screen_tint"]).convert("RGBA")


def small_chip(text: str, fill=K["screen_tint"], ink=K["ink_soft"]) -> Image.Image:
    lab = txt(text, "bold", 26, color=ink)
    w, h = lab.width + 38, 54
    c = Image.new("RGBA", (w, h), (*fill, 0))
    c.putalpha(rounded_mask((w, h), h // 2))
    c.alpha_composite(lab, ((w - lab.width) // 2, (h - lab.height) // 2 - 1))
    return c


def chips_rtl(labels, max_w: int, **kw) -> Image.Image:
    items = [small_chip(t, **kw) for t in labels]
    gap = 12
    rows, cur = [], []
    for it in items:
        if cur and sum(i.width for i in cur) + gap * len(cur) + it.width > max_w:
            rows.append(cur)
            cur = []
        cur.append(it)
    rows.append(cur)
    rh = items[0].height
    out = Image.new("RGBA", (max_w, len(rows) * rh + (len(rows) - 1) * gap), (0, 0, 0, 0))
    for r, row in enumerate(rows):
        x = max_w
        for it in row:
            x -= it.width
            out.alpha_composite(it, (x, r * (rh + gap)))
            x -= gap
    return out


def stars(n: int, size: int, gap: int = 6) -> Image.Image:
    row = Image.new("RGBA", (n * size + (n - 1) * gap, size), (0, 0, 0, 0))
    for i in range(n):
        row.alpha_composite(icon_star(size, K["star"]), (i * (size + gap), 0))
    return row


def screen_button(label: str, done: bool, w: int = SW - 70, h: int = 108) -> Image.Image:
    a, b = (K["done"], K["done"]) if done else (K["accent_2"], K["accent"])
    btn = linear_gradient((w, h), a, b, horizontal=True).convert("RGBA")
    btn.putalpha(rounded_mask((w, h), h // 2))
    lab = txt(label, "headline", 40, color=K["white"])
    parts = [lab]
    if done:
        parts.append(icon_check(46, bg=K["white"], fg=K["done"]))
    gw = sum(p.width for p in parts) + 14 * (len(parts) - 1)
    x = (w + gw) // 2
    for p in parts:                     # RTL: label first on the right
        x -= p.width
        btn.alpha_composite(p, (x, (h - p.height) // 2 - (3 if p is lab else 0)))
        x -= 14
    return btn


BUTTON_Y = 820   # screen y of product / checkout buttons


def _icon_canvas(size: int, s: int = 4):
    img = Image.new("RGBA", (size * s, size * s), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img), size * s


def icon_gem(size: int) -> Image.Image:
    img, d, S = _icon_canvas(size)
    t = S * 0.36
    A, B = (S * 0.3, S * 0.12), (S * 0.7, S * 0.12)
    Lp, Rp = (S * 0.08, t), (S * 0.92, t)
    M1, M2, tip = (S * 0.38, t), (S * 0.62, t), (S * 0.5, S * 0.9)
    for pts, col in (([A, B, M2, M1], K["white"]), ([Lp, A, M1], K["screen_tint"]),
                     ([B, Rp, M2], K["screen_tint"]), ([Lp, M1, tip], K["white"]),
                     ([M1, M2, tip], K["screen_tint"]), ([M2, Rp, tip], K["white"])):
        d.polygon(pts, fill=(*col, 255))
    for seg in ([A, B, Rp, tip, Lp, A], [Lp, Rp], [M1, tip], [M2, tip]):
        d.line(seg, fill=(*K["bg_3"], 140), width=int(S * 0.012), joint="curve")
    return img.resize((size, size), Image.LANCZOS)


def icon_rocket(size: int) -> Image.Image:
    img, d, S = _icon_canvas(size)
    d.polygon([(S * 0.4, S * 0.86), (S * 0.5, S * 0.98), (S * 0.6, S * 0.86)], fill=(*K["accent"], 255))
    d.polygon([(S * 0.32, S * 0.62), (S * 0.2, S * 0.84), (S * 0.38, S * 0.78)], fill=(*K["screen_tint"], 255))
    d.polygon([(S * 0.68, S * 0.62), (S * 0.8, S * 0.84), (S * 0.62, S * 0.78)], fill=(*K["screen_tint"], 255))
    d.rounded_rectangle((S * 0.36, S * 0.3, S * 0.64, S * 0.86), radius=S * 0.08, fill=(*K["white"], 255))
    d.ellipse((S * 0.36, S * 0.04, S * 0.64, S * 0.5), fill=(*K["white"], 255))
    d.ellipse((S * 0.42, S * 0.34, S * 0.58, S * 0.5), fill=(*K["bg_3"], 255))
    d.ellipse((S * 0.45, S * 0.37, S * 0.55, S * 0.47), fill=(*K["bg_2"], 255))
    return img.resize((size, size), Image.LANCZOS)


def icon_controller(size: int) -> Image.Image:
    img, d, S = _icon_canvas(size)
    d.rounded_rectangle((S * 0.1, S * 0.3, S * 0.9, S * 0.66), radius=S * 0.18, fill=(*K["white"], 255))
    d.ellipse((S * 0.06, S * 0.42, S * 0.4, S * 0.86), fill=(*K["white"], 255))
    d.ellipse((S * 0.6, S * 0.42, S * 0.94, S * 0.86), fill=(*K["white"], 255))
    w = S * 0.05
    cx, cy = S * 0.3, S * 0.5
    d.rectangle((cx - w, cy - 2.6 * w, cx + w, cy + 2.6 * w), fill=(*K["bg_3"], 255))
    d.rectangle((cx - 2.6 * w, cy - w, cx + 2.6 * w, cy + w), fill=(*K["bg_3"], 255))
    for bx, by, col in ((0.68, 0.44, K["accent"]), (0.76, 0.52, K["bg_2"]), (0.6, 0.52, K["bg_2"]),
                        (0.68, 0.6, K["accent"])):
        d.ellipse((S * bx - w, S * by - w, S * bx + w, S * by + w), fill=(*col, 255))
    return img.resize((size, size), Image.LANCZOS)


ICONS = {"gem": icon_gem, "rocket": icon_rocket, "controller": icon_controller}


def product_art(icon: str, size) -> Image.Image:
    """Brand-made product visual (no third-party logos): gradient tile + icon."""
    w, h = size
    art = linear_gradient((w, h), K["bg_2"], K["bg_3"]).convert("RGBA")
    ring = Image.new("L", (w * 2, h * 2), 0)
    rd = ImageDraw.Draw(ring)
    r = int(min(w, h) * 0.78)
    rd.ellipse((w - r, h - r, w + r, h + r), fill=60)
    halo = Image.new("RGBA", (w, h), (*K["white"], 0))
    halo.putalpha(ring.resize((w, h), Image.LANCZOS))
    art.alpha_composite(halo)
    ic = ICONS[icon](int(min(w, h) * 0.72))
    art.alpha_composite(ic, ((w - ic.width) // 2, (h - ic.height) // 2))
    return art


def visual(sp: dict, images, size) -> Image.Image:
    """Product visual: the store's own image ('store' style) or a drawn icon ('safe')."""
    sel = sp.get("image")
    if sel:
        img = load_image(pick_image(images, sel.get("kind", "banner"), sel.get("index", 0)))
        if img is not None:
            return cover_crop(img, size, focus_x=sp.get("focus_x", 0.5))
    return product_art(sp.get("icon", "gem"), size)


def product_screen(art: Image.Image, name, tags, desc: str, added: bool) -> Image.Image:
    s = _screen_base()
    pad = 26
    cw, ch = SW - 2 * pad, 360
    pic = art.copy()
    pic.putalpha(rounded_mask((cw, ch), 34))
    sh, sp = soft_shadow(pic, blur=14, offset=8, opacity=0.25)
    s.alpha_composite(sh, (pad - sp, TOPBAR + 14 - sp))
    y = TOPBAR + 14 + ch + 28
    title = txt(name, "headline", 44, max_width=SW - 2 * pad)
    s.alpha_composite(title, (SW - pad - title.width, y))
    y += title.height - 6
    row = Image.new("RGBA", (SW, 40), (0, 0, 0, 0))
    st = stars(5, 28)
    rating = txt("5.0", "headline", 26, color=K["ink"])
    row.alpha_composite(st, (SW - pad - st.width, 6))
    row.alpha_composite(rating, (SW - pad - st.width - 10 - rating.width, -4))
    s.alpha_composite(row, (0, y))
    y += 58
    ch_ = chips_rtl(tags, SW - 2 * pad)
    s.alpha_composite(ch_, (pad, y))
    y += ch_.height + 22
    d = txt(desc, "body", 30, color=K["ink_soft"], max_width=SW - 2 * pad)
    s.alpha_composite(d, (SW - pad - d.width, y))
    btn = screen_button("تمت الإضافة" if added else "أضف للسلة", added)
    s.alpha_composite(btn, ((SW - btn.width) // 2, BUTTON_Y))
    return s


def splash_screen(logo) -> Image.Image:
    s = linear_gradient((SW, SH), K["bg_3"], K["bg_2"]).convert("RGBA")
    tile = logo_tile(logo, 210)
    ts, tp = soft_shadow(tile, blur=20, offset=12, opacity=0.4)
    s.alpha_composite(ts, ((SW - tile.width) // 2 - tp, 380 - tp))
    name = txt(config.BRAND_NAME, "headline", 50, color=K["white"], align="center")
    s.alpha_composite(name, ((SW - name.width) // 2, 620))
    sub = txt("خدمات رقمية موثوقة", "body", 28, color=K["screen_tint"], align="center")
    s.alpha_composite(sub, ((SW - sub.width) // 2, 700))
    return s


def review_card(quote: str) -> Image.Image:
    pad = 26
    w = SW - 48
    body = txt(quote, "body", 32, max_width=w - 2 * pad)
    st = stars(5, 24)
    h = pad + st.height + 10 + body.height + pad - 14
    c = Image.new("RGBA", (w, h), (*K["white"], 0))
    c.putalpha(rounded_mask((w, h), 28))
    c.alpha_composite(rounded_outline((w, h), 28, 2, (*K["line"], 110)))
    c.alpha_composite(st, (w - pad - st.width, pad))
    c.alpha_composite(body, (w - pad - body.width, pad + st.height + 4))
    out, _ = soft_shadow(c, blur=10, offset=6, opacity=0.15)
    return out


def reviews_screen() -> Image.Image:
    cards = [review_card(q) for q in config.SHOP_REVIEWS]
    content_h = TOPBAR + 330 + sum(c.height - 16 for c in cards) + 80
    s = _screen_base(max(SH, content_h))
    pad = 24
    y = TOPBAR + 20
    head = txt("تقييمات العملاء", "headline", 38)
    s.alpha_composite(head, (SW - pad - head.width, y))
    y += head.height + 4
    score = txt("5.0", "headline", 120, color=K["ink"])
    s.alpha_composite(score, (SW - pad - score.width, y - 20))
    st = stars(5, 40, 8)
    s.alpha_composite(st, (pad + 6, y + 40))
    cnt = txt("100+ تقييم", "body", 26, color=K["ink_soft"])
    s.alpha_composite(cnt, (pad + 6, y + 92))
    y += score.height - 10
    for c in cards:
        s.alpha_composite(c, ((SW - c.width) // 2, y))
        y += c.height - 16
    return s


def checkout_screen(specs, images, done: bool) -> Image.Image:
    s = _screen_base()
    pad = 24
    y = TOPBAR + 16
    head = txt("سلتك", "headline", 44)
    s.alpha_composite(head, (SW - pad - head.width, y))
    y += head.height + 4
    for sp in specs:   # cart line items (thumbnail + name + check)
        th = visual(sp, images, (120, 84))
        th.putalpha(rounded_mask((120, 84), 18))
        s.alpha_composite(th, (SW - pad - 120, y))
        nm = txt(sp["cart"], "bold", 32)
        s.alpha_composite(nm, (SW - pad - 120 - 18 - nm.width, y + 16))
        s.alpha_composite(icon_check(40, bg=K["done"], fg=K["white"]), (pad + 4, y + 22))
        y += 104
    ImageDraw.Draw(s).line((pad, y + 4, SW - pad, y + 4), fill=(*K["line"], 120), width=2)
    y += 24
    lab = txt("طرق الدفع", "bold", 30, color=K["ink_soft"])
    s.alpha_composite(lab, (SW - pad - lab.width, y))
    y += lab.height + 4
    pay = chips_rtl(config.SHOP_PAYMENTS, SW - 2 * pad, fill=K["white"], ink=K["ink"])
    s.alpha_composite(pay, (pad, y))
    btn = screen_button("اطلب الآن", False)
    s.alpha_composite(btn, ((SW - btn.width) // 2, BUTTON_Y + 40))
    if done:   # success sheet
        sheet = Image.new("RGBA", (SW, SH), (*K["white"], 0))
        sheet.putalpha(235)
        ck = icon_check(230, bg=K["done"], fg=K["white"])
        sheet.alpha_composite(ck, ((SW - ck.width) // 2, 330))
        t = txt("تم الطلب", "headline", 60, align="center")
        sheet.alpha_composite(t, ((SW - t.width) // 2, 600))
        u = txt(config.WEBSITE_LABEL, "bold", 34, color=K["ink_soft"], align="center")
        sheet.alpha_composite(u, ((SW - u.width) // 2, 690))
        s.alpha_composite(sheet)
    return s


def cart_icon(size: int, color=K["ink"]) -> Image.Image:
    s = 4
    img = Image.new("RGBA", (size * s, size * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    S = size * s
    w = int(S * 0.08)
    d.line([(S * 0.04, S * 0.16), (S * 0.2, S * 0.16), (S * 0.32, S * 0.66), (S * 0.84, S * 0.66),
            (S * 0.94, S * 0.3), (S * 0.25, S * 0.3)], fill=(*color, 255), width=w, joint="curve")
    for cx in (0.38, 0.78):
        d.ellipse((S * cx - w * 1.1, S * 0.8 - w * 1.1, S * cx + w * 1.1, S * 0.8 + w * 1.1), fill=(*color, 255))
    return img.resize((size, size), Image.LANCZOS)


def topbar(logo, count: int, bounce: float = 0.0) -> Image.Image:
    bar = Image.new("RGBA", (SW, TOPBAR), (0, 0, 0, 0))
    pad = 26
    tile = logo_tile(logo, 52)
    bar.alpha_composite(tile, (SW - pad - 52, 52))
    nm = txt(config.BRAND_NAME, "headline", 28)
    bar.alpha_composite(nm, (SW - pad - 52 - 12 - nm.width, 50))
    ic = cart_icon(50)
    bar.alpha_composite(ic, (pad, 54))
    if count:
        r = int(17 * (1 + 0.35 * bounce))
        badge = Image.new("RGBA", (2 * r, 2 * r), (*K["accent"], 0))
        m = Image.new("L", (6 * r, 6 * r), 0)
        ImageDraw.Draw(m).ellipse((0, 0, 6 * r - 1, 6 * r - 1), fill=255)
        badge.putalpha(m.resize((2 * r, 2 * r), Image.LANCZOS))
        n = txt(str(count), "headline", int(r * 1.3), color=K["white"], align="center")
        badge.alpha_composite(n, ((2 * r - n.width) // 2, (2 * r - n.height) // 2 - 2))
        _place(bar, badge, pad + 38 - r, 50 - r + 4)
    return bar


CART_ICON_POS = (26 + 25, 54 + 25)   # screen coords of the cart icon centre


def phone_frame() -> tuple[Image.Image, Image.Image]:
    """(frame with transparent screen hole, screen mask)."""
    frame = linear_gradient((PW, PH), K["frame"], K["bg_3"]).convert("RGBA")
    frame.putalpha(rounded_mask((PW, PH), 90))
    frame.alpha_composite(rounded_outline((PW, PH), 90, 4, (*K["screen_tint"], 170)))
    hole = rounded_mask((SW, SH), SCREEN_R)
    a = frame.getchannel("A")
    cut = Image.new("L", (PW, PH), 0)
    cut.paste(hole, (BEZEL, BEZEL))
    frame.putalpha(ImageChops.subtract(a, cut))
    # dynamic island
    d = ImageDraw.Draw(frame)
    d.rounded_rectangle((PW * 0.37, BEZEL + 16, PW * 0.63, BEZEL + 50), radius=17, fill=(*K["frame"], 255))
    return frame, hole


# --------------------------------------------------------------------------
# Scenes
# --------------------------------------------------------------------------
@dataclass
class ShopScene:
    index: int
    kind: str
    start: float
    end: float
    screen: Image.Image
    screen_after: Image.Image | None = None
    tap: float | None = None                  # local time of the tap
    tap_pos: tuple[int, int] | None = None    # screen coords
    adds_to_cart: bool = False
    headline: Image.Image | None = None
    sub: Image.Image | None = None
    extra: dict = field(default_factory=dict)

    @property
    def duration(self) -> float:
        return self.end - self.start


def shop_scenes(style: str | None = None) -> list[dict]:
    style = style or config.SHOP_STYLE
    return config.SHOP_SCENES_STORE if style == "store" else config.SHOP_SCENES


def design_all(images: list[ScrapedImage]):
    logo = load_image(pick_image(images, "logo", 0)) if images else None
    scenes = []
    specs = shop_scenes()
    products = [s for s in specs if s["kind"] == "product"]
    for i, sp in enumerate(specs):
        hl = txt(sp["headline"], "headline", 112, color=K["headline"], align="center", max_width=980)
        sub = txt(sp["sub"], "body", 50, color=K["sub"], align="center", max_width=980)
        kind = sp["kind"]
        sc = ShopScene(i, kind, float(sp["start"]), float(sp["end"]), screen=None, headline=hl, sub=sub)
        if kind == "splash":
            sc.screen = splash_screen(logo)
        elif kind == "product":
            args = (visual(sp, images, (SW - 52, 360)), sp["name"], sp["tags"], sp["desc"])
            sc.screen = product_screen(*args, False)
            sc.screen_after = product_screen(*args, True)
            sc.tap, sc.adds_to_cart = sp["tap"], True
            sc.tap_pos = (SW // 2 + 60, BUTTON_Y + 54)
        elif kind == "reviews":
            sc.screen = reviews_screen()
        elif kind == "checkout":
            sc.screen = checkout_screen(products, images, False)
            sc.screen_after = checkout_screen(products, images, True)
            sc.tap = sp["tap"]
            sc.tap_pos = (SW // 2 + 40, BUTTON_Y + 40 + 54)
        scenes.append(sc)
    return logo, scenes


# --------------------------------------------------------------------------
# Renderer
# --------------------------------------------------------------------------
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


def _fade(img: Image.Image, a: float) -> Image.Image:
    if a >= 0.995:
        return img
    img = img.copy()
    img.putalpha(img.getchannel("A").point(_alpha_lut(round(clamp(a) * 255))))
    return img


class ShopRenderer:
    def __init__(self, logo, scenes: list[ShopScene], duration: float):
        self.logo = logo
        self.scenes = scenes
        self.duration = duration
        top = linear_gradient((W, H), K["bg_1"], K["bg_2"]).convert("RGBA")
        bottom = linear_gradient((W, H), K["bg_2"], K["bg_3"]).convert("RGBA")
        mask = Image.linear_gradient("L").resize((W, H))
        self.bg = Image.composite(bottom, top, mask)
        self.blobs = [(_disc(900, K["white"], 40), -380, -260, 0.07, 0.0),
                      (_disc(620, K["white"], 34), 640, 260, 0.09, 1.7),
                      (_ring(420, K["white"], 70, 4), 760, 1300, 0.11, 0.9),
                      (_disc(300, K["accent"], 120), -90, 1180, 0.08, 2.4)]
        self.frame, self.hole = phone_frame()
        self.frame_shadow, self.fs_pad = soft_shadow(self.frame.copy(), blur=40, offset=30, opacity=0.45)
        self.taps = sorted(s.start + s.tap for s in scenes if s.adds_to_cart)
        self.topbars = {}

    def _topbar(self, count: int, bounce: float) -> Image.Image:
        key = (count, round(bounce, 2))
        if key not in self.topbars:
            self.topbars[key] = topbar(self.logo, count, bounce)
        return self.topbars[key]

    def _scene_at(self, t: float) -> tuple[int, ShopScene]:
        for i, sc in enumerate(self.scenes):
            if sc.start <= t < sc.end:
                return i, sc
        return len(self.scenes) - 1, self.scenes[-1]

    @staticmethod
    def _screen_state(sc: ShopScene, local: float) -> Image.Image:
        if sc.screen_after is not None and sc.tap is not None and local >= sc.tap + 0.12:
            return sc.screen_after
        return sc.screen

    def _screen(self, t: float) -> Image.Image:
        i, sc = self._scene_at(t)
        local = t - sc.start
        cur = self._screen_state(sc, local)
        scr = Image.new("RGBA", (SW, SH), (*K["screen"], 255))
        scroll = 0
        if sc.kind == "reviews" and cur.height > SH:      # slow scroll through the reviews
            scroll = int((cur.height - SH) * ease_in_out_sine((local - 1.6) / max(sc.duration - 2.6, 0.1)))
        if i > 0 and local < SCROLL:                      # previous screen scrolls up
            p = ease_in_out_sine(local / SCROLL)
            prev = self.scenes[i - 1]
            prev_img = self._screen_state(prev, prev.duration)
            pscroll = (prev_img.height - SH) if prev.kind == "reviews" else 0
            _place(scr, prev_img, 0, int(-pscroll - p * SH))
            _place(scr, cur, 0, int(SH * (1 - p)))
        else:
            _place(scr, cur, 0, -scroll)
        if sc.kind != "splash" and not (sc.kind == "checkout" and local >= (sc.tap or 99) + 0.12):
            count = sum(1 for tp in self.taps if tp + TAP_FLY <= t)
            last = max([tp + TAP_FLY for tp in self.taps if tp + TAP_FLY <= t], default=-9)
            bounce = math.sin(math.pi * clamp((t - last) / 0.35)) if t - last < 0.35 else 0.0
            bar_bg = Image.new("RGBA", (SW, TOPBAR), (*K["screen"], 235))
            scr.alpha_composite(bar_bg)
            scr.alpha_composite(self._topbar(count, bounce))
        out = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
        out.paste(scr, (0, 0), self.hole)
        return out

    def _background(self, t: float) -> Image.Image:
        f = self.bg.copy()
        for img, x, y, sp, ph in self.blobs:
            _place(f, img, int(x + 40 * math.sin(2 * math.pi * sp * t + ph)),
                   int(y + 30 * math.cos(2 * math.pi * sp * t + ph)))
        return f

    def _headline(self, f: Image.Image, t: float) -> None:
        i, sc = self._scene_at(t)
        local = t - sc.start
        last = i == len(self.scenes) - 1
        base_y = 170
        for k, im in enumerate((sc.headline, sc.sub)):
            if im is None:
                continue
            p = (local - 0.1 - k * 0.15) / 0.5
            if p <= 0:
                continue
            e = ease_out_cubic(p)
            a = clamp(p * 1.8)
            dy = 70 * (1 - e)
            if not last:
                q = clamp((local - (sc.duration - 0.3)) / 0.3)
                a *= 1 - q
                dy -= 60 * ease_in_cubic(q)
            y = base_y + (0 if k == 0 else sc.headline.height - 14)
            sh = Image.new("RGBA", im.size, (*K["bg_3"], 0))
            sh.putalpha(im.getchannel("A").filter(ImageFilter.GaussianBlur(6)).point(lambda v: v * 90 // 255))
            _place(f, _fade(sh, a), (W - im.width) // 2, int(y + dy + 5))
            _place(f, _fade(im, a), (W - im.width) // 2, int(y + dy))

    def _phone_offset(self, t: float) -> float:
        enter = 1 - ease_out_cubic(t / 0.75)        # slides up from below at the start
        return 1100 * enter + 8 * math.sin(2 * math.pi * 0.35 * t)

    def _tap(self, f: Image.Image, t: float, oy: float) -> None:
        i, sc = self._scene_at(t)
        if sc.tap is None:
            return
        local = t - sc.start
        tx, ty = SX + sc.tap_pos[0], SY + sc.tap_pos[1] + oy
        # finger dot approaches, presses, lifts
        dt = local - sc.tap
        if -0.45 <= dt <= 0.5:
            appear = clamp((dt + 0.45) / 0.2) * (1 - clamp((dt - 0.3) / 0.2))
            press = 1 - 0.25 * math.sin(math.pi * clamp(dt / 0.18)) if 0 <= dt <= 0.18 else 1.0
            d = int(92 * press)
            dot = _disc(d, K["white"], 200)
            ring = _ring(d, K["ink_soft"], 120, 3)
            dot.alpha_composite(ring)
            _place(f, _fade(dot, appear), int(tx - d / 2), int(ty - d / 2))
        if 0 <= dt <= 0.6:
            r = int(40 + 150 * ease_out_cubic(dt / 0.6))
            _place(f, _ring(2 * r, K["white"], int(230 * (1 - dt / 0.6)), 5), int(tx - r), int(ty - r))
        # "+1" flies to the cart
        if sc.adds_to_cart and 0.05 <= dt <= TAP_FLY:
            p = ease_in_out_sine((dt - 0.05) / (TAP_FLY - 0.05))
            cx, cy = SX + CART_ICON_POS[0], SY + CART_ICON_POS[1] + oy
            x = tx + (cx - tx) * p
            y = ty + (cy - ty) * p - 260 * math.sin(math.pi * p)
            tag = small_chip("+1", fill=K["accent"], ink=K["white"])
            s = 1.3 - 0.6 * p
            tag = tag.resize((int(tag.width * s), int(tag.height * s)), Image.BILINEAR)
            _place(f, tag, int(x - tag.width / 2), int(y - tag.height / 2))

    def _progress(self, f: Image.Image, t: float) -> None:
        bw, bh = 860, 10
        x, y = (W - bw) // 2, H - 54
        tr = Image.new("RGBA", (bw, bh), (*K["white"], 0))
        tr.putalpha(rounded_mask((bw, bh), 5).point(lambda a: a * 80 // 255))
        f.alpha_composite(tr, (x, y))
        n = round(bw * clamp(t / self.duration))
        if n > bh:
            fl = Image.new("RGBA", (n, bh), (*K["white"], 0))
            fl.putalpha(rounded_mask((n, bh), 5))
            f.alpha_composite(fl, (x + bw - n, y))

    def frame_at(self, t: float) -> Image.Image:
        f = self._background(t)
        self._headline(f, t)
        oy = self._phone_offset(t)
        _place(f, self.frame_shadow, PX - self.fs_pad, int(PY - self.fs_pad + oy))
        _place(f, self._screen(t), SX, int(SY + oy))
        _place(f, self.frame, PX, int(PY + oy))
        self._tap(f, t, oy)
        self._progress(f, t)
        return f

    def make_frame(self, t: float) -> np.ndarray:
        return np.asarray(self.frame_at(min(t, self.duration - 1e-3)).convert("RGB"))


# --------------------------------------------------------------------------
# Build
# --------------------------------------------------------------------------
def sync(scenes: list[ShopScene], audio_len: float | None):
    end = scenes[-1].end
    if not audio_len:
        return scenes, end
    if config.FIT_TIMINGS_TO_AUDIO:
        k = audio_len / end
        return [replace(s, start=s.start * k, end=s.end * k) for s in scenes], audio_len
    return scenes[:-1] + [replace(scenes[-1], end=audio_len)], audio_len


def save_previews(logo, scenes, duration) -> list:
    config.SHOP_PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    r = ShopRenderer(logo, scenes, duration)
    paths = []
    for sc in scenes:
        local = (sc.tap + 0.7) if sc.tap is not None else min(sc.duration - 0.4, 2.2)
        p = config.SHOP_PREVIEW_DIR / f"scene_{sc.index + 1:02d}_{sc.kind}.png"
        r.frame_at(sc.start + min(local, sc.duration - 0.35)).convert("RGB").save(p)
        paths.append(p)
    return paths


def build_shop_video(images, audio_path=config.SHOP_AUDIO_PATH, output_path=config.SHOP_OUTPUT_VIDEO,
                     preview_seconds: float | None = None, previews_only: bool = False):
    logo, scenes = design_all(images)
    audio_len = audio_duration(audio_path)
    if not audio_len:
        log.warning("No audio found at %s – rendering a silent video", audio_path)
    scenes, duration = sync(scenes, audio_len)
    for p in save_previews(logo, scenes, duration):
        log.info("Preview: %s", p.relative_to(config.ROOT_DIR))
    if previews_only:
        return None
    r = ShopRenderer(logo, scenes, duration)
    render_len = min(duration, preview_seconds) if preview_seconds else duration
    return write_video(r.make_frame, render_len, audio_path, audio_len, output_path)


# --------------------------------------------------------------------------
# Still poster (image post / video cover) – same TikTok-safe rules
# --------------------------------------------------------------------------
def make_poster(images, path=None) -> Image.Image:
    """1080x1920 still: headline, the three services, phone with a product page."""
    logo, scenes = design_all(images)
    r = ShopRenderer(logo, scenes, scenes[-1].end)
    f = r._background(3.0)
    head = txt("خدماتك الرقمية بدون تعب", "headline", 84, color=K["headline"], align="center")
    _place(f, head, (W - head.width) // 2, 170)
    y = 170 + head.height - 6
    labels = [sp["headline"] for sp in shop_scenes() if sp["kind"] == "product"]
    pills = [small_chip(t, fill=K["white"], ink=K["ink_soft"]) for t in labels]
    pills = [p.resize((int(p.width * 1.35), int(p.height * 1.35)), Image.LANCZOS) for p in pills]
    gap = 16
    total = sum(p.width for p in pills) + gap * (len(pills) - 1)
    x = (W + total) // 2
    for p in pills:            # RTL order
        x -= p.width
        _place(f, p, x, y + 10)
        x -= gap
    product = next(s for s in scenes if s.kind == "product")
    oy = 40
    _place(f, r.frame_shadow, PX - r.fs_pad, PY - r.fs_pad + oy)
    scr = Image.new("RGBA", (SW, SH), (*K["screen"], 255))
    scr.alpha_composite(product.screen)
    scr.alpha_composite(Image.new("RGBA", (SW, TOPBAR), (*K["screen"], 235)))
    scr.alpha_composite(r._topbar(0, 0.0))
    out = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
    out.paste(scr, (0, 0), r.hole)
    _place(f, out, SX, SY + oy)
    _place(f, r.frame, PX, PY + oy)
    # website pill over the lower part of the phone
    pill = small_chip(config.WEBSITE_LABEL, fill=K["accent"], ink=K["white"])
    pill = pill.resize((int(pill.width * 1.6), int(pill.height * 1.6)), Image.LANCZOS)
    pill, pad = soft_shadow(pill, blur=16, offset=8, opacity=0.35)
    _place(f, pill, (W - pill.width) // 2, 1600 - pad)
    img = f.convert("RGB")
    if path:
        img.save(path, quality=95)
    return img


def make_full_poster(images, path=None) -> Image.Image:
    """Complete 1080x1920 ad image: brand, headline, the three services, features,
    rating + a real review, payment methods and the order button (TikTok-safe)."""
    from src.designer import icon_arrow_left
    logo, scenes = design_all(images)
    r = ShopRenderer(logo, scenes, scenes[-1].end)
    f = r._background(5.0)

    def centre(im, y):
        _place(f, im, (W - im.width) // 2, y)
        return y + im.height

    # brand lockup
    tile = logo_tile(logo, 84)
    word = txt(config.BRAND_NAME, "headline", 46, color=K["white"], align="left")
    lock = Image.new("RGBA", (tile.width + 18 + word.width, max(tile.height, word.height)), (0, 0, 0, 0))
    lock.alpha_composite(tile, (0, (lock.height - tile.height) // 2))
    lock.alpha_composite(word, (tile.width + 18, (lock.height - word.height) // 2))
    y = centre(lock, 130) + 26

    # headline + sub
    y = centre(txt("خدماتك الرقمية بدون تعب", "headline", 86, color=K["white"], align="center"), y) - 18
    y = centre(txt("تجربة شراء موثوقة وسريعة", "body", 44, color=K["white"], align="center"), y) + 44

    # three service cards (RTL: first on the right)
    services = [("gem", "اشتراكات رقمية"), ("rocket", "تعزيز السيرفرات"), ("controller", "خدمات الألعاب")]
    cw, ch, gap = 312, 318, 22
    x = (W + 3 * cw + 2 * gap) // 2
    for icon, name in services:
        card = Image.new("RGBA", (cw, ch), (*K["white"], 0))
        card.putalpha(rounded_mask((cw, ch), 34))
        art = product_art(icon, (cw - 28, 210))
        art.putalpha(rounded_mask(art.size, 24))
        card.alpha_composite(art, (14, 14))
        nm = txt(name, "headline", 34, align="center")
        card.alpha_composite(nm, ((cw - nm.width) // 2, 236))
        sh, pad = soft_shadow(card, blur=18, offset=10, opacity=0.3)
        x -= cw
        _place(f, sh, x - pad, y - pad)
        x -= gap
    y += ch + 40

    # features
    feats = ["دعم فني متواصل", "تفعيل سريع", "أسعار مناسبة"]
    pills = []
    for t in feats:
        lab = txt(t, "bold", 32, color=K["white"])
        ic = icon_check(40, bg=K["white"], fg=K["accent"])
        w, h = lab.width + ic.width + 44, 66
        p = Image.new("RGBA", (w, h), (*K["white"], 0))
        p.putalpha(rounded_mask((w, h), h // 2).point(lambda a: a * 50 // 255))
        p.alpha_composite(rounded_outline((w, h), h // 2, 2, (*K["white"], 170)))
        p.alpha_composite(ic, (w - ic.width - 14, (h - ic.height) // 2))
        p.alpha_composite(lab, (w - ic.width - 22 - lab.width, (h - lab.height) // 2 - 2))
        pills.append(p)
    total = sum(p.width for p in pills) + 14 * (len(pills) - 1)
    x = (W + total) // 2
    for p in pills:
        x -= p.width
        _place(f, p, x, y)
        x -= 14
    y += 66 + 44

    # rating + one real review
    rw, rh = W - 120, 290
    rc = Image.new("RGBA", (rw, rh), (*K["white"], 0))
    rc.putalpha(rounded_mask((rw, rh), 34))
    score = txt("5.0", "headline", 104)
    rc.alpha_composite(score, (rw - 40 - score.width, 4))
    st = stars(5, 34, 6)
    rc.alpha_composite(st, (rw - 40 - st.width, 4 + score.height - 18))
    cnt = txt("+100 تقييم", "body", 26, color=K["ink_soft"])
    rc.alpha_composite(cnt, (rw - 40 - cnt.width, 4 + score.height + 16))
    ImageDraw.Draw(rc).line((rw - 300, 40, rw - 300, rh - 40), fill=(*K["line"], 140), width=2)
    lab = txt("من تقييمات عملائنا", "bold", 28, color=K["ink_soft"])
    rc.alpha_composite(lab, (rw - 330 - lab.width, 36))
    quote = txt(config.SHOP_REVIEWS[0], "body", 36, max_width=rw - 380)
    rc.alpha_composite(quote, (rw - 330 - quote.width, 36 + lab.height - 6))
    sh, pad = soft_shadow(rc, blur=18, offset=10, opacity=0.3)
    _place(f, sh, 60 - pad, y - pad)
    y += rh + 44

    # payment methods
    y = centre(txt("طرق الدفع", "headline", 38, color=K["white"], align="center"), y) - 4
    pay = chips_rtl(config.SHOP_PAYMENTS, W - 120, fill=K["white"], ink=K["ink"])
    pay = pay.resize((int(pay.width * 1.2), int(pay.height * 1.2)), Image.LANCZOS)
    bb = pay.getchannel("A").getbbox()
    pay = pay.crop((bb[0], 0, bb[2], pay.height))
    y = centre(pay, y) + 54

    # order button + website
    bw, bh = 780, 150
    btn = linear_gradient((bw, bh), K["accent_2"], K["accent"], horizontal=True).convert("RGBA")
    btn.putalpha(rounded_mask((bw, bh), bh // 2))
    lab = txt("اطلب الآن", "headline", 62, color=K["white"])
    arrow = icon_arrow_left(58, K["white"])
    gw = lab.width + 24 + arrow.width
    bx = (bw - gw) // 2
    btn.alpha_composite(arrow, (bx, (bh - arrow.height) // 2))
    btn.alpha_composite(lab, (bx + arrow.width + 24, (bh - lab.height) // 2 - 4))
    btn.alpha_composite(rounded_outline((bw, bh), bh // 2, 3, (*K["white"], 170)))
    sh, pad = soft_shadow(btn, blur=24, offset=14, opacity=0.35)
    _place(f, sh, (W - bw) // 2 - pad, y - pad)
    y += bh + 16
    centre(txt(config.WEBSITE_LABEL, "headline", 46, color=K["white"], align="center"), y)

    img = f.convert("RGB")
    if path:
        img.save(path, quality=95)
    return img
