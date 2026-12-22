import base64
import unittest

from web.app import _safe_job_path
from web.runner import decode_video


class WebHelperTest(unittest.TestCase):
    def test_safe_job_path_rejects_traversal(self):
        self.assertIsNone(_safe_job_path("..", "secret.txt"))
        self.assertIsNone(_safe_job_path("abc", "../other/file.wav"))
        self.assertIsNone(_safe_job_path("abc", "..\\..\\file.wav"))
        self.assertIsNone(_safe_job_path("", "file.wav"))

    def test_safe_job_path_missing_file(self):
        self.assertIsNone(_safe_job_path("nojobexists", "none.wav"))

    def test_decode_video_roundtrip(self):
        payload = b"fake-video-bytes"
        data_url = "data:video/mp4;base64," + base64.b64encode(payload).decode()
        self.assertEqual(decode_video(data_url), (payload, "mp4"))

    def test_decode_video_keeps_container_extension(self):
        data_url = "data:video/webm;base64," + base64.b64encode(b"x").decode()
        self.assertEqual(decode_video(data_url)[1], "webm")

    def test_decode_video_rejects_garbage(self):
        self.assertIsNone(decode_video("not-a-data-url"))
        self.assertIsNone(decode_video("data:audio/wav;base64,AAAA"))


if __name__ == "__main__":
    unittest.main()
