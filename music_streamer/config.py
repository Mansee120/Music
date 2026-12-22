"""Configuration loading with defaults (see config.yaml at project root)."""

from __future__ import annotations

import copy
import os
from typing import Any, Dict

import yaml

DEFAULT_CONFIG: Dict[str, Any] = {
    # Perception
    "sample_interval_s": 3.0,
    "adaptive_sampling": True,
    "change_threshold": 0.05,
    "captioner_backend": "auto",  # auto | blip | heuristic
    "max_frames": 60,
    # Planning
    "tempo_range": [60, 150],
    "intensity_range": [0.0, 1.0],
    # Generation
    "generator_backend": "auto",  # auto | musicgen | procedural
    "sample_rate": 22050,
    "crossfade_s": 0.3,
    "seed": 42,
    # Evaluation / refinement
    "fitness_threshold": 0.72,
    "max_refinements": 2,
    "temporal_tolerance_s": 1.5,
    "weights": {
        "semantic": 0.35,
        "emotion": 0.25,
        "temporal": 0.30,
        "artifact": 0.10,
    },
    # Output
    "output_dir": "outputs",
}


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    merged = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def load_config(path: str | None = None, overrides: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """Load defaults, then a YAML file if present, then explicit overrides."""
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if path and os.path.exists(path):
        with open(path, "r", encoding="utf-8") as handle:
            cfg = _deep_merge(cfg, yaml.safe_load(handle) or {})
    if overrides:
        cfg = _deep_merge(cfg, overrides)
    return cfg


def ensure_output_dir(cfg: Dict[str, Any]) -> str:
    out = cfg.get("output_dir", "outputs")
    os.makedirs(out, exist_ok=True)
    return out
