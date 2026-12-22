"""Procedural music synthesizer.

Renders a planned segment into an actual audio waveform with numpy/scipy:
chord pads, bass, melody and drum layers whose tempo, mode, brightness and
density are driven by the structured music plan.  It is the lightweight
synthesis primitive used when no neural music generator is installed.
"""

from __future__ import annotations

import numpy as np

from .planner import MOOD_LIBRARY, SCALES, mood_profile
from .types import SegmentPlan

try:  # scipy is part of the base install; keep a graceful fallback anyway
    from scipy.signal import butter, lfilter

    _HAS_SCIPY = True
except Exception:  # pragma: no cover
    _HAS_SCIPY = False

ROOT_MIDI = 60  # C4

PROGRESSIONS = {
    "major": [0, 4, 5, 3],
    "minor": [0, 5, 2, 6],
    "dorian": [0, 3, 0, 6],
    "phrygian": [0, 1, 0, 6],
    "lydian": [0, 4, 1, 5],
    "harmonic_minor": [0, 5, 4, 0],
}


def midi_to_hz(midi: float) -> float:
    return 440.0 * 2.0 ** ((midi - 69.0) / 12.0)


def _lowpass(x: np.ndarray, cutoff: float, sr: int, order: int = 2) -> np.ndarray:
    if not _HAS_SCIPY:
        return x
    nyq = sr / 2.0
    cutoff = max(20.0, min(cutoff, nyq * 0.95))
    b, a = butter(order, cutoff / nyq, btype="low")
    return lfilter(b, a, x)


def _bandpass(x: np.ndarray, low: float, high: float, sr: int, order: int = 2) -> np.ndarray:
    if not _HAS_SCIPY:
        return x
    nyq = sr / 2.0
    low = max(20.0, min(low, nyq * 0.9))
    high = max(low + 50.0, min(high, nyq * 0.95))
    b, a = butter(order, [low / nyq, high / nyq], btype="band")
    return lfilter(b, a, x)


def _highpass(x: np.ndarray, cutoff: float, sr: int, order: int = 2) -> np.ndarray:
    if not _HAS_SCIPY:
        return x
    nyq = sr / 2.0
    cutoff = max(20.0, min(cutoff, nyq * 0.9))
    b, a = butter(order, cutoff / nyq, btype="high")
    return lfilter(b, a, x)


def _adsr(n: int, sr: int, attack: float, decay: float, sustain: float, release: float) -> np.ndarray:
    """Piecewise-linear ADSR envelope of length n."""
    if n <= 0:
        return np.zeros(0)
    a = int(max(0.0, attack) * sr)
    d = int(max(0.0, decay) * sr)
    r = int(max(0.0, release) * sr)
    a = min(a, n)
    d = min(d, n - a)
    r = min(r, n - a - d)
    s = n - a - d - r
    parts = []
    if a > 0:
        parts.append(np.linspace(0.0, 1.0, a, endpoint=False))
    if d > 0:
        parts.append(np.linspace(1.0, sustain, d, endpoint=False))
    if s > 0:
        parts.append(np.full(s, sustain))
    if r > 0:
        parts.append(np.linspace(sustain, 0.0, r))
    env = np.concatenate(parts) if parts else np.zeros(n)
    if env.size < n:
        env = np.pad(env, (0, n - env.size))
    return env[:n]


def _osc(kind: str, freq: float, n: int, sr: int, rng: np.random.Generator) -> np.ndarray:
    """Simple oscillator bank; each instrument has its own harmonic recipe."""
    t = np.arange(n, dtype=np.float64) / sr
    phase = 2.0 * np.pi * freq * t
    if kind == "piano":
        wave = np.sin(phase) + 0.45 * np.sin(2 * phase) + 0.22 * np.sin(3 * phase)
        wave += 0.10 * np.sin(4 * phase)
    elif kind == "pad":
        detune = 1.0 + 0.003 * rng.standard_normal()
        wave = (
            np.sin(phase)
            + np.sin(phase * detune)
            + 0.30 * np.sin(2 * phase)
            + 0.12 * np.sin(3 * phase)
        )
    elif kind == "strings":
        vibrato = 0.006 * np.sin(2 * np.pi * 5.5 * t)
        phase_v = 2.0 * np.pi * freq * (t + vibrato)
        wave = np.sin(phase_v) + 0.5 * np.sin(2 * phase_v) + 0.3 * np.sin(3 * phase_v)
        wave += 0.15 * np.sin(4 * phase_v)
    elif kind == "flute":
        breath = _highpass(rng.standard_normal(n), 3000, sr) * 0.03
        wave = np.sin(phase) + 0.08 * np.sin(2 * phase) + breath
    elif kind == "synth":
        wave = np.sin(phase) + 0.33 * np.sin(3 * phase) + 0.2 * np.sin(5 * phase)
    elif kind == "guitar":
        wave = np.sin(phase) + 0.6 * np.sin(2 * phase) + 0.35 * np.sin(3 * phase)
        wave += 0.18 * np.sin(4 * phase) + 0.09 * np.sin(5 * phase)
    elif kind == "bass":
        wave = np.sin(phase) + 0.35 * np.sin(2 * phase) + 0.12 * np.sin(3 * phase)
    else:  # generic sine
        wave = np.sin(phase)
    return wave


