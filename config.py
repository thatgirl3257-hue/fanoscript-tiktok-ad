"""Central configuration for the Fano Store TikTok ad.

Everything you are likely to tweak lives here: paths, colors, fonts,
the scene list and its timings. Times are in seconds and are matched to
``content.mp3`` (see ``FIT_TIMINGS_TO_AUDIO``).
"""
from pathlib import Path

# --------------------------------------------------------------------------
# Paths (all absolute, resolved relative to this file so the project works
# no matter which directory you run it from)
# --------------------------------------------------------------------------
ROOT_DIR = Path(__file__).resolve().parent
ASSETS_DIR = ROOT_DIR / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
IMAGES_DIR = ASSETS_DIR / "images"          # scraped images (cache)
MANIFEST_PATH = IMAGES_DIR / "manifest.json"
OUTPUT_DIR = ROOT_DIR / "output"
PREVIEW_DIR = OUTPUT_DIR / "previews"        # one PNG per scene for review
OUTPUT_VIDEO = OUTPUT_DIR / "tiktok_ad.mp4"
AUDIO_PATH = ROOT_DIR / "content.mp3"

# --------------------------------------------------------------------------
# Source website
# --------------------------------------------------------------------------
SOURCE_URL = "https://fanoscript.com/"
REQUEST_TIMEOUT = 20
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
# URLs containing any of these are placeholders/avatars, not ad material.
IMAGE_URL_BLOCKLIST = ("s-empty", "avatar", "customer_profiles", "favicon", ".svg")
MIN_IMAGE_SIDE = 200  # px – ignore icons smaller than this

# --------------------------------------------------------------------------
# Video
# --------------------------------------------------------------------------
WIDTH, HEIGHT = 1080, 1920
FPS = 30
VIDEO_CODEC = "libx264"
AUDIO_CODEC = "aac"
VIDEO_BITRATE = "8000k"
# True  -> scale every scene time so the last scene ends with content.mp3.
# False -> keep the times below as-is (they are measured from content.mp3);
#          the last scene is stretched/trimmed so the video ends exactly
#          when the audio ends.
FIT_TIMINGS_TO_AUDIO = False

# Motion (seconds)
ENTER_DURATION = 0.55     # each element's entrance
EXIT_DURATION = 0.32      # scene exit, finishes exactly on the scene boundary
STAGGER = 0.12            # extra delay between elements of the same scene
SWEEP_DURATION = 0.55     # light sweep that marks each scene change
KEN_BURNS = 0.045         # how much image cards slowly zoom during a scene

# TikTok safe zone: keep text & buttons away from the app's own UI
# (top bar, right-hand action icons, caption area at the bottom).
SAFE_TOP = 130
SAFE_BOTTOM = 1620
SAFE_SIDE = 90

# --------------------------------------------------------------------------
# Brand identity colors – the ONLY colors the design may use.
# (No pure/harsh black such as #0F0520, and no blue/cyan.)
# --------------------------------------------------------------------------
PALETTE = {
    # core identity (exclusive)
    "brand_purple": "#5520A8",   # بنفسجي الهوية
    "dark_purple": "#502985",    # بنفسجي غامق
    "magenta": "#943999",        # ماجنتا
    "light_lilac": "#D8ADE3",    # ليلكي فاتح
    "gem_pink": "#F23CD2",       # وردي الجواهر: marketing bar, buttons, alerts, prices
    "white": "#FFFFFF",
    # depth & light (royal purple)
    "ground_deep": "#240F5F",    # backgrounds
    "ground_mid": "#3B158A",
    "light_violet": "#6E2CF2",   # glows & highlights
    "light_soft": "#9D6BFF",
    "star_violet": "#7C3AED",    # stars, dividers, thin lines (never bright pink)
    "star_soft": "#A78BFA",
}


def hex_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


_P = {name: hex_rgb(h) for name, h in PALETTE.items()}

