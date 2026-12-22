"""Music generation backends (synthesis primitives).

Two interchangeable backends implement the same interface:

* ``ProceduralBackend`` - always available; renders the plan with the
  numpy synthesizer in :mod:`music_streamer.synth`.
* ``MusicGenBackend``  - optional; prompts MusicGen (transformers) per
  planned segment.  Selected automatically only when installed.

The generator deliberately knows nothing about the video: it turns a
validated structured plan into audio.  Temporal synchronization is the
planner's job, which mirrors the architectural separation described in
the survey.
"""

from __future__ import annotations

import importlib.util
from typing import List

import numpy as np

from .assembler import assemble_segments, normalize
from .synth import synthesize_segment
from .types import MusicPlan, SegmentPlan


class ProceduralBackend:
    name = "procedural"

    def available(self) -> bool:
        return True

    def synthesize(self, segment: SegmentPlan, sample_rate: int, seed: int) -> np.ndarray:
        return synthesize_segment(segment, sr=sample_rate, seed=seed)


class MusicGenBackend:
    """Optional neural backend: facebook/musicgen-small via transformers."""

    name = "musicgen"

    def __init__(self, model_name: str = "facebook/musicgen-small"):
        self.model_name = model_name
        self._pipe = None

    def available(self) -> bool:
        return (
            importlib.util.find_spec("transformers") is not None
            and importlib.util.find_spec("torch") is not None
        )

    def _load(self) -> None:
        if self._pipe is not None:
            return
        from transformers import pipeline

        self._pipe = pipeline("text-to-audio", model=self.model_name)

    def _prompt(self, segment: SegmentPlan) -> str:
        energy = "high energy" if segment.intensity > 0.65 else (
            "gentle" if segment.intensity < 0.35 else "moderate energy")
        instruments = ", ".join(segment.instruments)
        return (
            "%s %s background music with %s, %d bpm, instrumental soundtrack"
            % (energy, segment.mood, instruments, int(segment.tempo_bpm))
        )

    def synthesize(self, segment: SegmentPlan, sample_rate: int, seed: int) -> np.ndarray:
        self._load()
        import torch
        from scipy.signal import resample_poly

        torch.manual_seed(seed + segment.index)
        out = self._pipe(
            self._prompt(segment),
            forward_params={"do_sample": True, "max_new_tokens": 256},
        )
        audio = np.asarray(out["audio"], dtype=np.float32).squeeze()
        native = int(out.get("sampling_rate", 32000))
        if native != sample_rate:
            gcd = np.gcd(native, sample_rate) or 1
            audio = resample_poly(audio, sample_rate // gcd, native // gcd).astype(np.float32)

        target = int(round(segment.duration_s * sample_rate))
        if audio.size >= target:
            audio = audio[:target]
        else:
            audio = np.pad(audio, (0, target - audio.size))
        peak = float(np.max(np.abs(audio))) if audio.size else 0.0
        if peak > 1e-9:
            audio = audio / peak * (0.30 + 0.55 * segment.intensity)
        return audio.astype(np.float32)


def get_backend(name: str = "auto"):
    """Select the synthesis backend, degrading gracefully."""
    if name == "musicgen":
        backend = MusicGenBackend()
        if backend.available():
            return backend
        print("[generator] musicgen requested but transformers/torch missing; "
              "falling back to procedural synth")
        return ProceduralBackend()
    if name == "auto":
        backend = MusicGenBackend()
        if backend.available():
            return backend
    return ProceduralBackend()


def render_track(
    plan: MusicPlan,
    backend,
    sample_rate: int,
    crossfade_s: float,
    seed: int = 42,
    normalize_track: bool = True,
) -> np.ndarray:
    """Synthesize every segment and overlap-add it on the planned timeline."""
    waves: List[np.ndarray] = []
    starts: List[float] = []
    for segment in plan.segments:
        waves.append(backend.synthesize(segment, sample_rate, seed))
        starts.append(segment.start_s)
    track = assemble_segments(waves, starts, sample_rate, crossfade_s)
    if normalize_track:
        track = normalize(track)
    return track
