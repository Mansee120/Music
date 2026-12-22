"""SQLite persistence layer for Music Streamer runs.

Every pipeline run is stored with its plan, scores, refinement records and
artifact filenames, so the web UI can list, reopen and delete past runs.

Schema
------
runs          one row per pipeline run (scenario, video, scores, plan JSON)
artifacts     generated files per run (audio / figure / plan), FK -> runs
refinements   one row per refinement-loop iteration, FK -> runs
"""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id                TEXT PRIMARY KEY,
    created_at        TEXT NOT NULL,
    scenario          TEXT NOT NULL,
    video_name        TEXT,
    duration_s        REAL,
    captioner         TEXT,
    generator_backend TEXT,
    runtime_s         REAL,
    semantic          REAL,
    emotion           REAL,
    temporal          REAL,
    artifact          REAL,
    total             REAL,
    plan_json         TEXT NOT NULL,
    timeline_json     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS artifacts (
    run_id   TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    kind     TEXT NOT NULL,
    filename TEXT NOT NULL,
    PRIMARY KEY (run_id, kind)
);

CREATE TABLE IF NOT EXISTS refinements (
    run_id     TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    iteration  INTEGER NOT NULL,
    target     TEXT,
    score_json TEXT,
    tags_json  TEXT,
    PRIMARY KEY (run_id, iteration)
);

CREATE TABLE IF NOT EXISTS ab_tests (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT NOT NULL,
    run_a       TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    run_b       TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    naturalness TEXT,
    emotion     TEXT,
    sync        TEXT
);