# Semantic roles used by the code – every value comes from PALETTE.
COLORS = {
    "bg_top": _P["ground_deep"],       # background gradient
    "bg_bottom": _P["ground_mid"],
    "bg_glow": _P["brand_purple"],
    "glow_1": _P["light_violet"],      # soft lights / card glow
    "glow_2": _P["light_soft"],
    "glow_3": _P["light_lilac"],
    "accent": _P["gem_pink"],          # CTA button, highlight badges, progress bar
    "accent_2": _P["magenta"],         # second stop of pink gradients
    "brand": _P["brand_purple"],       # logo tile, star badge
    "brand_dark": _P["dark_purple"],
    "text": _P["white"],
    "text_muted": _P["light_lilac"],   # subtitles
    "panel": _P["ground_deep"],        # glass panel behind text
    "shadow": _P["ground_deep"],       # shadows: deep purple, never black
    "check": _P["white"],
    "star": _P["light_lilac"],         # rating stars
    "line": _P["star_soft"],           # dividers / thin decorative lines
    "sparkle": _P["light_lilac"],      # dots & floating particles
    "outline": _P["white"],            # thin translucent borders
}

# Readex Pro (OFL) – Arabic + Latin + digits. Static weights bundled in
# assets/fonts (generated from the official Google Fonts variable font).
FONTS = {
    "headline": FONTS_DIR / "ReadexPro-Bold.ttf",
    "title": FONTS_DIR / "ReadexPro-SemiBold.ttf",
    "bold": FONTS_DIR / "ReadexPro-SemiBold.ttf",
    "body": FONTS_DIR / "ReadexPro-Medium.ttf",
    "light": FONTS_DIR / "ReadexPro-Regular.ttf",
    # thin, monoline display lettering for big titles
    "display": FONTS_DIR / "ReadexPro-ExtraLight.ttf",
    "display_light": FONTS_DIR / "ReadexPro-Light.ttf",
}

# Banner typography: IBM Plex Sans Arabic (OFL) – the closest open font to the
# reference lettering (thin monoline, rounded, flat extended final kaf).
# It ships the Arabic presentation forms, so it works with arabic-reshaper.
BANNER_FONTS = {
    "display": FONTS_DIR / "IBMPlexSansArabic-Light.ttf",
    "body": FONTS_DIR / "IBMPlexSansArabic-Regular.ttf",
    "light": FONTS_DIR / "IBMPlexSansArabic-Light.ttf",
    "bold": FONTS_DIR / "IBMPlexSansArabic-Medium.ttf",
    "headline": FONTS_DIR / "IBMPlexSansArabic-SemiBold.ttf",
}
FALLBACK_FONTS = [
    "/usr/share/fonts/truetype/readexpro/ReadexPro-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/tahomabd.ttf",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
]

BRAND_NAME = "Fano Store"
WEBSITE_LABEL = "fanoscript.com"

