"""SZSD intake audit pilot (docs/SZSD_INTAKE_AUDIT.md). Synthetic fixtures only: no Zomi text, no real data."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import socket
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "ml_pipeline" / "scripts" / "szsd_intake_audit.py"
sys.path.insert(0, str(ROOT / "ml_pipeline" / "scripts"))

import szsd_intake_audit as audit_module  # noqa: E402

MARK = "SYNTHETIC_MARKER_MUST_NOT_APPEAR"
EXPECTED_KEYS = {"schema_version", "input_sha256", "rows", "malformed_rows", "missing_required", "invalid_characters",
                 "duplicate_headword_meaning", "missing_id", "duplicate_id", "unique_normalized_headwords",
                 "unique_headword_meaning_pairs", "id_checked", "linguistic_approval", "rights"}


class Base(unittest.TestCase):
    def setUp(self) -> None:
        patcher = patch.object(socket.socket, "connect", side_effect=AssertionError("network used"))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def write(self, content: str | bytes, name: str = "synthetic.csv") -> Path:
        path = self.dir / name
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        return path

    def run_audit(self, text: str, **kw):
        path = self.write(text)
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        result = audit_module.audit(path, kw.get("headword", "word"), kw.get("meaning", "meaning"), kw.get("entry_id", "id"))
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), before)  # the input is never modified
        self.assertEqual(result["input_sha256"], before)
        return result

    def cli(self, path: Path, *args: str) -> tuple[int, str, str]:
        done = subprocess.run([sys.executable, "-I", str(SCRIPT), str(path), *args], capture_output=True, text=True)
        return done.returncode, done.stdout, done.stderr


class Duplicates(Base):
    def test_distinct_senses_of_one_headword_are_kept(self) -> None:
        result = self.run_audit("word,meaning,id\nAlpha,One,1\nAlpha,Two,2\nAlpha,Three,3\n")
        self.assertEqual(result["unique_normalized_headwords"], 1)
        self.assertEqual(result["unique_headword_meaning_pairs"], 3)
        self.assertEqual(result["duplicate_headword_meaning"], 0)

    def test_the_same_headword_and_meaning_is_a_candidate_not_a_defect(self) -> None:
        result = self.run_audit("word,meaning,id\nAlpha,One,1\nalpha,  ONE ,2\n")
        self.assertEqual(result["duplicate_headword_meaning"], 1)
        self.assertEqual(result["unique_headword_meaning_pairs"], 1)

    def test_unicode_normalisation_forms_count_as_the_same_text(self) -> None:
        composed, decomposed = "café", unicodedata.normalize("NFD", "café")
        self.assertNotEqual(composed, decomposed)
        result = self.run_audit(f"word,meaning,id\n{composed},One,1\n{decomposed},One,2\n")
        self.assertEqual(result["duplicate_headword_meaning"], 1)

    def test_duplicate_and_missing_identifiers(self) -> None:
        result = self.run_audit("word,meaning,id\nA,One,1\nB,Two,1\nC,Three,\nD,Four, \n")
        self.assertEqual((result["duplicate_id"], result["missing_id"]), (1, 2))

    def test_a_duplicate_id_cannot_hide_behind_a_row_with_a_missing_value(self) -> None:
        result = self.run_audit("word,meaning,id\nA,One,7\nB,,7\n")
        self.assertEqual(result["duplicate_id"], 1)
        self.assertEqual(result["missing_required"], 1)


class Malformed(Base):
    def test_short_and_long_rows_are_malformed(self) -> None:
        result = self.run_audit("word,meaning,id\nA,One,1\nB,Two\nC,Three,3,extra\n")
        self.assertEqual((result["rows"], result["malformed_rows"]), (3, 2))

    def test_missing_and_blank_values(self) -> None:
        result = self.run_audit("word,meaning,id\nA,,1\n ,Two,2\nB, ,3\n")
        self.assertEqual(result["missing_required"], 3)

    def test_replacement_and_control_characters_are_invalid(self) -> None:
        text = "word,meaning,id\nA,bad�text,1\nB,bell\x07char,2\nC,nul\x00char,3\nD,fine,4\n"
        result = self.run_audit(text)
        self.assertEqual(result["invalid_characters"], 3)

    def test_tabs_and_line_breaks_inside_a_quoted_cell_are_allowed(self) -> None:
        buffer = io.StringIO()
        csv.writer(buffer).writerows([["word", "meaning", "id"], ["A", "line one\nline two\tindented", "1"]])
        result = self.run_audit(buffer.getvalue())
        self.assertEqual((result["rows"], result["invalid_characters"]), (1, 0))

    def test_a_byte_order_mark_is_ignored(self) -> None:
        path = self.write(b"\xef\xbb\xbfword,meaning,id\nA,One,1\n")
        self.assertEqual(audit_module.audit(path, "word", "meaning", "id")["rows"], 1)

    def test_bad_mappings_are_errors(self) -> None:
        for text, kw in (("wrong,meaning,id\nA,One,1\n", {}), ("word,word,id\nA,B,1\n", {"meaning": "word"}),
                         ("word,meaning,word\nA,B,C\n", {}), ("word,meaning,id\nA,One,1\n", {"entry_id": "absent"})):
            with self.assertRaises(ValueError, msg=text):
                self.run_audit(text, **kw)

    def test_duplicate_header_names_are_an_error(self) -> None:
        with self.assertRaises(ValueError):
            self.run_audit("word,meaning,id,word\nA,One,1,B\n")

    def test_the_id_column_is_optional(self) -> None:
        path = self.write("word,meaning\nA,One\n")
        result = audit_module.audit(path, "word", "meaning")
        self.assertFalse(result["id_checked"])


class CommandLine(Base):
    def test_clean_file_exits_zero_and_flagged_file_exits_one(self) -> None:
        clean = self.write("word,meaning,id\nA,One,1\n")
        code, out, _ = self.cli(clean, "--headword", "word", "--meaning", "meaning", "--entry-id", "id")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["linguistic_approval"], "not_assessed")
        flagged = self.write("word,meaning,id\nA,,1\n", "flagged.csv")
        self.assertEqual(self.cli(flagged, "--headword", "word", "--meaning", "meaning", "--entry-id", "id")[0], 1)

    def test_header_only_and_empty_files(self) -> None:
        header_only = self.write("word,meaning,id\n", "h.csv")
        self.assertEqual(self.cli(header_only, "--headword", "word", "--meaning", "meaning")[0], 1)  # no rows
        empty = self.write("", "e.csv")
        self.assertEqual(self.cli(empty, "--headword", "word", "--meaning", "meaning")[0], 2)  # no header

    def test_invalid_utf8_is_a_clean_input_failure_that_echoes_nothing(self) -> None:
        bad = self.write(b"word,meaning,id\n" + MARK.encode() + b",\xff\xfe\xfa,1\n", "bad.csv")
        code, out, err = self.cli(bad, "--headword", "word", "--meaning", "meaning")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertNotIn(MARK, out + err)
        self.assertNotIn("Traceback", err)

    def test_broken_quoting_is_a_clean_input_failure(self) -> None:
        bad = self.write('word,meaning,id\nA,"unterminated,1\n', "q.csv")
        code, out, err = self.cli(bad, "--headword", "word", "--meaning", "meaning")
        self.assertIn(code, {1, 2})
        self.assertNotIn("Traceback", err)

    def test_a_missing_file_is_a_clean_input_failure(self) -> None:
        code, out, err = self.cli(self.dir / "absent.csv", "--headword", "word", "--meaning", "meaning")
        self.assertEqual((code, out), (2, ""))
        self.assertNotIn(str(self.dir), err)  # no path in the message

    def test_output_has_aggregates_and_a_hash_only(self) -> None:
        path = self.write(f"word,meaning,id\n{MARK}_w,{MARK}_m,{MARK}_id\n{MARK}_w,{MARK}_m,{MARK}_id\n", "private-name.csv")
        code, out, err = self.cli(path, "--headword", "word", "--meaning", "meaning", "--entry-id", "id")
        self.assertEqual(code, 1)  # the duplicate id is a structural issue
        self.assertNotIn(MARK, out + err)
        self.assertNotIn("private-name", out + err)
        self.assertNotIn(str(self.dir), out + err)
        self.assertEqual(set(json.loads(out)), EXPECTED_KEYS)

    def test_a_large_cell_is_a_clean_failure_not_a_crash(self) -> None:
        path = self.write("word,meaning,id\nA," + "x" * 200_000 + ",1\n", "big.csv")
        code, _, err = self.cli(path, "--headword", "word", "--meaning", "meaning")
        self.assertIn(code, {1, 2})
        self.assertNotIn("Traceback", err)


if __name__ == "__main__":
    unittest.main()
