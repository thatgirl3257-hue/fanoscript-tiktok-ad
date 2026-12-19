"""Offline tests: fonts, Arabic shaping, layout, timing sync and frames.

Run:  python -m unittest discover -s tests -v      (or: python -m pytest)
They use the cached images in assets/images if present, otherwise a
built-in fallback (no network needed).
"""
import colorsys
import sys
import unittest
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fontTools.ttLib import TTFont  # noqa: E402
from PIL import Image  # noqa: E402

import config  # noqa: E402
from src import designer, scraper, video_builder  # noqa: E402


def _all_scene_text() -> str:
    parts = [config.BRAND_NAME, config.WEBSITE_LABEL]
    for s in config.SCENES:
        parts += [s.get("title", ""), s.get("subtitle", ""), s.get("button", ""), s.get("url", "")]
        parts += s.get("chips", [])
        if s.get("badge") and s["badge"] != "stars":
            parts.append(s["badge"])
    return " ".join(p for p in parts if p)


class FontTests(unittest.TestCase):
    def test_readex_pro_is_the_primary_font(self):
        for role, path in config.FONTS.items():
            self.assertTrue(Path(path).exists(), f"missing font for {role}: {path}")
            self.assertIn("ReadexPro", Path(path).name)
            self.assertEqual(designer.font_path(role), str(path))

    def test_banner_fonts_cover_shaped_text(self):
        """IBM Plex Sans Arabic (banners) must contain every reshaped glyph."""
        from src import banners
        for role, path in config.BANNER_FONTS.items():
            self.assertTrue(Path(path).exists(), f"missing banner font {role}: {path}")
            self.assertIn("IBMPlexSansArabic", Path(path).name)
            self.assertEqual(banners.get_font(role, 20).path, str(path))
            cmap = TTFont(str(path)).getBestCmap()
            text = "من نحن سياساتنا طرق الدفع الشروط والأحكام التذكرة لا تُنا 0123 Fano Store"
            shaped = designer._reshaper.reshape(text)
            missing = {c for c in shaped if not c.isspace() and ord(c) not in cmap}
            self.assertFalse(missing, f"{Path(path).name} lacks {missing!r}")

    def test_every_shaped_glyph_exists_in_font(self):
        """All presentation forms, Latin letters and digits used must be in the font."""
        alphabet = "ءآأؤإئابةتثجحخدذرزسشصضطظعغفقكلمنهوىي"
        samples = [_all_scene_text(), "لا بلا لأ بلأ الله 0123456789 ABCxyz ٠١٢٣ ، ؟"]
        for ch in alphabet:
            samples += [ch, ch + "ب", "ب" + ch + "ب", "ب" + ch]
        for path in set(config.FONTS.values()):
            cmap = TTFont(str(path)).getBestCmap()
            for text in samples:
                shaped = designer._reshaper.reshape(text)
                missing = {c for c in shaped if not c.isspace() and ord(c) not in cmap}
                self.assertFalse(missing, f"{Path(path).name} lacks {missing!r} (from {text!r})")


class BrandColorTests(unittest.TestCase):
    ALLOWED = {config.hex_rgb(h) for h in config.PALETTE.values()}

    def test_palette_is_the_brand_identity(self):
        expected = {"#5520A8", "#502985", "#943999", "#D8ADE3", "#F23CD2", "#FFFFFF",
                    "#240F5F", "#3B158A", "#6E2CF2", "#9D6BFF", "#7C3AED", "#A78BFA"}
        self.assertEqual({h.upper() for h in config.PALETTE.values()}, expected)

    def test_every_role_uses_a_palette_color(self):
        for role, rgb in config.COLORS.items():
            self.assertIn(tuple(rgb), self.ALLOWED, f"COLORS[{role!r}] = {rgb} is not a brand color")

    def test_no_black_blue_or_cyan(self):
        for rgb in self.ALLOWED:
            r, g, b = rgb
            self.assertGreater(max(rgb), 0x5F - 1, f"{rgb} is too close to black")
            h, sat, _ = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
            if sat > 0.15:  # ignore white / greys
                self.assertFalse(170 <= h * 360 <= 250, f"{rgb} reads as blue/cyan (hue {h * 360:.0f}°)")
        self.assertNotIn(config.hex_rgb("#0F0520"), self.ALLOWED)

    def test_no_hardcoded_colors_in_source(self):
        """Drawing code must take colors from config.COLORS, not RGB literals."""
        import re
        patterns = [
            re.compile(r"(?:fill|outline|color|stroke_fill)\s*=\s*\(\s*\d+\s*,\s*\d+\s*,\s*\d+"),
            re.compile(r"linear_gradient\([^\n]*?,\s*\(\s*\d+\s*,\s*\d+\s*,\s*\d+"),
            re.compile(r"Image\.new\(\s*\"RGBA?\"\s*,[^\n]*?\(\s*(?!0\s*,\s*0\s*,\s*0)\d+\s*,\s*\d+\s*,\s*\d+"),
        ]
        for name in ("designer.py", "video_builder.py", "banners.py", "light_ad.py", "shop_ad.py", "poster.py", "poster_video.py"):
            src = (ROOT / "src" / name).read_text(encoding="utf-8")
            for pat in patterns:
                hit = pat.search(src)
                self.assertIsNone(hit, f"{name}: hardcoded color in {hit.group(0) if hit else ''!r}")


