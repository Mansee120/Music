import os
import tempfile
import unittest

from web.database import RunDatabase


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
                 "metadata": {"duration_s": 24.0},
                 "segments": [{"index": 0, "start_s": 0.0, "end_s": 24.0,
                               "mood": "epic", "intensity": 0.8,
                               "tempo_bpm": 100.0, "instruments": ["strings"],
                               "tags": []}]},
        "timeline": [{"start_s": 0.0, "end_s": 24.0, "caption": "bright scene"}],
        "history": [
            {"iteration": 0, "target": "-", "score": {"total": 0.78}, "tags": []},
            {"iteration": 1, "target": "emotion",
             "score": {"total": 0.82}, "tags": ["raise tempo at t=0.0s"]},
        ],
        "artifacts": {"audio": "clip_soundtrack.wav", "figure": "run_report.png",
                      "plan": "music_plan.json"},
    }


class DatabaseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = RunDatabase(os.path.join(self.tmp.name, "nested", "runs.db"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_save_and_list(self):
        self.db.save_run(_record())
        runs = self.db.list_runs()
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0]["id"], "run0001")
        self.assertAlmostEqual(runs[0]["total"], 0.82)

    def test_get_roundtrip_matches_api_envelope(self):
        self.db.save_run(_record())
        stored = self.db.get_run("run0001")
        self.assertIsNotNone(stored)
        self.assertEqual(stored["job"], "run0001")
        result = stored["result"]
        self.assertEqual(result["scenario"], "epic fantasy soundtrack")
        self.assertEqual(result["plan"]["global_mood"], "epic")
        self.assertEqual(len(result["refinement_history"]), 2)
        self.assertEqual(result["refinement_history"][1]["target"], "emotion")
        self.assertEqual(stored["media"]["audio"], "/media/run0001/clip_soundtrack.wav")
        self.assertEqual(stored["media"]["figure"], "/media/run0001/run_report.png")

    def test_get_missing_returns_none(self):
        self.assertIsNone(self.db.get_run("doesnotexist"))

    def test_delete_cascades(self):
        self.db.save_run(_record())
        self.assertTrue(self.db.delete_run("run0001"))
        self.assertFalse(self.db.delete_run("run0001"))
        self.assertIsNone(self.db.get_run("run0001"))
        self.assertEqual(self.db.list_runs(), [])

    def test_resave_replaces_children(self):
        record = _record()
        self.db.save_run(record)
        record["history"] = record["history"][:1]
        record["artifacts"] = {"audio": "clip_soundtrack.wav"}
        self.db.save_run(record)
        stored = self.db.get_run("run0001")
        self.assertEqual(len(stored["result"]["refinement_history"]), 1)
        self.assertEqual(list(stored["media"].keys()), ["audio"])

    def test_list_orders_newest_first(self):
        older = _record("runold")
        newer = _record("runnew")
        newer["created_at"] = "2026-02-01T10:00:00+00:00"
        self.db.save_run(older)
        self.db.save_run(newer)
        self.assertEqual([r["id"] for r in self.db.list_runs()], ["runnew", "runold"])

    def test_ab_tests_and_summary(self):
        self.db.save_run(_record("runA"))
        self.db.save_run(_record("runB"))
        self.db.save_ab_test("runA", "runB",
                             {"naturalness": "A", "emotion": "B", "sync": "TIE"})
        summary = self.db.ab_summary()
        self.assertEqual(summary["runA"], {"wins": 1, "ties": 1, "losses": 1})
        self.assertEqual(summary["runB"], {"wins": 1, "ties": 1, "losses": 1})

    def test_ab_summary_counts_across_tests(self):
        self.db.save_run(_record("runA"))
        self.db.save_run(_record("runB"))
        self.db.save_ab_test("runA", "runB", {"naturalness": "A"})
        self.db.save_ab_test("runA", "runB", {"naturalness": "B"})
        summary = self.db.ab_summary()
        self.assertEqual(summary["runA"]["wins"], 1)
        self.assertEqual(summary["runB"]["wins"], 1)

    def test_stats(self):
        empty = self.db.stats()
        self.assertEqual(empty["total_runs"], 0)
        self.assertIsNone(empty["best"])

        self.db.save_run(_record("runA"))
        second = _record("runB")
        second["scores"]["total"] = 0.95
        self.db.save_run(second)

        stats = self.db.stats()
        self.assertEqual(stats["total_runs"], 2)
        self.assertAlmostEqual(stats["averages"]["total"], (0.82 + 0.95) / 2)
        self.assertEqual(stats["best"]["id"], "runB")

    def test_search_and_sort(self):
        first = _record("run1")
        first["scenario"] = "peaceful nature ambience"
        first["created_at"] = "2026-01-01T10:00:00+00:00"
        second = _record("run2")
        second["scenario"] = "epic battle drums"
        second["created_at"] = "2026-01-02T10:00:00+00:00"
        second["scores"]["total"] = 0.4
        self.db.save_run(first)
        self.db.save_run(second)

        found = self.db.list_runs(query="battle")
        self.assertEqual([run["id"] for run in found], ["run2"])
        best = self.db.list_runs(sort="best")
        self.assertEqual(best[0]["id"], "run1")
        worst = self.db.list_runs(sort="worst")
        self.assertEqual(worst[0]["id"], "run2")

    def test_favorites(self):
        self.db.save_run(_record("run1"))
        self.assertFalse(self.db.set_favorite("missing", True))
        self.assertTrue(self.db.set_favorite("run1", True))
        self.assertTrue(self.db.list_runs()[0]["favorite"])
        self.assertTrue(self.db.set_favorite("run1", False))
        self.assertFalse(self.db.list_runs()[0]["favorite"])

    def test_favorite_cascades_on_run_delete(self):
        self.db.save_run(_record("run1"))
        self.db.set_favorite("run1", True)
        self.db.delete_run("run1")
        self.assertEqual(self.db.list_runs(), [])

    def test_settings_roundtrip(self):
        self.assertEqual(self.db.get_settings(), {})
        saved = self.db.set_settings({"default_seed": 7, "default_backend": "musicgen"})
        self.assertEqual(saved["default_seed"], 7)
        self.assertEqual(self.db.get_settings()["default_backend"], "musicgen")
        self.db.set_settings({"default_seed": 9})
        self.assertEqual(self.db.get_settings()["default_seed"], 9)

    def test_export_csv(self):
        self.db.save_run(_record("run1"))
        csv_text = self.db.export_csv()
        lines = csv_text.strip().splitlines()
        self.assertTrue(lines[0].startswith("id,created_at,scenario"))
        self.assertEqual(len(lines), 2)
        self.assertIn("run1", lines[1])
        self.assertIn("epic fantasy soundtrack", lines[1])
        self.assertTrue(csv_text.endswith("\r\n") or csv_text.endswith("\n"))


if __name__ == "__main__":
    unittest.main()
