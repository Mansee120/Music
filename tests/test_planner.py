import unittest

from music_streamer.fusion import fuse_scenario
from music_streamer.planner import MOOD_LIBRARY, build_plan, validate_plan
from music_streamer.timeline import build_timeline
from music_streamer.types import FrameSample


def _timeline(duration=18.0, step=3.0):
    samples = []
    captions = [
        "dark grey-toned scene with slow motion",
        "dark grey-toned scene with slow motion",
        "bright red-toned scene with fast motion",
        "bright red-toned scene with fast motion",
        "bright colourful scene with moderate motion",
        "bright colourful scene with moderate motion",
    ]
    for i, t in enumerate([x * step for x in range(int(duration / step))]):
        brightness = 0.25 if i < 2 else (0.6 if i < 4 else 0.75)
        motion = 0.02 if i < 2 else (0.3 if i < 4 else 0.08)
        samples.append(FrameSample(time_s=t, frame_index=int(t * 24),
                                   caption=captions[i % len(captions)],
                                   stats={"brightness": brightness, "motion": motion, "saturation": 0.5}))
    return build_timeline(samples, duration)


class FusionTest(unittest.TestCase):
    def test_mood_and_energy_parsing(self):
        intent = fuse_scenario("epic fantasy soundtrack that builds during action")
        self.assertIn("action", intent.moods)
        self.assertIn("epic", intent.moods)
        self.assertEqual(intent.energy_curve, "rising")
        self.assertGreater(intent.energy_bias, 0)

    def test_defaults_when_empty(self):
        intent = fuse_scenario("")
        self.assertTrue(intent.moods)
        self.assertTrue(intent.instruments)


class PlannerTest(unittest.TestCase):
    def setUp(self):
        self.timeline = _timeline()
        self.intent = fuse_scenario("ambient fantasy soundtrack that intensifies during action")
        self.plan = build_plan(self.timeline, self.intent, [60, 150])

    def test_plan_is_valid_and_covers_duration(self):
        self.assertEqual(validate_plan(self.plan, [60, 150]), [])
        self.assertAlmostEqual(self.plan.segments[-1].end_s, self.timeline.duration_s)

    def test_segments_contiguous(self):
        for previous, current in zip(self.plan.segments, self.plan.segments[1:]):
            self.assertAlmostEqual(previous.end_s, current.start_s)

    def test_validation_rejects_bad_tempo(self):
        self.plan.segments[0].tempo_bpm = 220
        errors = validate_plan(self.plan, [60, 150])
        self.assertTrue(any("tempo" in e for e in errors))

    def test_validation_rejects_unknown_mood(self):
        self.plan.segments[0].mood = "polka"
        errors = validate_plan(self.plan, [60, 150])
        self.assertTrue(any("mood" in e for e in errors))

    def test_all_moods_in_vocabulary(self):
        for segment in self.plan.segments:
            self.assertIn(segment.mood, MOOD_LIBRARY)

    def test_motif_groups_follow_scale_runs(self):
        segments = self.plan.segments
        for index in range(1, len(segments)):
            if segments[index].scale == segments[index - 1].scale:
                self.assertEqual(segments[index].motif_id, segments[index - 1].motif_id)
            else:
                self.assertEqual(segments[index].motif_id, index)


if __name__ == "__main__":
    unittest.main()