class LightConceptTests(unittest.TestCase):
    """The bright 'live design' ad (python main.py --concept light)."""

    @classmethod
    def setUpClass(cls):
        from src import light_ad
        cls.light_ad = light_ad
        cls.chrome, cls.scenes = light_ad.design_all(scraper.load_manifest())

    def test_light_colors_are_brand_colors(self):
        allowed = {config.hex_rgb(h) for h in config.PALETTE.values()}
        for role, rgb in config.LIGHT_COLORS.items():
            self.assertIn(tuple(rgb), allowed, f"LIGHT_COLORS[{role!r}] is not a brand color")

    def test_same_timings_as_classic(self):
        self.assertEqual([(s["start"], s["end"]) for s in config.LIGHT_SCENES],
                         [(s["start"], s["end"]) for s in config.SCENES])

    def test_layout_has_no_overlaps(self):
        for sc in self.scenes:
            self.assertEqual(self.light_ad.check_layout(sc, self.chrome), [], f"scene {sc.index + 1}")

    def test_every_scene_has_a_cursor_selection(self):
        for sc in self.scenes:
            self.assertTrue(any(it.anim == "wipe" for it in sc.items), f"scene {sc.index + 1}")
            self.assertGreaterEqual(len(sc.cursor), 3)
        self.assertTrue(any(k[3] for k in self.scenes[-1].cursor), "CTA must click the button")

    def test_frames_render(self):
        scenes, dur = self.light_ad.sync(self.scenes, None)
        r = self.light_ad.LightRenderer(self.chrome, scenes, dur)
        for t in (0.1, 1.0, scenes[1].start, scenes[4].start + 5, dur - 0.01):
            frame = r.make_frame(t)
            self.assertEqual(frame.shape, (config.HEIGHT, config.WIDTH, 3))
        self.assertGreater(frame.mean(), 150, "light concept should be bright")


