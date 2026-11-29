"""Songbook catalog tooling (docs/SONGS_CATALOG.md). Synthetic placeholder text only: no real lyrics anywhere."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ml_pipeline" / "scripts"))

import songbook_catalog as sc  # noqa: E402

LYRIC = "placeholder lyric line"  # lower case, like real verses; a header is ALL CAPS


def page(no: int, text: str) -> dict:
    return {"source": "test.pdf", "page": no, "raw_text": text, "review_status": "unreviewed"}


PAGES = [
    page(1, f"1.FIRST TEST SONG (F) \n1. {LYRIC} one,  \n{LYRIC} two  \n \n(Cho) {LYRIC} chorus\n \n2. {LYRIC} verse two"),
    page(2, f"2. SECOND TEST SONG ( Key: E)\n{LYRIC} a\n \n(Cho){LYRIC} b\n \n{LYRIC} c"),
    page(3, f"{LYRIC} tail of the second song\n4. FOURTH TEST SONG\n{LYRIC} d"),
    page(4, f"UNNUMBERED TEST SONG (D)\n{LYRIC} e"),
    page(5, "\n".join(f"Title Like Entry {n}" for n in range(12))),
]


def run(*argv: str) -> tuple[int, str]:
    out = StringIO()
    with redirect_stdout(out):
        try:
            code = sc.main(list(argv))
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 1
            out.write(str(exc.code))
    return code, out.getvalue()


class Structure(unittest.TestCase):
    def setUp(self) -> None:
        self.records = sc.structure(PAGES)
        self.songs = {r["id"]: r for r in self.records if r["kind"] == "song"}

    def test_boundaries_numbers_titles_and_keys(self) -> None:
        self.assertEqual(sorted(self.songs), ["galhiam-001", "galhiam-002", "galhiam-004", "galhiam-u004"])
        self.assertEqual(self.songs["galhiam-001"]["title"], "FIRST TEST SONG")
        self.assertEqual(self.songs["galhiam-001"]["key"], "F")
        self.assertEqual(self.songs["galhiam-002"]["key"], "E")
        self.assertIsNone(self.songs["galhiam-004"]["key"])

    def test_a_header_in_the_middle_of_a_page_ends_the_previous_song(self) -> None:
        self.assertEqual((self.songs["galhiam-002"]["page_start"], self.songs["galhiam-002"]["page_end"]), (2, 3))
        self.assertIn("tail of the second song", self.songs["galhiam-002"]["lyrics"])
        self.assertNotIn("FOURTH", self.songs["galhiam-002"]["lyrics"])

    def test_an_unnumbered_title_is_kept_unnumbered_and_flagged_never_guessed(self) -> None:
        song = self.songs["galhiam-u004"]
        self.assertIsNone(song["number"])
        self.assertIn("number_missing", song["flags"])

    def test_sections_are_verses_choruses_and_stanzas(self) -> None:
        kinds = [(s["kind"], s["label"]) for s in self.songs["galhiam-001"]["sections"]]
        self.assertEqual(kinds, [("verse", 1), ("chorus", None), ("verse", 2)])
        self.assertEqual([s["kind"] for s in self.songs["galhiam-002"]["sections"]], ["stanza", "chorus", "stanza"])

    def test_text_is_kept_verbatim_including_trailing_spaces(self) -> None:
        self.assertIn(f"{LYRIC} one,  \n{LYRIC} two  ", self.songs["galhiam-001"]["lyrics"])

    def test_index_pages_are_not_songs(self) -> None:
        index = [r for r in self.records if r["kind"] == "index_page"]
        self.assertEqual([r["page_start"] for r in index], [5])
        self.assertEqual(index[0]["review_status"], "excluded")

    def test_a_song_missing_from_the_books_own_index_is_flagged(self) -> None:
        index = page(6, "\n".join(["First Test Song", "Second Test Song", "Unnumbered Test Song"] + [f"Other Entry {n}" for n in range(10)]))
        songs = {r["id"]: r for r in sc.structure(PAGES + [index]) if r["kind"] == "song"}
        self.assertNotIn("title_not_in_index", songs["galhiam-001"]["flags"])
        self.assertIn("title_not_in_index", songs["galhiam-004"]["flags"])  # FOURTH TEST SONG is not listed

    def test_nothing_is_approved_or_permitted_by_the_parser(self) -> None:
        for song in self.songs.values():
            self.assertEqual(song["review_status"], "unreviewed")
            self.assertIs(song["display_permission_verified"], False)
            self.assertIsNone(song["approved_by"])
            self.assertIsNone(song["author"])

    def test_a_number_that_does_not_increase_is_flagged(self) -> None:
        records = sc.structure([page(1, "5. FIVE\nx"), page(2, "3. THREE\ny")])
        self.assertIn("number_not_increasing", records[1]["flags"])

    def test_report_holds_counts_only(self) -> None:
        report = json.dumps(sc.build_report(self.records))
        self.assertNotIn(LYRIC, report)
        self.assertEqual(sc.build_report(self.records)["numbered_songs"], 3)


class ReviewAndExport(unittest.TestCase):
    def files(self, tmp: str) -> tuple[Path, Path]:
        pages = Path(tmp) / "pages.jsonl"
        pages.write_text("".join(json.dumps(p) + "\n" for p in PAGES), encoding="utf-8")
        return pages, Path(tmp) / "draft.jsonl"

    def decisions(self, draft: Path, sheet: Path, mapping: dict[str, tuple[str, str]], extra: dict | None = None) -> None:
        from openpyxl import load_workbook
        book = load_workbook(sheet)
        ws = book["Songs"]
        head = [c.value for c in ws[1]]
        for row in ws.iter_rows(min_row=2):
            song_id = row[head.index("id")].value
            if song_id in mapping:
                row[head.index("decision")].value, row[head.index("permission verified")].value = mapping[song_id]
            for key, value in (extra or {}).get(song_id, {}).items():
                row[head.index(key)].value = value
        book.save(sheet)

    def run_all(self, mapping, extra=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cwd = os.getcwd()
        os.chdir(ROOT)  # the checkout; the data lives in a temp directory outside it
        self.addCleanup(os.chdir, cwd)
        pages, draft = self.files(tmp.name)
        self.assertEqual(run("structure", str(pages), "--out", str(draft))[0], 0)
        sheet = Path(tmp.name) / "review.xlsx"
        self.assertEqual(run("review-sheet", str(draft), "--out", str(sheet))[0], 0)
        self.decisions(draft, sheet, mapping, extra)
        reviewed = Path(tmp.name) / "reviewed.jsonl"
        code, out = run("apply-review", str(draft), str(sheet), "--owner-code", "E01", "--out", str(reviewed))
        return tmp.name, draft, sheet, reviewed, code, out

    def test_the_review_sheet_holds_no_lyrics(self) -> None:
        tmp, draft, sheet, *_ = self.run_all({})
        from openpyxl import load_workbook
        book = load_workbook(sheet)
        cells = " ".join(str(c.value) for ws in book for row in ws.iter_rows() for c in row if c.value is not None)
        self.assertNotIn(LYRIC, cells)
        self.assertIn("FIRST TEST SONG", cells)

    def test_only_approve_with_permission_yes_approves(self) -> None:
        tmp, draft, sheet, reviewed, code, out = self.run_all({
            "galhiam-001": ("approve", "yes"),       # approved
            "galhiam-002": ("approve", ""),          # approval without permission: held
            "galhiam-004": ("reject", "yes"),        # rejected
        })
        self.assertEqual(code, 0)
        status = {r["id"]: r for r in sc.load_jsonl(reviewed)}
        self.assertEqual(status["galhiam-001"]["review_status"], "approved")
        self.assertIs(status["galhiam-001"]["display_permission_verified"], True)
        self.assertEqual(status["galhiam-001"]["approved_by"], "E01")
        self.assertEqual(status["galhiam-002"]["review_status"], "held")
        self.assertFalse(status["galhiam-002"]["display_permission_verified"])
        self.assertEqual(status["galhiam-004"]["review_status"], "rejected")
        self.assertEqual(status["galhiam-u004"]["review_status"], "unreviewed")
        self.assertEqual(json.loads(draft.read_text().splitlines()[0])["review_status"], "unreviewed")  # draft untouched

    def test_confirmed_number_title_and_author_come_from_the_owner(self) -> None:
        *_, reviewed, code, _ = self.run_all(
            {"galhiam-u004": ("approve", "yes")},
            {"galhiam-u004": {"number (confirmed)": 26, "title (confirmed)": "OWNER TITLE", "author": "Owner Credit"}})
        record = {r["id"]: r for r in sc.load_jsonl(reviewed)}["galhiam-u004"]
        self.assertEqual((record["number"], record["title"], record["author"]), (26, "OWNER TITLE", "Owner Credit"))

    def test_export_contains_only_approved_songs_verbatim(self) -> None:
        tmp, draft, sheet, reviewed, *_ = self.run_all({"galhiam-001": ("approve", "yes"), "galhiam-002": ("hold", "yes")})
        catalog = sc.build_catalog(sc.load_jsonl(reviewed))
        self.assertEqual([s["id"] for s in catalog["songs"]], ["galhiam-001"])
        self.assertEqual(catalog["songs"][0]["source"], "Galhiam Labu")
        self.assertIn(f"{LYRIC} one,  \n", catalog["songs"][0]["lyrics"])  # trailing spaces survive
        self.assertEqual(catalog["songs"][0]["number"], 1)

    def test_export_refuses_an_approved_song_without_verified_permission(self) -> None:
        bad = [{"kind": "song", "id": "x", "title": "T", "lyrics": "L", "source": "S", "review_status": "approved",
                "display_permission_verified": False}]
        with self.assertRaises(ValueError):
            sc.build_catalog(bad)

    def test_export_refuses_duplicate_ids(self) -> None:
        song = {"kind": "song", "id": "x", "title": "T", "lyrics": "L", "source": "S", "review_status": "approved",
                "display_permission_verified": True}
        with self.assertRaises(ValueError):
            sc.build_catalog([song, dict(song)])

    def test_unknown_ids_and_bad_decisions_are_errors(self) -> None:
        rows = [{"id": "nope", "decision": "approve", "permission verified": "yes"}]
        with self.assertRaises(SystemExit):
            sc.apply_review(sc.structure(PAGES), rows, "E01")
        rows = [{"id": "galhiam-001", "decision": "maybe", "permission verified": ""}]
        with self.assertRaises(SystemExit):
            sc.apply_review(sc.structure(PAGES), rows, "E01")

    def test_files_inside_the_checkout_are_refused(self) -> None:
        cwd = os.getcwd()
        os.chdir(ROOT)
        self.addCleanup(os.chdir, cwd)
        code, out = run("structure", str(ROOT / "README.md"), "--out", str(ROOT / "draft.jsonl"))
        self.assertNotEqual(code, 0)
        self.assertIn("inside the git checkout", out)
        self.assertFalse((ROOT / "draft.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
