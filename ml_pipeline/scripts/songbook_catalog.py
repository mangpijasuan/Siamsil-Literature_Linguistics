#!/usr/bin/env python3
"""Structure, review and export a private songbook catalog (Siamsil Songs; docs/SONGS_CATALOG.md).

The songbook text is third-party material shown under written permission. Lyrics never belong in this repository
or in any log: every file this tool reads or writes that holds lyrics must live OUTSIDE the git checkout, and
`report` and the review sheet print and hold no lyrics.

Pipeline (page JSONL comes from siamsil-data/scripts/extract_galhiam_songs.py):

  structure PAGES.jsonl --out DRAFT.jsonl      split pages into songs; every record is `unreviewed`
  report DRAFT.jsonl                           aggregate counts and parser flags only
  review-sheet DRAFT.jsonl --out REVIEW.xlsx   an index for the owner: page, number, title, flags, NO lyrics
  apply-review DRAFT.jsonl REVIEW.xlsx --owner-code E01 --out REVIEWED.jsonl
  export REVIEWED.jsonl --out catalog.json     only approved songs with verified display permission

Nothing is approved by default. A song becomes `approved` only when the owner's decision cell says `approve` AND
the `permission verified` cell says `yes`; the tool never decides either. Text is kept verbatim: line breaks,
spacing, spelling and punctuation are not corrected, so a page-faithful copy is what the owner reviews.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

HEADER_NUMBERED = re.compile(r"^\s*(\d{1,3})\s*[.\-]\s*(\S.*?)\s*$")
KEY_SUFFIX = re.compile(r"\(\s*(?:Key\s*:?\s*)?([A-G][b#]?m?)\s*\)\s*$", re.IGNORECASE)
VERSE_MARK = re.compile(r"^\s*(\d{1,2})\s*[.)]\s*\S")
CHORUS_MARK = re.compile(r"^\s*\(\s*(?:Cho|Chorus|Cho\.)\s*\)", re.IGNORECASE)
BRIDGE_MARK = re.compile(r"^\s*\(\s*(?:Bridge|Br)\s*\)", re.IGNORECASE)
CREDIT_WORDS = re.compile(r"\b(author|composer|words by|music by|tune|arranged|arranger|translat\w*|lyrics by|copyright)\b|©", re.IGNORECASE)
REVIEW_COLUMNS = ["id", "page_start", "page_end", "number", "title", "key", "verses", "choruses", "flags",
                  "decision", "number (confirmed)", "title (confirmed)", "author", "permission verified", "notes"]
DECISIONS = {"approve", "reject", "hold"}


def upper_ratio(text: str) -> float:
    letters = [c for c in text if c.isalpha()]
    return sum(c.isupper() for c in letters) / len(letters) if letters else 0.0


def letters(text: str) -> int:
    return sum(c.isalpha() for c in text)


def split_title(printed: str) -> tuple[str, str | None]:
    """Title as printed without a trailing key marker such as (F), (Key: E) or ( E )."""
    match = KEY_SUFFIX.search(printed)
    if not match:
        return printed.strip(), None
    return printed[: match.start()].strip(), match.group(1)


def header_of(line: str, first_on_page: bool, last_number: int | None) -> dict | None:
    """A song header is a numbered ALL-CAPS title, or an ALL-CAPS title alone as a page's first line."""
    numbered = HEADER_NUMBERED.match(line)
    if numbered:
        body = numbered.group(2)
        title_part = KEY_SUFFIX.sub("", body)
        if upper_ratio(title_part) >= 0.8 and letters(title_part) >= 3:
            number = int(numbered.group(1))
            return {"number": number, "printed": body, "monotonic": last_number is None or number > last_number}
    stripped = line.strip()
    if first_on_page and stripped and not VERSE_MARK.match(line) and not stripped.startswith("("):
        title_part = KEY_SUFFIX.sub("", stripped)
        if upper_ratio(title_part) >= 0.9 and letters(title_part) >= 3 and len(stripped) <= 90:
            return {"number": None, "printed": stripped, "monotonic": True}
    return None


def looks_like_index(lines: list[str]) -> bool:
    """A page of short title-like lines with no verse or chorus markers (a table of contents)."""
    body = [line for line in lines if line.strip()]
    if len(body) < 8:
        return False
    if any(VERSE_MARK.match(line) or CHORUS_MARK.match(line) for line in body):
        return False
    short = sum(1 for line in body if len(line.strip()) <= 45)
    return short / len(body) >= 0.85


