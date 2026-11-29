"""Marker lexicon and pair scoring for other-Chin-language words (ml_pipeline/scripts/zomi_contamination.py).

Every word here is a placeholder (alpha, beta, ...), not language data.
"""
from __future__ import annotations

import sqlite3
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "ml_pipeline" / "scripts"))

import zomi_contamination as zc  # type: ignore  # noqa: E402


class TokenTests(unittest.TestCase):
    def test_lowercases_and_unifies_apostrophes(self):
        self.assertEqual(zc.tokens("Alpha, BETA’s gamma' x"), ["alpha", "beta's", "gamma", "x"])

    def test_empty(self):
        self.assertEqual(zc.tokens(""), [])
        self.assertEqual(zc.tokens(None), [])


class LexiconTests(unittest.TestCase):
    def counts(self):
        tedim = Counter({"alpha": 500, "beta": 300, "shared": 40, "rare": 1})
        foreign = {
            "falam": Counter({"zeta": 12, "shared": 30, "alpha": 20, "rare": 50}),
            "hakha": Counter({"eta": 9, "shared": 25, "tiny": 3}),
        }
        return tedim, foreign

    def test_strong_marker_is_frequent_in_foreign_and_absent_in_tedim(self):
        tedim, foreign = self.counts()
        markers = zc.build_lexicon(tedim, foreign)
        self.assertEqual(markers["zeta"]["class"], "strong")
        self.assertEqual(markers["eta"]["class"], "strong")

    def test_words_tedim_uses_are_not_markers(self):
        tedim, foreign = self.counts()
        markers = zc.build_lexicon(tedim, foreign)
        self.assertNotIn("alpha", markers)
        self.assertNotIn("shared", markers)

    def test_too_rare_in_foreign_is_not_a_marker(self):
        tedim, foreign = self.counts()
        self.assertNotIn("tiny", zc.build_lexicon(tedim, foreign))

    def test_weak_marker_needs_a_large_rate_ratio(self):
        tedim = Counter({"alpha": 100_000, "rare": 1})
        foreign = {"falam": Counter({"rare": 40, "alpha": 100_000})}
        self.assertEqual(zc.build_lexicon(tedim, foreign)["rare"]["class"], "weak")
        tedim_even = Counter({"alpha": 100_000, "even": 3})
        foreign_even = {"falam": Counter({"even": 30, "alpha": 100_000})}
        self.assertNotIn("even", zc.build_lexicon(tedim_even, foreign_even))


class ScoreTests(unittest.TestCase):
    def setUp(self):
        self.tedim = Counter({"alpha": 50, "beta": 50, "gamma": 50})
        self.markers = {"zeta": {"class": "strong", "tedim": 0, "falam": 12, "hakha": 0},
                        "weakling": {"class": "weak", "tedim": 1, "falam": 30, "hakha": 0}}

    def test_strong_marker_is_contaminated(self):
        result = zc.score_text("alpha zeta beta", self.markers, self.tedim)
        self.assertEqual(result["label"], "contaminated")
        self.assertEqual(result["strong"], ["zeta"])

    def test_weak_marker_is_suspect(self):
        self.assertEqual(zc.score_text("alpha weakling", self.markers, self.tedim)["label"], "suspect")

    def test_many_unknown_words_is_suspect(self):
        result = zc.score_text("alpha unk1 unk2 unk3", self.markers, self.tedim)
        self.assertEqual(result["label"], "suspect")
        self.assertEqual(result["oov_rate"], 0.75)

    def test_short_sentences_are_not_judged_by_unknown_words(self):
        self.assertEqual(zc.score_text("unk1 unk2", self.markers, self.tedim)["label"], "no_marker")

    def test_known_words_only_has_no_marker(self):
        self.assertEqual(zc.score_text("alpha beta gamma alpha", self.markers, self.tedim)["label"], "no_marker")

    def test_a_word_copied_from_the_english_source_is_not_a_hit(self):
        # A name such as "Zeta" carried across from the English side is not a borrowed Chin word.
        result = zc.score_text("alpha zeta beta", self.markers, self.tedim, source="Zeta went home")
        self.assertEqual(result["label"], "no_marker")
        self.assertEqual(result["strong"], [])

    def test_a_possessive_in_the_english_source_still_matches_the_name(self):
        result = zc.score_text("alpha zeta beta", self.markers, self.tedim, source="Zeta's house")
        self.assertEqual(result["label"], "no_marker")

    def test_copied_words_do_not_count_as_unknown(self):
        result = zc.score_text("alpha unk1 unk2 unk3", self.markers, self.tedim, source="unk1 unk2 unk3")
        self.assertEqual(result["label"], "no_marker")


class DecisionTests(unittest.TestCase):
    markers = {"alpha": {"class": "weak", "tedim": 0}, "beta": {"class": "strong", "tedim": 0}, "gamma": {"class": "weak", "tedim": 0}}

    def test_reject_drops_confirm_makes_strong_unsure_keeps(self):
        out = zc.apply_decisions(self.markers, {"alpha": "confirm", "beta": "reject", "gamma": "unsure"})
        self.assertEqual(sorted(out), ["alpha", "gamma"])
        self.assertEqual(out["alpha"]["class"], "strong")
        self.assertEqual(out["gamma"]["class"], "weak")
        self.assertEqual(self.markers["beta"]["class"], "strong")  # input untouched

    def test_load_decisions_ignores_blank_and_unknown_values(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "markers.csv"
            path.write_text("token,class,owner_decision,notes\nalpha,strong,Confirm,\nbeta,strong,,\ngamma,weak,maybe,\ndelta,weak,reject,x\n", encoding="utf-8")
            self.assertEqual(zc.load_decisions(path), {"alpha": "confirm", "delta": "reject"})
        self.assertEqual(zc.load_decisions(None), {})


class BibleReadTests(unittest.TestCase):
    def test_reads_only_the_requested_version_read_only(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "bible.sqlite"
            with sqlite3.connect(db) as con:
                con.execute("CREATE TABLE verses (version_id TEXT, text TEXT)")
                con.executemany("INSERT INTO verses VALUES (?, ?)", [("tdb", "alpha beta"), ("fcl", "zeta"), ("tdb", "gamma")])
            self.assertEqual(list(zc.bible_texts(db, "tdb")), ["alpha beta", "gamma"])
            self.assertEqual(zc.count(zc.bible_texts(db, "fcl")), Counter({"zeta": 1}))


if __name__ == "__main__":
    unittest.main()
