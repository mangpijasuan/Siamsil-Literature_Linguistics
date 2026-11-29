#!/usr/bin/env python3
"""Validate, leakage-check, and fingerprint human evaluation sets.

The format and process are specified in docs/EVALUATION_SET.md.

Commands:
  validate FILE                 schema, unique IDs, independent review
  leakage FILE --corpus CSV     items whose text also appears in the parallel corpus
  manifest FILE                 write FILE's .manifest.json (counts and SHA-256)
  check-sources SOURCES.csv --database DB [--bible-versions DB]
                                source sentences (before translation) that match the same
                                language's side of the corpus or a Bible in that language,
                                exactly or as a template variant

A sources list has the columns id, domain, and either english (an en-zomi set) or zomi
(a zomi-en set, from text written by Zomi speakers). It can be passed to
build_language_db.py and export_datasets.py like a finished set, so the sentences are
kept out of training from the day they are chosen, before any translation exists.

Version-1 additions (docs/EVALUATION_SET_V1.md):
  annotate FILE --meta CSV --out OUT
                                add category, source_class and source_approved_by from a metadata CSV
  approve-sources META --owner-code E01 --ids ... --out OUT
                                the owner approves AI-drafted source sentences, row by row
  coverage FILE --blueprint JSON
                                report items per category against the blueprint's quotas
  validate/manifest --profile v1   require category, source_class and reference_origin

Each command exits non-zero when the set must not be frozen.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from build_language_db import normalize_word, template_key

SCHEMA_VERSION = 1
DIRECTIONS = {"en-zomi", "zomi-en"}
DOMAINS = ("conversation", "education", "government", "health", "religion", "news", "informal")
OUTCOMES = {"accepted", "corrected", "adjudicated"}
# Capability categories of the version-1 evaluation sets (docs/EVALUATION_SET_V1.md). Optional on older files.
CATEGORIES = ("vocabulary", "grammar", "idiom", "contextual_meaning", "sentence", "cultural_nuance")
# Where a source sentence came from. An AI-drafted source never counts as human-verified: it needs the owner's approval.
SOURCE_CLASSES = ("human_written", "published_permitted", "ai_drafted")
AI_DRAFTED = "ai_drafted"
REFERENCE_ORIGINS = ("human",)  # a reference translation is written by a person, never by a model
REQUIRED_TEXT = ("id", "direction", "domain", "source_text", "source_origin", "translator", "reviewer")


def load_items(path: Path) -> tuple[list[dict], list[str]]:
    items: list[dict] = []
    errors: list[str] = []
    with path.open(encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                errors.append(f"line {line_no}: invalid JSON ({exc.msg})")
                continue
            if not isinstance(item, dict):
                errors.append(f"line {line_no}: expected a JSON object")
                continue
            item["_line"] = line_no
            items.append(item)
    return items, errors


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


OWNER_SOLE = "owner_sole"


def validate_items(
    items: list[dict], owner_code: str | None = None, profile: str | None = None
) -> tuple[list[str], list[str]]:
    """Return (errors, warnings). Errors block freezing; warnings are coverage gaps.

    A translator may also be the reviewer only under the owner's working-phase decision
    (docs/SZSF.md, "Owner-approved records"): the item says `"approval": "owner_sole"`, the caller
    names the owner's roster code with `owner_code`, and that code is both translator and reviewer.
    Anyone else, or any item without the marker, still needs an independent reviewer.

    `category`, `source_class`, `source_approved_by` and `reference_origin` are optional on older files and
    checked when present. `profile="v1"` makes `category`, `source_class` and `reference_origin` required.
    An `ai_drafted` source must carry `source_approved_by` (the owner's code) before the set can freeze, and a
    reference can only be `human`: no AI output is classed as human-verified without the owner's approval."""
    errors: list[str] = []
    warnings: list[str] = []
    seen_ids: set[str] = set()
    directions: Counter[str] = Counter()
    domains: Counter[str] = Counter()
    categories: Counter[str] = Counter()

    for item in items:
        where = f"line {item['_line']}"
        for field in REQUIRED_TEXT:
            if not _text(item.get(field)):
                errors.append(f"{where}: '{field}' must be a non-empty string")

        item_id = _text(item.get("id"))
        if item_id:
            if item_id in seen_ids:
                errors.append(f"{where}: duplicate id '{item_id}'")
            seen_ids.add(item_id)

        direction = item.get("direction")
        if direction not in DIRECTIONS:
            errors.append(f"{where}: direction must be one of {sorted(DIRECTIONS)}")
        else:
            directions[direction] += 1

        domain = item.get("domain")
        if domain not in DOMAINS:
            errors.append(f"{where}: domain must be one of {list(DOMAINS)}")
        else:
            domains[domain] += 1

        category = item.get("category")
        if category is None:
            if profile == "v1":
                errors.append(f"{where}: 'category' is required in the v1 profile; one of {list(CATEGORIES)}")
        elif category not in CATEGORIES:
            errors.append(f"{where}: category must be one of {list(CATEGORIES)}")
        else:
            categories[category] += 1

        source_class = item.get("source_class")
        if source_class is None:
            if profile == "v1":
                errors.append(f"{where}: 'source_class' is required in the v1 profile; one of {list(SOURCE_CLASSES)}")
        elif source_class not in SOURCE_CLASSES:
            errors.append(f"{where}: source_class must be one of {list(SOURCE_CLASSES)}")
        elif source_class == AI_DRAFTED:
            approver = _text(item.get("source_approved_by"))
            if not approver:
                errors.append(f"{where}: an AI-drafted source needs the owner's approval ('source_approved_by') before freezing")
            elif owner_code and approver != owner_code:
                errors.append(f"{where}: source_approved_by must be the owner ({owner_code})")

        reference_origin = item.get("reference_origin")
        if reference_origin is None:
            if profile == "v1":
                errors.append(f"{where}: 'reference_origin' is required in the v1 profile ('human')")
        elif reference_origin not in REFERENCE_ORIGINS:
            errors.append(f"{where}: reference_origin must be 'human'; an AI-written reference is never an evaluation reference")

        references = item.get("references")
        if not isinstance(references, list) or not references or not all(_text(r) for r in references):
            errors.append(f"{where}: 'references' must be a non-empty list of non-empty strings")

        outcome = item.get("review_outcome")
        if outcome not in OUTCOMES:
            errors.append(f"{where}: review_outcome must be one of {sorted(OUTCOMES)}")

        translator = _text(item.get("translator"))
        reviewer = _text(item.get("reviewer"))
        adjudicator = _text(item.get("adjudicator"))
        approval = item.get("approval")
        if approval not in (None, OWNER_SOLE):
            errors.append(f"{where}: approval must be '{OWNER_SOLE}' when present")
        if approval == OWNER_SOLE:
            if not owner_code:
                errors.append(f"{where}: owner_sole approval needs the owner's roster code (--owner-code)")
            elif translator != owner_code or reviewer != owner_code:
                errors.append(f"{where}: owner_sole approval is only for the owner ({owner_code}) as translator and reviewer")
        elif translator and translator == reviewer:
            errors.append(f"{where}: reviewer must differ from translator")
        if outcome == "adjudicated" and not adjudicator:
            errors.append(f"{where}: adjudicated items need an adjudicator")
        if adjudicator and adjudicator in {translator, reviewer}:
            errors.append(f"{where}: adjudicator must differ from translator and reviewer")

    if len(directions) > 1:
        errors.append(f"a set holds one direction; found {dict(directions)}")

    missing = [d for d in DOMAINS if domains[d] == 0]
    if items and missing:
        warnings.append(f"no items for domains: {', '.join(missing)}")
    if items and categories:
        uncovered = [c for c in CATEGORIES if categories[c] == 0]
        if uncovered:
            warnings.append(f"no items for categories: {', '.join(uncovered)}")

    return errors, warnings


# The source-text column a sources list has decides the set's direction.
SOURCE_LANGUAGE_COLUMNS = {"english": "en-zomi", "zomi": "zomi-en"}


def read_sources(path: Path) -> tuple[list[dict], list[str]]:
    """Source sentences for a set, as items without references yet.

    Columns: id, domain, and either english (en-zomi) or zomi (zomi-en), not both.
    Read with utf-8-sig: Excel's "CSV UTF-8" adds a byte-order mark before the header."""
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames or []
        text_columns = [column for column in SOURCE_LANGUAGE_COLUMNS if column in fields]
        missing = [c for c in ("id", "domain") if c not in fields]
        if not text_columns:
            missing.append(" or ".join(SOURCE_LANGUAGE_COLUMNS))
        if missing:
            return [], [f"{path.name}: missing columns {', '.join(missing)}"]
        if len(text_columns) > 1:
            return [], [f"{path.name}: has both english and zomi columns; a sources list holds one language"]
        rows = list(reader)
    column = text_columns[0]
    direction = SOURCE_LANGUAGE_COLUMNS[column]
    items, errors, seen = [], [], set()
    for line, row in enumerate(rows, start=2):
        item_id, domain, text = ((row.get(c) or "").strip() for c in ("id", "domain", column))
        if not item_id or not text:
            errors.append(f"line {line}: id and {column} are required")
        elif item_id in seen:
            errors.append(f"line {line}: duplicate id {item_id}")
        elif domain not in DOMAINS:
            errors.append(f"line {line}: domain must be one of {', '.join(DOMAINS)}")
        seen.add(item_id)
        items.append({"id": item_id, "direction": direction, "domain": domain,
                      "source_text": text, "references": [], "_line": line})
    return items, errors


def item_texts(item: dict) -> tuple[list[str], list[str]]:
    """Return (english_texts, zomi_texts) for an item, in the human-set or corpus-sample format."""
    if "source_text" not in item and ("english" in item or "zomi" in item):
        return [_text(item.get("english"))], [_text(item.get("zomi"))]
    source = [_text(item.get("source_text"))]
    references = [_text(r) for r in item.get("references") or [] if isinstance(r, str)]
    if item.get("direction") == "zomi-en":
        return references, source
    return source, references


def find_leaks(items: list[dict], corpus_rows) -> dict[str, set[str]]:
    """Map item id -> corpus sides ('en', 'zomi') where its normalized text appears.

    corpus_rows yields (english, zomi) pairs, e.g. from the parallel CSV.
    """
    english_index: dict[str, set[str]] = {}
    zomi_index: dict[str, set[str]] = {}
    for item in items:
        item_id = _text(item.get("id")) or f"line {item['_line']}"
        english, zomi = item_texts(item)
        for text in english:
            key = normalize_word(text)
            if key:
                english_index.setdefault(key, set()).add(item_id)
        for text in zomi:
            key = normalize_word(text)
            if key:
                zomi_index.setdefault(key, set()).add(item_id)

    leaks: dict[str, set[str]] = {}
    for english, zomi in corpus_rows:
        for item_id in english_index.get(normalize_word(english), ()):
            leaks.setdefault(item_id, set()).add("en")
        for item_id in zomi_index.get(normalize_word(zomi), ()):
            leaks.setdefault(item_id, set()).add("zomi")
    return leaks


def read_corpus(path: Path):
    csv.field_size_limit(min(sys.maxsize, 8_000_000))
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            yield row.get("en") or "", row.get("zomi") or ""


def source_overlaps(items: list[dict], texts) -> dict[str, set[str]]:
    """Map item id -> {'exact', 'variant'} for texts (in the items' source language) that match an item.

    'variant' is the corpus build's template key (numbers masked). For English that is the
    rule that later moves matching training pairs to the evaluation holdout; the build
    matches Zomi exactly, so for Zomi sources a variant is reported as a caution.
    """
    exact: dict[str, set[str]] = {}
    variant: dict[str, set[str]] = {}
    for item in items:
        text = item["source_text"]
        exact.setdefault(normalize_word(text), set()).add(item["id"])
        variant.setdefault(template_key(text, set()), set()).add(item["id"])
    hits: dict[str, set[str]] = {}
    for text in texts:
        for item_id in exact.get(normalize_word(text), ()):
            hits.setdefault(item_id, set()).add("exact")
        for item_id in variant.get(template_key(text, set()), ()):
            hits.setdefault(item_id, set()).add("variant")
    return hits


def build_manifest(path: Path, items: list[dict]) -> dict:
    directions = sorted({item.get("direction") for item in items if item.get("direction") in DIRECTIONS})
    return {
        "schema_version": SCHEMA_VERSION,
        "file": path.name,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "direction": directions[0] if len(directions) == 1 else None,
        "items": len(items),
        "by_domain": {d: sum(1 for i in items if i.get("domain") == d) for d in DOMAINS},
        "by_outcome": dict(sorted(Counter(i.get("review_outcome") for i in items).items(), key=str)),
        "by_approval": dict(sorted(Counter(i.get("approval") or "independent" for i in items).items())),
        "by_category": {c: sum(1 for i in items if i.get("category") == c) for c in CATEGORIES},
        "by_source_class": {c: sum(1 for i in items if i.get("source_class") == c) for c in SOURCE_CLASSES},
        "independently_reviewed": all(i.get("approval") != OWNER_SOLE for i in items),
    }


def _load_or_exit(path: Path) -> list[dict]:
    if not path.exists():
        sys.exit(f"Evaluation file not found: {path}")
    items, parse_errors = load_items(path)
    if parse_errors:
        for error in parse_errors:
            print(f"error: {error}")
        sys.exit(1)
    return items


def cmd_validate(args: argparse.Namespace) -> int:
    items = _load_or_exit(args.file)
    errors, warnings = validate_items(items, args.owner_code, args.profile)
    if any(i.get("approval") == OWNER_SOLE for i in items):
        print("note: owner-only review (owner_sole); this set is not independently reviewed")
    for warning in warnings:
        print(f"warning: {warning}")
    for error in errors:
        print(f"error: {error}")
    print(f"{len(items)} items, {len(errors)} errors, {len(warnings)} warnings")
    return 1 if errors or not items else 0


def cmd_leakage(args: argparse.Namespace) -> int:
    items = _load_or_exit(args.file)
    if not args.corpus.exists():
        sys.exit(f"Parallel corpus not found: {args.corpus}")
    leaks = find_leaks(items, read_corpus(args.corpus))
    for item_id in sorted(leaks):
        print(f"leak: {item_id} matches corpus {'+'.join(sorted(leaks[item_id]))}")
    print(f"{len(leaks)} of {len(items)} items overlap the corpus")
    return 1 if leaks else 0


# Fixed queries, one per source language; nothing from the sources list reaches the SQL text.
CORPUS_SIDE_QUERY = {
    "english": "SELECT normalized_source_text FROM parallel_sentences",
    "zomi": "SELECT normalized_target_text FROM parallel_sentences",
}


def cmd_check_sources(args: argparse.Namespace) -> int:
    import sqlite3

    items, errors = read_sources(args.sources)
    for error in errors:
        print(f"error: {error}")
    if errors:
        return 1
    # Compare with the side of the corpus, and the Bibles, written in the sources' own language.
    zomi = bool(items) and items[0]["direction"] == "zomi-en"
    corpus_query = CORPUS_SIDE_QUERY["zomi" if zomi else "english"]
    # Zomi is ctd; databases imported before 2026-10-27 label it zom until they are rebuilt.
    bible_languages = ("ctd", "zom") if zomi else ("eng", "eng")
    found: dict[str, set[str]] = {}
    con = sqlite3.connect(f"file:{args.database}?mode=ro", uri=True)
    corpus = (row[0] for row in con.execute(corpus_query))
    for item_id, kinds in source_overlaps(items, corpus).items():
        found.setdefault(item_id, set()).update(f"corpus {kind}" for kind in kinds)
    con.close()
    if args.bible_versions:
        con = sqlite3.connect(f"file:{args.bible_versions}?mode=ro", uri=True)
        verses = (row[0] for row in con.execute(
            "SELECT text FROM verses WHERE version_id IN (SELECT id FROM versions WHERE language_iso IN (?, ?))",
            bible_languages))
        for item_id, kinds in source_overlaps(items, verses).items():
            found.setdefault(item_id, set()).update(f"Bible {kind}" for kind in kinds)
        con.close()
    by_id = {item["id"]: item for item in items}
    for item_id in sorted(found):
        print(f"overlap: {item_id} ({', '.join(sorted(found[item_id]))}): {by_id[item_id]['source_text']}")
    print(f"{len(found)} of {len(items)} source sentences overlap; replace them before translation")
    return 1 if found else 0


def cmd_manifest(args: argparse.Namespace) -> int:
    items = _load_or_exit(args.file)
    errors, _ = validate_items(items, args.owner_code, args.profile)
    if errors or not items:
        print("error: set does not validate; run 'validate' first")
        return 1
    manifest = build_manifest(args.file, items)
    out = args.file.with_suffix(".manifest.json")
    out.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {out}")
    return 0


def cmd_owner_approve(args: argparse.Namespace) -> int:
    """Mark the owner's own translations as owner-reviewed. The owner runs this after reading each item."""
    items = _load_or_exit(args.file)
    chosen = set(args.ids) if args.ids else None
    changed = skipped = 0
    out: list[dict] = []
    for item in items:
        item = {k: v for k, v in item.items() if k != "_line"}
        selected = chosen is None or item.get("id") in chosen
        if selected and _text(item.get("translator")) == args.owner_code:
            item["reviewer"] = args.owner_code
            item["approval"] = OWNER_SOLE
            item["review_outcome"] = "corrected" if args.corrected else "accepted"
            changed += 1
        else:
            if selected:
                skipped += 1
        out.append(item)
    if chosen:
        unknown = chosen - {i.get("id") for i in out}
        if unknown:
            print(f"error: unknown ids: {', '.join(sorted(unknown))}")
            return 1
    if args.out.resolve() == args.file.resolve():
        print("error: write to a new file with --out; the input is never changed")
        return 1
    args.out.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in out), encoding="utf-8")
    print(f"marked {changed} items owner-reviewed ({skipped} not the owner's translations, left as they were); wrote {args.out}")
    return 0


