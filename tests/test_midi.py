import os
import struct
import tempfile
import unittest

from music_streamer.fusion import fuse_scenario
from music_streamer.midi_export import plan_to_midi
from music_streamer.planner import build_plan
from music_streamer.timeline import build_timeline
from music_streamer.types import FrameSample


def _plan():
    samples = [
        FrameSample(time_s=0, frame_index=0, caption="calm green scene",
                    stats={"brightness": 0.6, "motion": 0.02, "saturation": 0.5}),
        FrameSample(time_s=6, frame_index=144, caption="fast red action",
                    stats={"brightness": 0.5, "motion": 0.3, "saturation": 0.8}),
    ]
    timeline = build_timeline(samples, 12.0)
    return build_plan(timeline, fuse_scenario("epic fantasy soundtrack"), [60, 150])


class MidiExportTest(unittest.TestCase):
    def test_writes_valid_smf_structure(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "plan.mid")
            plan_to_midi(_plan(), path)
            with open(path, "rb") as handle:
                data = handle.read()

        self.assertTrue(data.startswith(b"MThd"))
        header_length, file_type, track_count, division = struct.unpack(">IHHH", data[4:14])
        self.assertEqual((header_length, file_type, track_count, division), (6, 1, 4, 480))
        self.assertEqual(data.count(b"MTrk"), 4)

        offset = 14
        for _ in range(track_count):
            self.assertEqual(data[offset:offset + 4], b"MTrk")
            length = struct.unpack(">I", data[offset + 4:offset + 8])[0]
            offset += 8 + length
        self.assertEqual(offset, len(data))

    def test_contains_tempo_and_note_events(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "plan.mid")
            plan_to_midi(_plan(), path)
            with open(path, "rb") as handle:
                data = handle.read()
        self.assertIn(b"\xff\x51\x03", data)   # tempo meta event
        self.assertIn(b"\x90", data)           # note-on
        self.assertIn(b"\x80", data)           # note-off
        self.assertTrue(data.endswith(b"\xff\x2f\x00"))


if __name__ == "__main__":
    unittest.main()
