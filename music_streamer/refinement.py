"""Feedback-guided refinement (survey Section VII-C).

If the composite fitness falls below tau, the weakest component is
identified and the plan is repaired with targeted corrective tags.
Regeneration is bounded to K_max attempts (each costs a synthesis pass),
and the best candidate seen is retained.
"""

from __future__ import annotations

from typing import Callable, List, Tuple

from .planner import MOOD_LIBRARY, mood_profile, validate_plan
from .types import MusicPlan, RefinementRecord, ScoreBreakdown

RenderFn = Callable[[MusicPlan], "object"]
ScoreFn = Callable[[MusicPlan, "object"], ScoreBreakdown]

_SCALE_BY_VALENCE = {"low": "minor", "mid": "dorian", "high": "major"}


def _retime(plan: MusicPlan) -> None:
    for segment in plan.segments:
        segment.start_s = 0.0 if segment.index == 0 else plan.segments[segment.index - 1].end_s


def _repair_semantic(plan: MusicPlan) -> List[str]:
    tags = []
    for segment in plan.segments:
        profile = mood_profile(segment.mood)
        merged = list(dict.fromkeys(profile["instruments"] + segment.instruments))
        segment.instruments = merged
        if segment.intensity > 0.6 and "drums" not in segment.instruments and profile["drums"] != "none":
            segment.instruments.append("drums")
        tag = "align instrumentation to '%s' at t=%.1fs" % (segment.mood, segment.start_s)
        segment.tags.append(tag)
        tags.append(tag)
    return tags


def _repair_emotion(plan: MusicPlan) -> List[str]:
    tags = []
    for segment in plan.segments:
        profile = mood_profile(segment.mood)
        if profile["arousal"] > 0.55:
            segment.tempo_bpm = min(150.0, segment.tempo_bpm * 1.12)
            segment.intensity = min(1.0, segment.intensity + 0.1)
            tag = "raise tempo/energy toward target arousal at t=%.1fs" % segment.start_s
        else:
            segment.tempo_bpm = max(60.0, segment.tempo_bpm * 0.92)
            segment.intensity = max(0.05, segment.intensity - 0.08)
            tag = "soften tempo/energy toward target arousal at t=%.1fs" % segment.start_s
        if profile["valence"] < 0.42 and segment.scale in ("major", "lydian", "dorian"):
            segment.scale = "minor"
            tag += " (shift to minor)"
        elif profile["valence"] > 0.62 and segment.scale in ("minor", "phrygian", "harmonic_minor"):
            segment.scale = "major"
            tag += " (shift to major)"
        segment.tags.append(tag)
        tags.append(tag)
    return tags


def _repair_temporal(plan: MusicPlan) -> List[str]:
    tags = []
    events = plan.metadata.get("events", [])
    event_starts = [e["start_s"] for e in events] or []
    if event_starts and len(plan.segments) > 1:
        for segment in plan.segments[1:]:
            nearest = min(event_starts, key=lambda t: abs(t - segment.start_s))
            if abs(nearest - segment.start_s) <= 2.0:
                segment.start_s = nearest
                plan.segments[segment.index - 1].end_s = nearest
                tag = "snap transition to scene boundary at t=%.1fs" % nearest
                segment.tags.append(tag)
                tags.append(tag)

    for i in range(1, len(plan.segments)):
        previous, current = plan.segments[i - 1], plan.segments[i]
        if previous.mood == current.mood:
            alternatives = [m for m in MOOD_LIBRARY if m != current.mood]
            current.mood = min(alternatives, key=lambda m: abs(MOOD_LIBRARY[m]["arousal"] - current.intensity))
            current.scale = mood_profile(current.mood)["scale"]
            tag = "increase contrast at t=%.1fs ('%s')" % (current.start_s, current.mood)
            current.tags.append(tag)
            tags.append(tag)
        if "drums" in current.instruments and "drums" not in previous.instruments:
            previous.instruments.append("drums")
    _retime(plan)
    return tags


_REPAIRS = {
    "semantic": _repair_semantic,
    "emotion": _repair_emotion,
    "temporal": _repair_temporal,
}


def repair_plan(plan: MusicPlan, weakest: str) -> Tuple[MusicPlan, List[str]]:
    """Return a repaired deep copy of the plan plus corrective tags."""
    candidate = plan.copy()
    tags = _REPAIRS[weakest](candidate)
    return candidate, tags


def refine(
    plan: MusicPlan,
    render_fn: RenderFn,
    score_fn: ScoreFn,
    threshold: float = 0.72,
    max_refinements: int = 2,
    tempo_range: List[int] | None = None,
) -> Tuple[MusicPlan, object, ScoreBreakdown, List[RefinementRecord]]:
    """Bounded iterative repair loop retaining the best candidate seen."""
    audio = render_fn(plan)
    score = score_fn(plan, audio)
    best_plan, best_audio, best_score = plan, audio, score
    history = [RefinementRecord(iteration=0, score=score, target="-", tags=[])]
    attempted: set = set()

    for iteration in range(1, max_refinements + 1):
        if score.total >= threshold:
            break
        weakest = score.weakest()
        if weakest in attempted:
            # Diversity guard against over-optimizing one metric: rotate to
            # a component that has not been repaired yet.
            remaining = [c for c in ("semantic", "emotion", "temporal") if c not in attempted]
            weakest = remaining[0] if remaining else weakest
        attempted.add(weakest)
        candidate, tags = repair_plan(plan, weakest)
        if validate_plan(candidate, tempo_range):
            break
        candidate_audio = render_fn(candidate)
        candidate_score = score_fn(candidate, candidate_audio)
        history.append(
            RefinementRecord(iteration=iteration, score=candidate_score, target=weakest, tags=tags)
        )
        if candidate_score.total > best_score.total:
            best_plan, best_audio, best_score = candidate, candidate_audio, candidate_score
        plan, audio, score = candidate, candidate_audio, candidate_score

    return best_plan, best_audio, best_score, history