# --------------------------------------------------------------------------
# Scenes – edit text & timings here.
#
# kind:    "hero" (logo + title), "feature" (site image card + text),
#          "cta" (call to action button)
# image:   {"kind": "banner"|"logo"|"square", "index": n} picks the n-th
#          scraped image of that kind (see assets/images/manifest.json)
# focus_x: 0..1, horizontal point of the wide banner kept when it is
#          cropped into the card (0 = left, 0.5 = center, 1 = right)
# badge:   short highlight label pinned to the image card's corner
#          ("stars" draws a five-star rating badge)
# chips:   short selling points shown with a check icon
# start/end: seconds, synced with content.mp3
# --------------------------------------------------------------------------
SCENES = [
    {
        "kind": "hero",
        "start": 0.0,
        "end": 2.95,
        "image": {"kind": "logo", "index": 0},
        "title": "Fano Store",
        "subtitle": "خدمات رقمية موثوقة لديسكورد والترفيه",
        "chips": ["تفعيل فوري", "ضمان كامل", "دعم 24/7"],
    },
    {
        "kind": "feature",
        "start": 2.95,
        "end": 7.95,
        "image": {"kind": "banner", "index": 1},
        "focus_x": 0.5,
        "badge": "الأكثر طلباً",
        "title": "اشتراكات ديسكورد نيترو",
        "subtitle": "تفعيل فوري وضمان كامل المدة",
        "chips": ["تفعيل فوري", "ضمان كامل"],
    },
    {
        "kind": "feature",
        "start": 7.95,
        "end": 12.65,
        "image": {"kind": "banner", "index": 1},
        "focus_x": 0.88,
        "badge": "Server Boosts",
        "title": "بوستات السيرفر",
        "subtitle": "ارفع مستوى سيرفرك ببوستات مضمونة",
        "chips": ["تسليم سريع", "ضمان كامل"],
    },
    {
        "kind": "feature",
        "start": 12.65,
        "end": 15.85,
        "image": {"kind": "banner", "index": 2},
        "focus_x": 0.5,
        "badge": "Steam",
        "title": "خدمات ألعاب ستيم",
        "subtitle": "ألعاب أوف لاين بأسعار مميزة",
        "chips": ["أوف لاين", "أسعار مميزة"],
    },
    {
        "kind": "feature",
        "start": 15.85,
        "end": 23.7,
        "image": {"kind": "banner", "index": 0},
        "focus_x": 0.97,
        "badge": "stars",  # draws five vector stars
        "title": "ثقة عملائنا أولاً",
        "subtitle": "سريعين وأسلوب محترم جدًا",
        "chips": ["دعم 24/7", "موثق في منصة الأعمال"],
    },
    {
        "kind": "cta",
        "start": 23.7,
        "end": 26.04,
        "image": {"kind": "logo", "index": 0},
        "title": "خدماتك الرقمية بضغطة زر",
        "subtitle": "تفعيل فوري • دعم متواصل",
        "button": "اطلب الآن",
        "url": "fanoscript.com",
    },
]


# --------------------------------------------------------------------------
# "Live design" concept – a bright, light version of the ad
# (python main.py --concept light  ->  output/tiktok_ad_light.mp4)
#
# A white design canvas: a named cursor drags the reference's selection box
# over each key phrase and finally clicks "اطلب الآن". Same voice-over and
# scene timings as SCENES. Every color still comes from PALETTE.
# --------------------------------------------------------------------------
LIGHT_OUTPUT_VIDEO = OUTPUT_DIR / "tiktok_ad_light.mp4"
LIGHT_PREVIEW_DIR = OUTPUT_DIR / "previews_light"

LIGHT_COLORS = {
    "bg_top": _P["white"],
    "bg_bottom": _P["light_lilac"],
    "grid": _P["star_soft"],          # canvas grid lines
    "ink": _P["ground_deep"],         # main text
    "ink_soft": _P["brand_purple"],   # secondary text
    "accent": _P["gem_pink"],         # cursor, handles, button, progress
    "accent_2": _P["magenta"],
    "violet": _P["light_soft"],       # bright flat shapes, swipe band
    "lilac": _P["light_lilac"],
    "star": _P["star_violet"],        # rating stars (never pink)
    "card": _P["white"],
    "shadow": _P["brand_purple"],     # soft, low-opacity purple shadows
    "brand": _P["brand_purple"],
    "brand_dark": _P["dark_purple"],
    "on_accent": _P["white"],
}

