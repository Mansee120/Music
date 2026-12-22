import unittest

import numpy as np

from music_streamer.evaluator import Evaluator, detect_change_points, estimate_descriptors
from music_streamer.planner import build_plan
from music_streamer.fusion import fuse_scenario
from music_streamer.timeline import build_timeline
from music_streamer.types import FrameSample

SR = 22050


def _plan():
    samples = [
        FrameSample(time_s=0, frame_index=0, caption="calm green scene",
                    stats={"brightness": 0.6, "motion": 0.02, "saturation": 0.5}),
        FrameSample(time_s=4, frame_index=96, caption="calm green scene",
                    stats={"brightness": 0.6, "motion": 0.02, "saturation": 0.5}),
        FrameSample(time_s=8, frame_index=192, caption="fast red action scene",
                    stats={"brightness": 0.5, "motion": 0.3, "saturation": 0.8}),
    ]
    timeline = build_timeline(samples, 12.0)
    return build_plan(timeline, fuse_scenario("cinematic soundtrack"), [60, 150])


class EvaluatorTest(unittest.TestCase):
    def setUp(self):
        self.evaluator = Evaluator({"semantic": 0.35, "emotion": 0.25,
                                    "temporal": 0.30, "artifact": 0.10})
        self.plan = _plan()

    def test_temporal_perfect_alignment(self):
        boundaries = [seg.start_s for seg in self.plan.segments[1:]]
        score = self.evaluator.temporal_score(self.plan, np.zeros(10), SR,
                                              change_points=boundaries)
        self.assertEqual(score, 1.0)

    def test_temporal_missed_alignment(self):
        boundaries = [seg.start_s for seg in self.plan.segments[1:]]
        shifted = [b + 10.0 for b in boundaries]
        score = self.evaluator.temporal_score(self.plan, np.zeros(10), SR,
                                              change_points=shifted)
        self.assertEqual(score, 0.0)

    def test_artifact_low_for_clean_tone(self):
        t = np.arange(SR) / SR
        tone = 0.3 * np.sin(2 * np.pi * 220 * t)
        penalty = self.evaluator.artifact_penalty(self.plan, tone, SR)
        self.assertLess(penalty, 0.5)

    def test_composite_bounds(self):
        t = np.arange(SR * 12) / SR
        audio = 0.3 * np.sin(2 * np.pi * 220 * t).astype(np.float32)
        score = self.evaluator.score(self.plan, audio, SR)
        for value in (score.semantic, score.emotion, score.temporal, score.artifact, score.total):
            self.assertGreaterEqual(value, 0.0)
            self.assertLessEqual(value, 1.0)

    def test_descriptors_in_range(self):
        t = np.arange(SR * 4) / SR
        audio = (0.3 * np.sin(2 * np.pi * 330 * t)).astype(np.float32)
        desc = estimate_descriptors(audio, SR)
        self.assertGreaterEqual(desc["valence"], 0.0)
        self.assertLessEqual(desc["valence"], 1.0)
        self.assertGreaterEqual(desc["arousal"], 0.0)
        self.assertLessEqual(desc["arousal"], 1.0)

    def test_change_points_detect_step(self):
        audio = np.concatenate([
            np.zeros(SR * 2, dtype=np.float32),
            0.5 * np.sin(2 * np.pi * 440 * np.arange(SR * 2) / SR).astype(np.float32),
        ])
        points = detect_change_points(audio, SR)
        self.assertTrue(any(abs(p - 2.0) < 0.6 for p in points))


if __name__ == "__main__":
    unittest.main()
