import unittest

import numpy as np

from music_streamer.synth import STEM_NAMES, synthesize_segment, synthesize_stems
from music_streamer.types import SegmentPlan

SR = 22050


def _segment(index=0, mood="action", intensity=0.8, tempo=140.0, start=0.0, end=4.0,
             instruments=("drums", "bass", "synth"), scale="minor"):
    return SegmentPlan(index=index, start_s=start, end_s=end, mood=mood,
                       intensity=intensity, tempo_bpm=tempo,
                       instruments=list(instruments), scale=scale)


class SynthTest(unittest.TestCase):
    def test_exact_length_and_finite(self):
        wave = synthesize_segment(_segment(), SR)
        self.assertEqual(len(wave), int(4.0 * SR))
        self.assertTrue(np.all(np.isfinite(wave)))

    def test_deterministic_with_seed(self):
        a = synthesize_segment(_segment(), SR, seed=11)
        b = synthesize_segment(_segment(), SR, seed=11)
        c = synthesize_segment(_segment(), SR, seed=12)
        np.testing.assert_allclose(a, b)
        self.assertFalse(np.allclose(a, c))

    def test_non_silent_and_bounded(self):
        wave = synthesize_segment(_segment(), SR)
        self.assertGreater(float(np.sqrt(np.mean(wave ** 2))), 0.01)
        self.assertLessEqual(float(np.max(np.abs(wave))), 1.0 + 1e-6)

    def test_low_intensity_is_quieter(self):
        loud = synthesize_segment(_segment(intensity=0.9), SR)
        soft = synthesize_segment(_segment(intensity=0.1), SR)
        self.assertGreater(float(np.sqrt(np.mean(loud ** 2))),
                           float(np.sqrt(np.mean(soft ** 2))))

    def test_all_moods_render(self):
        for mood in ("peaceful", "suspense", "action", "celebration", "emotional"):
            wave = synthesize_segment(_segment(mood=mood), SR)
            self.assertEqual(len(wave), int(4.0 * SR))

    def test_stems_sum_to_mix(self):
        segment = _segment()
        stems = synthesize_stems(segment, SR)
        self.assertEqual(set(stems), set(STEM_NAMES))
        for name in STEM_NAMES:
            self.assertEqual(len(stems[name]), int(4.0 * SR))
        mix = synthesize_segment(segment, SR)
        np.testing.assert_allclose(
            np.sum([stems[name] for name in STEM_NAMES], axis=0), mix, atol=1e-6
        )

    def test_stems_are_layer_specific(self):
        stems = synthesize_stems(_segment(mood="action"), SR)
        self.assertGreater(float(np.sqrt(np.mean(stems["drums"] ** 2))), 0.0)
        self.assertGreater(float(np.sqrt(np.mean(stems["bass"] ** 2))), 0.0)
        quiet = synthesize_stems(_segment(mood="calm", instruments=("pad", "piano")), SR)
        self.assertAlmostEqual(float(np.max(np.abs(quiet["drums"]))), 0.0)


if __name__ == "__main__":
    unittest.main()
