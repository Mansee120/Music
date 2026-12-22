"""Evaluation and composite fitness (survey Section VII).

Implements the weighted fitness

    S_total = w_s*S_semantic + w_e*S_emotion + w_t*S_temporal - w_a*C_artifact

CLAP is used for the semantic term when the transformers CLAP model is
available.  Otherwise a transparent proxy is used: audio descriptors
(tempo, brightness, valence/arousal estimates) are compared against the
descriptors targeted by the plan.  Temporal alignment compares detected
musical change points against the planned segment boundaries within a
tolerance window.
"""

from __future__ import annotations

import importlib.util
from typing import Dict, List, Sequence

import numpy as np

from .planner import mood_profile
from .types import MusicPlan, ScoreBreakdown


# ---------------------------------------------------------------- features

def _frames(x: np.ndarray, frame: int = 1024, hop: int = 512) -> np.ndarray:
    if len(x) < frame:
        x = np.pad(x, (0, frame - len(x)))
    count = 1 + (len(x) - frame) // hop
    idx = np.arange(frame)[None, :] + hop * np.arange(count)[:, None]
    return x[idx]


def _magnitude(x: np.ndarray, frame: int = 1024, hop: int = 512) -> np.ndarray:
    window = np.hanning(frame)
    return np.abs(np.fft.rfft(_frames(x, frame, hop) * window, axis=1))


def rms_envelope(x: np.ndarray, frame: int = 1024, hop: int = 512) -> np.ndarray:
    return np.sqrt(np.mean(_frames(x, frame, hop) ** 2, axis=1) + 1e-12)


def spectral_centroid(x: np.ndarray, sr: int, frame: int = 1024, hop: int = 512) -> np.ndarray:
    mag = _magnitude(x, frame, hop)
    freqs = np.fft.rfftfreq(frame, 1.0 / sr)
    denom = mag.sum(axis=1) + 1e-9
    return (mag * freqs[None, :]).sum(axis=1) / denom


def chroma(x: np.ndarray, sr: int, frame: int = 2048, hop: int = 1024) -> np.ndarray:
    """Average pitch-class profile in [0, 1)."""
    mag = _magnitude(x, frame, hop)
    freqs = np.fft.rfftfreq(frame, 1.0 / sr)
    keep = (freqs > 55.0) & (freqs < 2000.0)
    mag = mag[:, keep]
    freqs = freqs[keep]
    if freqs.size == 0:
        return np.zeros(12)
    pitch = np.round(12 * np.log2(freqs / 440.0) + 69).astype(int) % 12
    profile = np.zeros(12)
    for pc in range(12):
        profile[pc] = mag[:, pitch == pc].sum()
    total = profile.sum()
    return profile / total if total > 0 else profile


def onset_envelope(x: np.ndarray, frame: int = 1024, hop: int = 512) -> np.ndarray:
    mag = _magnitude(x, frame, hop)
    flux = np.maximum(0.0, np.diff(mag, axis=0)).sum(axis=1)
    flux = np.concatenate([[0.0], flux])
    std = flux.std()
    return flux / std if std > 1e-9 else flux


def estimate_tempo(x: np.ndarray, sr: int, hop: int = 512) -> float:
    """Autocorrelation tempo estimate in BPM (50-180 range)."""
    env = onset_envelope(x, hop=hop)
    env = env - env.mean()
    if env.std() < 1e-9:
        return 90.0
    spec = np.fft.rfft(env, n=2 * len(env))
    ac = np.fft.irfft(spec * np.conj(spec))[: len(env)]
    ac = ac / (ac[0] + 1e-12)
    frame_rate = sr / hop
    best_lag, best_value = None, -np.inf
    for lag in range(1, len(ac) - 1):
        bpm = 60.0 * frame_rate / lag
        if 50.0 <= bpm <= 180.0:
            value = ac[lag - 1] + ac[lag] + ac[lag + 1]
            if value > best_value:
                best_value, best_lag = value, lag
    if best_lag is None:
        return 90.0
    return float(np.clip(60.0 * frame_rate / best_lag, 50.0, 180.0))


