"""The editorial poster, built live in a video synced to the voice-over.

Every element of poster_pro.jpg (src/poster.py build_layers) appears on the
word that names it in audio/content_shop.mp3 (word timestamps from the
ElevenLabs take): the headline word by word, the selection box drawn around
«بدون تعب.», the white block sliding up, the phone filling its cart item by
item, the rating counting up to 5.0, the review revealed, then the payment
line, the order button and the website. The final frame equals the poster.

    python main.py --concept poster   # -> output/tiktok_ad_poster.mp4
"""
from __future__ import annotations

import logging
import math

import numpy as np
from PIL import Image

import config
from src import poster
from src.designer import _place
from src.video_builder import (
    _alpha_lut, audio_duration, clamp, ease_in_out_sine, ease_out_back, ease_out_cubic, write_video,
)

log = logging.getLogger(__name__)
W, H, SPLIT = config.WIDTH, config.HEIGHT, poster.SPLIT
P = poster.P

# name: (start second, animation). Times follow the voice-over words.
TIMELINE = {
    "h1": (0.40, "rise"),            # «خدماتك» 0.44
    "h2": (0.88, "rise"),            # «الرقمية» 0.92
    "h3_box": (1.40, "wipe_rtl"),    # «بدون تعب» 1.44
    "h3": (1.50, "fade"),
    "top_rule": (2.40, "wipe_rtl"),  # «فانو ستور» 2.48
    "tile": (2.45, "pop"),
    "brand": (2.55, "rise"),
    "top_url": (2.75, "fade"),
    "sub": (3.10, "rise"),
    "phone": (3.75, "slide"),        # «اشتراكات» 3.84
    "list_label": (3.95, "fade"),
    "rule1": (3.95, "wipe_rtl"),
    "item1": (4.05, "rise"),
    "num1": (4.20, "fade"),
    "rule2": (7.70, "wipe_rtl"),     # «وخدمات تعزيز» 7.72
    "item2": (7.85, "rise"),
    "num2": (8.00, "fade"),
    "rule3": (10.35, "wipe_rtl"),    # «وخدمات للألعاب» 10.36
    "item3": (10.50, "rise"),
    "num3": (10.65, "fade"),
    "rule4": (10.90, "wipe_rtl"),
    "star": (12.95, "pop"),          # «عملاؤنا» 12.96
    "score": (12.95, "count"),
    "count": (13.40, "fade"),
    "quote_bar": (14.00, "grow"),    # «وقيّموا» 14.08
    "quote": (14.10, "wipe_rtl"),
    "perks": (15.90, "fade"),        # «وفريق الدعم» 15.52
    "foot_rule": (17.60, "wipe_rtl"),
    "pay_label": (17.75, "fade"),
    "pay": (17.85, "wipe_rtl"),
    "button": (18.05, "pop"),        # «اطلبها» 18.05
    "url": (19.40, "wipe_ltr"),      # «موقع فانو سكربت» 18.96–20.16
}
BLOCK_SLIDE = (3.50, 0.55)            # white block slides up
HERO = {"h1", "h2", "h3_box", "h3", "sub"}   # start centred, rise to the top with the block
HERO_DROP, HERO_RISE = 380, (3.20, 0.75)
CART_TIMES = [6.60, 8.25, 10.92]      # «للسلة», «تعزيز», «للألعاب»: an item lands in the cart
DONE_TIME = 20.45                     # «دوت كوم»: order placed on the phone
DUR = {"rise": 0.5, "fade": 0.45, "pop": 0.55, "slide": 0.75, "wipe_rtl": 0.6, "wipe_ltr": 0.9,
       "grow": 0.4, "count": 1.4}


def _fade(img: Image.Image, a: float) -> Image.Image:
    if a >= 0.995:
        return img
    img = img.copy()
    img.putalpha(img.getchannel("A").point(_alpha_lut(round(clamp(a) * 255))))
    return img


