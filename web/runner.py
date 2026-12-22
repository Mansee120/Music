"""Pipeline execution helpers shared by the HTTP routes.

Each function here turns a request payload into a completed, persisted run
(or an export of one), keeping the HTTP layer in ``app.py`` thin.
"""

from __future__ import annotations

import base64
import json
import os
import re
import shutil
import time
import uuid
from typing import Any, Callable, Dict

import numpy as np

from music_streamer.assembler import write_wav
from music_streamer.baselines import no_fusion_plan, text_only_plan
from music_streamer.config import load_config
from music_streamer.demo import create_demo_video
from music_streamer.evaluator import Evaluator
from music_streamer.generator import get_backend, render_track
from music_streamer.pipeline import run_pipeline
from music_streamer.planner import mood_profile, validate_plan
from music_streamer.report import plot_report, write_run_pdf
from music_streamer.types import MusicPlan, RefinementRecord, ScoreBreakdown, SegmentPlan
from web import jobs, settings
from web.database import get_database

_VIDEO_EXTENSIONS = {
    "mp4": "mp4", "webm": "webm", "quicktime": "mov", "ogg": "ogv",
    "x-matroska": "mkv", "avi": "avi",
}


# ------------------------------------------------------------------ helpers

def decode_video(data_url: str) -> tuple[bytes, str] | None:
    """Decode a base64 video data URL into (bytes, file extension)."""
    match = re.match(r"data:video/([\w.+-]+);base64,(.*)", data_url or "", re.S)
    if not match:
        return None
    extension = _VIDEO_EXTENSIONS.get(match.group(1).lower(), "mp4")
    try:
        return base64.b64decode(match.group(2), validate=False), extension
    except Exception:
        return None


def plan_from_dict(data: dict) -> MusicPlan:
    segments = [SegmentPlan(**segment) for segment in data.get("segments", [])]
    return MusicPlan(
        segments=segments,
        scenario=data.get("scenario", ""),
        global_mood=data.get("global_mood", "happy"),
        metadata=data.get("metadata") or {},
    )


def _history_from_stored(records: list) -> list:
    history = []
    for record in records:
        score = record.get("score") or {}
        history.append(
            RefinementRecord(
                iteration=int(record.get("iteration", 0)),
                target=record.get("target") or "-",
                tags=list(record.get("tags") or []),
                score=ScoreBreakdown(
                    semantic=float(score.get("semantic", 0.0)),
                    emotion=float(score.get("emotion", 0.0)),
                    temporal=float(score.get("temporal", 0.0)),
                    artifact=float(score.get("artifact", 0.0)),
                    total=float(score.get("total", 0.0)),
                ),
            )
        )
    return history


def _base_config(job_dir: str, options: Dict[str, Any] | None = None) -> Dict[str, Any]:
    overrides: Dict[str, Any] = {"output_dir": job_dir}
    options = options or {}
    for key in ("sample_interval_s", "max_refinements", "seed", "sample_rate"):
        value = options.get(key)
        if value is not None:
            overrides[key] = value
    if options.get("generator_backend"):
        overrides["generator_backend"] = options["generator_backend"]
    if options.get("captioner_backend"):
        overrides["captioner_backend"] = options["captioner_backend"]
    return load_config(settings.CONFIG_PATH, overrides)


def _new_job_dir() -> tuple[str, str]:
    job = uuid.uuid4().hex[:10]
    job_dir = os.path.join(settings.JOBS_DIR, job)
    os.makedirs(job_dir, exist_ok=True)
    return job, job_dir


def _demo_clip() -> str:
    """Generate the synthetic demo clip once and cache it.

    VP8 encoding of the 24 s clip takes tens of seconds, so it is created
    a single time and copied into each run directory afterwards.
    """
    cache_dir = os.path.join(settings.JOBS_DIR, "_demo")
    os.makedirs(cache_dir, exist_ok=True)
    cached = os.path.join(cache_dir, "demo_clip.webm")
    if not os.path.exists(cached):
        temporary = cached + ".tmp.webm"
        create_demo_video(temporary)
        os.replace(temporary, cached)
    return cached


