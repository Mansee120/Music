"""End-to-end pipeline orchestration.

video -> sparse sampling -> VLM captions -> event timeline -> scenario
fusion -> structured music plan (validated JSON) -> synthesis ->
composite evaluation -> bounded refinement -> assembled soundtrack.
"""

from __future__ import annotations

import os
import time
from typing import Any, Callable, Dict

from .assembler import mux_audio_video, write_wav
from .config import ensure_output_dir
from .evaluator import Evaluator
from .fusion import fuse_scenario
from .generator import get_backend, render_track
from .perception import caption_frames, get_captioner
from .planner import build_plan, validate_plan
from .refinement import refine
from .timeline import build_timeline
from .video import sample_frames


def run_pipeline(
    video_path: str,
    scenario: str,
    cfg: Dict[str, Any],
    on_stage: Callable[[str], None] | None = None,
) -> Dict[str, Any]:
    timings: Dict[str, float] = {}
    started = time.perf_counter()

    def stage(name: str) -> None:
        if on_stage is not None:
            on_stage(name)

    def tick(stage_name: str, t0: float) -> None:
        timings[stage_name] = round(time.perf_counter() - t0, 3)

    stage("perception")
    t = time.perf_counter()
    samples, meta = sample_frames(
        video_path,
        interval_s=cfg["sample_interval_s"],
        max_frames=cfg["max_frames"],
        adaptive=bool(cfg.get("adaptive_sampling", False)),
        change_threshold=float(cfg.get("change_threshold", 0.05)),
    )
    captioner = get_captioner(cfg["captioner_backend"])
    samples = caption_frames(video_path, samples, captioner)
    tick("perception", t)

    stage("timeline")
    t = time.perf_counter()
    timeline = build_timeline(samples, meta["duration_s"])
    tick("timeline", t)

    stage("planning")
    t = time.perf_counter()
    intent = fuse_scenario(scenario)
    plan = build_plan(timeline, intent, cfg["tempo_range"])
    errors = validate_plan(plan, cfg["tempo_range"])
    if errors:
        raise ValueError("Invalid music plan: %s" % "; ".join(errors))
    tick("planning", t)

    stage("generation")
    t = time.perf_counter()
    backend = get_backend(cfg["generator_backend"])
    evaluator = Evaluator(cfg["weights"], tolerance_s=cfg["temporal_tolerance_s"])

    def render(p):
        return render_track(p, backend, cfg["sample_rate"], cfg["crossfade_s"], cfg["seed"])

    def score(p, audio):
        return evaluator.score(p, audio, cfg["sample_rate"])

    final_plan, final_audio, final_score, history = refine(
        plan,
        render,
        score,
        threshold=cfg["fitness_threshold"],
        max_refinements=cfg["max_refinements"],
        tempo_range=cfg["tempo_range"],
    )
    tick("generation+refinement", t)

    stage("assembly")
    t = time.perf_counter()
    out_dir = ensure_output_dir(cfg)
    stem = os.path.splitext(os.path.basename(video_path))[0]
    wav_path = write_wav(os.path.join(out_dir, "%s_soundtrack.wav" % stem),
                        final_audio, cfg["sample_rate"])
    mp4_path = mux_audio_video(video_path, wav_path,
                              os.path.join(out_dir, "%s_soundtracked.mp4" % stem))
    tick("assembly", t)

    runtime = round(time.perf_counter() - started, 2)
    return {
        "video": os.path.abspath(video_path),
        "video_meta": meta,
        "scenario": scenario,
        "captioner": getattr(captioner, "name", "heuristic"),
        "generator_backend": getattr(backend, "name", "procedural"),
        "timeline": [
            {"start_s": round(e.start_s, 2), "end_s": round(e.end_s, 2), "caption": e.caption}
            for e in timeline.events
        ],
        "plan": final_plan.to_dict(),
        "scores": final_score.as_dict(),
        "refinement_history": [r.to_dict() for r in history],
        "timings_s": timings,
        "runtime_s": runtime,
        "artifacts": {
            "soundtrack_wav": os.path.abspath(wav_path),
            "soundtracked_video": os.path.abspath(mp4_path) if mp4_path else None,
        },
        "_final_plan": final_plan,
        "_final_score": final_score,
        "_history": history,
    }
