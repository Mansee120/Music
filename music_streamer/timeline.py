"""Event timeline construction (survey Section V-C).

Captions are arranged chronologically into

    E = {(t1, e1), (t2, e2), ..., (tm, em)}

and adjacent events are merged into narrative scenes whenever the
caption or the visual statistics remain stable.  The timeline is the
explicit temporal representation that most video-conditioned systems
lack; it is symbolic and timestamped, therefore inspectable and editable
before any audio is synthesized.
"""

from __future__ import annotations

import re
from typing import List

from .types import Event, FrameSample, Timeline

_STOPWORDS = {
    "a", "an", "the", "with", "and", "of", "in", "on", "to", "is", "are",
    "scene", "visual", "texture", "motion", "toned", "lit",
}

SHIFT_THRESHOLD = 0.55


def _tokens(text: str) -> set:
    return {w for w in re.findall(r"[a-z]+", text.lower()) if w not in _STOPWORDS}


def caption_similarity(a: str, b: str) -> float:
    """Jaccard similarity over content words."""
    ta, tb = _tokens(a), _tokens(b)
    if not ta and not tb:
        return 1.0
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def _stat_distance(a: dict, b: dict) -> float:
    weights = {"brightness": 1.0, "saturation": 1.0, "motion": 1.0, "hist_dist": 1.5}
    total = sum(abs(a.get(key, 0.0) - b.get(key, 0.0)) * weight
                for key, weight in weights.items())
    return total / sum(weights.values())


def build_timeline(samples: List[FrameSample], duration_s: float) -> Timeline:
    """Convert samples into contiguous events and merge stable scenes."""
    if not samples:
        raise ValueError("Cannot build a timeline from zero samples")

    events: List[Event] = []
    for i, sample in enumerate(samples):
        start = sample.time_s
        end = samples[i + 1].time_s if i + 1 < len(samples) else duration_s
        end = min(end, duration_s)
        if end <= start:
            end = min(start + 1.0, duration_s)
        events.append(
            Event(
                start_s=float(start),
                end_s=float(end),
                caption=sample.caption or "unlabeled scene",
                stats=dict(sample.stats),
            )
        )

    merged: List[Event] = [events[0]]
    for event in events[1:]:
        last = merged[-1]
        similarity = caption_similarity(last.caption, event.caption)
        distance = _stat_distance(last.stats, event.stats)
        if similarity >= SHIFT_THRESHOLD and distance < 0.18:
            last.end_s = event.end_s
            last.stats = event.stats
        else:
            merged.append(event)

    return Timeline(events=merged, duration_s=float(duration_s))


def narrative_shift_indices(timeline: Timeline) -> List[int]:
    """Indices of events that start a new narrative segment."""
    return [i for i in range(1, len(timeline.events))]
