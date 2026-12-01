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
# Brand look (taken from the purple/magenta palette of fanoscript.com)
# --------------------------------------------------------------------------
COLORS = {
    "bg_top": (18, 8, 46),
    "bg_bottom": (58, 18, 120),
    "glow_1": (224, 64, 251),
    "glow_2": (98, 70, 255),
    "accent": (224, 64, 251),
    "accent_2": (124, 77, 255),
    "text": (255, 255, 255),
    "text_muted": (238, 232, 255),     # subtitles: near-white for contrast
    "panel": (16, 7, 40),              # dark glass panel behind text
    "shadow": (6, 0, 18),
    "check": (255, 255, 255),
}

# Readex Pro (OFL) – Arabic + Latin + digits. Static weights bundled in
# assets/fonts (generated from the official Google Fonts variable font).
FONTS = {
    "headline": FONTS_DIR / "ReadexPro-Bold.ttf",
    "title": FONTS_DIR / "ReadexPro-SemiBold.ttf",
    "bold": FONTS_DIR / "ReadexPro-SemiBold.ttf",
    "body": FONTS_DIR / "ReadexPro-Medium.ttf",
    "light": FONTS_DIR / "ReadexPro-Regular.ttf",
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