_ENVELOPES = {
    # kind: (attack, decay, sustain, release)
    "piano": (0.005, 0.25, 0.35, 0.30),
    "pad": (0.60, 0.20, 0.72, 0.80),
    "strings": (0.25, 0.20, 0.75, 0.45),
    "flute": (0.08, 0.10, 0.70, 0.25),
    "synth": (0.02, 0.15, 0.55, 0.25),
    "guitar": (0.004, 0.20, 0.25, 0.25),
    "bass": (0.006, 0.12, 0.50, 0.18),
}


def _add_note(
    track: np.ndarray,
    start_idx: int,
    freq: float,
    dur_s: float,
    sr: int,
    kind: str,
    gain: float,
    rng: np.random.Generator,
) -> None:
    n = int(dur_s * sr)
    if n < 16 or start_idx >= len(track):
        return
    n = min(n, len(track) - start_idx)
    wave = _osc(kind, freq, n, sr, rng)
    attack, decay, sustain, release = _ENVELOPES.get(kind, (0.01, 0.1, 0.6, 0.2))
    env = _adsr(n, sr, attack, decay, sustain, release)
    track[start_idx:start_idx + n] += gain * wave * env


def _kick(sr: int) -> np.ndarray:
    n = int(0.16 * sr)
    t = np.arange(n) / sr
    freq = 120.0 * np.exp(-t * 30.0) + 45.0
    phase = 2.0 * np.pi * np.cumsum(freq) / sr
    return np.sin(phase) * np.exp(-t * 16.0)


def _snare(sr: int, rng: np.random.Generator) -> np.ndarray:
    n = int(0.18 * sr)
    t = np.arange(n) / sr
    noise = _bandpass(rng.standard_normal(n), 1500.0, 7000.0, sr)
    tone = np.sin(2.0 * np.pi * 185.0 * t)
    return (0.65 * noise + 0.35 * tone) * np.exp(-t * 20.0)


def _hat(sr: int, rng: np.random.Generator) -> np.ndarray:
    n = int(0.05 * sr)
    t = np.arange(n) / sr
    noise = _highpass(rng.standard_normal(n), 6000.0, sr)
    return noise * np.exp(-t * 70.0)


