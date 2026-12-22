"""Run reporting: console summary, JSON report, figures and PDF."""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402

from .types import MusicPlan, RefinementRecord, ScoreBreakdown  # noqa: E402


def console_summary(
    plan: MusicPlan,
    score: ScoreBreakdown,
    history: List[RefinementRecord],
    runtime_s: float,
) -> str:
    lines = []
    lines.append("")
    lines.append("  Planned segments: %d  |  global mood: %s" % (len(plan.segments), plan.global_mood))
    for segment in plan.segments:
        lines.append(
            "    [%5.1fs - %5.1fs] %-12s intensity=%.2f tempo=%5.1f bpm  (%s)"
            % (segment.start_s, segment.end_s, segment.mood, segment.intensity,
               segment.tempo_bpm, ", ".join(segment.instruments))
        )
    lines.append("")
    lines.append("  Composite fitness  S_semantic=%.3f  S_emotion=%.3f  S_temporal=%.3f  "
                 "artifact=%.3f  =>  S_total=%.3f"
                 % (score.semantic, score.emotion, score.temporal, score.artifact, score.total))
    for record in history:
        lines.append(
            "    iteration %d (target: %-8s) total=%.3f  tags=%d"
            % (record.iteration, record.target, record.score.total, len(record.tags))
        )
    lines.append("  Wall-clock runtime: %.1fs" % runtime_s)
    return "\n".join(lines)


def write_json_report(path: str, payload: Dict[str, Any]) -> str:
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
    return path


def _step(ax, times, values, label, colour):
    ax.step(times, values, where="post", label=label, color=colour, linewidth=2)


def build_figure(plan: MusicPlan, history: List[RefinementRecord]):
    """Fitness curves and the tempo/intensity timeline as one figure."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.2))

    iterations = [r.iteration for r in history] or [0]
    for key, colour in (("semantic", "#4c72b0"), ("emotion", "#dd8452"), ("temporal", "#55a868")):
        ax1.plot(iterations, [getattr(r.score, key) for r in history] or [0.0], marker="o",
                 label=key.capitalize(), color=colour)
    ax1.plot(iterations, [r.score.total for r in history] or [0.0], marker="s",
             linestyle="--", label="Total", color="#222222")
    ax1.set_xlabel("Refinement iteration")
    ax1.set_ylabel("Score")
    ax1.set_ylim(0.0, 1.0)
    ax1.set_title("Fitness across the repair loop")
    ax1.legend(loc="lower right", fontsize=8)
    ax1.grid(alpha=0.3)

    starts = [seg.start_s for seg in plan.segments] + [plan.segments[-1].end_s]
    intensities = [seg.intensity for seg in plan.segments] + [plan.segments[-1].intensity]
    tempos = [seg.tempo_bpm for seg in plan.segments] + [plan.segments[-1].tempo_bpm]
    _step(ax2, starts, intensities, "Intensity", "#c44e52")
    ax2.set_xlabel("Video time (s)")
    ax2.set_ylabel("Intensity", color="#c44e52")
    ax2.set_ylim(0, 1.05)
    ax3 = ax2.twinx()
    _step(ax3, starts, tempos, "Tempo", "#8172b3")
    ax3.set_ylabel("Tempo (BPM)", color="#8172b3")
    for segment in plan.segments[1:]:
        ax2.axvline(segment.start_s, color="#999999", linestyle=":", linewidth=1)
    ax2.set_title("Temporal music plan")
    ax2.grid(alpha=0.3)

    fig.tight_layout()
    return fig


def plot_report(path: str, plan: MusicPlan, history: List[RefinementRecord]) -> str:
    fig = build_figure(plan, history)
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return os.path.abspath(path)


def write_run_pdf(path: str, plan: MusicPlan, history: List[RefinementRecord],
                  meta: Dict[str, Any] | None = None) -> str:
    """Single-file run report: a text summary page plus the figure page."""
    meta = meta or {}
    figure = plt.figure(figsize=(8.27, 11.69))
    figure.text(0.08, 0.95, "Music Streamer - Run Report", fontsize=20, weight="bold")
    figure.text(0.08, 0.925, "Scenario-aware multimodal music generation for video",
                fontsize=10, style="italic", color="#555555")

    y = 0.885
    rows = [
        "Run ID       : %s" % meta.get("run_id", "-"),
        "Created      : %s" % meta.get("created_at", "-"),
        "Scenario     : %s" % (plan.scenario or "-"),
        "Captioner    : %s" % meta.get("captioner", "-"),
        "Generator    : %s" % meta.get("generator_backend", "-"),
        "Runtime      : %s s" % meta.get("runtime_s", "-"),
        "Global mood  : %s" % plan.global_mood,
        "Segments     : %d" % len(plan.segments),
    ]
    scores = meta.get("scores") or {}
    if scores:
        rows.append("")
        rows.append("Composite fitness  S_total = %.3f" % scores.get("total", 0.0))
        rows.append("  S_semantic = %.3f    S_emotion = %.3f    S_temporal = %.3f    artifact = %.3f"
                    % (scores.get("semantic", 0.0), scores.get("emotion", 0.0),
                       scores.get("temporal", 0.0), scores.get("artifact", 0.0)))
    rows.append("")
    rows.append("Music plan")
    rows.append("  %-4s %-13s %-12s %5s %7s  %s" % ("#", "time (s)", "mood", "int", "tempo", "instruments"))
    for segment in plan.segments:
        rows.append(
            "  %-4d %5.1f - %5.1f  %-12s %5.2f %6.1f  %s"
            % (segment.index, segment.start_s, segment.end_s, segment.mood[:12],
               segment.intensity, segment.tempo_bpm, ", ".join(segment.instruments))
        )
    if history:
        rows.append("")
        rows.append("Refinement loop")
        for record in history:
            rows.append("  iteration %d  (target %-8s)  total %.3f  repairs: %d"
                        % (record.iteration, record.target, record.score.total, len(record.tags)))

    for row in rows:
        if y < 0.08:
            break
        figure.text(0.08, y, row, fontsize=9.5, family="monospace")
        y -= 0.02

    figure_page = build_figure(plan, history)
    with PdfPages(path) as pdf:
        pdf.savefig(figure)
        pdf.savefig(figure_page)
    plt.close(figure)
    plt.close(figure_page)
    return os.path.abspath(path)
