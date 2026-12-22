"""Shared paths and constants for the web backend."""

from __future__ import annotations

import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(WEB_DIR, "static")
DOCS_DIR = os.path.join(ROOT, "docs")
JOBS_DIR = os.path.join(ROOT, "outputs", "web")
CONFIG_PATH = os.path.join(ROOT, "config.yaml")

MAX_UPLOAD_BYTES = 300 * 1024 * 1024
VERSION = "1.1.0"

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json",
    ".png": "image/png",
    ".wav": "audio/wav",
    ".mp4": "video/mp4",
    ".webm": "video/webm",
    ".mov": "video/quicktime",
    ".ogv": "video/ogg",
    ".mkv": "video/x-matroska",
    ".tex": "text/plain; charset=utf-8",
    ".bib": "text/plain; charset=utf-8",
    ".pdf": "application/pdf",
    ".srt": "text/plain; charset=utf-8",
    ".mid": "audio/midi",
    ".csv": "text/csv; charset=utf-8",
}