def _materialize_video(payload: dict, job_dir: str) -> str:
    if payload.get("demo"):
        cached = _demo_clip()
        target = os.path.join(job_dir, "demo_clip.webm")
        shutil.copyfile(cached, target)
        return target
    decoded = decode_video(payload.get("video") or "")
    if not decoded:
        raise ValueError("Missing or invalid video upload")
    raw, extension = decoded
    video = os.path.join(job_dir, "upload." + extension)
    with open(video, "wb") as handle:
        handle.write(raw)
    return video


# ------------------------------------------------------------------ runs

def execute_run(video: str, scenario: str, options: Dict[str, Any], job: str,
                job_dir: str, on_stage: Callable[[str], None] | None = None) -> dict:
    """Run the pipeline, write artifacts, persist to the database."""
    cfg = _base_config(job_dir, options)
    result = run_pipeline(video, scenario, cfg, on_stage=on_stage)
    public = {key: value for key, value in result.items() if not key.startswith("_")}

    plot_report(os.path.join(job_dir, "run_report.png"), result["_final_plan"], result["_history"])
    with open(os.path.join(job_dir, "music_plan.json"), "w", encoding="utf-8") as handle:
        json.dump(public["plan"], handle, indent=2)

    stem = os.path.splitext(os.path.basename(video))[0]
    media_filenames = {
        "audio": "%s_soundtrack.wav" % stem,
        "figure": "run_report.png",
        "plan": "music_plan.json",
        "video": os.path.basename(video),
    }
    if on_stage:
        on_stage("saving")
    get_database().save_run({
        "id": job,
        "scenario": scenario,
        "video_name": os.path.basename(video),
        "duration_s": public["video_meta"]["duration_s"],
        "captioner": public["captioner"],
        "generator_backend": public["generator_backend"],
        "runtime_s": public["runtime_s"],
        "scores": public["scores"],
        "plan": public["plan"],
        "timeline": public["timeline"],
        "history": public["refinement_history"],
        "artifacts": media_filenames,
    })
    return {
        "job": job,
        "result": public,
        "media": {kind: "/media/%s/%s" % (job, name) for kind, name in media_filenames.items()},
    }


def run_pipeline_job(payload: dict, on_stage: Callable[[str], None] | None = None) -> dict:
    """POST /api/run body: {demo | video, scenario, options}."""
    scenario = str(payload.get("scenario") or "cinematic soundtrack")
    job, job_dir = _new_job_dir()
    video = _materialize_video(payload, job_dir)
    return execute_run(video, scenario, payload.get("options") or {}, job, job_dir, on_stage)


def run_scenario_on_video(video: str, scenario: str, options: Dict[str, Any]) -> dict:
    """Run one scenario against an already prepared video (batch items)."""
    job, job_dir = _new_job_dir()
    copied = os.path.join(job_dir, os.path.basename(video))
    shutil.copyfile(video, copied)
    return execute_run(copied, scenario, options, job, job_dir)


def start_run_job(payload: dict) -> str:
    return jobs.start_run(lambda on_stage: run_pipeline_job(payload, on_stage))


def start_batch(payload: dict) -> str:
    scenarios = [str(item).strip() for item in (payload.get("scenarios") or []) if str(item).strip()]
    if not scenarios:
        raise ValueError("Provide at least one scenario")
    batch_dir = os.path.join(settings.JOBS_DIR, "batch_" + uuid.uuid4().hex[:8])
    os.makedirs(batch_dir, exist_ok=True)
    video = _materialize_video(payload, batch_dir)
    options = payload.get("options") or {}
    return jobs.start_batch(lambda scenario: run_scenario_on_video(video, scenario, options), scenarios)


# ------------------------------------------------------------- regenerate

