import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from text_watermark import audit_file, detect, generate, replace_tokens


class TextWatermarkTests(unittest.TestCase):
    def setUp(self):
        self.options = {
            "token_count": 500,
            "vocabulary_size": 256,
            "key": b"test-only-key",
            "context_width": 1,
            "gamma": 0.5,
            "delta": 0.8,
            "seed": 1729,
        }

    def score(self, tokens):
        return detect(
            tokens,
            key=self.options["key"],
            context_width=self.options["context_width"],
            gamma=self.options["gamma"],
        )

    def test_watermark_is_detectable_but_plain_sample_is_not(self):
        plain = generate(watermarked=False, **self.options)
        marked = generate(watermarked=True, **self.options)
        self.assertLess(self.score(plain).z_score, 3.0)
        self.assertGreater(self.score(marked).z_score, 6.0)

    def test_copy_preserves_signal_and_editing_degrades_it(self):
        marked = generate(watermarked=True, **self.options)
        copied = list(marked)
        lightly_edited = replace_tokens(
            marked,
            rate=0.05,
            vocabulary_size=self.options["vocabulary_size"],
            seed=1,
        )
        heavily_edited = replace_tokens(
            marked,
            rate=0.5,
            vocabulary_size=self.options["vocabulary_size"],
            seed=2,
        )
        self.assertEqual(self.score(marked), self.score(copied))
        self.assertGreater(self.score(lightly_edited).z_score, 4.0)
        self.assertLess(
            self.score(heavily_edited).z_score,
            self.score(lightly_edited).z_score,
        )

    def test_audit_accepts_plain_normalized_text(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "plain.txt"
            path.write_text("Plain UTF-8 text with an em dash: —\n", encoding="utf-8")
            audit = audit_file(path)
        self.assertTrue(audit["utf8"])
        self.assertTrue(audit["nfc"])
        self.assertEqual(audit["suspicious"], [])

    def test_audit_flags_variation_selector_payloads(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "variation-selector.txt"
            path.write_text("visible\ufe0fpayload", encoding="utf-8")
            audit = audit_file(path)
        self.assertEqual(audit["suspicious"][0]["codepoint"], "U+FE0F")


if __name__ == "__main__":
    unittest.main()
