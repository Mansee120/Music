import time
import unittest

from web import jobs


class JobsTest(unittest.TestCase):
    def _wait_run(self, job_id, timeout=5.0):
        deadline = time.time() + timeout
        job = None
        while time.time() < deadline:
            job = jobs.get_run(job_id)
            if job and job["status"] in ("done", "error"):
                return job
            time.sleep(0.01)
        return job

    def test_run_lifecycle_with_stages(self):
        seen = []

        def executor(stage):
            stage("perception")
            seen.append("perception")
            stage("generation")
            seen.append("generation")
            return {"ok": True}

        job = self._wait_run(jobs.start_run(executor))
        self.assertEqual(job["status"], "done")
        self.assertEqual(job["stage"], "done")
        self.assertEqual(job["result"], {"ok": True})
        self.assertEqual(seen, ["perception", "generation"])

    def test_run_error_is_reported(self):
        def executor(stage):
            raise RuntimeError("boom")

        job = self._wait_run(jobs.start_run(executor))
        self.assertEqual(job["status"], "error")
        self.assertIn("boom", job["error"])

    def test_missing_run(self):
        self.assertIsNone(jobs.get_run("nope"))

    def test_batch_processes_items_sequentially(self):
        def run_item(scenario):
            return {"job": "run-" + scenario, "result": {"scores": {"total": 0.5}}}

        batch_id = jobs.start_batch(run_item, ["a", "b"])
        deadline = time.time() + 5
        batch = None
        while time.time() < deadline:
            batch = jobs.get_batch(batch_id)
            if batch and batch["status"] == "done":
                break
            time.sleep(0.01)
        self.assertEqual(batch["status"], "done")
        self.assertEqual([item["status"] for item in batch["items"]], ["done", "done"])
        self.assertEqual(batch["items"][1]["job"], "run-b")
        self.assertAlmostEqual(batch["items"][0]["total"], 0.5)

    def test_batch_item_error_does_not_stop_queue(self):
        def run_item(scenario):
            if scenario == "bad":
                raise RuntimeError("failed")
            return {"job": "ok", "result": {"scores": {"total": 0.4}}}

        batch_id = jobs.start_batch(run_item, ["bad", "good"])
        deadline = time.time() + 5
        batch = None
        while time.time() < deadline:
            batch = jobs.get_batch(batch_id)
            if batch and batch["status"] == "done":
                break
            time.sleep(0.01)
        self.assertEqual(batch["items"][0]["status"], "error")
        self.assertEqual(batch["items"][1]["status"], "done")


if __name__ == "__main__":
    unittest.main()
