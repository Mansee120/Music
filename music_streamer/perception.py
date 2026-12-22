"""Scene understanding with vision-language models (survey Section V-B).

Each sampled frame is captioned by Phi_VLM. Two captioners are provided:

* ``BlipCaptioner``  - BLIP image captioning through transformers
  (used automatically when the library and weights are available).
* ``HeuristicCaptioner`` - a dependency-light fallback that derives a
  scene description from colour, brightness, edge and motion statistics.

The sparse-sampling regime keeps either captioner affordable.
"""

from __future__ import annotations

import importlib.util
from typing import List

import cv2
import numpy as np

from .types import FrameSample


def compute_frame_stats(frame: np.ndarray) -> dict:
    """Colour / brightness / texture statistics for a BGR frame."""
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    hue = hsv[:, :, 0].astype(np.float32)
    saturation = hsv[:, :, 1].astype(np.float32) / 255.0
    value = hsv[:, :, 2].astype(np.float32) / 255.0
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 80, 160)

    weight = value + 1e-6
    mean_hue = float((hue * weight).sum() / weight.sum())
    return {
        "brightness": float(value.mean()),
        "saturation": float(saturation.mean()),
        "hue": mean_hue,
        "edge_density": float((edges > 0).mean()),
    }


def _describe(stats: dict) -> str:
    brightness = stats.get("brightness", 0.5)
    saturation = stats.get("saturation", 0.3)
    hue = stats.get("hue", 0.0)
    edges = stats.get("edge_density", 0.05)
    motion = stats.get("motion", 0.0)

    if brightness < 0.25:
        light = "dark"
    elif brightness < 0.45:
        light = "dimly lit"
    elif brightness > 0.75:
        light = "bright"
    else:
        light = "moderately lit"

    if saturation < 0.15:
        colour = "desaturated grey-toned"
    elif hue < 20 or hue >= 160:
        colour = "warm red-toned"
    elif hue < 45:
        colour = "golden orange-toned"
    elif hue < 90:
        colour = "green-toned"
    elif hue < 140:
        colour = "cool blue-toned"
    else:
        colour = "violet-toned"

    if motion < 0.01:
        movement = "almost no"
    elif motion < 0.05:
        movement = "slow"
    elif motion < 0.15:
        movement = "moderate"
    else:
        movement = "fast"

    texture = "busy, detailed" if edges > 0.08 else ("textured" if edges > 0.03 else "smooth")

    return "%s %s scene with %s motion and %s visual texture" % (light, colour, movement, texture)


class HeuristicCaptioner:
    """Fallback Phi_VLM: describes a frame from low-level statistics."""

    name = "heuristic"

    def available(self) -> bool:
        return True

    def caption(self, frame: np.ndarray, stats: dict) -> str:
        merged = dict(stats)
        merged.update(compute_frame_stats(frame))
        return _describe(merged)


class BlipCaptioner:
    """BLIP image captioning via transformers (optional heavy backend)."""

    name = "blip"

    def __init__(self, model_name: str = "Salesforce/blip-image-captioning-base"):
        self.model_name = model_name
        self._processor = None
        self._model = None

    def available(self) -> bool:
        return importlib.util.find_spec("transformers") is not None

    def _load(self) -> None:
        if self._model is not None:
            return
        from transformers import BlipForConditionalGeneration, BlipProcessor

        self._processor = BlipProcessor.from_pretrained(self.model_name)
        self._model = BlipForConditionalGeneration.from_pretrained(self.model_name)
        self._model.eval()

    def caption(self, frame: np.ndarray, stats: dict) -> str:
        self._load()
        import torch

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        inputs = self._processor(images=rgb, return_tensors="pt")
        with torch.no_grad():
            ids = self._model.generate(**inputs, max_new_tokens=32)
        return self._processor.decode(ids[0], skip_special_tokens=True).strip()


def get_captioner(backend: str = "auto"):
    """Select a captioner; falls back to the heuristic one."""
    if backend in ("auto", "blip"):
        blip = BlipCaptioner()
        if blip.available() and backend == "blip":
            return blip
        if backend == "auto" and blip.available():
            return blip
    return HeuristicCaptioner()


def caption_frames(video_path: str, samples: List[FrameSample], captioner) -> List[FrameSample]:
    """Caption every sampled frame in place (seeking by frame index)."""
    capture = cv2.VideoCapture(video_path)
    try:
        for sample in samples:
            capture.set(cv2.CAP_PROP_POS_FRAMES, sample.frame_index)
            ok, frame = capture.read()
            if not ok or frame is None:
                sample.caption = "unreadable frame"
                continue
            stats = compute_frame_stats(frame)
            stats["motion"] = sample.stats.get("motion", 0.0)
            sample.stats.update(stats)
            sample.caption = captioner.caption(frame, sample.stats)
    finally:
        capture.release()
    return samples
