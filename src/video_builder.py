"""Animate the designed layers and render the final MP4 with content.mp3.

Every frame is composed directly with Pillow (no stacked MoviePy clips), so
the motion is precise and deterministic:

* elements enter one after another (staggered rise / zoom / pop / fade),
* each scene exits (slide up + fade) so it is gone exactly on the boundary,
* a soft light sweep marks every scene change,
* image cards zoom slowly (Ken Burns) and the CTA button pulses,
* the background drifts gently and a right-to-left progress bar fills up.

MoviePy is used only to encode the frames (H.264, 30 fps) and to attach the
audio. The video always lasts exactly as long as content.mp3.
"""
from __future__ import annotations

import logging
import math
import os
import shutil
import subprocess
from dataclasses import dataclass, replace
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from moviepy import AudioFileClip, VideoClip, afx

import config
from src.designer import Layer, SceneDesign, _place, linear_gradient, rounded_mask

log = logging.getLogger(__name__)
W, H = config.WIDTH, config.HEIGHT
ENTER = config.ENTER_DURATION
EXIT = config.EXIT_DURATION
STAGGER = config.STAGGER


# --------------------------------------------------------------------------
# Easing
# --------------------------------------------------------------------------
def clamp(p: float) -> float:
    return 0.0 if p < 0 else 1.0 if p > 1 else p


def ease_out_cubic(p: float) -> float:
    p = clamp(p)
    return 1 - (1 - p) ** 3


def ease_in_cubic(p: float) -> float:
    p = clamp(p)
    return p ** 3


def ease_out_back(p: float, overshoot: float = 1.4) -> float:
    p = clamp(p)
    c3 = overshoot + 1
    return 1 + c3 * (p - 1) ** 3 + overshoot * (p - 1) ** 2


def ease_in_out_sine(p: float) -> float:
    p = clamp(p)
    return -(math.cos(math.pi * p) - 1) / 2


