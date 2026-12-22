import os
import tempfile
import unittest

import web.database as database_module
from web.database import RunDatabase
from web.runner import captions_srt


def _record(run_id="run0001"):
    return {
        "id": run_id,
        "created_at": "2026-01-01T10:00:00+00:00",
        "scenario": "epic fantasy soundtrack",
        "video_name": "clip.mp4",
        "duration_s": 24.0,
        "captioner": "heuristic",
        "generator_backend": "procedural",
        "runtime_s": 1.2,
        "scores": {"semantic": 0.9, "emotion": 0.7, "temporal": 0.8,
                   "artifact": 0.1, "total": 0.82},
        "plan": {"scenario": "epic fantasy soundtrack", "global_mood": "epic",
                 "metadata": {"duration_s": 24.0}, "segments": []},
        "timeline": [
            {"start_s": 0.0, "end_s": 12.5, "caption": "bright green scene"},
            {"start_s": 12.5, "end_s": 24.0, "caption": "dark action scene"},
        ],
        "history": [],
        "artifacts": {"audio": "clip_soundtrack.wav"},
    }


class ExportsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = RunDatabase(os.path.join(self.tmp.name, "runs.db"))
        self._previous = database_module._DB
        database_module._DB = self.db

    def tearDown(self):
        database_module._DB = self._previous
        self.tmp.cleanup()

    def test_captions_srt(self):
        self.db.save_run(_record())
        srt = captions_srt("run0001")
        self.assertIn("00:00:00,000 --> 00:00:12,500", srt)
        self.assertIn("00:00:12,500 --> 00:00:24,000", srt)
        self.assertIn("dark action scene", srt)
        self.assertTrue(srt.startswith("1\n"))

    def test_captions_srt_missing_run(self):
        self.assertIsNone(captions_srt("missing"))


if __name__ == "__main__":
    unittest.main()
