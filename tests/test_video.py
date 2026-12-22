import os
import tempfile
import unittest

from music_streamer.demo import create_demo_video
from music_streamer.video import probe_video, sample_frames


class VideoSamplingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.clip = create_demo_video(os.path.join(cls.tmp.name, "clip.mp4"),
                                     scene_s=2.0, fps=12, size=(160, 90))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_probe(self):
        meta = probe_video(self.clip)
        self.assertAlmostEqual(meta["duration_s"], 8.0, delta=0.3)
        self.assertEqual(meta["fps"], 12.0)

    def test_fixed_sampling(self):
        samples, _ = sample_frames(self.clip, interval_s=4.0)
        self.assertEqual(len(samples), 2)
        self.assertAlmostEqual(samples[0].time_s, 0.0)
        self.assertAlmostEqual(samples[1].time_s, 4.0)

    def test_adaptive_sampling_finds_more_around_cuts(self):
        fixed, _ = sample_frames(self.clip, interval_s=4.0)
        adaptive, _ = sample_frames(self.clip, interval_s=4.0, adaptive=True,
                                    change_threshold=0.03, min_interval_s=1.0)
        self.assertGreaterEqual(len(adaptive), len(fixed))
        times = [sample.time_s for sample in adaptive]
        self.assertEqual(times, sorted(times))
        for previous, current in zip(times, times[1:]):
            self.assertGreaterEqual(current - previous, 1.0 - 1e-6)

    def test_samples_carry_histogram_distance(self):
        samples, _ = sample_frames(self.clip, interval_s=2.0)
        self.assertTrue(all("hist_dist" in sample.stats for sample in samples))


if __name__ == "__main__":
    unittest.main()
