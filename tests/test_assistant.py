import unittest

from music_streamer.assistant import INTENTS, SUPPORTED, answer, detect_language


class LanguageDetectionTest(unittest.TestCase):
    def test_english(self):
        self.assertEqual(detect_language("Hello there"), "en")

    def test_marathi(self):
        self.assertEqual(detect_language("मला मदत हवी आहे"), "mr")

    def test_hindi(self):
        self.assertEqual(detect_language("मुझे मदद चाहिए"), "hi")

    def test_other_script(self):
        self.assertEqual(detect_language("\u4f60\u597d"), "Chinese")
        self.assertEqual(detect_language("\u043f\u0440\u0438\u0432\u0435\u0442"), "Cyrillic")

    def test_empty_defaults_to_english(self):
        self.assertEqual(detect_language(""), "en")


class AnswerTest(unittest.TestCase):
    def test_marathi_question_gets_marathi_reply(self):
        result = answer("प्रकल्प कसा चालवायचा?")
        self.assertEqual(result["language"], "mr")
        self.assertEqual(result["intent"], "howto")
        self.assertRegex(result["reply"], r"[\u0900-\u097F]")

    def test_hindi_question_gets_hindi_reply(self):
        result = answer("डेटाबेस क्या करता है?")
        self.assertEqual(result["language"], "hi")
        self.assertEqual(result["intent"], "history")
        self.assertRegex(result["reply"], r"[\u0900-\u097F]")

    def test_english_intents(self):
        self.assertEqual(answer("What does the total score mean?")["intent"], "scores")
        self.assertEqual(answer("How do I export MIDI?")["intent"], "exports")
        self.assertEqual(answer("hello")["intent"], "greeting")
        self.assertEqual(answer("धन्यवाद")["intent"], "thanks")

    def test_fallback_for_unknown_text(self):
        result = answer("blorp zzz")
        self.assertEqual(result["intent"], "fallback")
        self.assertTrue(result["reply"])

    def test_unsupported_script_answers_in_english(self):
        result = answer("プロジェクトの使い方")
        self.assertEqual(result["language"], "en")
        self.assertIn("Japanese", result["reply"])

    def test_every_intent_has_replies_for_supported_languages(self):
        for intent in INTENTS:
            for language in SUPPORTED:
                self.assertIn(language, intent["replies"], intent["name"])
                self.assertTrue(intent["replies"][language].strip(), intent["name"])

    def test_reply_metadata_shape(self):
        result = answer("how to run")
        for key in ("reply", "language", "language_name", "detected", "intent"):
            self.assertIn(key, result)


if __name__ == "__main__":
    unittest.main()