def split_sections(lines: list[str]) -> list[dict]:
    """Blank-line separated stanzas, labelled by their own printed marker. Text stays verbatim."""
    sections: list[dict] = []
    block: list[str] = []

    def flush() -> None:
        if not any(line.strip() for line in block):
            block.clear()
            return
        first = next(line for line in block if line.strip())
        if CHORUS_MARK.match(first):
            kind, label = "chorus", None
        elif BRIDGE_MARK.match(first):
            kind, label = "bridge", None
        else:
            verse = VERSE_MARK.match(first)
            kind, label = ("verse", int(verse.group(1))) if verse else ("stanza", None)
        sections.append({"kind": kind, "label": label, "text": "\n".join(block)})
        block.clear()

    for line in lines:
        if line.strip():
            block.append(line)
        else:
            flush()
    flush()
    return sections


def structure(pages: list[dict]) -> list[dict]:
    songs: list[dict] = []
    current: dict | None = None
    last_number: int | None = None
    for page in sorted(pages, key=lambda p: p["page"]):
        lines = (page.get("raw_text") or "").split("\n")
        no = page["page"]
        if not any(line.strip() for line in lines):
            if current:
                current["flags"].append(f"blank_page:{no}")
            continue
        header_seen_first = header_of(lines[0], True, last_number) is not None
        if not header_seen_first and looks_like_index(lines):
            songs.append({"kind": "index_page", "page_start": no, "page_end": no, "lines": lines, "flags": ["not_a_song"]})
            current = None
            continue
        for i, line in enumerate(lines):
            header = header_of(line, i == 0, last_number)
            if header:
                title, key = split_title(header["printed"])
                current = {"kind": "song", "number": header["number"], "title": title, "title_printed": header["printed"],
                           "key": key, "page_start": no, "page_end": no, "lines": [], "flags": []}
                if header["number"] is None:
                    current["flags"].append("number_missing")
                if not header["monotonic"]:
                    current["flags"].append("number_not_increasing")
                if header["number"] is not None:
                    last_number = header["number"]
                songs.append(current)
                continue
            if current is None:
                current = {"kind": "song", "number": None, "title": None, "title_printed": None, "key": None,
                           "page_start": no, "page_end": no, "lines": [], "flags": ["no_header"]}
                songs.append(current)
            current["lines"].append(line)
            current["page_end"] = no
        # a header found away from the top of the page means the page also carries the previous song's tail
    finished = [finish(s) for s in songs]
    cross_check_index(finished)
    return finished


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def cross_check_index(records: list[dict]) -> None:
    """Flag songs whose title is absent from the book's own index pages. Silent when there is no index."""
    entries = {_squash(line) for r in records if r.get("kind") == "index_page" for line in r.pop("index_lines", [])}
    if not entries:
        return
    for record in records:
        if record.get("kind") == "song" and record["title"] and _squash(record["title"]) not in entries:
            record["flags"].append("title_not_in_index")


def finish(song: dict) -> dict:
    lines = song.pop("lines")
    if song["kind"] == "index_page":
        song.update({"id": f"galhiam-index-p{song['page_start']:03d}", "review_status": "excluded",
                     "entries": sum(1 for l in lines if l.strip()), "index_lines": [l.strip() for l in lines if l.strip()]})
        return song
    sections = split_sections(lines)
    flags = song["flags"]
    if not sections:
        flags.append("empty_body")
    labels = [s["label"] for s in sections if s["kind"] == "verse"]
    if labels and labels != sorted(labels):
        flags.append("verse_order")
    if labels and labels[0] != 1 and len(labels) > 0:
        flags.append("first_verse_not_1")
    if any(CREDIT_WORDS.search(l) for l in lines):
        flags.append("possible_credit_line")
    number = song["number"]
    song_id = f"galhiam-{number:03d}" if number is not None else f"galhiam-u{song['page_start']:03d}"
    song.update({
        "id": song_id, "source": "Galhiam Labu", "author": None, "credits": [],
        "sections": sections, "lyrics": "\n".join(lines).strip("\n"),
        "review_status": "unreviewed", "display_permission_verified": False,
        "approved_by": None, "approved_on": None,
        "notes": "Draft only. Verify text, boundaries, credits and permission before approving.",
    })
    return song


