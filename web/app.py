"""Web frontend for Music Streamer - zero extra dependencies (stdlib only).

Run::

    python web/app.py            # http://127.0.0.1:8000

Endpoints
---------
GET    /                          single-page UI
GET    /api/health                service status
GET    /api/stats                 aggregate dashboard statistics
GET    /api/runs                  list stored runs
GET    /api/runs/<id>             full stored run
GET    /api/runs/<id>/captions.srt  SRT subtitles of the event timeline
GET    /api/runs/<id>/report.pdf    PDF report of the run
DELETE /api/runs/<id>             remove a run
GET    /api/jobs/<id>             async run status / progress / result
POST   /api/run                   start a run (upload or demo clip)
POST   /api/regenerate            re-synthesize an edited plan
POST   /api/compare               ablation comparison for a run
POST   /api/batch                 queue several scenarios on one video
GET    /api/batch/<id>            batch progress
POST   /api/ab                   store an A/B listening test
GET    /api/ab/summary            A/B win/tie/loss summary
GET    /media/<job>/<file>        generated artifacts
GET    /docs/<file>              survey paper, report template, references
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from music_streamer.assistant import answer as assistant_answer
from web import jobs, runner, settings
from web.database import get_database


def _safe_job_path(job: str, filename: str) -> str | None:
    if not re.fullmatch(r"[A-Za-z0-9_\-]{1,40}", job or ""):
        return None
    if not re.fullmatch(r"[A-Za-z0-9_.\-]{1,120}", filename or ""):
        return None
    root = os.path.realpath(settings.JOBS_DIR)
    path = os.path.realpath(os.path.join(root, job, filename))
    if path.startswith(root + os.sep) and os.path.isfile(path):
        return path
    return None


class Handler(BaseHTTPRequestHandler):
    server_version = "MusicStreamer/" + settings.VERSION

    # -- helpers -------------------------------------------------------
    def _send_bytes(self, body: bytes, content_type: str, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, payload: dict, status: int = 200) -> None:
        self._send_bytes(json.dumps(payload).encode("utf-8"), "application/json", status)

    def _send_file(self, path: str) -> None:
        ext = os.path.splitext(path)[1].lower()
        with open(path, "rb") as handle:
            body = handle.read()
        self._send_bytes(body, settings.CONTENT_TYPES.get(ext, "application/octet-stream"))

    def _read_payload(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > settings.MAX_UPLOAD_BYTES * 1.4:
            raise ValueError("Invalid payload size")
        return json.loads(self.rfile.read(length) or b"{}")

    def log_message(self, fmt: str, *args) -> None:  # concise server log
        sys.stderr.write("[web] %s\n" % (fmt % args))

    # -- GET -----------------------------------------------------------
    def do_GET(self) -> None:  # noqa: N802 (http.server API)
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        try:
            if path in ("/", "/index.html"):
                self._send_file(os.path.join(settings.STATIC_DIR, "index.html"))
            elif path == "/api/health":
                self._send_json({"status": "ok", "version": settings.VERSION})
            elif path == "/api/stats":
                self._send_json(get_database().stats())
            elif path == "/api/ab/summary":
                self._send_json({"summary": get_database().ab_summary()})
            elif path == "/api/settings":
                self._send_json(get_database().get_settings())
            elif path == "/api/moods":
                self._send_json({"moods": runner.moods()})
            elif re.fullmatch(r"/api/moods/[a-z_]+\.wav", path):
                mood = path[len("/api/moods/"):-len(".wav")]
                preview = runner.mood_preview(mood)
                if preview is None:
                    self._send_json({"error": "unknown mood"}, 404)
                else:
                    self._send_file(preview)
            elif path == "/api/runs":
                self._send_json({"runs": get_database().list_runs(
                    query=(query.get("q") or [None])[0],
                    sort=(query.get("sort") or ["newest"])[0],
                )})
            elif path.startswith("/api/jobs/"):
                job = jobs.get_run(path[len("/api/jobs/"):])
                if job is None:
                    self._send_json({"error": "job not found"}, 404)
                else:
                    self._send_json(job)
            elif path.startswith("/api/batch/"):
                batch = jobs.get_batch(path[len("/api/batch/"):])
                if batch is None:
                    self._send_json({"error": "batch not found"}, 404)
                else:
                    self._send_json(batch)
            elif path.startswith("/api/runs/"):
                self._route_run_export(path[len("/api/runs/"):])
            elif path.startswith("/media/"):
                parts = path[len("/media/"):].split("/", 1)
                resolved = _safe_job_path(parts[0], parts[1]) if len(parts) == 2 else None
                if resolved is None:
                    self._send_json({"error": "file not found"}, 404)
                else:
                    self._send_file(resolved)
            elif path == "/favicon.ico":
                self._send_bytes(b"", "image/x-icon", 204)
            elif path.startswith("/docs/"):
                name = os.path.basename(path)
                candidate = os.path.join(settings.DOCS_DIR, name)
                if os.path.isfile(candidate) and name in os.listdir(settings.DOCS_DIR):
                    self._send_file(candidate)
                else:
                    self._send_json({"error": "not found"}, 404)
            else:
                name = os.path.basename(path)
                candidate = os.path.join(settings.STATIC_DIR, name)
                if os.path.isfile(candidate) and name in os.listdir(settings.STATIC_DIR):
                    self._send_file(candidate)
                else:
                    self._send_json({"error": "not found"}, 404)
        except Exception:
            traceback.print_exc()
            self._send_json({"error": "internal server error"}, 500)

    def _route_run_export(self, remainder: str) -> None:
        if remainder == "export.csv":
            csv_text = get_database().export_csv()
            self._send_bytes(csv_text.encode("utf-8"), "text/csv; charset=utf-8")
        elif remainder.endswith("/captions.srt"):
            srt = runner.captions_srt(remainder[: -len("/captions.srt")])
            if srt is None:
                self._send_json({"error": "run not found"}, 404)
            else:
                self._send_bytes(srt.encode("utf-8"), "text/plain; charset=utf-8")
        elif remainder.endswith("/soundtrack.mid"):
            midi_path = runner.soundtrack_midi(remainder[: -len("/soundtrack.mid")])
            if midi_path is None:
                self._send_json({"error": "run not found"}, 404)
            else:
                self._send_file(midi_path)
        elif remainder.endswith("/stems.zip"):
            stems_path = runner.stems_zip(remainder[: -len("/stems.zip")])
            if stems_path is None:
                self._send_json({"error": "run not found"}, 404)
            else:
                self._send_file(stems_path)
        elif remainder.endswith("/cover.png"):
            cover_path = runner.album_cover(remainder[: -len("/cover.png")])
            if cover_path is None:
                self._send_json({"error": "run not found"}, 404)
            else:
                self._send_file(cover_path)
        elif remainder.endswith("/report.pdf"):
            pdf_path = runner.report_pdf(remainder[: -len("/report.pdf")])
            if pdf_path is None:
                self._send_json({"error": "run not found"}, 404)
            else:
                self._send_file(pdf_path)
        else:
            run = get_database().get_run(remainder)
            if run is None:
                self._send_json({"error": "run not found"}, 404)
            else:
                self._send_json(run)

    # -- POST ----------------------------------------------------------
    def do_POST(self) -> None:  # noqa: N802 (http.server API)
        path = self.path.split("?")[0]
        try:
            if path == "/api/settings":
                payload = self._read_payload()
                self._send_json(get_database().set_settings(payload.get("settings") or {}))
                return
            favorite = re.fullmatch(r"/api/runs/([A-Za-z0-9_\-]{1,40})/favorite", path)
            if favorite:
                payload = self._read_payload()
                updated = get_database().set_favorite(favorite.group(1), bool(payload.get("favorite")))
                self._send_json({"updated": updated}, 200 if updated else 404)
                return

            routes = ("/api/run", "/api/regenerate", "/api/compare", "/api/batch",
                      "/api/ab", "/api/chat", "/api/variations")
            if path not in routes:
                self._send_json({"error": "not found"}, 404)
                return
            payload = self._read_payload()
            if path == "/api/chat":
                self._send_json(assistant_answer(str(payload.get("message") or "")))
            elif path == "/api/variations":
                plan_data = payload.get("plan")
                if not plan_data and payload.get("job"):
                    stored = get_database().get_run(str(payload["job"]))
                    plan_data = stored["result"]["plan"] if stored else None
                if not plan_data:
                    raise ValueError("Provide a plan or a stored run id")
                self._send_json(runner.variations(
                    plan_data,
                    count=int(payload.get("count") or 4),
                    base_seed=payload.get("seed"),
                ))
            elif path == "/api/run":
                self._send_json({"job": runner.start_run_job(payload)}, 202)
            elif path == "/api/regenerate":
                self._send_json(runner.regenerate_from_plan(
                    payload.get("plan") or {}, seed=payload.get("seed")))
            elif path == "/api/compare":
                comparison = runner.comparison(str(payload.get("job") or ""))
                if comparison is None:
                    self._send_json({"error": "run not found"}, 404)
                else:
                    self._send_json(comparison)
            elif path == "/api/batch":
                self._send_json({"batch": runner.start_batch(payload)}, 202)
            elif path == "/api/ab":
                run_a = str(payload.get("run_a") or "")
                run_b = str(payload.get("run_b") or "")
                if not run_a or not run_b or run_a == run_b:
                    raise ValueError("Two different runs are required")
                get_database().save_ab_test(run_a, run_b, payload.get("preferences") or {})
                self._send_json({"saved": True, "summary": get_database().ab_summary()})
        except ValueError as error:
            self._send_json({"error": str(error)}, 400)
        except Exception as error:
            traceback.print_exc()
            self._send_json({"error": "%s: %s" % (type(error).__name__, error)}, 500)

    # -- DELETE --------------------------------------------------------
    def do_DELETE(self) -> None:  # noqa: N802 (http.server API)
        path = self.path.split("?")[0]
        if path.startswith("/api/runs/"):
            deleted = get_database().delete_run(path[len("/api/runs/"):])
            self._send_json({"deleted": bool(deleted)}, 200 if deleted else 404)
        else:
            self._send_json({"error": "not found"}, 404)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Music Streamer web interface")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)

    os.makedirs(settings.JOBS_DIR, exist_ok=True)
    get_database()  # create the database eagerly so startup errors surface
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print("Music Streamer UI running at http://%s:%d" % (args.host, args.port))
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
