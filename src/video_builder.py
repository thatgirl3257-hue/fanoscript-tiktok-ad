"""Animate the designed layers and render the final MP4 with content.mp3.

Scene timings come from ``config.SCENES``. When ``FIT_TIMINGS_TO_AUDIO`` is
on, all times are scaled so the last scene ends exactly with the audio, which
keeps every title in sync with the voice-over.
"""
from __future__ import annotations

import logging
import math
import os
from dataclasses import replace

import numpy as np
from moviepy import AudioFileClip, ColorClip, CompositeVideoClip, ImageClip, VideoClip, afx, vfx

import config
from src.designer import Layer, SceneDesign

log = logging.getLogger(__name__)
W, H = config.WIDTH, config.HEIGHT
T = config.TRANSITION


# --------------------------------------------------------------------------
# Easing
# --------------------------------------------------------------------------
def _clamp(p: float) -> float:
    return 0.0 if p < 0 else 1.0 if p > 1 else p


def ease_out_cubic(p: float) -> float:
    p = _clamp(p)
    return 1 - (1 - p) ** 3


def ease_out_back(p: float) -> float:
    p = _clamp(p)
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * (p - 1) ** 3 + c1 * (p - 1) ** 2


# --------------------------------------------------------------------------
# Timing
# --------------------------------------------------------------------------
def sync_timings(scenes: list[SceneDesign], audio_duration: float | None) -> tuple[list[SceneDesign], float]:
    """Return scenes with times matched to the audio, and the video duration."""
    timeline_end = max(s.end for s in scenes)
    if not audio_duration:
        return scenes, timeline_end
    if config.FIT_TIMINGS_TO_AUDIO:
        k = audio_duration / timeline_end
        log.info("Scaling scene timings x%.3f to match %.2fs of audio", k, audio_duration)
        return [replace(s, start=s.start * k, end=s.end * k) for s in scenes], audio_duration
    return scenes, max(timeline_end, audio_duration)


# --------------------------------------------------------------------------
# Layer -> clip
# --------------------------------------------------------------------------
def _scaled_position(x: int, y: int, w: int, h: int, scale_fn, dy_fn=lambda t: 0.0):
    """Keep a resized clip centred on its original box."""
    def pos(t):
        s = scale_fn(t)
        return (x + w * (1 - s) / 2, y + h * (1 - s) / 2 + dy_fn(t))
    return pos


def layer_clip(layer: Layer, start: float, end: float, fade_out: bool) -> ImageClip | None:
    t0 = start + layer.delay
    dur = end - t0
    if dur <= 0.05:
        return None
    arr = np.array(layer.image)  # RGBA -> ImageClip builds the mask
    clip = ImageClip(arr).with_start(t0).with_duration(dur)
    w, h = layer.image.size
    x, y = layer.x, layer.y

    if layer.anim == "rise":
        clip = clip.with_position(lambda t: (x, y + 70 * (1 - ease_out_cubic(t / T))))
    elif layer.anim == "zoom":
        # settle from 92% then a slow Ken Burns push for the rest of the scene
        def scale(t):
            return 0.92 + 0.08 * ease_out_cubic(t / (T * 1.4)) + 0.03 * (t / dur)
        clip = clip.resized(scale).with_position(_scaled_position(x, y, w, h, scale))
    elif layer.anim == "pop":
        def scale(t):
            return 0.75 + 0.25 * ease_out_back(t / T)
        clip = clip.resized(scale).with_position(_scaled_position(x, y, w, h, scale))
    elif layer.anim == "pulse":
        def scale(t):
            intro = 0.8 + 0.2 * ease_out_back(t / T)
            beat = 0.035 * math.sin(2 * math.pi * 1.1 * max(t - T, 0)) if t > T else 0.0
            return intro + beat
        clip = clip.resized(scale).with_position(_scaled_position(x, y, w, h, scale))
    else:
        clip = clip.with_position((x, y))

    effects = [vfx.CrossFadeIn(min(T, dur / 3))]
    if fade_out:
        effects.append(vfx.CrossFadeOut(min(T * 0.8, dur / 3)))
    return clip.with_effects(effects)


def progress_bar(duration: float) -> list[VideoClip]:
    bar_w, bar_h, y = 860, 8, H - 70
    x = (W - bar_w) // 2
    track = ColorClip((bar_w, bar_h), color=(255, 255, 255)).with_opacity(0.18)
    track = track.with_duration(duration).with_position((x, y))

    accent = np.array(config.COLORS["accent"], dtype=np.uint8)
    solid = np.broadcast_to(accent, (bar_h, bar_w, 3)).copy()

    # The mask grows from the right, matching the Arabic reading direction.
    def mask_frame(t):
        m = np.zeros((bar_h, bar_w), dtype=float)
        filled = int(bar_w * _clamp(t / duration))
        if filled:
            m[:, bar_w - filled:] = 1.0
        return m

    fill = VideoClip(lambda t: solid, duration=duration)
    fill = fill.with_mask(VideoClip(mask_frame, is_mask=True, duration=duration)).with_position((x, y))
    return [track, fill]


# --------------------------------------------------------------------------
# Build
# --------------------------------------------------------------------------
def build_video(background, chrome: list[Layer], scenes: list[SceneDesign],
                audio_path=config.AUDIO_PATH, output_path=config.OUTPUT_VIDEO,
                preview_seconds: float | None = None) -> str:
    audio = None
    if audio_path and os.path.exists(audio_path):
        audio = AudioFileClip(str(audio_path))
        log.info("Audio: %s (%.2fs)", audio_path, audio.duration)
    else:
        log.warning("No audio found at %s – rendering a silent video with config timings", audio_path)

    scenes, duration = sync_timings(scenes, audio.duration if audio else None)
    if preview_seconds:
        duration = min(duration, preview_seconds)

    clips = [ImageClip(np.array(background.convert("RGB"))).with_duration(duration)]

    feature = [s for s in scenes if s.kind == "feature"]
    if feature:
        hs, he = feature[0].start, min(feature[-1].end, duration)
        if he > hs:
            for layer in chrome:  # header + footer stay on screen across features
                c = ImageClip(np.array(layer.image)).with_start(hs).with_duration(he - hs)
                clips.append(c.with_position((layer.x, layer.y)).with_effects(
                    [vfx.CrossFadeIn(T), vfx.CrossFadeOut(T)]))

    for i, sd in enumerate(scenes):
        if sd.start >= duration:
            break
        last = i == len(scenes) - 1
        end = min(sd.end, duration)
        for layer in sd.layers:
            c = layer_clip(layer, sd.start, end, fade_out=not last)
            if c is not None:
                clips.append(c)

    clips.extend(progress_bar(duration))

    video = CompositeVideoClip(clips, size=(W, H)).with_duration(duration)
    if audio is not None:
        a = audio.subclipped(0, min(duration, audio.duration))
        if a.duration > 1.5:
            a = a.with_effects([afx.AudioFadeOut(0.6)])
        video = video.with_audio(a)

    output_path = os.fspath(output_path)
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    video.write_videofile(
        output_path,
        fps=config.FPS,
        codec=config.VIDEO_CODEC,
        audio_codec=config.AUDIO_CODEC,
        bitrate=config.VIDEO_BITRATE,
        preset="medium",
        threads=os.cpu_count() or 4,
        temp_audiofile=os.path.join(os.path.dirname(output_path), "_temp_audio.m4a"),
        remove_temp=True,
        ffmpeg_params=["-pix_fmt", "yuv420p", "-movflags", "+faststart"],
        logger="bar",
    )
    video.close()
    if audio is not None:
        audio.close()
    return output_path