def detect_change_points(x: np.ndarray, sr: int, hop: int = 512,
                         min_gap_s: float = 0.5) -> List[float]:
    """Times (s) of musical change points from RMS + spectral novelty."""
    rms = rms_envelope(x, hop=hop)
    smooth = np.convolve(rms, np.ones(5) / 5.0, mode="same")
    rms_novelty = np.abs(np.diff(smooth, prepend=smooth[0]))
    flux = onset_envelope(x, hop=hop)
    novelty = rms_novelty / (rms_novelty.max() + 1e-9) + 0.5 * flux / (flux.max() + 1e-9)

    threshold = np.percentile(novelty, 92)
    times: List[float] = []
    frame_rate = sr / hop
    for i in range(1, len(novelty) - 1):
        if novelty[i] >= threshold and novelty[i] >= novelty[i - 1] and novelty[i] >= novelty[i + 1]:
            t = i / frame_rate
            if not times or t - times[-1] >= min_gap_s:
                times.append(float(t))
    return times


def estimate_descriptors(x: np.ndarray, sr: int) -> Dict[str, float]:
    """Valence/arousal/brightness/tempo estimates from the audio itself."""
    x = np.asarray(x, dtype=np.float64)
    if x.size == 0:
        return {"valence": 0.5, "arousal": 0.3, "brightness": 0.5, "tempo": 90.0}
    tempo = estimate_tempo(x, sr)
    centroid = float(np.mean(spectral_centroid(x, sr)))
    brightness = float(np.clip(centroid / 3500.0, 0.0, 1.0))

    profile = chroma(x, sr)
    root = int(np.argmax(profile)) if profile.any() else 0
    major = profile[root] + profile[(root + 4) % 12] + profile[(root + 7) % 12]
    minor = profile[root] + profile[(root + 3) % 12] + profile[(root + 7) % 12]
    mode_hint = 1.0 if major >= minor else 0.0

    rms = float(np.sqrt(np.mean(x ** 2)))
    env = onset_envelope(x)
    onset_rate = float(np.mean(env > (env.mean() + env.std()))) if env.size else 0.0
    duration = x.size / sr

    arousal = np.clip(
        0.45 * (tempo - 50.0) / 130.0 + 0.35 * min(1.0, rms * 4.0) + 0.20 * min(1.0, onset_rate * 3.0),
        0.0, 1.0,
    )
    valence = np.clip(0.45 * brightness + 0.40 * mode_hint + 0.15 * (1.0 - abs(tempo - 100.0) / 100.0),
                      0.0, 1.0)
    return {
        "valence": float(valence),
        "arousal": float(arousal),
        "brightness": brightness,
        "tempo": tempo,
        "onset_rate": onset_rate,
        "duration_s": duration,
    }


# ---------------------------------------------------------------- CLAP hook

