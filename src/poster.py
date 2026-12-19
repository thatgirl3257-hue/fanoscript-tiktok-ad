"""Editorial ad poster (1080x1920) – designed like a human art director would.

Principles: strong type hierarchy over decoration, an asymmetric right-aligned
grid, two colour blocks split by a hard edge, ONE hero visual (the phone,
tilted and cropped across the split), numbered list with hairline rules
instead of cards/pills, payment methods as a typeset line, and a single
accent colour (gem pink) used only for the order button and the selection
box borrowed from the user's reference lettering.

TikTok-safe: no third-party names or logos.

    python main.py --poster        # -> output/poster_pro.jpg
"""
from __future__ import annotations

import random

from PIL import Image, ImageDraw

import config
from src.banners import logo_tile, text_img
from src.designer import _place, icon_arrow_left, icon_star, rounded_mask, soft_shadow
from src import shop_ad

W, H = config.WIDTH, config.HEIGHT
P = {k: config.hex_rgb(v) for k, v in config.PALETTE.items()}
M = 72                       # outer margin
SPLIT = 1000                 # purple block / white block edge
RIGHT = W - M


def t(text, role, size, color, max_width=None, align="right", tight=False):
    """Typeset text cropped to its ink (tight=True also crops vertically)."""
    im = text_img(text, role, size, color=color, max_width=max_width, align=align, shadow=False)
    bb = im.getchannel("A").getbbox()
    if not bb:
        return im
    return im.crop((bb[0], bb[1], bb[2], bb[3])) if tight else im.crop((bb[0], 0, bb[2], im.height))


def hline(f: Image.Image, x0, y, x1, color, alpha=255, width=2):
    """Hairline rule composited with real transparency."""
    layer = Image.new("RGBA", (x1 - x0, width), (*color, alpha))
    f.alpha_composite(layer, (x0, y))


