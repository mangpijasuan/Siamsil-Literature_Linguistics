from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "ml_pipeline" / "scripts"))

from eval_set import CATEGORIES, DOMAINS, build_manifest, coverage_report, find_leaks, main, validate_items  # type: ignore  # noqa: E402

# Zomi-side strings are placeholders, never real language data.


def make_item(**overrides) -> dict:
    item = {
        "_line": 1,
        "id": "en-zomi-0001",
        "direction": "en-zomi",
        "domain": "health",
        "source_text": "Where is the nearest clinic?",
        "references": ["ZOMI_PLACEHOLDER_REFERENCE_1"],
        "source_origin": "written by contributor T01",
        "translator": "T01",
        "reviewer": "R01",
        "adjudicator": None,
        "review_outcome": "accepted",
        "notes": "",
    }
    item.update(overrides)
    return item


def full_coverage() -> list[dict]:
    return [
        make_item(_line=n, id=f"en-zomi-{n:04d}", domain=domain, source_text=f"English sentence {n}.")
        for n, domain in enumerate(DOMAINS, start=1)
    ]


class ValidateTests(unittest.TestCase):
    def test_complete_set_has_no_errors_or_warnings(self) -> None:
        errors, warnings = validate_items(full_coverage())
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_reviewer_must_differ_from_translator(self) -> None:
        errors, _ = validate_items([make_item(reviewer="T01")])
        self.assertTrue(any("reviewer must differ" in e for e in errors))

    def test_owner_sole_allows_owner_as_translator_and_reviewer(self) -> None:
        item = make_item(translator="E01", reviewer="E01", approval="owner_sole")
        errors, _ = validate_items([item], owner_code="E01")
        self.assertEqual(errors, [])

    def test_owner_sole_needs_the_owner_code(self) -> None:
        item = make_item(translator="E01", reviewer="E01", approval="owner_sole")
        errors, _ = validate_items([item])
        self.assertTrue(any("roster code" in e for e in errors))

    def test_owner_sole_is_refused_for_anyone_but_the_owner(self) -> None:
        item = make_item(translator="T01", reviewer="T01", approval="owner_sole")
        errors, _ = validate_items([item], owner_code="E01")
        self.assertTrue(any("only for the owner" in e for e in errors))

    def test_self_review_without_the_marker_is_still_refused_for_the_owner(self) -> None:
        errors, _ = validate_items([make_item(translator="E01", reviewer="E01")], owner_code="E01")
        self.assertTrue(any("differ from translator" in e for e in errors))

    def test_unknown_approval_value_is_an_error(self) -> None:
        errors, _ = validate_items([make_item(approval="someone")], owner_code="E01")
        self.assertTrue(any("approval must be" in e for e in errors))

    def test_adjudicated_item_requires_independent_adjudicator(self) -> None:
        errors, _ = validate_items([make_item(review_outcome="adjudicated")])
        self.assertTrue(any("need an adjudicator" in e for e in errors))
        errors, _ = validate_items([make_item(review_outcome="adjudicated", adjudicator="R01")])
        self.assertTrue(any("adjudicator must differ" in e for e in errors))

    def test_duplicate_ids_and_bad_enums_are_errors(self) -> None:
        items = [make_item(), make_item(_line=2, domain="sports", direction="en-fr")]
        errors, _ = validate_items(items)
        self.assertTrue(any("duplicate id" in e for e in errors))
        self.assertTrue(any("domain must be" in e for e in errors))
        self.assertTrue(any("direction must be" in e for e in errors))

    def test_empty_references_are_errors(self) -> None:
        for references in ([], [""], None, "not a list"):
            errors, _ = validate_items([make_item(references=references)])
            self.assertTrue(any("references" in e for e in errors), references)

    def test_mixed_directions_are_an_error(self) -> None:
        items = [make_item(), make_item(_line=2, id="zomi-en-0001", direction="zomi-en")]
        errors, _ = validate_items(items)
        self.assertTrue(any("one direction" in e for e in errors))

    def test_missing_domains_are_warnings_not_errors(self) -> None:
        errors, warnings = validate_items([make_item()])
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 1)


