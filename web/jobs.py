"""In-memory registries for asynchronous run and batch jobs.

The web server is a single local process, so a thread-safe dictionary is a
sufficient job store: run results are also persisted in the SQLite database,
these registries only exist to report live progress to the UI.
"""

from __future__ import annotations

import threading
import time
import traceback
import uuid
from typing import Any, Callable, Dict, List

_LOCK = threading.Lock()
_RUNS: Dict[str, Dict[str, Any]] = {}
_BATCHES: Dict[str, Dict[str, Any]] = {}
_MAX_KEPT = 200


def _new_id() -> str:
    return uuid.uuid4().hex[:10]


def _trim(registry: Dict[str, Dict[str, Any]]) -> None:
    if len(registry) <= _MAX_KEPT:
        return
    oldest = sorted(registry, key=lambda key: registry[key].get("started", 0.0))
    for key in oldest[: len(registry) - _MAX_KEPT]:
        registry.pop(key, None)


def start_run(executor: Callable[[Callable[[str], None]], Any]) -> str:
    """Run ``executor(stage_callback)`` in a background thread."""
    job_id = _new_id()
    with _LOCK:
        _RUNS[job_id] = {
            "id": job_id,
            "status": "queued",
            "stage": "queued",
            "result": None,
            "error": None,
            "started": time.time(),
            "finished": None,
        }
        _trim(_RUNS)

    def update(**fields: Any) -> None:
        with _LOCK:
            _RUNS[job_id].update(fields)

    def work() -> None:
        update(status="running", stage="starting")
        try:
            result = executor(lambda stage: update(stage=stage))
            update(status="done", stage="done", result=result, finished=time.time())
        except Exception as error:
            traceback.print_exc()
            update(status="error", stage="error", error=str(error), finished=time.time())

    threading.Thread(target=work, daemon=True).start()
    return job_id


def get_run(job_id: str) -> Dict[str, Any] | None:
    with _LOCK:
        job = _RUNS.get(job_id)
        return dict(job) if job else None


def start_batch(run_item: Callable[[str], Dict[str, Any]], scenarios: List[str]) -> str:
    """Process scenarios sequentially in a background worker."""
    batch_id = _new_id()
    with _LOCK:
        _BATCHES[batch_id] = {
            "id": batch_id,
            "status": "running",
            "started": time.time(),
            "items": [
                {"scenario": scenario, "status": "queued", "job": None, "total": None, "error": None}
                for scenario in scenarios
            ],
        }
        _trim(_BATCHES)

    def work() -> None:
        for index, scenario in enumerate(scenarios):
            with _LOCK:
                _BATCHES[batch_id]["items"][index]["status"] = "running"
            try:
                response = run_item(scenario)
                scores = (response.get("result") or {}).get("scores") or {}
                with _LOCK:
                    _BATCHES[batch_id]["items"][index].update(
                        status="done", job=response.get("job"), total=scores.get("total")
                    )
            except Exception as error:
                traceback.print_exc()
                with _LOCK:
                    _BATCHES[batch_id]["items"][index].update(status="error", error=str(error))
        with _LOCK:
            _BATCHES[batch_id]["status"] = "done"
            _BATCHES[batch_id]["finished"] = time.time()

    threading.Thread(target=work, daemon=True).start()
    return batch_id


def get_batch(batch_id: str) -> Dict[str, Any] | None:
    with _LOCK:
        batch = _BATCHES.get(batch_id)
        if not batch:
            return None
        snapshot = dict(batch)
        snapshot["items"] = [dict(item) for item in batch["items"]]
        return snapshot
