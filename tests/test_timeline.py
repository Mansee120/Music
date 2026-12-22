import unittest

from music_streamer.timeline import build_timeline, caption_similarity
from music_streamer.types import FrameSample


def _sample(t, caption, brightness=0.5, motion=0.02):
    return FrameSample(time_s=t, frame_index=int(t * 24), caption=caption,
                       stats={"brightness": brightness, "motion": motion, "saturation": 0.4})


class TimelineTest(unittest.TestCase):
    def test_caption_similarity(self):
        self.assertEqual(caption_similarity("dark scene with slow motion",
                                            "dark scene with slow motion"), 1.0)
        self.assertLess(caption_similarity("dark scene", "bright colourful festival"), 0.2)

    def test_merges_stable_scenes_and_splits_shifts(self):
        samples = [
            _sample(0, "bright green-toned scene with slow motion", 0.6, 0.02),
            _sample(3, "bright green-toned scene with slow motion", 0.6, 0.02),
            _sample(6, "dark grey-toned scene with fast motion", 0.2, 0.3),
            _sample(9, "dark grey-toned scene with fast motion", 0.2, 0.3),
        ]
        timeline = build_timeline(samples, duration_s=12.0)
        self.assertEqual(len(timeline.events), 2)
        self.assertEqual(timeline.events[0].start_s, 0.0)
        self.assertEqual(timeline.events[0].end_s, 6.0)
        self.assertEqual(timeline.events[1].end_s, 12.0)

    def test_events_are_contiguous(self):
        samples = [_sample(t, "scene %d" % t) for t in range(0, 15, 3)]
        timeline = build_timeline(samples, duration_s=15.0)
        for previous, current in zip(timeline.events, timeline.events[1:]):
            self.assertAlmostEqual(previous.end_s, current.start_s)


if __name__ == "__main__":
    unittest.main()
