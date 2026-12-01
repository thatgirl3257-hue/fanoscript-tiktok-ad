"""Download the real images used on fanoscript.com.

The images are saved (as PNG) into ``assets/images`` together with a
``manifest.json`` that classifies each one as:

* ``banner`` – wide promotional banners (aspect ratio >= 2)
* ``logo``   – images with a transparent background (the white "F" mark)
* ``square`` – everything else

Duplicates (the same logo served from several URLs) are removed with a
small perceptual hash. If the site cannot be reached, the existing cache
is reused so the video can still be built offline.
"""
from __future__ import annotations

import io
import json
import logging
from dataclasses import asdict, dataclass
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from PIL import Image

import config

log = logging.getLogger(__name__)

IMAGE_ATTRS = ("src", "data-src", "data-lazy-src", "data-original")
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".gif")


@dataclass
class ScrapedImage:
    file: str      # file name inside IMAGES_DIR
    url: str
    kind: str      # banner | logo | square
    width: int
    height: int


# --------------------------------------------------------------------------
# HTML parsing
# --------------------------------------------------------------------------
def _session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": config.USER_AGENT, "Accept-Language": "ar,en;q=0.8"})
    return s


def _looks_like_image(url: str) -> bool:
    path = urlparse(url).path.lower()
    return path.endswith(IMAGE_EXTS) or "imgur.com" in url


def extract_image_urls(html: str, base_url: str) -> list[str]:
    """Return image URLs in page order, without duplicates or placeholders."""
    soup = BeautifulSoup(html, "html.parser")
    found: list[str] = []

    for meta in soup.find_all("meta"):
        if meta.get("property") in ("og:image", "twitter:image") and meta.get("content"):
            found.append(meta["content"])

    for img in soup.find_all(["img", "source"]):
        for attr in IMAGE_ATTRS:
            if img.get(attr):
                found.append(img[attr])
        srcset = img.get("srcset") or img.get("data-srcset")
        if srcset:
            # take the last (largest) candidate
            found.append(srcset.split(",")[-1].strip().split(" ")[0])

    urls: list[str] = []
    seen: set[str] = set()
    for raw in found:
        url = urljoin(base_url, raw.strip())
        low = url.lower()
        if url in seen or not url.startswith("http"):
            continue
        if any(bad in low for bad in config.IMAGE_URL_BLOCKLIST):
            continue
        if not _looks_like_image(url):
            continue
        seen.add(url)
        urls.append(url)
    return urls


def extract_page_text(html: str) -> dict[str, str]:
    """Title and description of the store (handy for writing ad copy)."""
    soup = BeautifulSoup(html, "html.parser")

    def meta(prop: str) -> str:
        tag = soup.find("meta", attrs={"property": prop}) or soup.find("meta", attrs={"name": prop})
        return (tag.get("content") or "").strip() if tag else ""

    return {
        "title": meta("og:title") or (soup.title.string.strip() if soup.title and soup.title.string else ""),
        "description": meta("og:description") or meta("description"),
    }


# --------------------------------------------------------------------------
# Image helpers
# --------------------------------------------------------------------------
def _classify(img: Image.Image) -> str:
    w, h = img.size
    if w / h >= 2.0:
        return "banner"
    if img.mode == "RGBA":
        alpha = img.getchannel("A")
        transparent = sum(alpha.histogram()[:16]) / (w * h)
        if transparent > 0.15:
            return "logo"
    return "square"


def _ahash(img: Image.Image) -> int:
    """8x8 average hash – identical-looking images get the same value."""
    small = img.convert("RGBA")
    bg = Image.new("RGBA", small.size, (128, 128, 128, 255))
    small = Image.alpha_composite(bg, small).convert("L").resize((8, 8), Image.LANCZOS)
    px = list(small.getdata())
    avg = sum(px) / len(px)
    return sum(1 << i for i, p in enumerate(px) if p > avg)


def _hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------
def load_manifest() -> list[ScrapedImage]:
    if not config.MANIFEST_PATH.exists():
        return []
    data = json.loads(config.MANIFEST_PATH.read_text(encoding="utf-8"))
    images = [ScrapedImage(**item) for item in data.get("images", [])]
    return [im for im in images if (config.IMAGES_DIR / im.file).exists()]


def scrape(url: str = config.SOURCE_URL, force: bool = False) -> list[ScrapedImage]:
    """Download the site's images into IMAGES_DIR and return the manifest."""
    config.IMAGES_DIR.mkdir(parents=True, exist_ok=True)

    cached = load_manifest()
    if cached and not force:
        log.info("Using %d cached images (run with --refresh to re-download)", len(cached))
        return cached

    session = _session()
    try:
        resp = session.get(url, timeout=config.REQUEST_TIMEOUT)
        resp.raise_for_status()
    except requests.RequestException as exc:
        if cached:
            log.warning("Could not reach %s (%s) – using cached images", url, exc)
            return cached
        raise RuntimeError(f"Could not download {url}: {exc}") from exc

    html = resp.text
    urls = extract_image_urls(html, url)
    log.info("Found %d candidate images on %s", len(urls), url)

    images: list[ScrapedImage] = []
    hashes: list[int] = []
    for src in urls:
        try:
            r = session.get(src, timeout=config.REQUEST_TIMEOUT)
            r.raise_for_status()
            img = Image.open(io.BytesIO(r.content))
            img.load()
        except Exception as exc:  # network or decode error – skip that image
            log.warning("Skipping %s: %s", src, exc)
            continue

        img = img.convert("RGBA") if img.mode in ("RGBA", "LA", "P") else img.convert("RGB")
        if min(img.size) < config.MIN_IMAGE_SIDE:
            continue
        h = _ahash(img)
        if any(_hamming(h, other) <= 4 for other in hashes):
            continue  # same picture served from another URL
        hashes.append(h)

        name = f"img_{len(images):02d}.png"
        img.save(config.IMAGES_DIR / name, optimize=True)
        item = ScrapedImage(name, src, _classify(img), img.width, img.height)
        images.append(item)
        log.info("Saved %s  [%s %dx%d]", name, item.kind, item.width, item.height)

    if not images:
        raise RuntimeError("No usable images were found on the page.")

    manifest = {
        "source": url,
        "page": extract_page_text(html),
        "images": [asdict(im) for im in images],
    }
    config.MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return images


def pick_image(images: list[ScrapedImage], kind: str, index: int = 0) -> ScrapedImage | None:
    """n-th image of a kind, falling back to any image if that kind is missing."""
    same = [im for im in images if im.kind == kind]
    pool = same or images
    if not pool:
        return None
    return pool[index % len(pool)]


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    for im in scrape(force=True):
        print(im)
