import unittest

import numpy as np

from music_streamer.planner import build_plan, validate_plan
from music_streamer.fusion import fuse_scenario
from music_streamer.refinement import refine, repair_plan
from music_streamer.timeline import build_timeline
from music_streamer.types import FrameSample


def _plan():
    samples = [
        FrameSample(time_s=0, frame_index=0, caption="calm green scene",
                    stats={"brightness": 0.6, "motion": 0.02, "saturation": 0.5}),
        FrameSample(time_s=4, frame_index=96, caption="fast red action",
                    stats={"brightness": 0.5, "motion": 0.3, "saturation": 0.8}),
        FrameSample(time_s=8, frame_index=192, caption="dark quiet corridor",
                    stats={"brightness": 0.2, "motion": 0.01, "saturation": 0.1}),
    ]
    timeline = build_timeline(samples, 12.0)
    return build_plan(timeline, fuse_scenario("cinematic soundtrack"), [60, 150])


class RefinementTest(unittest.TestCase):
    def test_repair_produces_valid_different_plan(self):
        plan = _plan()
        for target in ("semantic", "emotion", "temporal"):
            repaired, tags = repair_plan(plan, target)
            self.assertTrue(tags)
            self.assertEqual(validate_plan(repaired, [60, 150]), [])
            self.assertIsNot(plan, repaired)

    def test_loop_runs_when_below_threshold(self):
        plan = _plan()
        calls = {"n": 0}

        def render(p):
            calls["n"] += 1
            from music_streamer.generator import render_track, ProceduralBackend
            return render_track(p, ProceduralBackend(), 11025, 0.2)

        from music_streamer.evaluator import Evaluator
        evaluator = Evaluator({"semantic": 0.35, "emotion": 0.25,
                               "temporal": 0.30, "artifact": 0.10})

        best_plan, best_audio, best_score, history = refine(
            plan, render, lambda p, a: evaluator.score(p, a, 11025),
            threshold=0.99, max_refinements=2, tempo_range=[60, 150],
        )
        self.assertGreaterEqual(calls["n"], 2)
        self.assertGreaterEqual(len(history), 2)
        self.assertGreaterEqual(best_score.total + 1e-9,
                                max(record.score.total for record in history))

    def test_loop_stops_when_above_threshold(self):
        plan = _plan()
        calls = {"n": 0}

        def render(p):
            calls["n"] += 1
            from music_streamer.generator import render_track, ProceduralBackend
            return render_track(p, ProceduralBackend(), 11025, 0.2)

        from music_streamer.evaluator import Evaluator
        evaluator = Evaluator({"semantic": 0.35, "emotion": 0.25,
                               "temporal": 0.30, "artifact": 0.10})
        _, _, _, history = refine(
            plan, render, lambda p, a: evaluator.score(p, a, 11025),
            threshold=0.0, max_refinements=2, tempo_range=[60, 150],
        )
        self.assertEqual(calls["n"], 1)
        self.assertEqual(len(history), 1)


if __name__ == "__main__":
    unittest.main()
