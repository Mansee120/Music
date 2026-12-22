"""Music Streamer command-line interface.

Examples
--------
Run on your own clip::

    python main.py --video my_clip.mp4 --scenario "epic fantasy soundtrack that builds during action"

Generate a demo clip and run the full pipeline on it::

    python main.py --demo
"""

from __future__ import annotations

import argparse
import os
import sys

from .config import load_config
from .pipeline import run_pipeline
from .report import console_summary, plot_report, write_json_report


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="music-streamer",
        description="Scenario-aware multimodal music generation for video "
                    "(reference implementation of the Music Streamer survey framework).",
    )
    parser.add_argument("--video", help="path to the input video file")
    parser.add_argument("--scenario", default="cinematic soundtrack that builds during action",
                        help="natural-language description of the desired music")
    parser.add_argument("--out", help="output directory (default: outputs)")
    parser.add_argument("--config", default="config.yaml", help="YAML configuration file")
    parser.add_argument("--demo", action="store_true",
                        help="generate a synthetic demo clip and run the pipeline on it")
    parser.add_argument("--sample-interval", type=float, help="frame sampling interval in seconds")
    parser.add_argument("--refinements", type=int, help="maximum refinement iterations")
    parser.add_argument("--backend", choices=["auto", "musicgen", "procedural"],
                        help="music generation backend")
    parser.add_argument("--captioner", choices=["auto", "blip", "heuristic"],
                        help="frame captioning backend")
    parser.add_argument("--seed", type=int, help="random seed")
    parser.add_argument("--sr", type=int, help="audio sample rate")
    parser.add_argument("--ask", metavar="QUESTION",
                        help="ask the built-in multilingual assistant and exit")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:  # Devanagari replies need UTF-8 capable output
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    args = parse_args(argv)
    if args.ask:
        from .assistant import answer

        result = answer(args.ask)
        print("[%s] %s" % (result["language_name"], result["reply"]))
        return 0
    if not args.video and not args.demo:
        print("error: provide --video or use --demo", file=sys.stderr)
        return 2

    overrides = {}
    if args.out:
        overrides["output_dir"] = args.out
    if args.sample_interval:
        overrides["sample_interval_s"] = args.sample_interval
    if args.refinements is not None:
        overrides["max_refinements"] = args.refinements
    if args.backend:
        overrides["generator_backend"] = args.backend
    if args.captioner:
        overrides["captioner_backend"] = args.captioner
    if args.seed is not None:
        overrides["seed"] = args.seed
    if args.sr:
        overrides["sample_rate"] = args.sr

    cfg = load_config(args.config, overrides)
    os.makedirs(cfg["output_dir"], exist_ok=True)

    video = args.video
    if args.demo:
        from .demo import create_demo_video

        video = create_demo_video(os.path.join(cfg["output_dir"], "demo_clip.mp4"))
        print("[demo] synthetic clip written to %s" % video)

    result = run_pipeline(video, args.scenario, cfg)

    public = {k: v for k, v in result.items() if not k.startswith("_")}
    json_path = write_json_report(os.path.join(cfg["output_dir"], "run_report.json"), public)
    plan_path = write_json_report(os.path.join(cfg["output_dir"], "music_plan.json"), result["plan"])
    figure_path = plot_report(os.path.join(cfg["output_dir"], "run_report.png"),
                              result["_final_plan"], result["_history"])

    print(console_summary(result["_final_plan"], result["_final_score"],
                          result["_history"], result["runtime_s"]))
    print("")
    print("  Artifacts:")
    print("    soundtrack : %s" % result["artifacts"]["soundtrack_wav"])
    if result["artifacts"]["soundtracked_video"]:
        print("    video+audio: %s" % result["artifacts"]["soundtracked_video"])
    else:
        print("    video+audio: (install ffmpeg to mux the soundtrack into the video)")
    print("    plan JSON  : %s" % os.path.abspath(plan_path))
    print("    report JSON: %s" % os.path.abspath(json_path))
    print("    figure     : %s" % figure_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
