import os
import tempfile
import unittest

from music_streamer.config import load_config
from music_streamer.demo import create_demo_video
from music_streamer.pipeline import run_pipeline


class PipelineSmokeTest(unittest.TestCase):
    def test_end_to_end_on_demo_clip(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = create_demo_video(os.path.join(tmp, "clip.mp4"), scene_s=3.0, fps=12,
                                      size=(320, 180))
            overrides = {
                "output_dir": os.path.join(tmp, "out"),
                "sample_interval_s": 3.0,
                "max_refinements": 1,
                "sample_rate": 11025,
            }
            cfg = load_config(None, overrides)
            result = run_pipeline(video, "cinematic soundtrack that builds during action", cfg)

            self.assertTrue(os.path.exists(result["artifacts"]["soundtrack_wav"]))
            self.assertGreaterEqual(len(result["timeline"]), 2)
            self.assertGreaterEqual(len(result["plan"]["segments"]), 1)
            scores = result["scores"]
            for key in ("semantic", "emotion", "temporal", "total"):
                self.assertGreaterEqual(scores[key], 0.0)
                self.assertLessEqual(scores[key], 1.0)
            self.assertGreaterEqual(len(result["refinement_history"]), 1)


if __name__ == "__main__":
    unittest.main()
