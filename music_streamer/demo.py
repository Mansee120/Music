"""Synthetic demo clip: four cinematic scenes with distinct visual character.

Used by ``python main.py --demo`` so the full pipeline can be exercised
without shipping copyrighted footage.  Scenes: peaceful, action, suspense,
celebration.
"""

from __future__ import annotations

import os

import cv2
import numpy as np


def _peaceful(frame: np.ndarray, t: float, rng: np.random.Generator) -> None:
    height, width = frame.shape[:2]
    y = np.linspace(0.0, 1.0, height)[:, None]
    frame[:, :, 0] = (90 + 60 * y).astype(np.uint8)[:, 0:1]          # B
    frame[:, :, 1] = (170 - 40 * y).astype(np.uint8)[:, 0:1]         # G
    frame[:, :, 2] = (120 + 30 * y).astype(np.uint8)[:, 0:1]         # R
    cx = int(width * (0.5 + 0.25 * np.sin(t * 0.4)))
    cy = int(height * 0.4)
    cv2.circle(frame, (cx, cy), 28, (200, 235, 250), -1, lineType=cv2.LINE_AA)
    frame[:] = cv2.addWeighted(frame, 1.0, np.full_like(frame, 12), 0.0, 0)


def _action(frame: np.ndarray, t: float, rng: np.random.Generator) -> None:
    height, width = frame.shape[:2]
    frame[:] = (30, 30, 60)
    flash = 0.5 + 0.5 * np.sin(t * 18.0)
    for k in range(7):
        x = int((width * ((0.15 * k + t * (1.4 + 0.2 * k)) % 1.0)))
        y = int(height * (0.2 + 0.12 * k))
        colour = (int(60 + 180 * flash), int(40 + 60 * (k % 3)), int(180 + 70 * flash))
        cv2.rectangle(frame, (x, y), (x + 90, y + 26), colour, -1)
        cv2.line(frame, (0, y + 13), (width, y + 13), (90, 90, 140), 1)
    frame[:, :, 2] = np.clip(frame[:, :, 2].astype(int) + int(70 * flash), 0, 255)


def _suspense(frame: np.ndarray, t: float, rng: np.random.Generator) -> None:
    height, width = frame.shape[:2]
    base = 22 + int(10 * np.sin(t * 2.0)) + int(rng.integers(0, 8))
    frame[:] = base
    vanish = (int(width * 0.5), int(height * 0.48))
    for k in range(6):
        shade = base + 6 * k
        x0 = int(width * 0.5 - (k + 1) * 40)
        x1 = int(width * 0.5 + (k + 1) * 40)
        cv2.rectangle(frame, (x0, int(height * (0.18 + 0.09 * k))),
                      (x1, int(height * (0.82 - 0.05 * k))), shade, 2)
    shadow_x = int(vanish[0] + 120 * np.sin(t * 0.7))
    cv2.ellipse(frame, (shadow_x, int(height * 0.75)), (46, 95), 0, 0, 360, 8, -1)


def _celebration(frame: np.ndarray, t: float, rng: np.random.Generator) -> None:
    height, width = frame.shape[:2]
    frame[:] = (60, 40, 120)
    palette = [(80, 120, 255), (90, 255, 180), (255, 200, 80), (250, 120, 200), (120, 240, 255)]
    for k in range(40):
        x = int((k * 73 + t * (40 + 20 * (k % 5))) % width)
        y = int((k * 37 + t * (25 + 12 * (k % 7))) % height)
        colour = palette[k % len(palette)]
        cv2.rectangle(frame, (x, y), (x + 8, y + 5), colour, -1)
    cv2.circle(frame, (width // 2, height // 2), int(40 + 8 * np.sin(t * 4)), (255, 255, 255), 2)


_SCENES = [_peaceful, _action, _suspense, _celebration]

_EXT_FOURCC = {".webm": "VP80", ".avi": "MJPG"}


def create_demo_video(path: str, scene_s: float = 6.0, fps: int = 24,
                      size: tuple[int, int] = (640, 360)) -> str:
    width, height = size
    duration = scene_s * len(_SCENES)
    ext = os.path.splitext(path)[1].lower()
    fourcc = cv2.VideoWriter_fourcc(*_EXT_FOURCC.get(ext, "mp4v"))
    writer = cv2.VideoWriter(path, fourcc, fps, (width, height))
    if not writer.isOpened():
        raise RuntimeError("Cannot open video writer for: %s" % path)
    rng = np.random.default_rng(7)
    try:
        for index in range(int(duration * fps)):
            t = index / fps
            frame = np.zeros((height, width, 3), dtype=np.uint8)
            _SCENES[int(t // scene_s) % len(_SCENES)](frame, t, rng)
            writer.write(frame)
    finally:
        writer.release()
    return os.path.abspath(path)