META_FIELDS = ("category", "source_class", "source_approved_by")


def read_meta(path: Path) -> dict[str, dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if "id" not in (reader.fieldnames or []):
            raise SystemExit(f"error: {path} needs an 'id' column")
        return {row["id"].strip(): {k: (row.get(k) or "").strip() for k in META_FIELDS} for row in reader if (row.get("id") or "").strip()}


def cmd_annotate(args: argparse.Namespace) -> int:
    """Copy category, source class and the owner's source approval onto items by id. Never edits the input."""
    if args.out.resolve() == args.file.resolve():
        print("error: write to a new file with --out; the input is never changed")
        return 1
    items = _load_or_exit(args.file)
    meta = read_meta(args.meta)
    missing = [i["id"] for i in items if i.get("id") not in meta]
    if missing:
        print(f"error: no metadata row for {len(missing)} items, for example {missing[:3]}")
        return 1
    out = []
    for item in items:
        item = {k: v for k, v in item.items() if k != "_line"}
        for field, value in meta[item["id"]].items():
            if value:
                item[field] = value
        if args.references_human:
            item["reference_origin"] = "human"
        out.append(item)
    args.out.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in out), encoding="utf-8")
    print(f"annotated {len(out)} items; wrote {args.out}")
    return 0


def cmd_approve_sources(args: argparse.Namespace) -> int:
    """The owner approves chosen AI-drafted sources. Only the ids listed are touched; nothing is approved by default."""
    if args.out.resolve() == args.meta.resolve():
        print("error: write to a new file with --out; the input is never changed")
        return 1
    with args.meta.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = list(reader.fieldnames or [])
        rows = list(reader)
    for needed in ("id", "source_class"):
        if needed not in fields:
            print(f"error: {args.meta} needs a '{needed}' column")
            return 1
    if "source_approved_by" not in fields:
        fields.append("source_approved_by")
    chosen = set(args.ids)
    unknown = chosen - {r["id"] for r in rows}
    if unknown:
        print(f"error: unknown ids: {', '.join(sorted(unknown))}")
        return 1
    approved = 0
    for row in rows:
        row.setdefault("source_approved_by", "")
        if row["id"] in chosen and row["source_class"] == AI_DRAFTED:
            row["source_approved_by"] = args.owner_code
            approved += 1
    with args.out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print(f"approved {approved} AI-drafted sources as {args.owner_code}; wrote {args.out}")
    return 0


