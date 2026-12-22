"""Temporal semantic alignment and structured music planning.

Implements survey Section V-D and the schema-validation principle of
Section VI: the planner is constrained to a fixed grammar of moods,
tempo ranges and intensity bounds, so invalid plans are rejected before
synthesis.  The blueprint is emitted as validated JSON.
"""

from __future__ import annotations

from typing import Any, Dict, List

from .fusion import ScenarioIntent, fuse_mood
from .types import MusicPlan, SegmentPlan, Timeline

# Fixed grammar of moods.  Each entry defines the musical character used
# by both the planner and the synthesizer.
MOOD_LIBRARY: Dict[str, Dict[str, Any]] = {
    "peaceful":    {"scale": "major",          "tempo": 72,  "intensity": 0.28, "valence": 0.78, "arousal": 0.22, "instruments": ["pad", "piano", "flute"],   "drums": "none",    "brightness": 0.45},
    "calm":        {"scale": "major",          "tempo": 66,  "intensity": 0.22, "valence": 0.70, "arousal": 0.18, "instruments": ["pad", "piano"],            "drums": "none",    "brightness": 0.35},
    "happy":       {"scale": "major",          "tempo": 112, "intensity": 0.55, "valence": 0.85, "arousal": 0.55, "instruments": ["piano", "bass", "drums"],   "drums": "soft",    "brightness": 0.65},
    "warm":        {"scale": "major",          "tempo": 88,  "intensity": 0.40, "valence": 0.72, "arousal": 0.35, "instruments": ["piano", "pad", "guitar"],  "drums": "soft",    "brightness": 0.55},
    "emotional":   {"scale": "minor",          "tempo": 70,  "intensity": 0.38, "valence": 0.30, "arousal": 0.30, "instruments": ["piano", "strings", "pad"], "drums": "none",    "brightness": 0.40},
    "sad":         {"scale": "minor",          "tempo": 60,  "intensity": 0.30, "valence": 0.15, "arousal": 0.20, "instruments": ["piano", "strings"],        "drums": "none",    "brightness": 0.30},
    "suspense":    {"scale": "phrygian",       "tempo": 65,  "intensity": 0.35, "valence": 0.22, "arousal": 0.35, "instruments": ["pad", "strings", "bass"],  "drums": "sparse",  "brightness": 0.25},
    "tense":       {"scale": "harmonic_minor", "tempo": 96,  "intensity": 0.60, "valence": 0.25, "arousal": 0.60, "instruments": ["strings", "bass", "drums"], "drums": "driving", "brightness": 0.40},
    "dark":        {"scale": "minor",          "tempo": 72,  "intensity": 0.45, "valence": 0.12, "arousal": 0.40, "instruments": ["pad", "bass", "strings"],  "drums": "sparse",  "brightness": 0.22},
    "action":      {"scale": "minor",          "tempo": 140, "intensity": 0.85, "valence": 0.45, "arousal": 0.88, "instruments": ["drums", "bass", "synth"],  "drums": "driving", "brightness": 0.60},
    "energetic":   {"scale": "dorian",         "tempo": 128, "intensity": 0.75, "valence": 0.65, "arousal": 0.78, "instruments": ["drums", "bass", "synth"],  "drums": "driving", "brightness": 0.65},
    "epic":        {"scale": "minor",          "tempo": 100, "intensity": 0.80, "valence": 0.55, "arousal": 0.75, "instruments": ["strings", "drums", "bass"], "drums": "epic",    "brightness": 0.50},
    "triumphant":  {"scale": "major",          "tempo": 118, "intensity": 0.80, "valence": 0.88, "arousal": 0.72, "instruments": ["strings", "drums", "bass"], "drums": "epic",    "brightness": 0.70},
    "celebration": {"scale": "major",          "tempo": 124, "intensity": 0.70, "valence": 0.90, "arousal": 0.70, "instruments": ["drums", "piano", "bass"],   "drums": "driving", "brightness": 0.72},
    "dreamy":      {"scale": "lydian",         "tempo": 80,  "intensity": 0.32, "valence": 0.60, "arousal": 0.25, "instruments": ["pad", "synth", "flute"],   "drums": "none",    "brightness": 0.50},
    "mysterious":  {"scale": "phrygian",       "tempo": 78,  "intensity": 0.42, "valence": 0.30, "arousal": 0.38, "instruments": ["pad", "bass", "synth"],    "drums": "sparse",  "brightness": 0.30},
    "fantasy":     {"scale": "dorian",         "tempo": 92,  "intensity": 0.50, "valence": 0.68, "arousal": 0.45, "instruments": ["pad", "flute", "strings"],  "drums": "soft",    "brightness": 0.52},
}

SCALES: Dict[str, List[int]] = {
    "major": [0, 2, 4, 5, 7, 9, 11],
    "minor": [0, 2, 3, 5, 7, 8, 10],
    "dorian": [0, 2, 3, 5, 7, 9, 10],
    "phrygian": [0, 1, 3, 5, 7, 8, 10],
    "lydian": [0, 2, 4, 6, 7, 9, 11],
    "harmonic_minor": [0, 2, 3, 5, 7, 8, 11],
}

