"""Build the Fano Store TikTok ad end to end.

    python main.py                 # scrape (cached) -> design -> render
    python main.py --refresh       # re-download images from fanoscript.com
    python main.py --previews-only # only write output/previews/*.png
    python main.py --preview 5     # render only the first 5 seconds
    python main.py --concept light # bright "live design" ad -> output/tiktok_ad_light.mp4
    python main.py --concept shop  # phone shopping journey -> output/tiktok_ad_shop_safe.mp4
    python main.py --concept poster # the editorial poster built live -> output/tiktok_ad_poster.mp4
    python main.py --poster        # TikTok-safe still images -> output/poster_pro.jpg (+ simpler variants)
"""
import argparse
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config  # noqa: E402
from src import designer, light_ad, poster, poster_video, scraper, shop_ad, video_builder  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate the 1080x1920 TikTok ad for fanoscript.com")
    parser.add_argument("--refresh", action="store_true", help="re-download images even if cached")
    parser.add_argument("--previews-only", action="store_true", help="only render still previews")
    parser.add_argument("--preview", type=float, metavar="SECONDS", help="render only the first N seconds")
    parser.add_argument("--audio", type=Path, default=config.AUDIO_PATH, help="audio file (default: content.mp3)")
    parser.add_argument("--output", type=Path, default=None,
                        help="output mp4 path (default depends on --concept)")
    parser.add_argument("--poster", action="store_true", help="render the TikTok-safe still poster only")
    parser.add_argument("--shop-style", choices=["store", "safe"], default=config.SHOP_STYLE,
                        help="shop concept: store images & names, or TikTok-safe icons")
    parser.add_argument("--concept", choices=["classic", "light", "shop", "poster"], default="classic",
                        help="classic = dark purple ad; light = 'live design'; shop = phone shopping journey")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    log = logging.getLogger("main")

    images = scraper.scrape(force=args.refresh)
    log.info("Images: %s", ", ".join(f"{im.file}[{im.kind}]" for im in images))

    if args.poster:
        config.SHOP_STYLE = "safe"
        for name, fn in (("poster_pro.jpg", poster.make_pro_poster),
                         ("poster_full.jpg", shop_ad.make_full_poster), ("poster_shop.jpg", shop_ad.make_poster)):
            path = config.OUTPUT_DIR / name
            fn(images, path)
            log.info("Poster: %s", path)
        return 0

    if args.concept == "poster":
        config.SHOP_STYLE = "safe"
        audio = args.audio if args.audio != config.AUDIO_PATH else config.SHOP_AUDIO_PATH
        out = poster_video.build_poster_video(images, audio_path=audio,
                                              output_path=args.output or config.OUTPUT_DIR / "tiktok_ad_poster.mp4",
                                              preview_seconds=args.preview)
        log.info("Done: %s", out)
        return 0

    if args.concept == "shop":
        audio = args.audio if args.audio != config.AUDIO_PATH else config.SHOP_AUDIO_PATH
        config.SHOP_STYLE = args.shop_style
        default_out = config.SHOP_OUTPUT_VIDEO if args.shop_style == "store" else config.SHOP_SAFE_OUTPUT_VIDEO
        out = shop_ad.build_shop_video(images, audio_path=audio,
                                       output_path=args.output or default_out,
                                       preview_seconds=args.preview, previews_only=args.previews_only)
        if out:
            log.info("Done: %s", out)
        return 0

    if args.concept == "light":
        out = light_ad.build_light_video(images, audio_path=args.audio,
                                         output_path=args.output or config.LIGHT_OUTPUT_VIDEO,
                                         preview_seconds=args.preview, previews_only=args.previews_only)
        if out:
            log.info("Done: %s", out)
        return 0

    background, chrome, scenes = designer.design_all(images)
    for p in designer.save_previews(background, chrome, scenes):
        log.info("Preview: %s", p.relative_to(ROOT))
    if args.previews_only:
        return 0

    out = video_builder.build_video(background, chrome, scenes, audio_path=args.audio,
                                    output_path=args.output or config.OUTPUT_VIDEO,
                                    preview_seconds=args.preview)
    log.info("Done: %s", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