def regenerate_from_plan(plan_data: dict, seed: int | None = None,
                         on_stage: Callable[[str], None] | None = None) -> dict:
    """Re-synthesize and re-evaluate an edited plan (human-in-the-loop)."""
    plan = plan_from_dict(plan_data)
    job, job_dir = _new_job_dir()
    options = {"seed": seed} if seed is not None else None
    cfg = _base_config(job_dir, options)
    errors = validate_plan(plan, cfg["tempo_range"])
    if errors:
        raise ValueError("Invalid plan: " + "; ".join(errors))

    if on_stage:
        on_stage("generation")
    backend = get_backend(cfg["generator_backend"])
    evaluator = Evaluator(cfg["weights"], tolerance_s=cfg["temporal_tolerance_s"])
    started = time.perf_counter()
    audio = render_track(plan, backend, cfg["sample_rate"], cfg["crossfade_s"], cfg["seed"])
    score = evaluator.score(plan, audio, cfg["sample_rate"])
    runtime = round(time.perf_counter() - started, 2)

    write_wav(os.path.join(job_dir, "edited_soundtrack.wav"), audio, cfg["sample_rate"])
    history = [RefinementRecord(iteration=0, score=score, target="-", tags=[])]
    plot_report(os.path.join(job_dir, "run_report.png"), plan, history)
    with open(os.path.join(job_dir, "music_plan.json"), "w", encoding="utf-8") as handle:
        json.dump(plan.to_dict(), handle, indent=2)

    duration = plan.metadata.get("duration_s") or plan.segments[-1].end_s
    timeline = [
        {"start_s": segment.start_s, "end_s": segment.end_s, "caption": segment.mood}
        for segment in plan.segments
    ]
    get_database().save_run({
        "id": job,
        "scenario": plan.scenario or "edited plan",
        "video_name": None,
        "duration_s": duration,
        "captioner": "manual edit",
        "generator_backend": getattr(backend, "name", "procedural"),
        "runtime_s": runtime,
        "scores": score.as_dict(),
        "plan": plan.to_dict(),
        "timeline": timeline,
        "history": [record.to_dict() for record in history],
        "artifacts": {
            "audio": "edited_soundtrack.wav",
            "figure": "run_report.png",
            "plan": "music_plan.json",
        },
    })
    return {
        "job": job,
        "result": {
            "scenario": plan.scenario,
            "video": None,
            "captioner": "manual edit",
            "generator_backend": getattr(backend, "name", "procedural"),
            "runtime_s": runtime,
            "plan": plan.to_dict(),
            "timeline": timeline,
            "scores": score.as_dict(),
            "refinement_history": [record.to_dict() for record in history],
        },
        "media": {
            "audio": "/media/%s/edited_soundtrack.wav" % job,
            "figure": "/media/%s/run_report.png" % job,
            "plan": "/media/%s/music_plan.json" % job,
        },
    }


# ------------------------------------------------------------- comparison

def comparison(job: str) -> dict | None:
    """Re-evaluate a stored run against the ablation baselines."""
    stored = get_database().get_run(job)
    if not stored:
        return None
    plan = plan_from_dict(stored["result"]["plan"])
    cfg = load_config(settings.CONFIG_PATH)
    backend = get_backend(cfg["generator_backend"])
    evaluator = Evaluator(cfg["weights"], tolerance_s=cfg["temporal_tolerance_s"])

    variants = [
        ("Baseline A - text-only", text_only_plan(plan)),
        ("Baseline B - captions, no fusion", no_fusion_plan(plan)),
        ("Proposed - full pipeline", plan),
    ]
    rows = []
    for label, variant in variants:
        started = time.perf_counter()
        audio = render_track(variant, backend, cfg["sample_rate"], cfg["crossfade_s"], cfg["seed"])
        score = evaluator.score(variant, audio, cfg["sample_rate"])
        rows.append({
            "method": label,
            "scores": score.as_dict(),
            "runtime_s": round(time.perf_counter() - started, 2),
        })
    return {"job": job, "rows": rows}


# --------------------------------------------------------------- exports

def _srt_time(seconds: float) -> str:
    milliseconds = int(round(max(0.0, seconds) * 1000))
    hours, rest = divmod(milliseconds, 3600_000)
    minutes, rest = divmod(rest, 60_000)
    secs, millis = divmod(rest, 1000)
    return "%02d:%02d:%02d,%03d" % (hours, minutes, secs, millis)


def captions_srt(run_id: str) -> str | None:
    """SRT subtitles describing the video event timeline."""
    stored = get_database().get_run(run_id)
    if not stored:
        return None
    blocks = []
    for index, event in enumerate(stored["result"]["timeline"], start=1):
        blocks.append(str(index))
        blocks.append("%s --> %s" % (_srt_time(event["start_s"]), _srt_time(event["end_s"])))
        blocks.append(event.get("caption") or "")
        blocks.append("")
    return "\n".join(blocks)


def soundtrack_midi(run_id: str) -> str | None:
    """Generate (and cache) a MIDI export of the stored plan."""
    from music_streamer.midi_export import plan_to_midi

    stored = get_database().get_run(run_id)
    if not stored:
        return None
    job_dir = os.path.join(settings.JOBS_DIR, run_id)
    os.makedirs(job_dir, exist_ok=True)
    path = os.path.join(job_dir, "soundtrack.mid")
    plan_to_midi(plan_from_dict(stored["result"]["plan"]), path)
    return path