# --------------------------------------------------------------------------
# Timing / audio sync
# --------------------------------------------------------------------------
def audio_duration(path) -> float | None:
    """Exact audio length in seconds (ffprobe when available, else MoviePy).

    MoviePy rounds the container duration to 1/100 s and can miss the tail
    of the file; ffprobe reads it precisely.
    """
    if not path or not os.path.exists(path):
        return None
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        try:
            out = subprocess.run(
                [ffprobe, "-v", "error", "-show_entries", "format=duration",
                 "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
                capture_output=True, text=True, timeout=30, check=True,
            )
            return float(out.stdout.strip())
        except (subprocess.SubprocessError, ValueError):
            pass
    clip = AudioFileClip(str(path))
    try:
        return float(clip.duration)
    finally:
        clip.close()


def sync_timings(scenes: list[SceneDesign], audio_len: float | None) -> tuple[list[SceneDesign], float]:
    """Match scene times to the audio and return (scenes, video duration).

    * no audio      -> keep config times, duration = last scene end
    * FIT on        -> scale all times so the last scene ends with the audio
    * FIT off       -> keep times; the last scene is stretched/trimmed so the
                       video ends exactly with the audio; scenes that would
                       start after the audio ends are dropped.
    """
    scenes = sorted(scenes, key=lambda s: s.start)
    for a, b in zip(scenes, scenes[1:]):
        if b.start < a.end - 1e-6:
            raise ValueError(f"Scenes {a.index + 1} and {b.index + 1} overlap ({a.end:.2f}s > {b.start:.2f}s)")
        if b.start > a.end + 1e-6:
            log.warning("Gap between scene %d and %d (%.2fs) – extending scene %d",
                        a.index + 1, b.index + 1, b.start - a.end, a.index + 1)
    # close gaps so there is never an empty frame
    scenes = [replace(s, end=scenes[i + 1].start) if i + 1 < len(scenes) else s
              for i, s in enumerate(scenes)]
    timeline_end = scenes[-1].end
    if not audio_len:
        return scenes, timeline_end
    if config.FIT_TIMINGS_TO_AUDIO:
        k = audio_len / timeline_end
        log.info("Scaling scene timings x%.3f to match %.2fs of audio", k, audio_len)
        scenes = [replace(s, start=s.start * k, end=s.end * k) for s in scenes]
    else:
        kept = [s for s in scenes if s.start < audio_len - 0.5]
        if len(kept) < len(scenes):
            log.warning("%d scene(s) start after the audio ends and were dropped", len(scenes) - len(kept))
        if abs(kept[-1].end - audio_len) > 0.05:
            log.info("Last scene end adjusted %.2fs -> %.2fs to match the audio", kept[-1].end, audio_len)
        scenes = kept[:-1] + [replace(kept[-1], end=audio_len)]
    return scenes, audio_len


# --------------------------------------------------------------------------
# Motion of one layer at time t (seconds since scene start)
# --------------------------------------------------------------------------
@dataclass
class Pose:
    dx: float = 0.0
    dy: float = 0.0
    scale: float = 1.0
    alpha: float = 1.0


def layer_pose(layer: Layer, t: float, duration: float, n_layers: int,
               enter: bool = True, exit_: bool = True) -> Pose:
    pose = Pose()
    # ---- entrance (staggered) ----
    if enter:
        t_in = t - layer.order * STAGGER
        p = t_in / ENTER
        if p <= 0:
            return Pose(alpha=0.0)
        e = ease_out_cubic(p)
        pose.alpha = clamp(p * 1.6)
        if layer.anim == "rise":
            pose.dy = 70 * (1 - e)
        elif layer.anim == "zoom":
            pose.scale = 0.9 + 0.1 * e
            pose.dy = 40 * (1 - e)
        elif layer.anim in ("pop", "pulse"):
            pose.scale = 0.6 + 0.4 * ease_out_back(p)
        elif layer.anim == "fade":
            pose.dy = 16 * (1 - e)

    # ---- life ----
    if layer.ken_burns:
        pose.scale *= 1 + config.KEN_BURNS * ease_in_out_sine(t / max(duration, 0.1))
    if layer.anim == "pulse":
        settle = layer.order * STAGGER + ENTER
        if t > settle:
            pose.scale *= 1 + 0.035 * math.sin(2 * math.pi * 1.25 * (t - settle))

    # ---- exit: reverse stagger, everything gone exactly at the boundary ----
    if exit_:
        exit_len = EXIT + (n_layers - 1) * 0.03
        t_out = t - (duration - exit_len) - (n_layers - 1 - layer.order) * 0.03
        q = clamp(t_out / EXIT)
        if q > 0:
            e = ease_in_cubic(q)
            pose.alpha *= 1 - q
            pose.dy -= 90 * e
            pose.scale *= 1 - 0.04 * e
    return pose


# --------------------------------------------------------------------------
# Frame composition helpers
# --------------------------------------------------------------------------
@lru_cache(maxsize=4096)
def _alpha_lut(a: int):
    return [int(v * a / 255) for v in range(256)]


def draw_layer(frame: Image.Image, layer: Layer, pose: Pose) -> None:
    if pose.alpha <= 0.01:
        return
    img = layer.image
    x, y = layer.x + pose.dx, layer.y + pose.dy
    if abs(pose.scale - 1) > 0.002:
        w, h = max(1, round(img.width * pose.scale)), max(1, round(img.height * pose.scale))
        x += (img.width - w) / 2
        y += (img.height - h) / 2
        img = img.resize((w, h), Image.BILINEAR)
    if pose.alpha < 0.995:
        img = img.copy()
        img.putalpha(img.getchannel("A").point(_alpha_lut(round(pose.alpha * 255))))
    _place(frame, img, round(x), round(y))


def make_sweep() -> Image.Image:
    """Diagonal soft light band used to mark scene changes."""
    w, h = 520, int(H * 1.5)
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    for i in range(w):
        v = math.sin(math.pi * i / (w - 1)) ** 2
        d.line((i, 0, i, h), fill=int(120 * v))
    light = Image.new("RGBA", (w, h), (*config.COLORS["glow_2"], 0))
    core = Image.new("RGBA", (w, h), (*config.COLORS["glow_3"], 0))
    light.putalpha(mask)
    core.putalpha(mask.point(lambda a: int(a * 0.35)))
    light.alpha_composite(core)
    return light.rotate(-14, expand=True, resample=Image.BICUBIC).filter(ImageFilter.GaussianBlur(6))


def make_progress_track(width: int = 860, height: int = 10):
    track = Image.new("RGBA", (width, height), (*config.COLORS["glow_3"], 0))
    track.putalpha(rounded_mask((width, height), height // 2).point(lambda a: int(a * 0.22)))
    fill = linear_gradient((width, height), config.COLORS["accent"], config.COLORS["accent_2"],
                           horizontal=True).convert("RGBA")
    fill.putalpha(rounded_mask((width, height), height // 2))
    return track, fill


# --------------------------------------------------------------------------
# Renderer
# --------------------------------------------------------------------------
class AdRenderer:
    def __init__(self, background: Image.Image, chrome: list[Layer], scenes: list[SceneDesign], duration: float):
        self.background = background.convert("RGBA")
        self.chrome = chrome
        self.scenes = scenes
        self.duration = duration
        self.sweep = make_sweep()
        self.track, self.fill = make_progress_track()
        self.boundaries = [s.start for s in scenes[1:]]
        feats = [s for s in scenes if s.kind == "feature"]
        self.chrome_span = (feats[0].start, feats[-1].end) if feats else None
        rng = np.random.default_rng(7)
        self.particles = [(rng.uniform(40, W - 40), rng.uniform(0, H), rng.uniform(2, 4.5),
                           rng.uniform(14, 38), rng.uniform(0, 6.28)) for _ in range(16)]

    # -- pieces -------------------------------------------------------------
    def _background(self, t: float) -> Image.Image:
        drift = (self.background.height - H) * ease_in_out_sine(t / max(self.duration, 0.1))
        frame = self.background.crop((0, int(drift), W, int(drift) + H))
        d = ImageDraw.Draw(frame, "RGBA")
        for x, y0, r, speed, phase in self.particles:   # slow floating sparkles
            y = (y0 - speed * t) % H
            a = int(34 + 26 * math.sin(phase + t * 1.7))
            d.ellipse((x - r, y - r, x + r, y + r), fill=(*config.COLORS["sparkle"], max(a, 0)))
        return frame

    def _chrome(self, frame: Image.Image, t: float) -> None:
        if not self.chrome_span:
            return
        start, end = self.chrome_span
        if not (start <= t < end):
            return
        a = min(ease_out_cubic((t - start) / ENTER), 1 - ease_in_cubic((t - (end - EXIT)) / EXIT))
        for layer in self.chrome:
            draw_layer(frame, layer, Pose(alpha=a, dy=-14 * (1 - a) if layer.name == "header" else 14 * (1 - a)))

    def _sweep(self, frame: Image.Image, t: float) -> None:
        for b in self.boundaries:
            p = (t - (b - config.SWEEP_DURATION / 2)) / config.SWEEP_DURATION
            if 0 <= p <= 1:   # moves right -> left (RTL)
                x = W + 120 - (W + self.sweep.width + 240) * ease_in_out_sine(p)
                img = self.sweep
                fade = math.sin(math.pi * p)
                if fade < 0.99:
                    img = img.copy()
                    img.putalpha(img.getchannel("A").point(_alpha_lut(round(fade * 255))))
                _place(frame, img, round(x), (H - img.height) // 2)

    def _progress(self, frame: Image.Image, t: float) -> None:
        x = (W - self.track.width) // 2
        y = H - 54
        frame.alpha_composite(self.track, (x, y))
        filled = round(self.track.width * clamp(t / self.duration))
        if filled > 0:   # fills from the right, matching Arabic reading direction
            part = self.fill.crop((self.fill.width - filled, 0, self.fill.width, self.fill.height))
            frame.alpha_composite(part, (x + self.track.width - filled, y))

    # -- frame ----------------------------------------------------------------
    def frame_at(self, t: float) -> Image.Image:
        frame = self._background(t)
        self._chrome(frame, t)
        for i, sd in enumerate(self.scenes):
            if not (sd.start <= t < sd.end) and not (i == len(self.scenes) - 1 and t >= sd.end):
                continue
            local = t - sd.start
            n = len(sd.layers)
            last = i == len(self.scenes) - 1
            for layer in sd.layers:
                draw_layer(frame, layer, layer_pose(layer, local, sd.duration, n, exit_=not last))
        self._sweep(frame, t)
        self._progress(frame, t)
        return frame

    def make_frame(self, t: float) -> np.ndarray:
        return np.asarray(self.frame_at(min(t, self.duration - 1e-3)).convert("RGB"))


# --------------------------------------------------------------------------
# Build
# --------------------------------------------------------------------------
def build_video(background, chrome: list[Layer], scenes: list[SceneDesign],
                audio_path=config.AUDIO_PATH, output_path=config.OUTPUT_VIDEO,
                preview_seconds: float | None = None) -> str:
    audio_len = audio_duration(audio_path)
    if audio_len:
        log.info("Audio: %s (%.2fs)", audio_path, audio_len)
    else:
        log.warning("No audio found at %s – rendering a silent video with config timings", audio_path)

    scenes, duration = sync_timings(scenes, audio_len)
    for s in scenes:
        log.info("Scene %d %-8s %6.2fs → %6.2fs", s.index + 1, s.kind, s.start, s.end)
    renderer = AdRenderer(background, chrome, scenes, duration)

    render_len = min(duration, preview_seconds) if preview_seconds else duration
    return write_video(renderer.make_frame, render_len, audio_path, audio_len, output_path)


def write_video(make_frame, render_len: float, audio_path, audio_len: float | None, output_path) -> str:
    """Encode frames from ``make_frame(t)`` to H.264/AAC MP4 (shared by every concept)."""
    video = VideoClip(make_frame, duration=render_len)
    audio = None
    if audio_len:
        audio = AudioFileClip(str(audio_path))
        a = audio.subclipped(0, min(render_len, audio.duration))
        if a.duration > 1.5:
            a = a.with_effects([afx.AudioFadeOut(0.3)])
        video = video.with_audio(a)

    output_path = os.fspath(output_path)
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    video.write_videofile(
        output_path,
        fps=config.FPS,
        codec=config.VIDEO_CODEC,
        audio_codec=config.AUDIO_CODEC,
        bitrate=config.VIDEO_BITRATE,
        preset="medium",
        threads=os.cpu_count() or 4,
        temp_audiofile=os.path.join(os.path.dirname(output_path) or ".", "_temp_audio.m4a"),
        remove_temp=True,
        ffmpeg_params=["-pix_fmt", "yuv420p", "-movflags", "+faststart"],
        logger="bar",
    )
    video.close()
    if audio is not None:
        audio.close()
    return output_path