def grain(size, strength=10, seed=11) -> Image.Image:
    w, h = size
    rnd = random.Random(seed)
    small = Image.new("L", (w // 2, h // 2))
    small.putdata([rnd.randint(0, strength) for _ in range(small.width * small.height)])
    g = Image.new("RGBA", (w, h), (*P["white"], 0))
    g.putalpha(small.resize((w, h), Image.NEAREST))
    return g


def selection(word: Image.Image, size: int, with_text: bool = True):
    """Reference 'selected text' box: soft fill, pink side rules, two handle dots.

    Returns (image, dx, dy): where to put the *word image's* top-left relative to
    the box image, so text and box can also be animated separately.
    """
    bb = word.getchannel("A").point(lambda a: 255 if a > 60 else 0).getbbox()
    g = word.crop(bb)
    px, py = int(size * 0.14), int(size * 0.06)
    bw, bh = g.width + 2 * px, g.height + 2 * py
    rule, dot, ext = max(3, size // 45), max(8, size // 13), int(size * 0.12)
    out = Image.new("RGBA", (bw + 2 * dot, bh + 2 * (ext + dot)), (0, 0, 0, 0))
    x0, y0 = dot, ext + dot
    out.alpha_composite(Image.new("RGBA", (bw, bh), (*P["light_lilac"], 60)), (x0, y0))
    if with_text:
        out.alpha_composite(g, (x0 + px, y0 + py))
    d = ImageDraw.Draw(out)
    d.rectangle((x0 - rule // 2, y0 - ext, x0 + rule // 2, y0 + bh), fill=(*P["gem_pink"], 255))
    d.rectangle((x0 + bw - rule // 2, y0, x0 + bw + rule // 2, y0 + bh + ext), fill=(*P["gem_pink"], 255))
    s = 4
    big = Image.new("RGBA", (out.width * s, out.height * s), (0, 0, 0, 0))
    bd = ImageDraw.Draw(big)
    for cx, cy in ((x0, y0 - ext), (x0 + bw, y0 + bh + ext)):
        bd.ellipse(((cx - dot) * s, (cy - dot) * s, (cx + dot) * s, (cy + dot) * s), fill=(*P["gem_pink"], 255))
    out.alpha_composite(big.resize(out.size, Image.LANCZOS))
    return out, x0 + px - bb[0], y0 + py - bb[1]


PHONE_SCALE, PHONE_POS, PHONE_TILT = 0.6, (-120, 600), 9


def phone_state(images, items: int = 3, done: bool = False) -> Image.Image:
    """The shop phone on its cart screen with ``items`` products (tilted, scaled)."""
    logo, scenes = shop_ad.design_all(images)
    r = shop_ad.ShopRenderer(logo, scenes, scenes[-1].end)
    products = [sp for sp in shop_ad.shop_scenes() if sp["kind"] == "product"]
    screen = shop_ad.checkout_screen(products[:items], images, done)
    scr = Image.new("RGBA", (shop_ad.SW, shop_ad.SH), (*P["white"], 255))
    scr.alpha_composite(screen)
    if not done:
        scr.alpha_composite(Image.new("RGBA", (shop_ad.SW, shop_ad.TOPBAR), (*P["white"], 240)))
        scr.alpha_composite(r._topbar(items, 0.0))
    phone = Image.new("RGBA", (shop_ad.PW, shop_ad.PH), (0, 0, 0, 0))
    hole = Image.new("RGBA", scr.size, (0, 0, 0, 0))
    hole.paste(scr, (0, 0), r.hole)
    phone.alpha_composite(hole, (shop_ad.BEZEL, shop_ad.BEZEL))
    phone.alpha_composite(r.frame)
    phone, _ = soft_shadow(phone, blur=40, offset=34, opacity=0.45)
    phone = phone.rotate(PHONE_TILT, expand=True, resample=Image.BICUBIC)
    return phone.resize((int(phone.width * PHONE_SCALE), int(phone.height * PHONE_SCALE)), Image.LANCZOS)


def phone_hero(images) -> Image.Image:
    return phone_state(images, 3, False)


def _rule(x0, x1, color, alpha=255, width=2) -> Image.Image:
    return Image.new("RGBA", (x1 - x0, width), (*color, alpha))


def backgrounds():
    """(top purple block W x SPLIT, bottom lilac block W x (H - SPLIT))."""
    ramp = Image.linear_gradient("L").resize((W, SPLIT))
    top = Image.composite(Image.new("RGBA", (W, SPLIT), (*P["ground_deep"], 255)),
                          Image.new("RGBA", (W, SPLIT), (*P["ground_mid"], 255)), ramp)
    top.alpha_composite(grain((W, SPLIT)))
    low = Image.new("RGBA", (W, H - SPLIT), (*P["white"], 255))
    low.alpha_composite(Image.new("RGBA", (W, H - SPLIT), (*P["light_lilac"], 38)))
    return top, low


def build_layers(images) -> dict:
    """Every element of the poster as name -> (image, x, y), in paint order."""
    L = {}
    logo, _ = shop_ad.design_all(images)
    tile = logo_tile(logo, 64)
    name = t(config.BRAND_NAME, "headline", 34, P["white"], align="left")
    L["tile"] = (tile, RIGHT - tile.width, 96)
    L["brand"] = (name, RIGHT - tile.width - 16 - name.width, 96 + (64 - name.height) // 2)
    lab = t("fanoscript.com", "body", 28, P["light_lilac"], align="left")
    L["top_url"] = (lab, M, 96 + (64 - lab.height) // 2)
    L["top_rule"] = (_rule(M, RIGHT, P["star_soft"], 90), M, 190)

    y = 262
    l1 = t("خدماتك", "display", 168, P["white"], tight=True)
    L["h1"] = (l1, RIGHT - l1.width, y)
    y += l1.height + 34
    l2 = t("الرقمية", "headline", 168, P["white"], tight=True)
    L["h2"] = (l2, RIGHT - l2.width, y)
    y += l2.height + 44
    l3 = t("بدون تعب.", "display", 140, P["white"], tight=True)
    box, dx, dy = selection(l3, 140, with_text=False)
    L["h3_box"] = (box, RIGHT - l3.width - dx, y - dy)
    L["h3"] = (l3, RIGHT - l3.width, y)
    y += l3.height + 64
    sub = t("تجربة شراء موثوقة وسريعة", "light", 38, P["light_lilac"])
    L["sub"] = (sub, RIGHT - sub.width, y)

    L["phone"] = (phone_hero(images), *PHONE_POS)

    colx = 560
    y = SPLIT + 56
    small = t("ما نقدمه", "headline", 28, P["brand_purple"])
    L["list_label"] = (small, RIGHT - small.width, y)
    y += small.height + 10
    for i, item in enumerate(["اشتراكات رقمية", "تعزيز السيرفرات", "خدمات الألعاب"], 1):
        L[f"rule{i}"] = (_rule(colx, RIGHT, P["ground_deep"], 40), colx, y)
        txt = t(item, "headline", 46, P["ground_deep"])
        L[f"item{i}"] = (txt, RIGHT - txt.width, y + 18)
        L[f"num{i}"] = (t(f"0{i}", "light", 34, P["gem_pink"], align="left"), colx, y + 26)
        y += 92
    L["rule4"] = (_rule(colx, RIGHT, P["ground_deep"], 40), colx, y)
    y += 30

    star = icon_star(34, P["star_violet"])
    score = t("5.0", "headline", 46, P["ground_deep"], align="left")
    cnt = t("من +100 تقييم", "body", 28, P["brand_purple"])
    L["count"] = (cnt, RIGHT - cnt.width, y + 12)
    L["score"] = (score, RIGHT - cnt.width - 16 - score.width, y)
    L["star"] = (star, RIGHT - cnt.width - 16 - score.width - 10 - star.width, y + 22)
    y += score.height + 6
    quote = t(config.SHOP_REVIEWS[0], "light", 32, P["ground_deep"], max_width=RIGHT - M - 30)
    L["quote_bar"] = (Image.new("RGBA", (4, quote.height - 22), (*P["gem_pink"], 255)), RIGHT - 4, y + 8)
    L["quote"] = (quote, RIGHT - 22 - quote.width, y)

    y = 1660
    L["foot_rule"] = (_rule(M, RIGHT, P["ground_deep"], 40), M, y)
    pay_lab = t("طرق الدفع", "headline", 26, P["brand_purple"])
    L["pay_label"] = (pay_lab, RIGHT - pay_lab.width, y + 20)
    pay = t("  ·  ".join(config.SHOP_PAYMENTS), "body", 28, P["ground_deep"])
    L["pay"] = (pay, RIGHT - pay_lab.width - 24 - pay.width, y + 18)

    bw, bh = 420, 104
    btn = Image.new("RGBA", (bw, bh), (*P["gem_pink"], 0))
    btn.putalpha(rounded_mask((bw, bh), 20))
    bl = t("اطلب الآن", "headline", 46, P["white"])
    ar = icon_arrow_left(44, P["white"])
    gx = (bw - bl.width - 18 - ar.width) // 2
    btn.alpha_composite(ar, (gx, (bh - ar.height) // 2))
    btn.alpha_composite(bl, (gx + ar.width + 18, (bh - bl.height) // 2 - 3))
    by = 1752
    L["button"] = (btn, RIGHT - bw, by)
    url = t(config.WEBSITE_LABEL, "headline", 40, P["ground_deep"], align="left")
    L["url"] = (url, M, by + 6)
    perks = t("تفعيل سريع · دعم فني متواصل · أسعار مناسبة", "body", 26, P["brand_purple"], align="left")
    L["perks"] = (perks, M, by + 6 + url.height - 12)
    return L


def make_pro_poster(images, path=None) -> Image.Image:
    f = Image.new("RGBA", (W, H), (*P["white"], 255))
    top, low = backgrounds()
    f.alpha_composite(top)
    f.alpha_composite(low, (0, SPLIT))
    for img, x, y in build_layers(images).values():
        _place(f, img, x, y)
    img = f.convert("RGB")
    if path:
        img.save(path, quality=95)
    return img
