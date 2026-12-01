"""Offline tests: fonts, Arabic shaping, layout, timing sync and frames.

Run:  python -m unittest discover -s tests -v      (or: python -m pytest)
They use the cached images in assets/images if present, otherwise a
built-in fallback (no network needed).
"""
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