def report_pdf(run_id: str) -> str | None:
    """Generate (and cache) a PDF report for a stored run."""
    stored = get_database().get_run(run_id)
    if not stored:
        return None
    job_dir = os.path.join(settings.JOBS_DIR, run_id)
    os.makedirs(job_dir, exist_ok=True)
    path = os.path.join(job_dir, "run_report.pdf")
    result = stored["result"]
    plan = plan_from_dict(result["plan"])
    history = _history_from_stored(result.get("refinement_history") or [])
    meta = {
        "run_id": run_id,
        "created_at": result.get("created_at") or "-",
        "captioner": result.get("captioner") or "-",
        "generator_backend": result.get("generator_backend") or "-",
        "runtime_s": result.get("runtime_s") or "-",
        "scores": result.get("scores") or {},
    }
    write_run_pdf(path, plan, history, meta)
    return path


# ------------------------------------------------------------ variations

def variations(plan_data: dict, count: int = 4, base_seed: int | None = None) -> dict:
    """Render several seeded variants of a plan and score each one.

    Each variant combines a new seed with a small plan perturbation
    (intensity and tempo scaling) so the grid explores the plan space,
    not just note noise. The variant plans are returned so the UI can
    load the best one back into the editor.
    """
    plan = plan_from_dict(plan_data)
    config = load_config(settings.CONFIG_PATH)
    errors = validate_plan(plan, config["tempo_range"])
    if errors:
        raise ValueError("Invalid plan: " + "; ".join(errors))
    backend = get_backend(config["generator_backend"])
    evaluator = Evaluator(config["weights"], tolerance_s=config["temporal_tolerance_s"])
    count = max(2, min(8, int(count or 4)))
    base = int(base_seed if base_seed is not None else config["seed"])
    job, job_dir = _new_job_dir()

    rows = []
    for index in range(count):
        seed = base + index + 1
        variant = plan.copy()
        intensity_factor = 0.90 + 0.05 * index
        tempo_factor = 0.96 + 0.02 * index
        for segment in variant.segments:
            segment.intensity = min(1.0, segment.intensity * intensity_factor)
            segment.tempo_bpm = float(np.clip(segment.tempo_bpm * tempo_factor, 40, 180))
        audio = render_track(variant, backend, config["sample_rate"], config["crossfade_s"], seed)
        score = evaluator.score(variant, audio, config["sample_rate"])
        filename = "variation_%d.wav" % (index + 1)
        write_wav(os.path.join(job_dir, filename), audio, config["sample_rate"])
        rows.append({
            "index": index + 1,
            "seed": seed,
            "scores": score.as_dict(),
            "audio": "/media/%s/%s" % (job, filename),
            "plan": variant.to_dict(),
        })
    best = max(rows, key=lambda row: row["scores"]["total"])
    return {"job": job, "rows": rows, "best": best["index"]}


# ----------------------------------------------------------- stem export

