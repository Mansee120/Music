"""Shared dataclasses for the music_streamer pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class FrameSample:
    """One sparsely sampled video frame with its caption and visual stats."""

    time_s: float
    frame_index: int
    caption: str = ""
    stats: Dict[str, float] = field(default_factory=dict)


@dataclass
class Event:
    """A timestamped interval of the video with a semantic description."""

    start_s: float
    end_s: float
    caption: str
    stats: Dict[str, float] = field(default_factory=dict)

    @property
    def duration_s(self) -> float:
        return max(0.0, self.end_s - self.start_s)


@dataclass
class Timeline:
    """Explicit, inspectable temporal representation of the video."""

    events: List[Event]
    duration_s: float

    def boundaries(self) -> List[float]:
        return [event.start_s for event in self.events[1:]]


@dataclass
class SegmentPlan:
    """One timed music segment of the structured plan."""

    index: int
    start_s: float
    end_s: float
    mood: str
    intensity: float
    tempo_bpm: float
    instruments: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)
    scale: str = ""
    motif_id: int = 0

    @property
    def duration_s(self) -> float:
        return max(0.0, self.end_s - self.start_s)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "index": self.index,
            "start_s": round(self.start_s, 3),
            "end_s": round(self.end_s, 3),
            "mood": self.mood,
            "intensity": round(self.intensity, 3),
            "tempo_bpm": round(self.tempo_bpm, 2),
            "instruments": list(self.instruments),
            "tags": list(self.tags),
            "scale": self.scale,
            "motif_id": self.motif_id,
        }


@dataclass
class MusicPlan:
    """Structured blueprint emitted as validated JSON."""

    segments: List[SegmentPlan]
    scenario: str
    global_mood: str
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scenario": self.scenario,
            "global_mood": self.global_mood,
            "metadata": self.metadata,
            "segments": [segment.to_dict() for segment in self.segments],
        }

    def copy(self) -> "MusicPlan":
        import copy as _copy

        return _copy.deepcopy(self)

@dataclass
class ScoreBreakdown:
    """Composite fitness components (survey Eq. 7)."""

    semantic: float
    emotion: float
    temporal: float
    artifact: float
    total: float

    def as_dict(self) -> Dict[str, float]:
        return {
            "semantic": round(self.semantic, 4),
            "emotion": round(self.emotion, 4),
            "temporal": round(self.temporal, 4),
            "artifact": round(self.artifact, 4),
            "total": round(self.total, 4),
        }

    def weakest(self) -> str:
        components = {
            "semantic": self.semantic,
            "emotion": self.emotion,
            "temporal": self.temporal,
        }
        return min(components, key=components.get)


@dataclass
class RefinementRecord:
    """One entry of the iterative repair history."""

    iteration: int
    score: ScoreBreakdown
    target: str
    tags: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "iteration": self.iteration,
            "target": self.target,
            "tags": list(self.tags),
            "score": self.score.as_dict(),
        }
