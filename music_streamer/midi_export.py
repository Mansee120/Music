"""Standard MIDI File export of a music plan - pure Python, no dependencies.

The plan is rendered into four MIDI tracks: a tempo map, chord pads, a bass
line and an eighth-note melody, using the same scale/chord grammar as the
audio synthesizer. The resulting ``.mid`` can be opened in any DAW.
"""

from __future__ import annotations

import struct
from typing import List, Tuple

from .planner import SCALES, mood_profile
from .synth import PROGRESSIONS, ROOT_MIDI
from .types import MusicPlan

TICKS_PER_QUARTER = 480


def _vlq(value: int) -> bytes:
    """MIDI variable-length quantity."""
    value = max(0, int(value))
    out = bytearray([value & 0x7F])
    value >>= 7
    while value:
        out.insert(0, 0x80 | (value & 0x7F))
        value >>= 7
    return bytes(out)


class MidiTrack:
    """Collects timestamped MIDI events and serializes them as an MTrk chunk."""

    def __init__(self) -> None:
        self.events: List[Tuple[int, int, bytes]] = []

    def _add(self, tick: int, order: int, payload: bytes) -> None:
        self.events.append((max(0, int(tick)), order, payload))

    def note(self, start_tick: int, duration_ticks: int, pitch: int,
             velocity: int, channel: int = 0) -> None:
        pitch = max(0, min(127, int(pitch)))
        velocity = max(1, min(127, int(velocity)))
        # order 0 = note-off sorts before order 1 = note-on at equal ticks
        self._add(start_tick, 1, bytes([0x90 | channel, pitch, velocity]))
        self._add(start_tick + max(1, int(duration_ticks)), 0, bytes([0x80 | channel, pitch, 0]))

    def tempo(self, tick: int, bpm: float) -> None:
        microseconds = int(round(60_000_000 / max(1.0, float(bpm))))
        self._add(tick, 0, b"\xff\x51\x03" + microseconds.to_bytes(3, "big"))

    def end_of_track(self, tick: int) -> None:
        self._add(tick, 2, b"\xff\x2f\x00")

    def to_chunk(self) -> bytes:
        events = sorted(self.events, key=lambda item: (item[0], item[1]))
        data = bytearray()
        previous = 0
        for tick, _order, payload in events:
            data += _vlq(tick - previous)
            data += payload
            previous = tick
        return b"MTrk" + struct.pack(">I", len(data)) + bytes(data)


def plan_to_midi(plan: MusicPlan, path: str) -> str:
    """Render the plan into a type-1 MIDI file and return its path."""
    tempo_track = MidiTrack()
    chord_track = MidiTrack()
    bass_track = MidiTrack()
    melody_track = MidiTrack()

    cursor = 0.0
    for segment in plan.segments:
        profile = mood_profile(segment.mood)
        scale_name = segment.scale or profile["scale"]
        scale = SCALES.get(scale_name, SCALES["major"])
        progression = PROGRESSIONS.get(scale_name, PROGRESSIONS["major"])

        beat = TICKS_PER_QUARTER
        bar = 4 * beat
        duration_ticks = segment.duration_s * (segment.tempo_bpm / 60.0) * TICKS_PER_QUARTER
        tempo_track.tempo(int(cursor), segment.tempo_bpm)
        velocity = int(45 + 65 * segment.intensity)
        bars = max(1, int(round(duration_ticks / bar)))

        for bar_index in range(bars):
            bar_start = int(cursor + bar_index * bar)
            degree = progression[bar_index % len(progression)]
            chord = []
            for interval in (0, 2, 4):
                d = degree + interval
                chord.append(ROOT_MIDI + 12 * (d // 7) + scale[d % 7])

            for pitch in chord:
                chord_track.note(bar_start, bar - 10, pitch, velocity)
            bass_track.note(bar_start, 2 * beat - 5, chord[0] - 12, velocity)
            bass_track.note(bar_start + 2 * beat, 2 * beat - 5, chord[0] - 12,
                            max(1, velocity - 10))
            for slot in range(8):
                pitch = chord[slot % 3] + 12
                melody_track.note(bar_start + slot * (bar // 8), beat // 2 - 5,
                                  pitch, max(1, velocity - 15))

        cursor += duration_ticks

    end_tick = int(cursor) + 10
    for track in (tempo_track, chord_track, bass_track, melody_track):
        last = max((tick for tick, _order, _payload in track.events), default=end_tick)
        track.end_of_track(max(end_tick, last + 1))

    header = b"MThd" + struct.pack(">IHHH", 6, 1, 4, TICKS_PER_QUARTER)
    with open(path, "wb") as handle:
        handle.write(
            header
            + tempo_track.to_chunk()
            + chord_track.to_chunk()
            + bass_track.to_chunk()
            + melody_track.to_chunk()
        )
    return path
