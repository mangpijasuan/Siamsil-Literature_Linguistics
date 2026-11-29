#!/usr/bin/env python3
"""Data-readiness report: counts, duplicates, review status and training/commercial rights per source.

Read-only. Opens the built databases with SQLite's read-only mode, never writes to data/raw or data/processed, and
prints AGGREGATE NUMBERS ONLY (no sentences, no headwords), so the output can be committed or pasted into a review.
It reports what the records say about themselves; it does not decide rights. Rights come from data/rights.json,
which mirrors docs/DATA_RIGHTS.md and is changed only by a human with evidence.

  python3 ml_pipeline/scripts/data_readiness_report.py --data-dir data --out docs/intelligence/data-readiness.json
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

USES = ("train", "display", "commercial")


def connect(path: Path) -> sqlite3.Connection:
    if not path.exists():
        raise SystemExit(f"missing database: {path}")
    return sqlite3.connect(f"file:{path.resolve()}?mode=ro", uri=True)


def rights_for(rights: dict, source_id: str) -> dict:
    entry = rights["sources"].get(source_id, {})
    return {use: entry.get(use, "unrecorded") for use in USES}


def parallel_report(db: sqlite3.Connection, rights: dict) -> dict:
    one = lambda q: db.execute(q).fetchone()[0]  # noqa: E731
    total = one("select count(*) from parallel_sentences")
    by_model = dict(db.execute("select coalesce(model,'(none)'), count(*) from parallel_sentences group by 1"))
    return {
        "records": total,
        "unique_english": one("select count(distinct normalized_source_text) from parallel_sentences"),
        "unique_zomi": one("select count(distinct normalized_target_text) from parallel_sentences"),
        "zomi_strings_reused_for_several_english": one(
            "select count(*) from (select 1 from parallel_sentences group by normalized_target_text "
            "having count(distinct normalized_source_text) > 1)"),
        "english_with_several_zomi": one(
            "select count(*) from (select 1 from parallel_sentences group by normalized_source_text "
            "having count(distinct normalized_target_text) > 1)"),
        "human_verified": one("select count(*) from parallel_sentences where verified = 1"),
        "flagged_by_quality_checks": one(
            "select count(*) from parallel_sentences where quality_flags is not null and quality_flags not in ('', '[]')"),
        "provider_generated_zomi_side": sum(n for m, n in by_model.items() if m.startswith("gemini")),
        "no_model_recorded": by_model.get("(none)", 0) + by_model.get("", 0),
        "by_model": by_model,
        "by_split": dict(db.execute("select dataset_split, count(*) from parallel_sentences group by 1")),
        "rights": {
            "combined": rights_for(rights, "parallel_corpus"),
            "english_side_tatoeba": rights_for(rights, "parallel_corpus_english_tatoeba"),
            "zomi_side_gemini": rights_for(rights, "parallel_corpus_zomi_gemini"),
        },
    }


def dictionary_report(db: sqlite3.Connection, rights: dict) -> dict:
    one = lambda q: db.execute(q).fetchone()[0]  # noqa: E731
    return {
        "senses": one("select count(*) from dictionary_entries"),
        "unique_headwords": one("select count(distinct normalized_word) from dictionary_entries"),
        "by_source": dict(db.execute("select source, count(*) from dictionary_entries group by 1")),
        "by_verification_status": dict(db.execute("select verification_status, count(*) from dictionary_entries group by 1")),
        "by_usage_tier": dict(db.execute("select coalesce(usage_tier,'(none)'), count(*) from dictionary_entries group by 1")),
        "rights_translation_master_50k": rights_for(rights, "translation_master_50k"),
    }


def bible_report(db: sqlite3.Connection, rights: dict) -> dict:
    rows = db.execute(
        "select v.abbreviation, v.language_iso, v.rights_source, count(*) from versions v "
        "join verses s on s.version_id = v.id group by v.id order by v.abbreviation").fetchall()
    return {
        "versions": [
            {"version": a, "language_iso": lang, "verses": n, "rights": rights_for(rights, src)}
            for a, lang, src, n in rows
        ],
        "verses_total": sum(r[3] for r in rows),
    }


def rights_summary(rights: dict) -> dict:
    summary = {use: {} for use in USES}
    for source in rights["sources"].values():
        for use in USES:
            status = source.get(use, "unrecorded")
            summary[use][status] = summary[use].get(status, 0) + 1
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    data = args.data_dir
    rights = json.loads((data / "rights.json").read_text())
    report = {
        "parallel_corpus": parallel_report(connect(data / "processed/language/siamsil_language.sqlite"), rights),
        "dictionary": dictionary_report(connect(data / "processed/language/siamsil_language.sqlite"), rights),
        "bible": bible_report(connect(data / "processed/bible/bible_versions.sqlite"), rights),
        "rights_status_counts_by_use": rights_summary(rights),
        "note": "Aggregate numbers only. Rights are read from data/rights.json; this script grants nothing.",
    }
    text = json.dumps(report, indent=2, ensure_ascii=False)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