class PosterVideo:
    def __init__(self, images, duration: float):
        self.duration = duration
        self.layers = poster.build_layers(images)
        top, low = poster.backgrounds()
        # below the split the purple continues in the colour the top block ends with
        base = Image.new("RGBA", (W, H), (*P["ground_deep"], 255))
        base.alpha_composite(top)
        base.alpha_composite(poster.grain((W, H - SPLIT)), (0, SPLIT))
        self.base, self.low = base, low
        self.phones = [poster.phone_state(images, k, False) for k in range(4)]
        self.phone_done = poster.phone_state(images, 3, True)
        self.score_cache = {}

    # -- helpers -------------------------------------------------------------
    def _score(self, value: float) -> Image.Image:
        key = round(value, 1)
        if key not in self.score_cache:
            self.score_cache[key] = poster.t(f"{key:.1f}", "headline", 46, P["ground_deep"], align="left")
        return self.score_cache[key]

    @staticmethod
    def _hero_offset(t: float) -> int:
        start, dur = HERO_RISE
        return int(HERO_DROP * (1 - ease_in_out_sine((t - start) / dur)))

    def _draw(self, f: Image.Image, name: str, t: float) -> None:
        img, x, y = self.layers[name]
        if name in HERO:
            y += self._hero_offset(t)
        start, anim = TIMELINE[name]
        p = (t - start) / DUR[anim]
        if p <= 0:
            return
        e = ease_out_cubic(p)
        if anim == "rise":
            _place(f, _fade(img, clamp(p * 1.6)), x, int(y + 46 * (1 - e)))
        elif anim == "fade":
            _place(f, _fade(img, e), x, y)
        elif anim == "pop":
            s = 0.6 + 0.4 * ease_out_back(p)
            if name == "button" and p > 1:         # gentle pulse after it lands
                s *= 1 + 0.025 * math.sin(2 * math.pi * 1.2 * (t - start - DUR[anim]))
            w, h = max(1, int(img.width * s)), max(1, int(img.height * s))
            im = img.resize((w, h), Image.BILINEAR)
            _place(f, _fade(im, clamp(p * 2)), int(x + (img.width - w) / 2), int(y + (img.height - h) / 2))
        elif anim in ("wipe_rtl", "wipe_ltr"):
            k = ease_in_out_sine(p)
            rw = max(1, int(img.width * k))
            if anim == "wipe_rtl":
                _place(f, img.crop((img.width - rw, 0, img.width, img.height)), x + img.width - rw, y)
            else:
                _place(f, img.crop((0, 0, rw, img.height)), x, y)
        elif anim == "grow":
            rh = max(1, int(img.height * e))
            _place(f, img.crop((0, 0, img.width, rh)), x, y)
        elif anim == "count":
            sc = self._score(5.0 * ease_out_cubic(p))
            _place(f, sc, x + img.width - sc.width, y)

    def _phone(self, f: Image.Image, t: float) -> None:
        start, _ = TIMELINE["phone"]
        p = (t - start) / DUR["slide"]
        if p <= 0:
            return
        e = ease_out_cubic(p)
        items = sum(1 for c in CART_TIMES if t >= c)
        img = self.phone_done if t >= DONE_TIME else self.phones[items]
        changes = CART_TIMES + [DONE_TIME]
        last = max([c for c in changes if c <= t], default=-9)
        s = 1 + 0.03 * math.sin(math.pi * clamp((t - last) / 0.3)) if t - last < 0.3 else 1.0
        _, x, y = self.layers["phone"]
        x = int(x - 520 * (1 - e))
        y = int(y + 6 * math.sin(2 * math.pi * 0.3 * t))   # quiet float
        if s != 1.0:
            w, h = int(img.width * s), int(img.height * s)
            x += (img.width - w) // 2
            y += (img.height - h) // 2
            img = img.resize((w, h), Image.BILINEAR)
        _place(f, _fade(img, clamp(p * 2)), x, y)

    # -- frame ---------------------------------------------------------------
    def frame_at(self, t: float) -> Image.Image:
        f = self.base.copy()
        start, dur = BLOCK_SLIDE
        p = clamp((t - start) / dur)
        if p > 0:
            _place(f, self.low, 0, int(SPLIT + (H - SPLIT) * (1 - ease_in_out_sine(p))))
        for name in self.layers:
            if name == "phone":
                self._phone(f, t)
            elif name in TIMELINE:
                self._draw(f, name, t)
        return f

    def make_frame(self, t: float) -> np.ndarray:
        return np.asarray(self.frame_at(min(t, self.duration - 1e-3)).convert("RGB"))


def build_poster_video(images, audio_path=config.SHOP_AUDIO_PATH,
                       output_path=config.OUTPUT_DIR / "tiktok_ad_poster.mp4",
                       preview_seconds: float | None = None) -> str:
    audio_len = audio_duration(audio_path)
    duration = audio_len or 22.3
    v = PosterVideo(images, duration)
    render_len = min(duration, preview_seconds) if preview_seconds else duration
    return write_video(v.make_frame, render_len, audio_path, audio_len, output_path)
