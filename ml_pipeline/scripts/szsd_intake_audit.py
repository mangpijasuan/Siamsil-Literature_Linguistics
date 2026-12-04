"""Local, read-only SZSD CSV intake audit. No text or row identifiers in output."""
import argparse
import csv
import hashlib
import io
import json
import unicodedata
from collections import Counter
from pathlib import Path

# Tab and line breaks are ordinary inside a quoted dictionary cell; every other control character is not.
ALLOWED_CONTROLS = {"\t", "\n", "\r"}


def has_invalid_character(value):
    return any(
        (unicodedata.category(c) in {"Cc", "Cs"} and c not in ALLOWED_CONTROLS) or c == "\ufffd"
        for c in value
    )


def normalized(value):
    return " ".join(unicodedata.normalize("NFC", value).split()).casefold()

def audit(path, headword, meaning, entry_id=None):
    columns = [headword, meaning] + ([entry_id] if entry_id else [])
    if len(set(columns)) != len(columns):
        raise ValueError("mapping columns must be distinct")
    counts = Counter()
    words, pairs, ids = set(), set(), set()
    with path.open("rb") as raw:
        digest = hashlib.file_digest(raw, "sha256").hexdigest()
        raw.seek(0)
        with io.TextIOWrapper(raw, encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, strict=True)
            headers = reader.fieldnames or []
            if len(headers) != len(set(headers)) or not set(columns) <= set(headers):
                raise ValueError("missing mapped columns or duplicate headers")
            for row in reader:
                counts["rows"] += 1
                if None in row or any(v is None for v in row.values()):
                    counts["malformed_rows"] += 1
                    continue
                # Identifiers are checked for every well-formed row, even one that is rejected below,
                # so a duplicate id cannot hide behind a row with a missing value.
                if entry_id:
                    key = row[entry_id].strip()
                    if not key:
                        counts["missing_id"] += 1
                    elif key in ids:
                        counts["duplicate_id"] += 1
                    ids.add(key)
                word, gloss = row[headword], row[meaning]
                w, g = normalized(word), normalized(gloss)
                if not w or not g:
                    counts["missing_required"] += 1
                    continue
                if any(has_invalid_character(v) for v in row.values()):
                    counts["invalid_characters"] += 1
                    continue
                words.add(w)
                if (w, g) in pairs:
                    counts["duplicate_headword_meaning"] += 1
                pairs.add((w, g))
    with path.open("rb") as raw:
        if hashlib.file_digest(raw, "sha256").hexdigest() != digest:
            raise ValueError("input changed during audit")
    fields = ("rows", "malformed_rows", "missing_required", "invalid_characters",
              "duplicate_headword_meaning", "missing_id", "duplicate_id")
    return {"schema_version": 1, "input_sha256": digest,
            **{k: counts[k] for k in fields},
            "unique_normalized_headwords": len(words), "unique_headword_meaning_pairs": len(pairs),
            "id_checked": entry_id is not None, "linguistic_approval": "not_assessed",
            "rights": "not_assessed"}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--headword", required=True)
    parser.add_argument("--meaning", required=True)
    parser.add_argument("--entry-id")
    args = parser.parse_args()
    try:
        result = audit(args.input, args.headword, args.meaning, args.entry_id)
    except (OSError, UnicodeError, csv.Error, ValueError):
        parser.exit(2, "Audit failed: check input encoding, CSV structure and mapping locally.\n")
    print(json.dumps(result, indent=2))
    return 1 if not result["rows"] or any(result[k] for k in ("malformed_rows", "missing_required", "invalid_characters", "missing_id", "duplicate_id")) else 0

if __name__ == "__main__":
    raise SystemExit(main())
