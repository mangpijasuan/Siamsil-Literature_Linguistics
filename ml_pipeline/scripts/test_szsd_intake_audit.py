import tempfile
import unittest
from pathlib import Path
from szsd_intake_audit import audit

class IntakeTests(unittest.TestCase):
    def run_audit(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "synthetic.csv"
            path.write_text(text, encoding="utf-8")
            result = audit(path, "word", "meaning", "id")
            self.assertEqual(path.read_text(), text)
            return result

    def test_duplicates_and_senses(self):
        result = self.run_audit("word,meaning,id\nAlpha,One,1\nalpha,one,2\nAlpha,Two,3\n")
        self.assertEqual(result["unique_normalized_headwords"], 1)
        self.assertEqual(result["unique_headword_meaning_pairs"], 2)
        self.assertEqual(result["duplicate_headword_meaning"], 1)
        self.assertEqual(result["linguistic_approval"], "not_assessed")

    def test_invalid_rows(self):
        result = self.run_audit("word,meaning,id\nAlpha,,1\nBeta,Two,2\nGamma,Three,2\nDelta,Four,\nExtra,Five,3,extra\n")
        for key in ("missing_required", "duplicate_id", "missing_id", "malformed_rows"):
            self.assertEqual(result[key], 1)

    def test_bad_mapping(self):
        with self.assertRaises(ValueError):
            self.run_audit("wrong,meaning,id\nAlpha,One,1\n")

if __name__ == "__main__":
    unittest.main()