def stems_zip(run_id: str) -> str | None:
    """Export the run's soundtrack as separate pad/bass/melody/drums WAVs."""
    import zipfile

    from music_streamer.assembler import assemble_segments, normalize
    from music_streamer.synth import STEM_NAMES, synthesize_stems

    stored = get_database().get_run(run_id)
    if not stored:
        return None
    plan = plan_from_dict(stored["result"]["plan"])
    cfg = load_config(settings.CONFIG_PATH)
    sr = cfg["sample_rate"]
    job_dir = os.path.join(settings.JOBS_DIR, run_id)
    os.makedirs(job_dir, exist_ok=True)
    starts = [segment.start_s for segment in plan.segments]

    per_stem = {name: [] for name in STEM_NAMES}
    for segment in plan.segments:
        rendered = synthesize_stems(segment, sr=sr, seed=cfg["seed"])
        for name in STEM_NAMES:
            per_stem[name].append(rendered[name])

    zip_path = os.path.join(job_dir, "stems.zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in STEM_NAMES:
            wave = normalize(assemble_segments(per_stem[name], starts, sr, cfg["crossfade_s"]))
            wav_path = os.path.join(job_dir, "stem_%s.wav" % name)
            write_wav(wav_path, wave, sr)
            archive.write(wav_path, "stem_%s.wav" % name)
    return zip_path


# ---------------------------------------------------------- mood library

def moods() -> list:
    """The mood vocabulary with metadata and preview URLs."""
    from music_streamer.planner import MOOD_LIBRARY

    items = []
    for name, profile in sorted(MOOD_LIBRARY.items()):
        items.append({
            "name": name,
            "tempo": profile["tempo"],
            "intensity": profile["intensity"],
            "valence": profile["valence"],
            "arousal": profile["arousal"],
            "scale": profile["scale"],
            "instruments": profile["instruments"],
            "preview": "/api/moods/%s.wav" % name,
        })
    return items


def mood_preview(mood: str) -> str | None:
    """Render (and cache) a four-second preview of one mood."""
    from music_streamer.planner import MOOD_LIBRARY
    from music_streamer.synth import synthesize_segment
    from music_streamer.types import SegmentPlan

    if mood not in MOOD_LIBRARY:
        return None
    directory = os.path.join(settings.JOBS_DIR, "_moods")
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, "%s.wav" % mood)
    if os.path.exists(path):
        return path
    profile = MOOD_LIBRARY[mood]
    segment = SegmentPlan(
        index=0,
        start_s=0.0,
        end_s=4.0,
        mood=mood,
        intensity=profile["intensity"],
        tempo_bpm=float(profile["tempo"]),
        instruments=list(profile["instruments"]),
        scale=profile["scale"],
    )
    write_wav(path, synthesize_segment(segment, sr=22050, seed=5), 22050)
    return path


# ------------------------------------------------------------ album art

def album_cover(run_id: str) -> str | None:
    """Generate (and cache) a cover image for a run from its mood palette."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import hsv_to_rgb
    from matplotlib.patches import Rectangle

    stored = get_database().get_run(run_id)
    if not stored:
        return None
    result = stored["result"]
    plan = plan_from_dict(result["plan"])
    job_dir = os.path.join(settings.JOBS_DIR, run_id)
    os.makedirs(job_dir, exist_ok=True)
    path = os.path.join(job_dir, "cover.png")

    profile = mood_profile(plan.global_mood)
    hue = 0.62 + 0.28 * profile["valence"] - 0.10 * profile["arousal"]
    hue %= 1.0
    base = hsv_to_rgb(np.array([hue, 0.55, 0.28]))
    glow = hsv_to_rgb(np.array([(hue + 0.08) % 1.0, 0.65, 0.85]))

    fig = plt.figure(figsize=(6, 6), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    gradient = np.linspace(0, 1, 256)[:, None] * (glow - base) + base
    ax.imshow(gradient, extent=[0, 1, 0, 1], aspect="auto", origin="lower", zorder=0)
    for radius, alpha in ((0.62, 0.10), (0.48, 0.14), (0.34, 0.18)):
        ax.add_patch(plt.Circle((0.30, 0.72), radius, color=glow, alpha=alpha, zorder=1))

    ax.text(0.08, 0.86, "MUSIC STREAMER", fontsize=12, color="white", alpha=0.75,
            family="monospace", zorder=3)
    title = plan.scenario or "Cinematic Soundtrack"
    wrapped = [title[i:i + 22] for i in range(0, min(len(title), 66), 22)]
    for offset, line in enumerate(wrapped[:3]):
        ax.text(0.08, 0.62 - 0.09 * offset, line, fontsize=24, weight="bold",
                color="white", zorder=3)
    ax.text(0.08, 0.36, plan.global_mood.upper(), fontsize=13, color="white",
            alpha=0.85, family="monospace", zorder=3)
    ax.text(0.08, 0.30, "%d segments  -  S_total %.2f" % (
        len(plan.segments), (result.get("scores") or {}).get("total") or 0.0),
        fontsize=10.5, color="white", alpha=0.7, family="monospace", zorder=3)

    total = max(1e-6, plan.segments[-1].end_s)
    for segment in plan.segments:
        width = (segment.end_s - segment.start_s) / total
        shade = 0.35 + 0.55 * segment.intensity
        ax.add_patch(Rectangle(
            (segment.start_s / total, 0.10), max(0.01, width - 0.005), 0.08 + 0.10 * segment.intensity,
            color=(shade, shade * 0.9, shade), alpha=0.85, zorder=3))

    fig.savefig(path, facecolor=base)
    plt.close(fig)
    return path
