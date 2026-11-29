"""Data-readiness report (docs/intelligence/02-data-readiness.md): read-only, deterministic, aggregate-only.

Synthetic fixtures only; the sentence and verse strings are markers that must never appear in the output."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "ml_pipeline" / "scripts" / "data_readiness_report.py"
MARK = "TEXT_THAT_MUST_NEVER_BE_PRINTED"


def build(data: Path) -> None:
    (data / "processed/language").mkdir(parents=True)
    (data / "processed/bible").mkdir(parents=True)
    db = sqlite3.connect(data / "processed/language/siamsil_language.sqlite")
    db.execute("create table parallel_sentences (normalized_source_text, normalized_target_text, model, "
               "quality_flags, verified, dataset_split)")
    db.executemany("insert into parallel_sentences values (?,?,?,?,?,?)", [
        (f"{MARK} en 1", f"{MARK} zo 1", "gemini-x", "[]", 0, "train"),
        (f"{MARK} en 2", f"{MARK} zo 1", None, '["short"]', 1, "validation"),
    ])
    db.execute("create table dictionary_entries (normalized_word, source, verification_status, usage_tier)")
    db.execute(f"insert into dictionary_entries values ('{MARK}', 'tm50k', 'unreviewed', null)")
    db.commit()
    db.close()
    bd = sqlite3.connect(data / "processed/bible/bible_versions.sqlite")
    bd.execute("create table versions (id integer primary key, abbreviation, language_iso, rights_source)")
    bd.execute("create table verses (version_id, text)")
    bd.execute("insert into versions values (1, 'XYZ', 'ctd', 'bible_x')")
    bd.execute(f"insert into verses values (1, '{MARK}')")
    bd.commit()
    bd.close()
    (data / "rights.json").write_text(json.dumps({"sources": {
        "parallel_corpus": {"train": "blocked", "display": "blocked", "commercial": "blocked"},
        "bible_x": {"train": "cleared", "display": "cleared", "commercial": "not_permitted"},
    }}))


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


class DataReadinessReport(unittest.TestCase):
    def run_report(self, data: Path) -> str:
        done = subprocess.run([sys.executable, "-I", str(SCRIPT), "--data-dir", str(data)],
                              capture_output=True, text=True, check=True)
        return done.stdout

    def test_aggregate_only_deterministic_and_read_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            build(data)
            files = [data / "processed/language/siamsil_language.sqlite",
                     data / "processed/bible/bible_versions.sqlite", data / "rights.json"]
            before = [sha(f) for f in files]
            first, second = self.run_report(data), self.run_report(data)
            self.assertEqual(first, second)  # deterministic
            self.assertNotIn(MARK, first)  # no record text
            self.assertEqual(before, [sha(f) for f in files])  # inputs untouched
            report = json.loads(first)
            self.assertEqual(report["parallel_corpus"]["records"], 2)
            self.assertEqual(report["parallel_corpus"]["human_verified"], 1)
            self.assertEqual(report["parallel_corpus"]["provider_generated_zomi_side"], 1)
            self.assertEqual(report["parallel_corpus"]["rights"]["combined"]["train"], "blocked")
            self.assertEqual(report["bible"]["verses_total"], 1)

    def test_connection_is_read_only(self) -> None:
        sys.path.insert(0, str(ROOT / "ml_pipeline" / "scripts"))
        import data_readiness_report as rep
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            build(data)
            conn = rep.connect(data / "processed/language/siamsil_language.sqlite")
            with self.assertRaises(sqlite3.OperationalError):
                conn.execute("insert into dictionary_entries values ('x','y','z',null)")
            conn.close()

    def test_missing_database_exits(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "rights.json").write_text('{"sources": {}}')
            done = subprocess.run([sys.executable, "-I", str(SCRIPT), "--data-dir", tmp], capture_output=True, text=True)
            self.assertNotEqual(done.returncode, 0)


if __name__ == "__main__":
    unittest.main()
