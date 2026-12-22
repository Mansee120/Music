"""Ablation baselines mirroring the survey's comparison table.

* ``text_only_plan`` - Baseline A: a single static segment driven only by
  the scenario mood, with no temporal structure at all.
* ``no_fusion_plan``  - Baseline B: keeps the video-derived segment
  boundaries but drops scenario-aware shaping (tempo, intensity and
  instrumentation revert to the mood defaults).

The full pipeline plan is the third configuration in the comparison.
"""

from __future__ import annotations

from .planner import mood_profile
from .types import MusicPlan, SegmentPlan


def text_only_plan(plan: MusicPlan) -> MusicPlan:
    duration = plan.metadata.get("duration_s") or plan.segments[-1].end_s
    profile = mood_profile(plan.global_mood)
    segment = SegmentPlan(
        index=0,
        start_s=0.0,
        end_s=duration,
        mood=plan.global_mood,
        intensity=profile["intensity"],
        tempo_bpm=float(profile["tempo"]),
        instruments=list(profile["instruments"]),
        scale=profile["scale"],
    )
    return MusicPlan(
        segments=[segment],
        scenario=plan.scenario,
        global_mood=plan.global_mood,
        metadata={"variant": "text_only", "duration_s": duration},
    )


def no_fusion_plan(plan: MusicPlan) -> MusicPlan:
    segments = []
    for segment in plan.segments:
        profile = mood_profile(segment.mood)
        segments.append(
            SegmentPlan(
                index=segment.index,
                start_s=segment.start_s,
                end_s=segment.end_s,
                mood=segment.mood,
                intensity=profile["intensity"],
                tempo_bpm=float(profile["tempo"]),
                instruments=list(profile["instruments"]),
                scale=segment.scale or profile["scale"],
            )
        )
    return MusicPlan(
        segments=segments,
        scenario=plan.scenario,
        global_mood=plan.global_mood,
        metadata={"variant": "no_fusion", "duration_s": plan.metadata.get("duration_s")},
    )
