"""Owner word rules (ml_pipeline/scripts/corpus_rules.py and the build step that applies them).

Zomi-side strings are placeholders (alpha, beta, ...), never real language data.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "ml_pipeline" / "scripts"))

import corpus_rules as cr  # type: ignore  # noqa: E402
from build_language_db import apply_rules  # type: ignore  # noqa: E402


def rule(word: str, replacement: str, **extra) -> dict:
    return {"kind": "rule", "word": word, "replacement": replacement, "approver": "O01",
            "approval": "owner_sole", "approved_on": "2026-11-29", **extra}


class RuleRecordTests(unittest.TestCase):
    def test_a_good_rule_and_what_is_refused(self) -> None:
        self.assertEqual(cr.validate(rule("alpha", "beta")), [])
        cases = [
            ({**rule("alpha", "beta"), "approval": "two_reviewers"}, "owner_sole"),
            (rule("alpha", "Alpha"), "does not change"),
            (rule("alpha", "two words"), "one word"),
            (rule("alpha", "beta", approver="Ann Smith"), "roster code"),
            ({k: v for k, v in rule("alpha", "beta").items() if k != "replacement"}, "missing replacement"),
            ({"kind": "vote"}, "unknown kind"),
        ]
        for record, message in cases:
            self.assertIn(message, "; ".join(cr.validate(record)), message)

    def test_newest_record_wins_and_withdrawing_drops_the_rule(self) -> None:
        records = [rule("alpha", "beta"), rule("gamma", "delta"), rule("alpha", "zeta"),
                   {"kind": "withdrawn", "word": "gamma", "approver": "O01", "approval": "owner_sole", "approved_on": "d"}]
        self.assertEqual(cr.active_rules(records), {"alpha": "zeta"})

    def test_loading_stops_on_a_bad_line(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rules.jsonl"
            self.assertEqual(cr.load(path), [])
            path.write_text(json.dumps(rule("alpha", "beta")) + "\n", encoding="utf-8")
            self.assertEqual(len(cr.load(path)), 1)
            path.write_text("{not json\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "not JSON"):
                cr.load(path)


class TextTests(unittest.TestCase):
    compiled = cr.compile_rules({"alpha": "beta"})

    def test_whole_words_only_and_capital_is_kept(self) -> None:
        self.assertEqual(cr.apply_to_text("Alpha x alpha", self.compiled)[0], "Beta x beta")
        self.assertEqual(cr.apply_to_text("alphabet xalpha", self.compiled)[0], "alphabet xalpha")
        self.assertEqual(cr.apply_to_text("alpha's x", self.compiled)[0], "alpha's x")

    def test_reports_which_rules_changed_the_text(self) -> None:
        self.assertEqual(cr.apply_to_text("alpha", self.compiled)[1], ["beta"])
        self.assertEqual(cr.apply_to_text("gamma", self.compiled), ("gamma", []))


class ApplyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.con = sqlite3.connect(":memory:")
        self.con.execute("CREATE TABLE parallel_sentences (id INTEGER PRIMARY KEY, raw_target_text TEXT, "
                         "normalized_target_text TEXT, quality_flags TEXT, quality_score REAL, verified INTEGER)")
        self.con.execute("CREATE TABLE parallel_fts (normalized_target_text TEXT)")
        rows = [(1, "alpha x", "alpha x", "[]", 0.5, 0),
                (2, "alpha y", "alpha y", '["reviewer_rejected"]', 0.0, 0),
                (3, "alpha z", "ZOMI_HAND_FIXED alpha", '["human_corrected"]', 1.0, 1),
                (4, "gamma", "gamma", "[]", 0.5, 0)]
        self.con.executemany("INSERT INTO parallel_sentences VALUES (?,?,?,?,?,?)", rows)
        self.con.executemany("INSERT INTO parallel_fts(rowid, normalized_target_text) VALUES (?,?)",
                             [(r[0], r[2]) for r in rows])
        self.counts = apply_rules(self.con, {"alpha": "beta"})

    def row(self, row_id: int):
        return self.con.execute("SELECT raw_target_text, normalized_target_text, quality_flags, quality_score, verified "
                                "FROM parallel_sentences WHERE id = ?", (row_id,)).fetchone()

    def test_a_changed_pair_is_flagged_and_stays_unverified(self) -> None:
        raw, text, flags, score, verified = self.row(1)
        self.assertEqual((raw, text, verified, score), ("alpha x", "beta x", 0, 0.5))
        self.assertIn("owner_rule_applied", json.loads(flags))
        self.assertEqual(self.con.execute("SELECT normalized_target_text FROM parallel_fts WHERE rowid = 1").fetchone()[0], "beta x")

    def test_hand_corrected_and_rejected_pairs_are_left_alone(self) -> None:
        self.assertEqual(self.row(3)[1], "ZOMI_HAND_FIXED alpha")
        self.assertEqual(self.row(2)[1], "alpha y")
        self.assertEqual(self.row(4)[1], "gamma")
        self.assertEqual(self.counts, {"pairs_changed": 1, "skipped_rejected": 1})


if __name__ == "__main__":
    unittest.main()
