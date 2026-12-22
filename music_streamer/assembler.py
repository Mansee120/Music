"""Track assembly: overlap-add crossfading, normalization, file output."""

from __future__ import annotations

import os
import shutil
import subprocess
from typing import List, Sequence

import numpy as np

try:
    from scipy.io import wavfile
except Exception:  # pragma: no cover
    wavfile = None


def assemble_segments(
    waves: Sequence[np.ndarray],
    starts_s: Sequence[float],
    sample_rate: int,
    crossfade_s: float = 0.3,
) -> np.ndarray:
    """Overlap-add segments at their planned start times.

    Equal-power crossfades are applied in the overlap regions so that the
    assembled track keeps the exact planned timeline (no duration drift).
    """
    if not waves:
        return np.zeros(1, dtype=np.float32)

    total = max(int(round((starts_s[i] + len(waves[i]) / sample_rate) * sample_rate))
                for i in range(len(waves)))
    canvas = np.zeros(total, dtype=np.float64)
    fade = max(0, int(crossfade_s * sample_rate))

    for i, wave in enumerate(waves):
        wave = np.asarray(wave, dtype=np.float64)
        start = int(round(starts_s[i] * sample_rate))
        end = min(total, start + len(wave))
        if end <= start:
            continue
        chunk = wave[: end - start].copy()
        n = end - start
        if fade > 1 and i > 0 and n > fade:
            chunk[:fade] *= np.sin(np.linspace(0.0, np.pi / 2.0, fade))
        if fade > 1 and i < len(waves) - 1 and n > fade:
            chunk[-fade:] *= np.cos(np.linspace(0.0, np.pi / 2.0, fade))
        canvas[start:end] += chunk

    return canvas.astype(np.float32)


def normalize(track: np.ndarray, peak: float = 0.95) -> np.ndarray:
    track = np.asarray(track, dtype=np.float64)
    maximum = float(np.max(np.abs(track))) if track.size else 0.0
    if maximum > 1e-9:
        track = track * (peak / maximum)
    return track.astype(np.float32)


def write_wav(path: str, waveform: np.ndarray, sample_rate: int) -> str:
    if wavfile is None:  # pragma: no cover
        raise RuntimeError("scipy is required to write WAV files")
    clipped = np.clip(np.asarray(waveform, dtype=np.float64), -1.0, 1.0)
    wavfile.write(path, sample_rate, (clipped * 32767.0).astype(np.int16))
    return path


def mux_audio_video(video_path: str, wav_path: str, out_path: str) -> str | None:
    """Attach the soundtrack to the video when ffmpeg is available."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return None
    cmd = [
        ffmpeg, "-y", "-i", video_path, "-i", wav_path,
        "-c:v", "copy", "-c:a", "aac", "-shortest", out_path,
    ]
    try:
        subprocess.run(cmd, check=True, capture_output=True)
        return out_path if os.path.exists(out_path) else None
    except subprocess.CalledProcessError:
        return None


def tracks_differ(a: np.ndarray, b: np.ndarray, tolerance: float = 1e-4) -> bool:
    """Utility used by the refinement loop to detect regenerated audio."""
    if a.shape != b.shape:
        return True
    return bool(np.mean(np.abs(a - b)) > tolerance)