# kicker = small line above the title; title = the phrase the cursor selects
LIGHT_SCENES = [
    {"kind": "hero", "start": 0.0, "end": 2.95,
     "title": "Fano Store", "subtitle": "خدمات رقمية موثوقة لديسكورد والترفيه",
     "chips": ["تفعيل فوري", "ضمان كامل", "دعم 24/7"]},
    {"kind": "feature", "start": 2.95, "end": 7.95,
     "image": {"kind": "banner", "index": 1}, "focus_x": 0.5, "tilt": -4, "badge": "الأكثر طلباً",
     "kicker": "اشتراكات", "title": "ديسكورد نيترو", "subtitle": "تفعيل فوري وضمان كامل المدة",
     "chips": ["تفعيل فوري", "ضمان كامل"]},
    {"kind": "feature", "start": 7.95, "end": 12.65,
     "image": {"kind": "banner", "index": 1}, "focus_x": 0.88, "tilt": 4,
     "kicker": "ارفع مستوى سيرفرك", "title": "بوستات السيرفر", "subtitle": "بوستات مضمونة وتسليم سريع",
     "chips": ["تسليم سريع", "ضمان كامل"]},
    {"kind": "feature", "start": 12.65, "end": 15.85,
     "image": {"kind": "banner", "index": 2}, "focus_x": 0.5, "tilt": -3,
     "kicker": "خدمات ألعاب", "title": "ستيم أوف لاين", "subtitle": "بأسعار مميزة"},
    # real customer reviews from fanoscript.com (quoted without names)
    {"kind": "reviews", "start": 15.85, "end": 23.7,
     "kicker": "ثقة عملائنا", "title": "أولاً",
     "reviews": ["سريعين وأسلوب محترم جدًا شكرًا فانو ستور",
                 "تجربة مو اخيرة، تعامل سلس وواضح ومضمون",
                 "فوق التقييم وسريييعيين"],
     "chips": ["دعم 24/7"]},
    {"kind": "cta", "start": 23.7, "end": 26.04,
     "kicker": "خدماتك الرقمية", "title": "بضغطة زر",
     "button": "اطلب الآن", "url": "fanoscript.com"},
]


# --------------------------------------------------------------------------
# "Your order in 26 seconds" concept – a shopping journey inside a phone
# (python main.py --concept shop  ->  output/tiktok_ad_shop.mp4)
# --------------------------------------------------------------------------
SHOP_OUTPUT_VIDEO = OUTPUT_DIR / "tiktok_ad_shop.mp4"
SHOP_PREVIEW_DIR = OUTPUT_DIR / "previews_shop"

SHOP_COLORS = {
    "bg_1": _P["gem_pink"],           # vivid gradient background
    "bg_2": _P["light_soft"],
    "bg_3": _P["brand_purple"],
    "headline": _P["white"],
    "sub": _P["white"],
    "screen": _P["white"],
    "screen_tint": _P["light_lilac"],
    "ink": _P["ground_deep"],
    "ink_soft": _P["brand_purple"],
    "accent": _P["gem_pink"],
    "accent_2": _P["magenta"],
    "done": _P["light_violet"],       # "added" state / success
    "frame": _P["dark_purple"],
    "star": _P["star_violet"],
    "line": _P["star_soft"],
    "white": _P["white"],
}

# Store payment methods, from the store's own settings on fanoscript.com
SHOP_PAYMENTS = ["مدى", "Apple Pay", "STC Pay", "بطاقة ائتمانية", "محفظة المتجر"]

# Real customer reviews from fanoscript.com (quoted without names)
SHOP_REVIEWS = [
    "سريعين وأسلوب محترم جدًا شكرًا فانو ستور",
    "تجربة مو اخيرة، تعامل سلس وواضح ومضمون",
    "فوق التقييم وسريييعيين",
    "ربي يسعدهم تعامل طيب وخدمه سريع",
]

# Soundtrack: voice-over (ElevenLabs, voice "Reem") + original music
# composed in tools/make_shop_audio.py (no copyrighted music).
AUDIO_DIR = ROOT_DIR / "audio"
SHOP_VOICE_PATH = AUDIO_DIR / "voice_shop.mp3"
SHOP_AUDIO_PATH = AUDIO_DIR / "content_shop.mp3"