class LeakageTests(unittest.TestCase):
    def test_matches_normalized_english_and_zomi(self) -> None:
        items = [
            make_item(id="a", source_text="Where is the nearest clinic?"),
            make_item(id="b", source_text="Unseen sentence.", references=["ZOMI_PLACEHOLDER_SHARED"]),
            make_item(id="c", source_text="Another unseen sentence."),
        ]
        corpus = [
            ("where is the NEAREST clinic", "ZOMI_PLACEHOLDER_OTHER"),
            ("Unrelated corpus sentence.", "zomi_placeholder_shared!"),
        ]
        self.assertEqual(find_leaks(items, corpus), {"a": {"en"}, "b": {"zomi"}})

    def test_reverse_direction_checks_source_as_zomi(self) -> None:
        item = make_item(
            id="z", direction="zomi-en", source_text="ZOMI_PLACEHOLDER_SOURCE", references=["Good morning."]
        )
        corpus = [("Good morning.", "x"), ("y", "ZOMI_PLACEHOLDER_SOURCE")]
        self.assertEqual(find_leaks([item], corpus), {"z": {"en", "zomi"}})


class CommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def write_set(self, items: list[dict]) -> Path:
        path = self.dir / "en-zomi-v1.jsonl"
        lines = [json.dumps({k: v for k, v in item.items() if k != "_line"}) for item in items]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    def run_main(self, *argv: str) -> int:
        with redirect_stdout(StringIO()):
            return main(list(argv))

    def test_manifest_written_for_valid_set(self) -> None:
        path = self.write_set(full_coverage())
        self.assertEqual(self.run_main("validate", str(path)), 0)
        self.assertEqual(self.run_main("manifest", str(path)), 0)
        manifest = json.loads(path.with_suffix(".manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["items"], len(DOMAINS))
        self.assertEqual(manifest["direction"], "en-zomi")
        self.assertEqual(manifest, build_manifest(path, full_coverage()))

    def test_owner_approve_marks_only_the_owners_items_and_never_edits_the_input(self) -> None:
        owner = [make_item(id=f"o{i}", translator="E01", reviewer="", review_outcome="pending") for i in range(2)]
        other = make_item(id="t1", translator="T01", reviewer="", review_outcome="pending")
        path = self.write_set([*owner, other])
        before = path.read_text(encoding="utf-8")
        out = self.dir / "approved.jsonl"
        self.assertEqual(self.run_main("owner-approve", str(path), "--owner-code", "E01", "--out", str(out)), 0)
        self.assertEqual(path.read_text(encoding="utf-8"), before)
        rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([r.get("approval") for r in rows], ["owner_sole", "owner_sole", None])
        self.assertEqual(rows[2]["review_outcome"], "pending")
        self.assertEqual(self.run_main("owner-approve", str(path), "--owner-code", "E01", "--out", str(path)), 1)

    def test_owner_sole_set_validates_with_the_code_and_the_manifest_is_marked(self) -> None:
        items = [dict(i, translator="E01", reviewer="E01", approval="owner_sole") for i in full_coverage()]
        path = self.write_set(items)
        self.assertEqual(self.run_main("validate", str(path)), 1)
        self.assertEqual(self.run_main("validate", str(path), "--owner-code", "E01"), 0)
        self.assertEqual(self.run_main("manifest", str(path), "--owner-code", "E01"), 0)
        manifest = json.loads(path.with_suffix(".manifest.json").read_text(encoding="utf-8"))
        self.assertFalse(manifest["independently_reviewed"])
        self.assertEqual(manifest["by_approval"], {"owner_sole": len(items)})

    def test_manifest_refused_for_invalid_set(self) -> None:
        path = self.write_set([make_item(reviewer="T01")])
        self.assertEqual(self.run_main("validate", str(path)), 1)
        self.assertEqual(self.run_main("manifest", str(path)), 1)
        self.assertFalse(path.with_suffix(".manifest.json").exists())

    def test_leakage_command_reads_corpus_csv(self) -> None:
        path = self.write_set(full_coverage())
        corpus = self.dir / "corpus.csv"
        with corpus.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["index", "en", "zomi"])
            writer.writerow([1, "Unrelated.", "ZOMI_PLACEHOLDER_OTHER"])
        self.assertEqual(self.run_main("leakage", str(path), "--corpus", str(corpus)), 0)
        with corpus.open("a", encoding="utf-8", newline="") as handle:
            csv.writer(handle).writerow([2, "English sentence 3.", "ZOMI_PLACEHOLDER_OTHER"])
        self.assertEqual(self.run_main("leakage", str(path), "--corpus", str(corpus)), 1)


def v1_item(**overrides) -> dict:
    fields = {"category": "sentence", "source_class": "human_written", "reference_origin": "human", **overrides}
    return make_item(**fields)


class VersionOneProfileTests(unittest.TestCase):
    """docs/EVALUATION_SET_V1.md: categories, source classes and the rule that AI output is never human-verified."""

    def test_old_files_still_validate_without_the_new_fields(self) -> None:
        errors, _ = validate_items([make_item()])
        self.assertEqual(errors, [])

    def test_v1_profile_requires_category_source_class_and_reference_origin(self) -> None:
        errors, _ = validate_items([make_item()], profile="v1")
        joined = " ".join(errors)
        for field in ("category", "source_class", "reference_origin"):
            self.assertIn(field, joined)

    def test_complete_v1_item_passes(self) -> None:
        errors, _ = validate_items([v1_item()], profile="v1")
        self.assertEqual(errors, [])

    def test_unknown_category_and_source_class_are_errors(self) -> None:
        errors, _ = validate_items([v1_item(category="trivia", source_class="scraped")])
        self.assertTrue(any("category must be one of" in e for e in errors))
        self.assertTrue(any("source_class must be one of" in e for e in errors))

    def test_ai_drafted_source_blocks_freezing_until_the_owner_approves_it(self) -> None:
        errors, _ = validate_items([v1_item(source_class="ai_drafted")], owner_code="E01", profile="v1")
        self.assertTrue(any("AI-drafted source needs the owner's approval" in e for e in errors))
        approved = v1_item(source_class="ai_drafted", source_approved_by="E01")
        errors, _ = validate_items([approved], owner_code="E01", profile="v1")
        self.assertEqual(errors, [])

    def test_only_the_owner_can_approve_an_ai_drafted_source(self) -> None:
        item = v1_item(source_class="ai_drafted", source_approved_by="R05")
        errors, _ = validate_items([item], owner_code="E01", profile="v1")
        self.assertTrue(any("must be the owner" in e for e in errors))

    def test_a_reference_can_only_be_human_written(self) -> None:
        for origin in ("ai", "machine", "model"):
            errors, _ = validate_items([v1_item(reference_origin=origin)])
            self.assertTrue(any("reference_origin must be 'human'" in e for e in errors), origin)

    def test_uncovered_categories_are_warnings_not_errors(self) -> None:
        errors, warnings = validate_items([v1_item()])
        self.assertEqual(errors, [])
        self.assertTrue(any("no items for categories" in w and "grammar" in w for w in warnings))

    def test_manifest_counts_categories_and_source_classes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "set.jsonl"
            path.write_text(json.dumps({k: v for k, v in v1_item().items() if k != "_line"}) + "\n", encoding="utf-8")
            manifest = build_manifest(path, [v1_item()])
        self.assertEqual(manifest["by_category"]["sentence"], 1)
        self.assertEqual(manifest["by_source_class"]["human_written"], 1)
        self.assertEqual(manifest["by_category"]["grammar"], 0)

    def test_coverage_reports_gaps_against_the_blueprint(self) -> None:
        blueprint = json.loads((PROJECT_ROOT / "data" / "evaluation" / "blueprint-v1.json").read_text(encoding="utf-8"))
        self.assertEqual(set(blueprint["minimum_items_per_category"]), set(CATEGORIES))
        table, gaps = coverage_report([v1_item(), v1_item(id="b")], blueprint)
        self.assertEqual(table["sentence"]["have"], 2)
        self.assertEqual(len(gaps), len(CATEGORIES))  # every category is under its minimum


class VersionOneCommandTests(unittest.TestCase):
    def run_main(self, *argv: str) -> tuple[int, str]:
        out = StringIO()
        with redirect_stdout(out):
            code = main(list(argv))
        return code, out.getvalue()

    def write_items(self, directory: Path) -> Path:
        path = directory / "draft.jsonl"
        items = [{k: v for k, v in make_item(id=f"en-zomi-{n:04d}").items() if k != "_line"} for n in (1, 2)]
        path.write_text("".join(json.dumps(i) + "\n" for i in items), encoding="utf-8")
        return path

    def write_meta(self, directory: Path) -> Path:
        path = directory / "meta.csv"
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["id", "category", "source_class", "source_approved_by"])
            writer.writerow(["en-zomi-0001", "grammar", "human_written", ""])
            writer.writerow(["en-zomi-0002", "idiom", "ai_drafted", ""])
        return path

    def test_annotate_then_owner_approval_makes_the_set_freezable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            draft, meta = self.write_items(d), self.write_meta(d)
            before = draft.read_text(encoding="utf-8")
            annotated = d / "annotated.jsonl"
            code, _ = self.run_main("annotate", str(draft), "--meta", str(meta), "--out", str(annotated), "--references-human")
            self.assertEqual(code, 0)
            self.assertEqual(draft.read_text(encoding="utf-8"), before)  # input untouched
            code, text = self.run_main("validate", str(annotated), "--profile", "v1", "--owner-code", "E01")
            self.assertEqual(code, 1)  # the AI-drafted source is not approved yet
            self.assertIn("AI-drafted source needs the owner's approval", text)
            approved = d / "meta-approved.csv"
            code, _ = self.run_main("approve-sources", str(meta), "--owner-code", "E01", "--ids", "en-zomi-0002", "--out", str(approved))
            self.assertEqual(code, 0)
            final = d / "final.jsonl"
            self.run_main("annotate", str(draft), "--meta", str(approved), "--out", str(final), "--references-human")
            code, _ = self.run_main("validate", str(final), "--profile", "v1", "--owner-code", "E01")
            self.assertEqual(code, 0)

    def test_approve_sources_touches_only_the_listed_ai_drafted_rows(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            meta = self.write_meta(d)
            out = d / "approved.csv"
            self.run_main("approve-sources", str(meta), "--owner-code", "E01", "--ids", "en-zomi-0001", "--out", str(out))
            with out.open(encoding="utf-8", newline="") as handle:
                rows = {r["id"]: r for r in csv.DictReader(handle)}
            self.assertEqual(rows["en-zomi-0001"]["source_approved_by"], "")  # human_written row: nothing to approve
            self.assertEqual(rows["en-zomi-0002"]["source_approved_by"], "")  # not listed: not approved
            code, text = self.run_main("approve-sources", str(meta), "--owner-code", "E01", "--ids", "nope", "--out", str(d / "x.csv"))
            self.assertEqual(code, 1)
            self.assertIn("unknown ids", text)

    def test_annotate_refuses_missing_metadata_and_overwriting_the_input(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            draft, meta = self.write_items(d), self.write_meta(d)
            code, _ = self.run_main("annotate", str(draft), "--meta", str(meta), "--out", str(draft))
            self.assertEqual(code, 1)
            short = d / "short.csv"
            short.write_text("id,category,source_class,source_approved_by\nen-zomi-0001,grammar,human_written,\n", encoding="utf-8")
            code, text = self.run_main("annotate", str(draft), "--meta", str(short), "--out", str(d / "o.jsonl"))
            self.assertEqual(code, 1)
            self.assertIn("no metadata row", text)


if __name__ == "__main__":
    unittest.main()