CREATE TABLE IF NOT EXISTS favorites (
    run_id     TEXT PRIMARY KEY REFERENCES runs(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_runs_created ON runs(created_at DESC);
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class RunDatabase:
    """Thread-safe by design: every operation opens its own connection."""

    def __init__(self, path: str):
        self.path = path
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # -- writes --------------------------------------------------------
    def save_run(self, run: Dict[str, Any]) -> None:
        """Persist one run (id, scenario, scores, plan, history, artifacts)."""
        scores = run["scores"]
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO runs
                    (id, created_at, scenario, video_name, duration_s, captioner,
                     generator_backend, runtime_s, semantic, emotion, temporal,
                     artifact, total, plan_json, timeline_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run["id"],
                    run.get("created_at") or utc_now(),
                    run["scenario"],
                    run.get("video_name"),
                    run.get("duration_s"),
                    run.get("captioner"),
                    run.get("generator_backend"),
                    run.get("runtime_s"),
                    scores.get("semantic"),
                    scores.get("emotion"),
                    scores.get("temporal"),
                    scores.get("artifact"),
                    scores.get("total"),
                    json.dumps(run["plan"]),
                    json.dumps(run["timeline"]),
                ),
            )
            conn.execute("DELETE FROM artifacts WHERE run_id = ?", (run["id"],))
            for kind, filename in (run.get("artifacts") or {}).items():
                conn.execute(
                    "INSERT INTO artifacts (run_id, kind, filename) VALUES (?, ?, ?)",
                    (run["id"], kind, filename),
                )
            conn.execute("DELETE FROM refinements WHERE run_id = ?", (run["id"],))
            for record in run.get("history") or []:
                conn.execute(
                    "INSERT INTO refinements (run_id, iteration, target, score_json, tags_json)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (
                        run["id"],
                        record["iteration"],
                        record.get("target"),
                        json.dumps(record.get("score") or {}),
                        json.dumps(record.get("tags") or []),
                    ),
                )

    def delete_run(self, run_id: str) -> bool:
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM runs WHERE id = ?", (run_id,))
            return cursor.rowcount > 0

    def save_ab_test(self, run_a: str, run_b: str, preferences: Dict[str, str]) -> None:
        """Store one A/B preference test ('A' | 'B' | 'TIE' per criterion)."""
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO ab_tests (created_at, run_a, run_b, naturalness, emotion, sync)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (
                    utc_now(),
                    run_a,
                    run_b,
                    preferences.get("naturalness"),
                    preferences.get("emotion"),
                    preferences.get("sync"),
                ),
            )

    def ab_summary(self) -> Dict[str, Dict[str, int]]:
        """Win/tie/loss counts per run across all A/B tests."""
        summary: Dict[str, Dict[str, int]] = {}
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT run_a, run_b, naturalness, emotion, sync FROM ab_tests"
            ).fetchall()
        for row in rows:
            for criterion in ("naturalness", "emotion", "sync"):
                choice = row[criterion]
                a = summary.setdefault(row["run_a"], {"wins": 0, "ties": 0, "losses": 0})
                b = summary.setdefault(row["run_b"], {"wins": 0, "ties": 0, "losses": 0})
                if choice == "A":
                    a["wins"] += 1
                    b["losses"] += 1
                elif choice == "B":
                    b["wins"] += 1
                    a["losses"] += 1
                else:
                    a["ties"] += 1
                    b["ties"] += 1
        return summary

    def stats(self) -> Dict[str, Any]:
        """Aggregate dashboard statistics."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS n, AVG(semantic) AS s, AVG(emotion) AS e,"
                " AVG(temporal) AS t, AVG(total) AS total FROM runs"
            ).fetchone()
            best = conn.execute(
                "SELECT id, scenario, total FROM runs ORDER BY total DESC LIMIT 1"
            ).fetchone()
        return {
            "total_runs": row["n"],
            "averages": {
                "semantic": row["s"],
                "emotion": row["e"],
                "temporal": row["t"],
                "total": row["total"],
            },
            "best": dict(best) if best else None,
        }

    # -- reads ---------------------------------------------------------
    def list_runs(self, limit: int = 50, query: str | None = None,
                  sort: str = "newest") -> List[Dict[str, Any]]:
        order = {
            "newest": "r.created_at DESC",
            "oldest": "r.created_at ASC",
            "best": "r.total DESC",
            "worst": "r.total ASC",
        }.get(sort, "r.created_at DESC")
        where = ""
        params: List[Any] = []
        if query:
            where = "WHERE r.scenario LIKE ?"
            params.append("%" + query + "%")
        params.append(int(limit))
        sql = (
            "SELECT r.id, r.created_at, r.scenario, r.video_name, r.duration_s,"
            " r.semantic, r.emotion, r.temporal, r.total,"
            " (f.run_id IS NOT NULL) AS favorite"
            " FROM runs r LEFT JOIN favorites f ON f.run_id = r.id"
            " %s ORDER BY %s LIMIT ?" % (where, order)
        )
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def set_favorite(self, run_id: str, favorite: bool) -> bool:
        with self._connect() as conn:
            exists = conn.execute("SELECT 1 FROM runs WHERE id = ?", (run_id,)).fetchone()
            if exists is None:
                return False
            if favorite:
                conn.execute(
                    "INSERT OR IGNORE INTO favorites (run_id, created_at) VALUES (?, ?)",
                    (run_id, utc_now()),
                )
            else:
                conn.execute("DELETE FROM favorites WHERE run_id = ?", (run_id,))
        return True

    def get_settings(self) -> Dict[str, Any]:
        with self._connect() as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
        return {row["key"]: json.loads(row["value"]) for row in rows}

    def set_settings(self, values: Dict[str, Any]) -> Dict[str, Any]:
        with self._connect() as conn:
            for key, value in values.items():
                conn.execute(
                    "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                    (str(key), json.dumps(value)),
                )
        return self.get_settings()

    def export_csv(self) -> str:
        """All runs as CSV, ready for a report table or spreadsheet."""
        import csv
        import io

        columns = ["id", "created_at", "scenario", "video_name", "duration_s",
                   "captioner", "generator_backend", "runtime_s", "semantic",
                   "emotion", "temporal", "artifact", "total"]
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(columns)
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT %s FROM runs ORDER BY created_at DESC" % ", ".join(columns)
            ).fetchall()
        for row in rows:
            writer.writerow([row[column] for column in columns])
        return buffer.getvalue()

    def get_run(self, run_id: str) -> Optional[Dict[str, Any]]:
        """Return a stored run in the same envelope shape as POST /api/run."""
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
            if row is None:
                return None
            artifacts = conn.execute(
                "SELECT kind, filename FROM artifacts WHERE run_id = ?", (run_id,)
            ).fetchall()
            refinements = conn.execute(
                "SELECT iteration, target, score_json, tags_json FROM refinements"
                " WHERE run_id = ? ORDER BY iteration",
                (run_id,),
            ).fetchall()

        run = dict(row)
        return {
            "job": run_id,
            "result": {
                "scenario": run["scenario"],
                "video": run["video_name"],
                "captioner": run["captioner"],
                "generator_backend": run["generator_backend"],
                "duration_s": run["duration_s"],
                "runtime_s": run["runtime_s"],
                "created_at": run["created_at"],
                "plan": json.loads(run["plan_json"]),
                "timeline": json.loads(run["timeline_json"]),
                "scores": {
                    "semantic": run["semantic"],
                    "emotion": run["emotion"],
                    "temporal": run["temporal"],
                    "artifact": run["artifact"],
                    "total": run["total"],
                },
                "refinement_history": [
                    {
                        "iteration": record["iteration"],
                        "target": record["target"],
                        "score": json.loads(record["score_json"] or "{}"),
                        "tags": json.loads(record["tags_json"] or "[]"),
                    }
                    for record in refinements
                ],
            },
            "media": {
                item["kind"]: "/media/%s/%s" % (run_id, item["filename"])
                for item in artifacts
            },
        }


_DB: RunDatabase | None = None
DEFAULT_DB_PATH = os.environ.get("MUSIC_STREAMER_DB") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "runs.db"
)


def get_database() -> RunDatabase:
    """Lazily open the process-wide database."""
    global _DB
    if _DB is None:
        _DB = RunDatabase(DEFAULT_DB_PATH)
    return _DB
