"""Owner-approved word rules for the Zomi of parallel-corpus pairs.

A rule says: this word is not Zomi (Tedim); write this one instead. The owner decides a rule once
(docs/GOVERNANCE.md, `owner_sole`), and the build applies it to every pair that holds the word. A rule is not a
review of each sentence, so a pair changed by a rule is NOT marked verified: it keeps `verified = 0` and its quality
score, and gets the flag `owner_rule_applied`. The original Zomi stays in `raw_target_text`. Pairs a person corrected
by hand (verified) or that a reviewer rejected are never touched by a rule.

The rules live in one small private file, reviews/corpus-rules.jsonl in siamsil-data, append-only:

   {"kind": "rule", "word": "chih", "replacement": "cih", "approver": "O01", "approval": "owner_sole",
    "approved_on": "2026-11-29", "notes": ""}
   {"kind": "withdrawn", "word": "chih", "approver": "O01", "approved_on": "2026-12-01"}

The newest record of a word wins, so withdrawing a rule is recording that it is withdrawn and building again.
A word matches whole, in any case; a capital first letter is kept. A word followed by an apostrophe and letters
(a possessive or an elision) is not matched.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from corpus_reviews import CODE, OWNER_SOLE

FLAG = "owner_rule_applied"
KINDS = ("rule", "withdrawn")
WORD = re.compile(r"^[A-Za-z]+$")


def validate(record: dict) -> list[str]:
    kind = record.get("kind")
    if kind not in KINDS:
        return [f"unknown kind {kind!r}"]
    required = ("word", "approver", "approved_on") + (("replacement",) if kind == "rule" else ())
    errors = [f"missing {name}" for name in required if record.get(name) in (None, "")]
    if errors:
        return errors
    if not WORD.match(str(record["word"])):
        errors.append("word must be one word of letters")
    if kind == "rule":
        if not WORD.match(str(record["replacement"])):
            errors.append("replacement must be one word of letters")
        elif str(record["replacement"]).lower() == str(record["word"]).lower():
            errors.append("the rule does not change the word")
    if not CODE.match(str(record["approver"])):
        errors.append("approver must be a roster code such as O01, not a name")
    if record.get("approval") != OWNER_SOLE:
        errors.append(f"approval must be {OWNER_SOLE}: only the owner adopts a word rule")
    return errors


def load(path: Path) -> list[dict]:
    """Every record of the rules file; a malformed line stops the caller instead of being skipped."""
    records: list[dict] = []
    if not path.exists():
        return records
    with path.open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(f"{path.name} line {number}: not JSON ({error.msg})") from None
            problems = validate(record) if isinstance(record, dict) else ["not an object"]
            if problems:
                raise ValueError(f"{path.name} line {number}: {'; '.join(problems)}")
            records.append(record)
    return records


def active_rules(records: list[dict]) -> dict[str, str]:
    """word (lower case) -> replacement, for every word whose newest record is a rule."""
    latest: dict[str, dict] = {}
    for record in records:
        latest[record["word"].lower()] = record
    return {word: r["replacement"] for word, r in latest.items() if r["kind"] == "rule"}


def compile_rules(rules: dict[str, str]) -> list[tuple[re.Pattern, str]]:
    return [(re.compile(r"(?<![A-Za-z'’])%s(?![A-Za-z]|['’][A-Za-z])" % re.escape(word), re.I), new)
            for word, new in sorted(rules.items())]


def apply_to_text(text: str, compiled: list[tuple[re.Pattern, str]]) -> tuple[str, list[str]]:
    """The text after every rule, and the words whose rule changed it."""
    hit: list[str] = []
    for pattern, new in compiled:
        def swap(match: re.Match, new: str = new) -> str:
            return new[0].upper() + new[1:] if match.group(0)[0].isupper() else new
        text, count = pattern.subn(swap, text)
        if count:
            hit.append(new)
    return text, hit