# TikTok-safe copy: no third-party brand names or logos (Discord, Nitro,
# Steam…), no absolute claims ("the best", "100% guaranteed"), no pressure.
# Product visuals are drawn icons, not the site banners (they show logos).
# Timings follow the word timestamps of voice_shop.mp3; desc lines come
# from the store's own "about us" text.
SHOP_SCENES = [
    {"kind": "splash", "start": 0.0, "end": 3.8,
     "headline": "Fano Store", "sub": "خدماتك الرقمية بدون تعب"},
    {"kind": "product", "start": 3.8, "end": 7.7, "tap": 2.85, "icon": "gem",
     "headline": "اشتراكات رقمية", "sub": "تختارها وتضيفها بضغطة",
     "name": "الاشتراكات الرقمية", "tags": ["تفعيل سريع", "دعم متواصل"], "cart": "اشتراك رقمي",
     "desc": "تجربة شراء موثوقة وسريعة"},
    {"kind": "product", "start": 7.7, "end": 10.34, "tap": 1.55, "icon": "rocket",
     "headline": "تعزيز السيرفرات", "sub": "لسيرفرك ومجتمعك",
     "name": "خدمات تعزيز السيرفر", "tags": ["تسليم سريع", "موثوق"], "cart": "تعزيز سيرفر",
     "desc": "مع دعم فني متواصل"},
    {"kind": "product", "start": 10.34, "end": 12.9, "tap": 1.45, "icon": "controller",
     "headline": "خدمات الألعاب", "sub": "بأسعار مناسبة",
     "name": "خدمات الألعاب", "tags": ["أسعار مناسبة", "دعم فني"], "cart": "خدمة ألعاب",
     "desc": "بجودة عالية وأسعار تنافسية"},
    {"kind": "reviews", "start": 12.9, "end": 18.0,
     "headline": "تجارب عملائنا", "sub": "والدعم معك أول بأول"},
    {"kind": "checkout", "start": 18.0, "end": 22.32, "tap": 1.5,
     "headline": "اطلبها الحين", "sub": "fanoscript.com"},
]


# "store" = the store's own images and product names (Nitro, Boosts, Steam)
#           with the new voice-over and music – output/tiktok_ad_shop.mp4
# "safe"  = TikTok-safe: drawn icons, no third-party names or logos
#           – output/tiktok_ad_shop_safe.mp4
SHOP_STYLE = "safe"   # the store-image version received a TikTok warning
SHOP_SAFE_OUTPUT_VIDEO = OUTPUT_DIR / "tiktok_ad_shop_safe.mp4"

# Same story and timings as SHOP_SCENES (they follow voice_shop.mp3), with the
# store's banners and product names. Note: the banners show Discord/Steam
# logos, which TikTok may reject without the brand owner's authorisation.
SHOP_SCENES_STORE = [
    {"kind": "splash", "start": 0.0, "end": 3.8,
     "headline": "Fano Store", "sub": "متجرك للخدمات الرقمية"},
    {"kind": "product", "start": 3.8, "end": 7.7, "tap": 2.85,
     "headline": "ديسكورد نيترو", "sub": "تفعيل فوري وضمان كامل",
     "image": {"kind": "banner", "index": 1}, "focus_x": 0.5,
     "name": "اشتراكات ديسكورد نيترو", "tags": ["تفعيل فوري", "ضمان كامل المدة"], "cart": "نيترو",
     "desc": "تجربة شراء موثوقة وسريعة"},
    {"kind": "product", "start": 7.7, "end": 10.34, "tap": 1.55,
     "headline": "بوستات السيرفر", "sub": "ارفع مستوى سيرفرك",
     "image": {"kind": "banner", "index": 1}, "focus_x": 0.88,
     "name": "بوستات السيرفر", "tags": ["تسليم سريع", "مضمونة"], "cart": "بوستات",
     "desc": "مع دعم فني متواصل"},
    {"kind": "product", "start": 10.34, "end": 12.9, "tap": 1.45,
     "headline": "ألعاب ستيم", "sub": "أوف لاين بأسعار مميزة",
     "image": {"kind": "banner", "index": 2}, "focus_x": 0.5,
     "name": "خدمات ألعاب ستيم", "tags": ["أوف لاين", "أسعار مميزة"], "cart": "ستيم",
     "desc": "بجودة عالية وأسعار تنافسية"},
    {"kind": "reviews", "start": 12.9, "end": 18.0,
     "headline": "عملاؤنا يقولون", "sub": "ودعمنا معك 24/7"},
    {"kind": "checkout", "start": 18.0, "end": 22.32, "tap": 1.5,
     "headline": "اطلب الآن", "sub": "fanoscript.com"},
]
