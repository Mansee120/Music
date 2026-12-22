"""Sparse temporal video sampling (survey Section V-A).

Full-rate analysis is unnecessary for soundtracking; a fixed interval
Delta t yields at most Duration/Delta t keyframes, reducing decode work
to O(M / (fps * Delta t)) seeks for M total frames.
"""

from __future__ import annotations

import os
from typing import List

import cv2

from .types import FrameSample


class VideoError(RuntimeError):
    """Raised when the video cannot be opened or sampled."""


def probe_video(path: str) -> dict:
    """Return basic metadata (fps, frame count, duration, size)."""
    if not os.path.exists(path):
        raise VideoError("Video file not found: %s" % path)
    capture = cv2.VideoCapture(path)
    try:
        if not capture.isOpened():
            raise VideoError("Cannot open video: %s" % path)
        fps = capture.get(cv2.CAP_PROP_FPS) or 0.0
        frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        duration = frame_count / fps if fps > 0 else 0.0
    finally:
        capture.release()
    if fps <= 0 or duration <= 0:
        raise VideoError("Invalid video metadata for: %s" % path)
    return {
        "fps": float(fps),
        "frame_count": frame_count,
        "duration_s": float(duration),
        "width": width,
        "height": height,
    }


def _hsv_histogram(frame: np.ndarray) -> np.ndarray:
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1], None, [16, 16], [0, 180, 0, 256])
    cv2.normalize(hist, hist, 0.0, 1.0, cv2.NORM_MINMAX)
    return hist


def sample_frames(
    path: str,
    interval_s: float = 3.0,
    max_frames: int = 60,
    adaptive: bool = False,
    change_threshold: float = 0.05,
    min_interval_s: float | None = None,
) -> tuple[List[FrameSample], dict]:
    """Seek-and-read keyframes every ``interval_s`` seconds.

    With ``adaptive=True`` the clip is scanned at a coarse stride and a
    frame is kept early whenever the visual change (pixel motion) is high,
    so rapid cuts are not missed while quiet scenes stay cheap
    (survey Section V-A: content-driven sampling).

    Returns the sampled frames (without captions; perception fills those)
    and the probed metadata.
    """
    meta = probe_video(path)
    fps = meta["fps"]
    scan_stride = max(1, int(round(fps * 0.25))) if adaptive else max(1, int(round(interval_s * fps)))
    min_gap = min_interval_s if min_interval_s is not None else interval_s / 2.0

    capture = cv2.VideoCapture(path)
    samples: List[FrameSample] = []
    previous_small = None
    previous_hist = None
    last_kept = -1e9
    try:
        index = 0
        while index < meta["frame_count"] and len(samples) < max_frames:
            capture.set(cv2.CAP_PROP_POS_FRAMES, index)
            ok, frame = capture.read()
            if not ok or frame is None:
                break
            small = cv2.resize(frame, (160, 90))
            motion = 0.0
            if previous_small is not None:
                motion = float(cv2.absdiff(small, previous_small).mean()) / 255.0
            previous_small = small
            hist = _hsv_histogram(small)
            hist_dist = (
                0.0 if previous_hist is None
                else float(cv2.compareHist(previous_hist, hist, cv2.HISTCMP_BHATTACHARYYA))
            )
            previous_hist = hist
            t = index / fps

            if adaptive:
                keep = (
                    last_kept < 0
                    or t - last_kept >= interval_s
                    or (motion >= change_threshold and t - last_kept >= min_gap)
                )
            else:
                keep = True
            if keep:
                samples.append(
                    FrameSample(
                        time_s=t,
                        frame_index=index,
                        stats={"motion": motion, "hist_dist": hist_dist,
                               "width": frame.shape[1], "height": frame.shape[0]},
                    )
                )
                last_kept = t
            index += scan_stride
    finally:
        capture.release()

    if not samples:
        raise VideoError("No frames could be sampled from: %s" % path)
    return samples, meta
