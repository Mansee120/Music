import unittest

from music_streamer.baselines import no_fusion_plan, text_only_plan
from music_streamer.fusion import fuse_scenario
from music_streamer.planner import build_plan, validate_plan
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
    return build_plan(timeline, fuse_scenario("epic fantasy soundtrack"), [60, 150])


class BaselinesTest(unittest.TestCase):
    def test_text_only_is_single_static_segment(self):
        plan = _plan()
        baseline = text_only_plan(plan)
        self.assertEqual(len(baseline.segments), 1)
        self.assertEqual(baseline.segments[0].start_s, 0.0)
        self.assertAlmostEqual(baseline.segments[0].end_s, plan.segments[-1].end_s)
        self.assertEqual(baseline.segments[0].mood, plan.global_mood)
        self.assertEqual(validate_plan(baseline, [60, 150]), [])

    def test_no_fusion_keeps_boundaries_but_resets_defaults(self):
        plan = _plan()
        baseline = no_fusion_plan(plan)
        self.assertEqual(len(baseline.segments), len(plan.segments))
        for original, ablated in zip(plan.segments, baseline.segments):
            self.assertAlmostEqual(original.start_s, ablated.start_s)
            self.assertAlmostEqual(original.end_s, ablated.end_s)
        self.assertEqual(validate_plan(baseline, [60, 150]), [])

    def test_variants_keep_duration(self):
        plan = _plan()
        for variant in (text_only_plan(plan), no_fusion_plan(plan)):
            self.assertAlmostEqual(variant.segments[-1].end_s, plan.segments[-1].end_s)


if __name__ == "__main__":
    unittest.main()
