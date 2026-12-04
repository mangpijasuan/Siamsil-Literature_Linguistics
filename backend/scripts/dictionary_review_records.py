#!/usr/bin/env python3
"""Move dictionary review decisions between the JSON-lines files and PostgreSQL (docs/SZSD_OWNER_REVIEW_CENTER_V1.md).

  import   add the records of dictionary-reviews.jsonl not yet stored; refuses a file whose history differs
  export   write the stored records back to a file in the same format

PostgreSQL is the one decision store once the owner has cut over (decision D2); the files are exports of it.
Do not write the files and the table separately. The files hold dictionary text and belong in the private
siamsil-data repository, never in this one.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))
sys.path.insert(0, str(BACKEND_ROOT.parent / "ml_pipeline" / "scripts"))

import dictionary_reviews as dr  # type: ignore  # noqa: E402
from database import get_session_factory  # noqa: E402
from dictionary.review_repository import DictionaryReviewRepository, RecordImportConflict  # noqa: E402
from reviews.repository import canonical  # noqa: E402


def cmd_import(args: argparse.Namespace) -> int:
    records = dr.load(args.file)  # validates every record; a malformed line stops here
    factory = get_session_factory()
    if factory is None:
        sys.exit("SIAMSIL_DATABASE_URL is not set")
    with factory() as session:
        try:
            result = DictionaryReviewRepository(session, args.owner_code).import_records(
                records, source_name=args.file.name, source_sha256=hashlib.sha256(args.file.read_bytes()).hexdigest())
        except RecordImportConflict as error:
            session.rollback()
            sys.exit(f"Nothing imported: {error}")
        session.commit()
    print(f"{result.records_in_file} records in the file, {result.already_stored} already stored, {result.added} added.")
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    factory = get_session_factory()
    if factory is None:
        sys.exit("SIAMSIL_DATABASE_URL is not set")
    with factory() as session:
        stored = DictionaryReviewRepository(session, args.owner_code).records()
    if args.out.exists():
        existing = dr.load(args.out)
        if [canonical(r) for r in existing] != [canonical(r) for r in stored[: len(existing)]]:
            sys.exit(f"Nothing written: {args.out.name} holds decisions that are not stored in the database. "
                     "Import it first, then export again.")
    text = "".join(dr.dumps(record) for record in stored)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.out.with_name(f".{args.out.name}.tmp")
    temporary.write_text(text, encoding="utf-8", newline="")
    if temporary.read_text(encoding="utf-8") != text:
        temporary.unlink()
        sys.exit("Nothing written: the exported file did not read back identically")
    temporary.replace(args.out)
    deferred = len(dr.deferred_senses(stored))
    print(f"Wrote {len(stored)} records to {args.out} ({deferred} senses deferred).")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--owner-code", default="O01", help="the roster code of the owner")
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("import")
    one.add_argument("file", type=Path)
    one.set_defaults(run=cmd_import)
    two = commands.add_parser("export")
    two.add_argument("--out", type=Path, required=True)
    two.set_defaults(run=cmd_export)
    args = parser.parse_args()
    return args.run(args)


if __name__ == "__main__":
    raise SystemExit(main())