INSTRUMENTS = ["pad", "piano", "strings", "drums", "flute", "synth", "bass", "guitar"]


def mood_profile(mood: str) -> Dict[str, Any]:
    return MOOD_LIBRARY.get(mood, MOOD_LIBRARY["happy"])


def plan_segment_intensity(mood: str, stats: dict, position: float, intent: ScenarioIntent) -> float:
    base = mood_profile(mood)["intensity"]
    motion = stats.get("motion", 0.0)
    brightness = stats.get("brightness", 0.5)
    value = base + 0.25 * min(1.0, motion * 4.0) + 0.10 * (brightness - 0.5)
    value += intent.energy_bias * (0.2 + 0.5 * position)
    return max(0.05, min(0.95, value))


def plan_segment_tempo(mood: str, intensity: float, tempo_range: List[int]) -> float:
    base = mood_profile(mood)["tempo"]
    tempo = base + (intensity - 0.5) * 24.0
    low, high = tempo_range
    return float(max(low, min(high, tempo)))


def build_plan(timeline: Timeline, intent: ScenarioIntent, tempo_range: List[int]) -> MusicPlan:
    """Construct the n-segment structured blueprint P = {p1, ..., pn}."""
    segments: List[SegmentPlan] = []
    duration = max(1e-3, timeline.duration_s)
    mood_votes: Dict[str, float] = {}
    motif_id = 0
    previous_scale = None

    for index, event in enumerate(timeline.events):
        position = event.start_s / duration
        mood = fuse_mood(intent, event.stats, position)
        profile = mood_profile(mood)
        intensity = plan_segment_intensity(mood, event.stats, position, intent)
        tempo = plan_segment_tempo(mood, intensity, tempo_range)

        # Musical continuity: segments sharing a scale share a motif group,
        # so the melody phrase can recur across segment boundaries.
        if previous_scale is not None and profile["scale"] != previous_scale:
            motif_id = index
        previous_scale = profile["scale"]

        instruments = list(profile["instruments"])
        for inst in intent.instruments:
            if inst not in instruments:
                instruments.append(inst)
        if "drums" in instruments and profile["drums"] == "none" and intensity > 0.55:
            instruments.remove("drums")

        segments.append(
            SegmentPlan(
                index=index,
                start_s=event.start_s,
                end_s=event.end_s,
                mood=mood,
                intensity=intensity,
                tempo_bpm=tempo,
                instruments=instruments,
                scale=profile["scale"],
                motif_id=motif_id,
            )
        )
        mood_votes[mood] = mood_votes.get(mood, 0.0) + event.duration_s

    # Guarantee contiguity and exact coverage of the video duration.
    for i, segment in enumerate(segments):
        segment.index = i
        segment.start_s = 0.0 if i == 0 else segments[i - 1].end_s
        if i == len(segments) - 1:
            segment.end_s = timeline.duration_s
        else:
            segment.end_s = timeline.events[i].end_s

    global_mood = max(mood_votes, key=mood_votes.get) if mood_votes else intent.moods[0]
    return MusicPlan(
        segments=segments,
        scenario=intent.text,
        global_mood=global_mood,
        metadata={
            "scenario_intent": intent.to_dict(),
            "duration_s": round(timeline.duration_s, 3),
            "events": [
                {"start_s": round(e.start_s, 3), "end_s": round(e.end_s, 3), "caption": e.caption}
                for e in timeline.events
            ],
        },
    )


def validate_plan(plan: MusicPlan, tempo_range: List[int] | None = None) -> List[str]:
    """Schema validation: mood vocabulary, tempo and intensity bounds, coverage."""
    errors: List[str] = []
    if not plan.segments:
        errors.append("plan has no segments")
        return errors

    low, high = tempo_range or [60, 150]
    cursor = 0.0
    for segment in plan.segments:
        where = "segment %d" % segment.index
        if segment.mood not in MOOD_LIBRARY:
            errors.append("%s: mood '%s' outside vocabulary" % (where, segment.mood))
        if not (0.0 <= segment.intensity <= 1.0):
            errors.append("%s: intensity %.2f outside [0, 1]" % (where, segment.intensity))
        if not (40 <= segment.tempo_bpm <= 180):
            errors.append("%s: tempo %.1f outside [40, 180] BPM" % (where, segment.tempo_bpm))
        elif not (low <= segment.tempo_bpm <= high):
            errors.append("%s: tempo %.1f outside planning range [%d, %d]" % (where, segment.tempo_bpm, low, high))
        if segment.end_s <= segment.start_s:
            errors.append("%s: non-positive duration" % where)
        if abs(segment.start_s - cursor) > 1e-6:
            errors.append("%s: gap or overlap at t=%.3f" % (where, segment.start_s))
        cursor = segment.end_s
        for inst in segment.instruments:
            if inst not in INSTRUMENTS:
                errors.append("%s: unknown instrument '%s'" % (where, inst))
    if not errors and abs(cursor - plan.metadata.get("duration_s", cursor)) > 0.5:
        errors.append("plan does not cover the video duration")
    return errors