def _add_drums(track: np.ndarray, bar_start: int, bar_len: int, style: str, sr: int,
               intensity: float, rng: np.random.Generator, bar_index: int) -> None:
    if style == "none":
        return
    beat = bar_len // 4
    gain = 0.35 + 0.65 * intensity
    kick = _kick(sr) * gain
    snare = _snare(sr, rng) * gain
    hat = _hat(sr, rng) * gain * (0.35 + 0.5 * intensity)

    def place(sound: np.ndarray, offset: int) -> None:
        end = min(len(track), offset + len(sound))
        if offset < len(track):
            track[offset:end] += sound[: end - offset]

    if style == "sparse":
        place(kick, bar_start)
        place(hat, bar_start + 2 * beat)
    elif style == "soft":
        place(kick, bar_start)
        place(kick, bar_start + 2 * beat)
        place(snare, bar_start + beat)
        place(snare, bar_start + 3 * beat)
        for k in range(0, 4):
            place(hat, bar_start + k * beat)
    elif style in ("driving", "epic"):
        for k in range(4):
            place(kick, bar_start + k * beat)
        place(snare, bar_start + beat)
        place(snare, bar_start + 3 * beat)
        for k in range(8):
            place(hat, bar_start + k * (beat // 2))
        if style == "epic" and bar_index % 4 == 3:
            for k in range(4):
                place(snare, bar_start + k * (beat // 2))


STEM_NAMES = ("pad", "bass", "melody", "drums")


def synthesize_stems(segment: SegmentPlan, sr: int = 22050, seed: int = 42) -> dict:
    """Render one planned segment as separate pad/bass/melody/drums stems."""
    rng = np.random.default_rng(seed + segment.index)
    # Melody phrases are seeded per motif group, so segments that share a
    # scale reuse the same phrase material (musical continuity).
    melody_rng = np.random.default_rng(seed + 1017 * (1 + segment.motif_id))
    profile = mood_profile(segment.mood)
    scale = SCALES.get(segment.scale or profile["scale"], SCALES["major"])
    progression = PROGRESSIONS.get(segment.scale or profile["scale"], PROGRESSIONS["major"])
    instruments = set(segment.instruments)
    intensity = float(segment.intensity)
    duration = segment.duration_s
    n_total = int(round(duration * sr))
    if n_total <= 0:
        return {name: np.zeros(1, dtype=np.float32) for name in STEM_NAMES}

    beat = 60.0 / max(40.0, segment.tempo_bpm)
    bar = 4.0 * beat
    n_bars = max(1, int(np.ceil(duration / bar)))
    margin = int(sr * 1.0)
    length = int(n_bars * bar * sr) + margin
    stems = {name: np.zeros(length) for name in STEM_NAMES}

    melody_kind = next(
        (k for k in ("piano", "flute", "synth", "guitar", "strings") if k in instruments),
        "piano",
    )
    brightness = 0.5 + 0.5 * intensity
    pad_cutoff = 600.0 + 2400.0 * brightness
    lead_cutoff = 1200.0 + 3400.0 * brightness

    for b in range(n_bars):
        degree = progression[b % len(progression)]
        chord = []
        for k in (0, 2, 4):
            d = degree + k
            chord.append(ROOT_MIDI + 12 * (d // 7) + scale[d % 7])
        bar_start = int(b * bar * sr)

        # Pad / strings: sustained chord tones.
        if instruments & {"pad", "strings"}:
            kind = "pad" if "pad" in instruments else "strings"
            for midi in chord:
                _add_note(stems["pad"], bar_start, midi_to_hz(midi), bar * 0.98, sr, kind,
                          0.10 * (0.5 + intensity), rng)

        # Bass: root of the chord, one octave down.
        if "bass" in instruments:
            root = chord[0] - 12
            for half in range(2):
                _add_note(stems["bass"], bar_start + int(half * 2 * beat * sr),
                          midi_to_hz(root), 2 * beat * 0.95, sr, "bass",
                          0.14 * (0.5 + intensity), rng)

        # Melody: seeded phrase over chord tones and neighbours.
        slots = 8
        density = int(2 + intensity * 5)
        positions = sorted(melody_rng.choice(slots, size=min(density, slots), replace=False))
        for slot_index, slot in enumerate(positions):
            step = int(melody_rng.integers(-2, 3))
            d = degree + (2 if slot_index % 2 == 0 else 4) + step
            midi = ROOT_MIDI + 12 + 12 * (d // 7) + scale[d % 7] if d >= 0 else chord[0] + 12
            midi = max(chord[0] + 7, min(chord[0] + 24, midi))
            when = bar_start + int(slot * (bar / slots) * sr)
            length_note = beat * (0.45 if slot_index % 2 == 0 else 0.9)
            _add_note(stems["melody"], when, midi_to_hz(midi), length_note, sr, melody_kind,
                      0.16 * (0.4 + intensity), rng)

        # Drums.
        if "drums" in instruments:
            _add_drums(stems["drums"], bar_start, int(bar * sr), profile["drums"], sr,
                       intensity, rng, b)
        elif profile["drums"] != "none" and intensity > 0.7:
            _add_drums(stems["drums"], bar_start, int(bar * sr), profile["drums"], sr,
                       intensity * 0.6, rng, b)

    stems["pad"] = _lowpass(stems["pad"], pad_cutoff, sr)
    stems["bass"] = _lowpass(stems["bass"], lead_cutoff * 0.5, sr)
    stems["melody"] = _lowpass(stems["melody"], lead_cutoff, sr)

    mix = sum(stems.values())
    peak = float(np.max(np.abs(mix))) if mix.size else 0.0
    gain = (0.30 + 0.55 * intensity) / (peak if peak > 1e-9 else 1.0)

    edge = min(int(0.02 * sr), n_total // 2)
    fade_in = np.linspace(0.0, 1.0, edge) if edge > 1 else None
    fade_out = np.linspace(1.0, 0.0, edge) if edge > 1 else None
    output = {}
    for name, wave in stems.items():
        wave = wave[:n_total] * gain
        if fade_in is not None:
            wave[:edge] *= fade_in
            wave[-edge:] *= fade_out
        output[name] = wave.astype(np.float32)
    return output


def synthesize_segment(segment: SegmentPlan, sr: int = 22050, seed: int = 42) -> np.ndarray:
    """Render one planned segment into a waveform of exact planned length."""
    stems = synthesize_stems(segment, sr=sr, seed=seed)
    mix = np.sum([stems[name] for name in STEM_NAMES], axis=0)
    return mix.astype(np.float32)
