"""Scenario-aware fusion (survey Section VI).

The scenario text S encodes the user's stylistic intent, which the video
alone cannot express.  Fusion combines S with the event timeline E into
a unified musical intent M = f_fuse(S, E), realized here as a parsed
``ScenarioIntent`` plus per-scene mood blending used by the planner.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List

MOOD_VOCAB = [
    "peaceful", "calm", "happy", "warm", "emotional", "sad", "suspense",
    "tense", "dark", "action", "energetic", "epic", "triumphant",
    "celebration", "dreamy", "mysterious", "fantasy",
]

INSTRUMENT_VOCAB = ["pad", "piano", "strings", "drums", "flute", "synth", "bass", "guitar"]

_SYNONYMS = {
    "melancholic": "emotional", "melancholy": "emotional", "sorrowful": "sad",
    "mournful": "sad", "horror": "dark", "scary": "dark", "eerie": "mysterious",
    "chase": "action", "battle": "action", "fight": "action", "fast": "energetic",
    "upbeat": "happy", "joyful": "happy", "cheerful": "happy", "party": "celebration",
    "festival": "celebration", "meditative": "calm", "soothing": "calm",
    "romantic": "warm", "nostalgic": "emotional", "majestic": "epic",
    "heroic": "triumphant", "magical": "fantasy", "ethereal": "dreamy",
    "ambient": "calm", "dramatic": "tense", "thriller": "suspense",
}

_ENERGY_MODIFIERS = {
    "rising": ["intensif", "build", "crescendo", "climax", "escalat", "rise", "swell"],
    "falling": ["fade", "calm down", "settle", "resolve", "descend", "wind down"],
}


@dataclass
class ScenarioIntent:
    """Parsed user intent extracted from the scenario prompt S."""

    text: str
    moods: List[str] = field(default_factory=list)
    instruments: List[str] = field(default_factory=list)
    energy_curve: str = "flat"  # rising | falling | flat
    energy_bias: float = 0.0    # -1 .. +1

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "moods": list(self.moods),
            "instruments": list(self.instruments),
            "energy_curve": self.energy_curve,
            "energy_bias": round(self.energy_bias, 3),
        }


def fuse_scenario(scenario: str) -> ScenarioIntent:
    """Parse the scenario text for moods, instruments and energy shaping."""
    text = (scenario or "").strip()
    lowered = text.lower()
    words = set(re.findall(r"[a-z]+", lowered))

    moods = [mood for mood in MOOD_VOCAB if mood in words]
    for word, mood in _SYNONYMS.items():
        if word in words and mood not in moods:
            moods.append(mood)
    if not moods:
        moods = ["happy"]

    def position(mood: str) -> int:
        candidates = [lowered.find(mood)]
        candidates += [lowered.find(syn) for syn, target in _SYNONYMS.items() if target == mood]
        found = [c for c in candidates if c >= 0]
        return min(found) if found else 10 ** 6

    moods.sort(key=position)

    instruments = [inst for inst in INSTRUMENT_VOCAB if inst in words]
    if not instruments:
        instruments = ["pad", "piano", "drums"]

    energy_curve = "flat"
    for curve, stems in _ENERGY_MODIFIERS.items():
        if any(stem in lowered for stem in stems):
            energy_curve = curve
            break

    energy_bias = 0.0
    if energy_curve == "rising":
        energy_bias = 0.25
    elif energy_curve == "falling":
        energy_bias = -0.25
    if any(w in lowered for w in ("epic", "powerful", "intense", "high energy")):
        energy_bias += 0.15
    if any(w in lowered for w in ("gentle", "soft", "quiet")):
        energy_bias -= 0.15
    energy_bias = max(-0.5, min(0.5, energy_bias))

    return ScenarioIntent(
        text=text,
        moods=moods,
        instruments=instruments,
        energy_curve=energy_curve,
        energy_bias=energy_bias,
    )


def visual_mood(stats: dict) -> tuple[str, float]:
    """Derive a mood label from visual statistics with a confidence."""
    brightness = stats.get("brightness", 0.5)
    motion = stats.get("motion", 0.0)
    saturation = stats.get("saturation", 0.3)

    if brightness < 0.3 and motion < 0.05:
        return "suspense", 0.7
    if motion > 0.12 or brightness > 0.7 and motion > 0.06:
        return "action", 0.75
    if brightness > 0.55 and saturation > 0.45:
        return "celebration", 0.6
    if saturation < 0.2 and brightness < 0.5:
        return "mysterious", 0.55
    if brightness > 0.5 and motion < 0.03:
        return "peaceful", 0.6
    if brightness < 0.45:
        return "emotional", 0.5
    return "happy", 0.45


def fuse_mood(intent: ScenarioIntent, stats: dict, position: float) -> str:
    """Blend scenario mood with visual mood.

    The scenario sets the overall style (weight ~0.55 for the leading mood,
    decaying for secondary ones), while the visual mood of the scene keeps
    a comparable weight so that distinct scenes still yield distinct music.
    ``position`` in [0, 1] indexes the scene along the video and shapes a
    rising/falling energy curve.
    """
    visual, confidence = visual_mood(stats)
    scores: dict[str, float] = {}
    for rank, mood in enumerate(intent.moods[:3]):
        scores[mood] = scores.get(mood, 0.0) + 0.55 / (1.0 + 0.7 * rank)
    scores[visual] = scores.get(visual, 0.0) + 0.55 * confidence

    if intent.energy_curve == "rising" and position > 0.4:
        scores["action"] = scores.get("action", 0.0) + 0.20 * position
        scores["epic"] = scores.get("epic", 0.0) + 0.12 * position
    elif intent.energy_curve == "falling" and position > 0.4:
        scores["calm"] = scores.get("calm", 0.0) + 0.20 * position

    return max(scores, key=scores.get)
