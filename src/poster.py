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


def selection(word: Image.Image, size: int) -> Image.Image:
    """Reference 'selected text' box: soft fill, pink side rules, two handle dots."""
    bb = word.getchannel("A").point(lambda a: 255 if a > 60 else 0).getbbox()
    g = word.crop(bb)
    px, py = int(size * 0.14), int(size * 0.06)
    bw, bh = g.width + 2 * px, g.height + 2 * py
    rule, dot, ext = max(3, size // 45), max(8, size // 13), int(size * 0.12)
    out = Image.new("RGBA", (bw + 2 * dot, bh + 2 * (ext + dot)), (0, 0, 0, 0))
    x0, y0 = dot, ext + dot
    out.alpha_composite(Image.new("RGBA", (bw, bh), (*P["light_lilac"], 60)), (x0, y0))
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


def phone_hero(images) -> Image.Image:
    """The shop phone showing the cart (services + payment methods), tilted."""
    logo, scenes = shop_ad.design_all(images)
    r = shop_ad.ShopRenderer(logo, scenes, scenes[-1].end)
    checkout = next(s for s in scenes if s.kind == "checkout")
    scr = Image.new("RGBA", (shop_ad.SW, shop_ad.SH), (*P["white"], 255))
    scr.alpha_composite(checkout.screen)
    scr.alpha_composite(Image.new("RGBA", (shop_ad.SW, shop_ad.TOPBAR), (*P["white"], 240)))
    scr.alpha_composite(r._topbar(3, 0.0))
    phone = Image.new("RGBA", (shop_ad.PW, shop_ad.PH), (0, 0, 0, 0))
    hole = Image.new("RGBA", scr.size, (0, 0, 0, 0))
    hole.paste(scr, (0, 0), r.hole)
    phone.alpha_composite(hole, (shop_ad.BEZEL, shop_ad.BEZEL))
    phone.alpha_composite(r.frame)
    phone, _ = soft_shadow(phone, blur=40, offset=34, opacity=0.45)
    return phone.rotate(9, expand=True, resample=Image.BICUBIC)


def make_pro_poster(images, path=None) -> Image.Image:
    f = Image.new("RGBA", (W, H), (*P["white"], 255))
    # top block: deep purple with a quiet vertical tone shift, hard edge at SPLIT
    top = Image.linear_gradient("L").resize((W, SPLIT))
    block = Image.composite(Image.new("RGBA", (W, SPLIT), (*P["ground_deep"], 255)),
                            Image.new("RGBA", (W, SPLIT), (*P["ground_mid"], 255)), top)
    f.alpha_composite(block)
    f.alpha_composite(grain((W, SPLIT)))
    # bottom block: off-white tinted with lilac
    low = Image.new("RGBA", (W, H - SPLIT), (*P["light_lilac"], 38))
    f.alpha_composite(low, (0, SPLIT))

    logo, _ = shop_ad.design_all(images)
    # --- brand lockup (top right) + small label (top left)
    tile = logo_tile(logo, 64)
    name = t(config.BRAND_NAME, "headline", 34, P["white"], align="left")
    _place(f, tile, RIGHT - tile.width, 96)
    _place(f, name, RIGHT - tile.width - 16 - name.width, 96 + (64 - name.height) // 2)
    lab = t("fanoscript.com", "body", 28, P["light_lilac"], align="left")
    _place(f, lab, M, 96 + (64 - lab.height) // 2)
    hline(f, M, 190, RIGHT, P["star_soft"], 90)

    # --- hero headline: mixed weights, right aligned, the last line selected
    y = 262
    l1 = t("خدماتك", "display", 168, P["white"], tight=True)
    _place(f, l1, RIGHT - l1.width, y)
    y += l1.height + 34
    l2 = t("الرقمية", "headline", 168, P["white"], tight=True)
    _place(f, l2, RIGHT - l2.width, y)
    y += l2.height + 44
    l3 = t("بدون تعب.", "display", 140, P["white"], tight=True)
    sel, ox, oy = selection(l3, 140)
    _place(f, sel, RIGHT - l3.width - ox, y - oy)
    y += l3.height + 64
    sub = t("تجربة شراء موثوقة وسريعة", "light", 38, P["light_lilac"])
    _place(f, sub, RIGHT - sub.width, y)

    # --- hero visual: phone tilted, cropped by the left edge, crossing the split
    ph = phone_hero(images)
    ph = ph.resize((int(ph.width * 0.6), int(ph.height * 0.6)), Image.LANCZOS)
    _place(f, ph, -120, 600)

    # --- services: numbered list with hairline rules (right column)
    colx = 560
    y = SPLIT + 56
    small = t("ما نقدمه", "headline", 28, P["brand_purple"])
    _place(f, small, RIGHT - small.width, y)
    y += small.height + 10
    d = ImageDraw.Draw(f)
    for i, item in enumerate(["اشتراكات رقمية", "تعزيز السيرفرات", "خدمات الألعاب"], 1):
        hline(f, colx, y, RIGHT, P["ground_deep"], 40)
        num = t(f"0{i}", "light", 34, P["gem_pink"], align="left")
        txt = t(item, "headline", 46, P["ground_deep"])
        _place(f, txt, RIGHT - txt.width, y + 18)
        _place(f, num, colx, y + 26)
        y += 92
    hline(f, colx, y, RIGHT, P["ground_deep"], 40)
    y += 30

    # --- rating + one real review
    star = icon_star(34, P["star_violet"])
    score = t("5.0", "headline", 46, P["ground_deep"], align="left")
    cnt = t("من +100 تقييم", "body", 28, P["brand_purple"])
    _place(f, cnt, RIGHT - cnt.width, y + 12)
    _place(f, score, RIGHT - cnt.width - 16 - score.width, y)
    _place(f, star, RIGHT - cnt.width - 16 - score.width - 10 - star.width, y + 22)
    y += score.height + 6
    quote = t(config.SHOP_REVIEWS[0], "light", 32, P["ground_deep"], max_width=RIGHT - M - 30)
    d.rectangle((RIGHT - 4, y + 8, RIGHT, y + quote.height - 14), fill=(*P["gem_pink"], 255))
    _place(f, quote, RIGHT - 22 - quote.width, y)

    # --- full-width footer: payment methods line, CTA row
    y = 1660
    hline(f, M, y, RIGHT, P["ground_deep"], 40)
    pay_lab = t("طرق الدفع", "headline", 26, P["brand_purple"])
    _place(f, pay_lab, RIGHT - pay_lab.width, y + 20)
    pay = t("  ·  ".join(config.SHOP_PAYMENTS), "body", 28, P["ground_deep"])
    _place(f, pay, RIGHT - pay_lab.width - 24 - pay.width, y + 18)

    bw, bh = 420, 104
    btn = Image.new("RGBA", (bw, bh), (*P["gem_pink"], 0))
    btn.putalpha(rounded_mask((bw, bh), 20))
    bl = t("اطلب الآن", "headline", 46, P["white"])
    ar = icon_arrow_left(44, P["white"])
    gx = (bw - bl.width - 18 - ar.width) // 2
    btn.alpha_composite(ar, (gx, (bh - ar.height) // 2))
    btn.alpha_composite(bl, (gx + ar.width + 18, (bh - bl.height) // 2 - 3))
    by = 1752
    _place(f, btn, RIGHT - bw, by)
    perks = t("تفعيل سريع · دعم فني متواصل · أسعار مناسبة", "body", 26, P["brand_purple"], align="left")
    url = t(config.WEBSITE_LABEL, "headline", 40, P["ground_deep"], align="left")
    _place(f, url, M, by + 6)
    _place(f, perks, M, by + 6 + url.height - 12)

    img = f.convert("RGB")
    if path:
        img.save(path, quality=95)
    return img