def coverage_report(items: list[dict], blueprint: dict) -> tuple[dict[str, dict[str, int]], list[str]]:
    """Items per category against the blueprint's minimum. Returns (table, gaps)."""
    minimum = blueprint.get("minimum_items_per_category", {})
    counts = Counter(i.get("category") for i in items)
    table = {c: {"have": counts[c], "need": int(minimum.get(c, 0))} for c in CATEGORIES}
    gaps = [f"{c}: {row['have']} of {row['need']}" for c, row in table.items() if row["have"] < row["need"]]
    return table, gaps


def cmd_coverage(args: argparse.Namespace) -> int:
    items = _load_or_exit(args.file)
    blueprint = json.loads(args.blueprint.read_text(encoding="utf-8"))
    table, gaps = coverage_report(items, blueprint)
    for category, row in table.items():
        print(f"{category:20} {row['have']:5} / {row['need']}")
    for gap in gaps:
        print(f"gap: {gap}")
    return 1 if gaps and args.strict else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)

    check = commands.add_parser("check-sources")
    check.add_argument("sources", type=Path, help="CSV with columns id, domain, and english or zomi")
    check.add_argument("--database", type=Path, required=True, help="language database with the corpus")
    check.add_argument("--bible-versions", type=Path, help="bible_versions.sqlite; checks its versions in the sources' language")
    check.set_defaults(run=cmd_check_sources)

    validate = commands.add_parser("validate")
    validate.add_argument("file", type=Path)
    validate.add_argument("--owner-code", help="the owner's roster code; allows owner_sole items (docs/SZSF.md)")
    validate.add_argument("--profile", choices=["v1"], help="v1 requires category, source_class and reference_origin")
    validate.set_defaults(run=cmd_validate)

    approve = commands.add_parser("owner-approve", help="the owner marks their own translations reviewed")
    approve.add_argument("file", type=Path)
    approve.add_argument("--owner-code", required=True)
    approve.add_argument("--out", type=Path, required=True)
    approve.add_argument("--ids", nargs="*", help="only these item ids (default: every item the owner translated)")
    approve.add_argument("--corrected", action="store_true", help="record the outcome as 'corrected' instead of 'accepted'")
    approve.set_defaults(run=cmd_owner_approve)

    leakage = commands.add_parser("leakage")
    leakage.add_argument("file", type=Path)
    leakage.add_argument("--corpus", type=Path, required=True)
    leakage.set_defaults(run=cmd_leakage)

    manifest = commands.add_parser("manifest")
    manifest.add_argument("file", type=Path)
    manifest.add_argument("--owner-code", help="the owner's roster code; allows owner_sole items")
    manifest.add_argument("--profile", choices=["v1"], help="v1 requires category, source_class and reference_origin")
    manifest.set_defaults(run=cmd_manifest)

    annotate = commands.add_parser("annotate", help="add v1 metadata to items by id")
    annotate.add_argument("file", type=Path)
    annotate.add_argument("--meta", type=Path, required=True, help="CSV: id, category, source_class, source_approved_by")
    annotate.add_argument("--out", type=Path, required=True)
    annotate.add_argument("--references-human", action="store_true",
                          help="assert that every reference was written by a person (sets reference_origin=human)")
    annotate.set_defaults(run=cmd_annotate)

    approve_sources = commands.add_parser("approve-sources", help="the owner approves AI-drafted source sentences")
    approve_sources.add_argument("meta", type=Path)
    approve_sources.add_argument("--owner-code", required=True)
    approve_sources.add_argument("--ids", nargs="+", required=True)
    approve_sources.add_argument("--out", type=Path, required=True)
    approve_sources.set_defaults(run=cmd_approve_sources)

    cover = commands.add_parser("coverage", help="items per category against the blueprint")
    cover.add_argument("file", type=Path)
    cover.add_argument("--blueprint", type=Path, required=True)
    cover.add_argument("--strict", action="store_true", help="exit non-zero when a category is under its minimum")
    cover.set_defaults(run=cmd_coverage)

    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