class ClapEngine:
    """Optional CLAP semantic similarity (transformers)."""

    def __init__(self, model_name: str = "laion/clap-htsat-unfused"):
        self.model_name = model_name
        self._model = None
        self._processor = None

    def available(self) -> bool:
        return importlib.util.find_spec("transformers") is not None

    def _load(self) -> None:
        if self._model is not None:
            return
        from transformers import ClapModel, ClapProcessor

        self._processor = ClapProcessor.from_pretrained(self.model_name)
        self._model = ClapModel.from_pretrained(self.model_name)
        self._model.eval()

    def similarity(self, text: str, audio: np.ndarray, sr: int) -> float:
        self._load()
        import torch
        from scipy.signal import resample_poly

        if sr != 48000:
            gcd = int(np.gcd(sr, 48000)) or 1
            audio = resample_poly(audio, 48000 // gcd, sr // gcd)
        inputs = self._processor(
            text=[text], audios=[audio.astype(np.float32)], sampling_rate=48000,
            return_tensors="pt", padding=True,
        )
        with torch.no_grad():
            out = self._model(**inputs)
        a = out.audio_embeds[0]
        t = out.text_embeds[0]
        cos = float(torch.dot(a, t) / (a.norm() * t.norm() + 1e-9))
        return float(np.clip((cos + 1.0) / 2.0, 0.0, 1.0))


# ---------------------------------------------------------------- evaluator

class Evaluator:
    def __init__(self, weights: Dict[str, float], tolerance_s: float = 1.5,
                 use_clap: bool = False):
        self.weights = {
            "semantic": weights.get("semantic", 0.35),
            "emotion": weights.get("emotion", 0.25),
            "temporal": weights.get("temporal", 0.30),
            "artifact": weights.get("artifact", 0.10),
        }
        self.tolerance_s = tolerance_s
        self.clap = ClapEngine() if use_clap else None

    # -- targets derived from the plan ----------------------------------
    def target_descriptors(self, plan: MusicPlan) -> Dict[str, float]:
        total = sum(max(1e-6, seg.duration_s) for seg in plan.segments)
        acc = {"valence": 0.0, "arousal": 0.0, "brightness": 0.0, "tempo": 0.0}
        for seg in plan.segments:
            profile = mood_profile(seg.mood)
            w = seg.duration_s / total
            acc["valence"] += w * profile["valence"]
            acc["arousal"] += w * profile["arousal"]
            acc["brightness"] += w * profile["brightness"]
            acc["tempo"] += w * seg.tempo_bpm
        return acc

    def target_text(self, plan: MusicPlan) -> str:
        moods = ", ".join(dict.fromkeys(seg.mood for seg in plan.segments))
        return "%s music, %s" % (plan.scenario or "cinematic", moods)

    # -- individual terms ------------------------------------------------
    def semantic_score(self, plan: MusicPlan, audio: np.ndarray, sr: int,
                       desc: Dict[str, float]) -> float:
        if self.clap is not None and self.clap.available():
            try:
                return self.clap.similarity(self.target_text(plan), audio, sr)
            except Exception:
                pass
        target = self.target_descriptors(plan)
        a = np.array([desc["valence"], desc["arousal"], desc["brightness"], desc["tempo"] / 180.0])
        t = np.array([target["valence"], target["arousal"], target["brightness"], target["tempo"] / 180.0])
        distance = float(np.linalg.norm(a - t)) / np.sqrt(len(a))
        return float(np.clip(1.0 - distance, 0.0, 1.0))

    def emotion_score(self, plan: MusicPlan, desc: Dict[str, float]) -> float:
        target = self.target_descriptors(plan)
        dv = abs(desc["valence"] - target["valence"])
        da = abs(desc["arousal"] - target["arousal"])
        return float(np.clip(1.0 - 0.5 * (dv + da), 0.0, 1.0))

    def temporal_score(self, plan: MusicPlan, audio: np.ndarray, sr: int,
                       change_points: Sequence[float] | None = None) -> float:
        boundaries = [seg.start_s for seg in plan.segments[1:]]
        if not boundaries:
            # No planned transitions means no musical shifts to align with
            # the video's scene changes - not a vacuous perfect score.
            return 0.0
        if change_points is None:
            change_points = detect_change_points(audio, sr)
        cps = np.asarray(list(change_points), dtype=np.float64)
        matched = 0
        for boundary in boundaries:
            if cps.size and np.min(np.abs(cps - boundary)) <= self.tolerance_s:
                matched += 1
        return matched / len(boundaries)

    def artifact_penalty(self, plan: MusicPlan, audio: np.ndarray, sr: int) -> float:
        audio = np.asarray(audio, dtype=np.float64)
        clipping = float(np.mean(np.abs(audio) > 0.995)) if audio.size else 0.0
        jump_scores = []
        for seg in plan.segments[1:]:
            idx = int(round(seg.start_s * sr))
            if idx < 2 or idx >= len(audio):
                continue
            local = float(np.sqrt(np.mean(audio[max(0, idx - 1024): idx + 1024] ** 2))) + 1e-6
            jump = abs(audio[idx] - audio[idx - 1]) / local
            jump_scores.append(min(1.0, jump / 2.0))
        boundary = max(jump_scores) if jump_scores else 0.0
        return float(np.clip(0.6 * min(1.0, clipping * 50.0) + 0.4 * boundary, 0.0, 1.0))

    # -- composite ------------------------------------------------------
    def score(self, plan: MusicPlan, audio: np.ndarray, sr: int) -> ScoreBreakdown:
        audio = np.asarray(audio, dtype=np.float32)
        desc = estimate_descriptors(audio, sr)
        # Beat-aware: change points closer than half a beat are merged,
        # using the tempo estimated from the audio itself.
        min_gap = max(0.25, 30.0 / max(50.0, desc["tempo"]))
        change_points = detect_change_points(audio, sr, min_gap_s=min_gap)

        semantic = self.semantic_score(plan, audio, sr, desc)
        emotion = self.emotion_score(plan, desc)
        temporal = self.temporal_score(plan, audio, sr, change_points)
        artifact = self.artifact_penalty(plan, audio, sr)

        total = (
            self.weights["semantic"] * semantic
            + self.weights["emotion"] * emotion
            + self.weights["temporal"] * temporal
            - self.weights["artifact"] * artifact
        )
        return ScoreBreakdown(
            semantic=semantic,
            emotion=emotion,
            temporal=temporal,
            artifact=artifact,
            total=float(np.clip(total, 0.0, 1.0)),
        )
