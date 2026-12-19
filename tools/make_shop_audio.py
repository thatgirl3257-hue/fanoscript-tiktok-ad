"""Build the soundtrack of the 'shop' TikTok ad: original music + voice-over.

TikTok mutes or rejects ads that use copyrighted music, so the background
track is composed here from scratch (pure numpy synthesis – no samples):
a light 112 BPM groove, C–G–Am–F progression, soft pad, plucked arpeggio,
kick and hi-hats. It is mixed under the voice with sidechain ducking.

    python tools/make_shop_audio.py
      in : audio/voice_shop.mp3   (voice-over)
      out: audio/music_shop.wav   (music only)
           audio/content_shop.mp3 (final mix used by --concept shop)
"""
from __future__ import annotations

import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import config  # noqa: E402

SR = 44100
BPM = 112
BEAT = 60 / BPM
TAIL = 1.4             # music keeps playing after the last word


def note_hz(n: int) -> float:
    """MIDI note number -> Hz."""
    return 440.0 * 2 ** ((n - 69) / 12)


def env_adsr(n: int, a=0.01, d=0.15, s=0.6, r=0.2) -> np.ndarray:
    t = np.arange(n) / SR
    dur = n / SR
    e = np.where(t < a, t / a, np.where(t < a + d, 1 - (1 - s) * (t - a) / d, s))
    rel = np.clip((dur - t) / r, 0, 1)
    return e * rel


def pad(freqs, dur) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    out = np.zeros(n)
    for f in freqs:
        for k, amp in ((1, 1.0), (2, 0.35), (3, 0.15)):
            out += amp * np.sin(2 * np.pi * f * k * t + k)
            out += 0.5 * amp * np.sin(2 * np.pi * f * k * 1.004 * t)   # gentle chorus
    return out * env_adsr(n, a=0.25, d=0.4, s=0.75, r=0.5) / (len(freqs) * 3)


def pluck(f, dur) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    tone = np.sin(2 * np.pi * f * t) + 0.4 * np.sin(4 * np.pi * f * t) + 0.15 * np.sin(6 * np.pi * f * t)
    return tone * np.exp(-t * 9)


def kick(dur=0.3) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = 110 * np.exp(-t * 18) + 45
    phase = 2 * np.pi * np.cumsum(f) / SR
    return np.sin(phase) * np.exp(-t * 10)


def hat(dur=0.06, seed=0) -> np.ndarray:
    n = int(dur * SR)
    rng = np.random.default_rng(seed)
    x = rng.standard_normal(n)
    x = np.diff(np.concatenate([[0], x]))          # crude high-pass
    return x * np.exp(-np.arange(n) / SR * 70) * 0.3


def compose(length: float) -> np.ndarray:
    n = int(length * SR)
    mix = np.zeros(n + SR)
    # C – G – Am – F (one bar = 4 beats each)
    chords = [(60, 64, 67), (55, 59, 62), (57, 60, 64), (53, 57, 60)]
    bar = 4 * BEAT
    t = 0.0
    i = 0
    while t < length:
        ch = chords[i % 4]
        p = pad([note_hz(x) for x in ch], bar + 0.4)
        s = int(t * SR)
        mix[s:s + len(p)] += 0.55 * p[: len(mix) - s]
        # bass on beats 1 and 3
        for b in (0, 2):
            bs = int((t + b * BEAT) * SR)
            bn = pluck(note_hz(ch[0] - 24), BEAT * 1.6)
            mix[bs:bs + len(bn)] += 0.45 * bn[: max(0, len(mix) - bs)]
        # arpeggio in eighths
        arp = [ch[0] + 12, ch[1] + 12, ch[2] + 12, ch[1] + 12]
        for k in range(8):
            ps = int((t + k * BEAT / 2) * SR)
            pn = pluck(note_hz(arp[k % 4]), BEAT)
            mix[ps:ps + len(pn)] += 0.16 * pn[: max(0, len(mix) - ps)]
        # drums (enter after the first bar so the opening line stays clean)
        if i >= 1:
            for b in range(4):
                ks = int((t + b * BEAT) * SR)
                kk = kick()
                mix[ks:ks + len(kk)] += 0.55 * kk[: max(0, len(mix) - ks)]
            for k in range(8):
                hs = int((t + k * BEAT / 2 + BEAT / 4) * SR)
                hh = hat(seed=k + i * 8)
                mix[hs:hs + len(hh)] += (0.22 if k % 2 else 0.14) * hh[: max(0, len(mix) - hs)]
        t += bar
        i += 1
    mix = mix[:n]
    fade = int(1.2 * SR)
    mix[-fade:] *= np.linspace(1, 0, fade)
    mix[: int(0.3 * SR)] *= np.linspace(0, 1, int(0.3 * SR))
    return mix / (np.max(np.abs(mix)) + 1e-9) * 0.8


def write_wav(path: Path, x: np.ndarray) -> None:
    data = (np.clip(x, -1, 1) * 32767).astype(np.int16)
    stereo = np.column_stack([data, data]).ravel()
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(stereo.tobytes())


def ffmpeg_bin() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def voice_duration(path: Path) -> float:
    from moviepy import AudioFileClip
    clip = AudioFileClip(str(path))
    try:
        return float(clip.duration)
    finally:
        clip.close()


def main() -> None:
    voice = config.SHOP_VOICE_PATH
    music = config.AUDIO_DIR / "music_shop.wav"
    out = config.SHOP_AUDIO_PATH
    length = voice_duration(voice) + TAIL
    write_wav(music, compose(length))
    # music ducks under the voice (sidechain), then loudness-normalised mix
    filt = (f"[1:a]volume=0.32[m];[0:a]apad=whole_dur={length:.3f},asplit=2[v][sc];"
            "[m][sc]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=300[md];"
            "[v][md]amix=inputs=2:duration=longest:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[out]")
    subprocess.run([ffmpeg_bin(), "-y", "-loglevel", "error", "-i", str(voice), "-i", str(music),
                    "-filter_complex", filt, "-map", "[out]", "-ar", "44100", "-b:a", "192k", str(out)],
                   check=True)
    print(f"music: {music.relative_to(ROOT)}  mix: {out.relative_to(ROOT)}  ({length:.2f}s)")


if __name__ == "__main__":
    main()