def load_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_jsonl(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")


def inside_checkout(path: Path) -> bool:
    here = Path.cwd().resolve()
    try:
        path.resolve().relative_to(here)
    except ValueError:
        return False
    return True


def refuse_inside_checkout(*paths: Path) -> None:
    for path in paths:
        if inside_checkout(path):
            raise SystemExit(f"error: {path} is inside the git checkout; lyrics files must stay outside it")


def build_report(records: list[dict]) -> dict:
    songs = [r for r in records if r.get("kind") == "song"]
    numbers = [r["number"] for r in songs if r["number"] is not None]
    flags = Counter(flag.split(":")[0] for r in records for flag in r["flags"])
    status = Counter(r["review_status"] for r in records)
    ranges = {"first": min(numbers), "last": max(numbers)} if numbers else {}
    missing = [n for n in range(1, (max(numbers) if numbers else 0) + 1) if n not in set(numbers)]
    return {
        "records": len(records), "songs": len(songs),
        "numbered_songs": len(numbers), "unnumbered_songs": len(songs) - len(numbers),
        "index_pages": sum(1 for r in records if r.get("kind") == "index_page"),
        "number_range": ranges, "numbers_absent_in_range": len(missing),
        "sections": dict(Counter(s["kind"] for r in songs for s in r["sections"])),
        "songs_with_key": sum(1 for r in songs if r["key"]), "songs_with_credit_line": sum(1 for r in songs if "possible_credit_line" in r["flags"]),
        "songs_with_author": sum(1 for r in songs if r["author"]),
        "flags": dict(flags), "review_status": dict(status),
        "pages_covered": sum(r["page_end"] - r["page_start"] + 1 for r in records),
    }


def cmd_structure(args: argparse.Namespace) -> int:
    refuse_inside_checkout(args.pages, args.out)
    records = structure(load_jsonl(args.pages))
    write_jsonl(args.out, records)
    print(json.dumps(build_report(records), indent=2, sort_keys=True))
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    print(json.dumps(build_report(load_jsonl(args.draft)), indent=2, sort_keys=True))
    return 0


def cmd_review_sheet(args: argparse.Namespace) -> int:
    refuse_inside_checkout(args.draft, args.out)
    from openpyxl import Workbook
    from openpyxl.worksheet.datavalidation import DataValidation

    records = [r for r in load_jsonl(args.draft) if r.get("kind") == "song"]
    book = Workbook()
    sheet = book.active
    sheet.title = "Songs"
    sheet.append(REVIEW_COLUMNS)
    for r in records:
        verses = sum(1 for s in r["sections"] if s["kind"] == "verse")
        choruses = sum(1 for s in r["sections"] if s["kind"] == "chorus")
        sheet.append([r["id"], r["page_start"], r["page_end"], r["number"], r["title"], r["key"], verses, choruses,
                      ", ".join(r["flags"]), "", "", "", r["author"] or "", "", ""])
    decisions = DataValidation(type="list", formula1='"approve,reject,hold"', allow_blank=True)
    permission = DataValidation(type="list", formula1='"yes,no"', allow_blank=True)
    sheet.add_data_validation(decisions)
    sheet.add_data_validation(permission)
    last = len(records) + 1
    decisions.add(f"J2:J{last}")
    permission.add(f"N2:N{last}")
    guide = book.create_sheet("Instructions")
    for line in (
        "This sheet holds NO lyrics. Compare each row with the PDF page range shown.",
        "decision: approve / reject / hold. Blank means undecided and is treated as hold.",
        "permission verified: yes only if you have confirmed the display permission covers this song.",
        "A song is approved only when decision = approve AND permission verified = yes.",
        "number (confirmed), title (confirmed) and author override what was extracted; leave blank to keep it.",
        "Only the project owner decides. Nothing in this file approves a song by itself.",
    ):
        guide.append([line])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    book.save(args.out)
    print(f"wrote review sheet with {len(records)} songs (no lyrics): {args.out}")
    return 0


def apply_review(records: list[dict], rows: list[dict], owner_code: str, today: str | None = None) -> tuple[list[dict], dict]:
    by_id = {r["id"]: r for r in records}
    today = today or date.today().isoformat()
    tally: Counter[str] = Counter()
    unknown = [row["id"] for row in rows if row["id"] not in by_id]
    if unknown:
        raise SystemExit(f"error: {len(unknown)} sheet rows match no song, for example {unknown[:3]}")
    out: list[dict] = []
    decided = {row["id"]: row for row in rows}
    for record in records:
        record = dict(record)
        row = decided.get(record["id"])
        if row is None or record.get("kind") != "song":
            out.append(record)
            continue
        decision = (row.get("decision") or "").strip().lower()
        if decision and decision not in DECISIONS:
            raise SystemExit(f"error: {record['id']}: decision must be one of {sorted(DECISIONS)}")
        permission = (row.get("permission verified") or "").strip().lower()
        if row.get("number (confirmed)") not in (None, ""):
            record["number"] = int(row["number (confirmed)"])
        if (row.get("title (confirmed)") or "").strip():
            record["title"] = row["title (confirmed)"].strip()
        if (row.get("author") or "").strip():
            record["author"] = row["author"].strip()
        if (row.get("notes") or "").strip():
            record["review_notes"] = row["notes"].strip()
        if decision == "approve" and permission == "yes":
            record.update({"review_status": "approved", "display_permission_verified": True,
                           "approved_by": owner_code, "approved_on": today})
            tally["approved"] += 1
        elif decision == "approve":
            record["review_status"] = "held"
            tally["held_without_permission"] += 1
        elif decision == "reject":
            record["review_status"] = "rejected"
            tally["rejected"] += 1
        else:
            tally["undecided"] += 1
        out.append(record)
    return out, dict(tally)


def read_sheet(path: Path) -> list[dict]:
    from openpyxl import load_workbook

    book = load_workbook(path, read_only=True, data_only=True)
    sheet = book["Songs"]
    rows = list(sheet.iter_rows(values_only=True))
    head = [str(c) if c is not None else "" for c in rows[0]]
    for needed in ("id", "decision", "permission verified"):
        if needed not in head:
            raise SystemExit(f"error: the sheet has no '{needed}' column")
    return [{h: ("" if v is None else v) for h, v in zip(head, row)} for row in rows[1:] if row and row[0]]


def cmd_apply_review(args: argparse.Namespace) -> int:
    refuse_inside_checkout(args.draft, args.sheet, args.out)
    if args.out.resolve() == args.draft.resolve():
        raise SystemExit("error: write to a new file with --out; the draft is never changed")
    records, tally = apply_review(load_jsonl(args.draft), read_sheet(args.sheet), args.owner_code)
    write_jsonl(args.out, records)
    print(json.dumps({"applied": tally, "review_status": dict(Counter(r["review_status"] for r in records))}, indent=2))
    return 0


def build_catalog(records: list[dict]) -> dict:
    """Same contract as siamsil-data/scripts/export_approved_songs.py: approved and permission-verified songs only."""
    songs, seen = [], set()
    for index, record in enumerate(records, 1):
        if record.get("kind") != "song" or record.get("review_status") != "approved":
            continue
        if record.get("display_permission_verified") is not True:
            raise ValueError(f"row {index}: approved song lacks verified display permission")
        song = {}
        for field in ("id", "title", "lyrics", "source"):
            value = record.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"row {index}: missing {field}")
            song[field] = value if field == "lyrics" else value.strip()
        if song["id"] in seen:
            raise ValueError(f"row {index}: duplicate song id {song['id']}")
        seen.add(song["id"])
        if record.get("number") is not None:
            song["number"] = record["number"]
        if record.get("author"):
            song["author"] = record["author"]
        songs.append(song)
    return {"songs": songs}


def cmd_export(args: argparse.Namespace) -> int:
    refuse_inside_checkout(args.reviewed, args.out)
    if args.out.resolve() == args.reviewed.resolve():
        raise SystemExit("error: input and output must differ")
    catalog = build_catalog(load_jsonl(args.reviewed))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"exported {len(catalog['songs'])} approved songs to {args.out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("structure")
    p.add_argument("pages", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.set_defaults(run=cmd_structure)
    p = commands.add_parser("report")
    p.add_argument("draft", type=Path)
    p.set_defaults(run=cmd_report)
    p = commands.add_parser("review-sheet")
    p.add_argument("draft", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.set_defaults(run=cmd_review_sheet)
    p = commands.add_parser("apply-review")
    p.add_argument("draft", type=Path)
    p.add_argument("sheet", type=Path)
    p.add_argument("--owner-code", required=True)
    p.add_argument("--out", type=Path, required=True)
    p.set_defaults(run=cmd_apply_review)
    p = commands.add_parser("export")
    p.add_argument("reviewed", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.set_defaults(run=cmd_export)
    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