class ShopConceptTests(unittest.TestCase):
    """'Your order in 26 seconds' (python main.py --concept shop)."""

    @classmethod
    def setUpClass(cls):
        from src import shop_ad
        cls.shop_ad = shop_ad
        cls.logo, cls.scenes = shop_ad.design_all(scraper.load_manifest())
        cls.store_specs = config.SHOP_SCENES_STORE

    def test_shop_colors_are_brand_colors(self):
        allowed = {config.hex_rgb(h) for h in config.PALETTE.values()}
        for role, rgb in config.SHOP_COLORS.items():
            self.assertIn(tuple(rgb), allowed, f"SHOP_COLORS[{role!r}] is not a brand color")

    def test_story_and_timings(self):
        kinds = [s.kind for s in self.scenes]
        self.assertEqual(kinds, ["splash", "product", "product", "product", "reviews", "checkout"])
        times = [(s["start"], s["end"]) for s in config.SHOP_SCENES]
        for (a0, a1), (b0, _) in zip(times, times[1:]):
            self.assertAlmostEqual(a1, b0)          # contiguous, no gaps

    def test_tiktok_safe_copy_and_audio(self):
        """No third-party brand names in on-screen copy; own soundtrack present."""
        banned = ["ديسكورد", "نيترو", "ستيم", "discord", "nitro", "steam", "الأفضل", "100%"]
        texts = []
        for sp in config.SHOP_SCENES:
            for key in ("headline", "sub", "name", "cart", "desc"):
                if sp.get(key):
                    texts.append(sp[key])
            texts += sp.get("tags", [])
        for t in texts:
            for word in banned:
                self.assertNotIn(word, t.lower(), f"{t!r} contains {word!r}")
        self.assertTrue(all("icon" in sp for sp in config.SHOP_SCENES if sp["kind"] == "product"))
        # both styles share the same timings and taps (they follow the same voice-over)
        self.assertEqual([(s["start"], s["end"], s.get("tap")) for s in config.SHOP_SCENES],
                         [(s["start"], s["end"], s.get("tap")) for s in config.SHOP_SCENES_STORE])
        if config.SHOP_AUDIO_PATH.exists():
            from src.video_builder import audio_duration
            self.assertAlmostEqual(audio_duration(config.SHOP_AUDIO_PATH),
                                   config.SHOP_SCENES[-1]["end"], delta=0.3)
        for sc in self.scenes:
            if sc.tap is not None:
                self.assertLess(sc.tap + 0.6, sc.duration, f"tap too late in scene {sc.index + 1}")

    def test_buttons_stay_in_safe_area(self):
        sm = self.shop_ad
        for y in (sm.BUTTON_Y, sm.BUTTON_Y + 40):
            self.assertLess(sm.SY + y + 108, config.SAFE_BOTTOM)

    def test_cart_counts_up_and_frames_render(self):
        scenes, dur = self.shop_ad.sync(self.scenes, None)
        r = self.shop_ad.ShopRenderer(self.logo, scenes, dur)
        self.assertEqual(len(r.taps), 3)
        for t in (0.2, scenes[1].start + 0.2, scenes[2].start + 3, scenes[4].start + 4, dur - 0.01):
            self.assertEqual(r.make_frame(t).shape, (config.HEIGHT, config.WIDTH, 3))


class PosterTests(unittest.TestCase):
    def test_poster_video_builds_to_the_poster(self):
        from src import poster_video
        orig = config.SHOP_STYLE
        config.SHOP_STYLE = "safe"
        try:
            v = poster_video.PosterVideo(scraper.load_manifest(), 22.3)
            self.assertEqual(v.make_frame(0.0).shape, (config.HEIGHT, config.WIDTH, 3))
            last = v.make_frame(22.29)
        finally:
            config.SHOP_STYLE = orig
        self.assertEqual(last.shape, (config.HEIGHT, config.WIDTH, 3))
        for name, (start, anim) in poster_video.TIMELINE.items():
            self.assertIn(name, v.layers)
            self.assertLess(start + poster_video.DUR[anim], 22.3, name)

    def test_pro_poster_renders(self):
        from src import poster
        orig = config.SHOP_STYLE
        config.SHOP_STYLE = "safe"
        try:
            img = poster.make_pro_poster(scraper.load_manifest())
        finally:
            config.SHOP_STYLE = orig
        self.assertEqual(img.size, (config.WIDTH, config.HEIGHT))


class BannerTests(unittest.TestCase):
    def test_banners_render_at_original_sizes(self):
        from src import banners
        images = scraper.load_manifest()
        logo = designer.load_image(designer.pick_image(images, "logo", 0)) if images else None
        for name, fn in banners.BANNERS.items():
            img = fn(logo)
            self.assertEqual(img.size, banners.EXPECTED_SIZES[name], name)
            self.assertGreater(img.convert("L").getextrema()[1], 200, f"{name} looks empty")


class ShapingTests(unittest.TestCase):
    def test_arabic_is_connected_and_rtl(self):
        out = designer.shape("اطلب الآن")
        self.assertTrue(all(0xFB50 <= ord(c) <= 0xFEFF for c in out if not c.isspace()))
        # display order is reversed: the first logical word ends up last
        self.assertEqual(out.split()[-1], designer.shape("اطلب"))

    def test_latin_and_digits_keep_their_order(self):
        out = designer.shape("دعم 24/7 على fanoscript.com")
        self.assertIn("24/7", out)
        self.assertIn("fanoscript.com", out)

    def test_render_text_draws_pixels(self):
        img = designer.render_text("خدمات ألعاب ستيم Steam 2026", "headline", 80)
        self.assertEqual(img.mode, "RGBA")
        self.assertIsNotNone(img.getchannel("A").getbbox())

    def test_long_text_respects_width_and_lines(self):
        img = designer.render_text("نص طويل جدا " * 12, "body", 60, max_width=500, max_lines=2, shadow=False)
        self.assertLessEqual(img.width, 500 + 48)


class LayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.images = scraper.load_manifest()
        cls.background, cls.chrome, cls.scenes = designer.design_all(cls.images)

    def test_no_overlaps_and_inside_safe_area(self):
        for sd in self.scenes:
            self.assertEqual(designer.check_layout(sd, self.chrome), [], f"scene {sd.index + 1}")

    def test_cta_has_button_and_url(self):
        cta = [s for s in self.scenes if s.kind == "cta"]
        self.assertTrue(cta)
        names = {l.name for l in cta[0].layers}
        self.assertTrue({"button", "url", "title"} <= names)

    def test_fallback_without_scraped_images(self):
        sd = designer.design_scene(0, config.SCENES[1], [])
        self.assertTrue(sd.layers)


class TimingTests(unittest.TestCase):
    def _scenes(self):
        return [designer.SceneDesign(i, "feature", s, e) for i, (s, e) in
                enumerate([(0, 3), (3, 7), (7, 10)])]

    def test_fixed_timings_end_with_audio(self):
        orig = config.FIT_TIMINGS_TO_AUDIO
        config.FIT_TIMINGS_TO_AUDIO = False
        try:
            scenes, dur = video_builder.sync_timings(self._scenes(), 10.6)
        finally:
            config.FIT_TIMINGS_TO_AUDIO = orig
        self.assertAlmostEqual(dur, 10.6)
        self.assertAlmostEqual(scenes[-1].end, 10.6)
        self.assertEqual([s.start for s in scenes], [0, 3, 7])

    def test_scaled_timings(self):
        orig = config.FIT_TIMINGS_TO_AUDIO
        config.FIT_TIMINGS_TO_AUDIO = True
        try:
            scenes, dur = video_builder.sync_timings(self._scenes(), 20.0)
        finally:
            config.FIT_TIMINGS_TO_AUDIO = orig
        self.assertAlmostEqual(scenes[1].start, 6.0)
        self.assertAlmostEqual(scenes[-1].end, 20.0)

    def test_gaps_are_closed_and_overlaps_rejected(self):
        s = self._scenes()
        s[1] = replace(s[1], start=3.5)
        scenes, _ = video_builder.sync_timings(s, None)
        self.assertEqual(scenes[0].end, 3.5)
        s[1] = replace(s[1], start=2.0)
        with self.assertRaises(ValueError):
            video_builder.sync_timings(s, None)

    def test_config_scenes_are_ordered(self):
        times = [(s["start"], s["end"]) for s in config.SCENES]
        for (a0, a1), (b0, b1) in zip(times, times[1:]):
            self.assertLess(a0, a1)
            self.assertLessEqual(a1, b0 + 1e-6)

    def test_audio_duration_matches_file(self):
        if not config.AUDIO_PATH.exists():
            self.skipTest("content.mp3 not present")
        self.assertGreater(video_builder.audio_duration(config.AUDIO_PATH), 1.0)


class MotionTests(unittest.TestCase):
    def test_pose_enters_and_exits(self):
        layer = designer.Layer(Image.new("RGBA", (10, 10)), 0, 0, order=0, anim="rise")
        self.assertEqual(video_builder.layer_pose(layer, 0.0, 4.0, 3).alpha, 0.0)
        mid = video_builder.layer_pose(layer, 2.0, 4.0, 3)
        self.assertAlmostEqual(mid.alpha, 1.0)
        self.assertAlmostEqual(mid.dy, 0.0)
        self.assertLess(video_builder.layer_pose(layer, 3.999, 4.0, 3).alpha, 0.05)


class RenderTests(unittest.TestCase):
    def test_frames_have_tiktok_size(self):
        images = scraper.load_manifest()
        bg, chrome, scenes = designer.design_all(images)
        scenes, dur = video_builder.sync_timings(scenes, None)
        r = video_builder.AdRenderer(bg, chrome, scenes, dur)
        for t in (0.0, scenes[1].start - 0.1, scenes[1].start + 1.0, dur - 0.01):
            frame = r.make_frame(t)
            self.assertEqual(frame.shape, (config.HEIGHT, config.WIDTH, 3))
        # a mid-scene frame is not just background
        self.assertGreater(r.make_frame(scenes[1].start + 1.5).std(), 10)


if __name__ == "__main__":
    unittest.main()
