"""Owner Review Center data layer (RC-1; docs/SZSD_OWNER_REVIEW_CENTER_V1.md).

One decision store: dictionary review records live in `dictionary_review_records` in the same shape as the
dictionary-reviews JSON-lines contract (ml_pipeline/scripts/dictionary_reviews.py), so they import from and export
back to the existing files. Sense edits are written as field-level revisions. Every change is bound to the row
version and content hash the owner saw, and nothing here sets `published`, calls a service or touches rights.

Records arrive already validated by ml_pipeline/scripts/dictionary_reviews.py (`load`); this module stores them,
gives them back, and refuses anything that would change history or skip the owner checks. The caller commits.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping
from uuid import UUID

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from models import (
    AuditEvent,
    DictionaryEntry,
    DictionaryEquivalent,
    DictionaryExample,
    DictionaryReviewRecord,
    DictionaryRevision,
    DictionarySense,
    ReviewImport,
)
from models.dictionary import REVIEW_STATUSES, SENSE_STATUSES
from models.dictionary_review import RECORD_KINDS
from reviews.repository import canonical, record_ids

OWNER_SOLE = "owner_sole"
SENSE_ID = re.compile(r"^(ZD|ZS)-[0-9]{6,}$")
# Any constant works; it only has to differ from the other importers' keys and be the same for every writer.
RECORD_LOCK_KEY = 0x5E1A_D1C7

SCALAR_FIELDS = ("definition_en", "explanation_ctd", "usage_tier", "domain")
EQUIVALENT_LANGUAGES = ("ctd", "my")
EQUIVALENT_KINDS = ("equivalent", "gloss")
EXAMPLE_KINDS = ("example", "phrase")
EDITABLE_FIELDS = (*SCALAR_FIELDS, "equivalents", "examples")
MAX_TEXT = 4000


class ReviewError(Exception):
    """Base class. Messages never contain dictionary text."""


class NotOwner(ReviewError, PermissionError):
    pass


class UnknownTarget(ReviewError, LookupError):
    pass


class ReviewConflict(ReviewError):
    """The sense changed since the owner looked at it (row version differs)."""


class StaleDecision(ReviewError):
    """The sense's content changed since the owner looked at it (content hash differs)."""


class InvalidChange(ReviewError, ValueError):
    pass


class PublishedReadOnly(ReviewError):
    pass


class RecordImportConflict(ReviewError, ValueError):
    """The decisions file disagrees with the records already stored."""


@dataclass(frozen=True)
class ImportResult:
    records_in_file: int
    already_stored: int
    added: int
    import_id: UUID


@dataclass(frozen=True)
class SenseState:
    sense_id: str
    row_version: int
    content_hash: str
    status: str
    review_status: str


def utc_stamp(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")


def content_hash(snapshot: Mapping[str, Any]) -> str:
    """SHA-256 over the canonical JSON of every reviewed field, so any change to any of them is detected."""
    return hashlib.sha256(canonical(dict(snapshot)).encode("utf-8")).hexdigest()


def zomi_text(snapshot: Mapping[str, Any]) -> str:
    """The Zomi a reviewer checks: Zomi equivalents, then any Zomi explanation (dictionary_review.zomi_of)."""
    equivalents = "; ".join(e["text"] for e in snapshot["equivalents"] if e["language"] == "ctd")
    return " | ".join(part for part in (equivalents, snapshot["sense"]["explanation_ctd"]) if part)


def _clean(value: Any, field: str, *, required: bool = False) -> str | None:
    if value is None:
        if required:
            raise InvalidChange(f"{field} is required")
        return None
    if not isinstance(value, str):
        raise InvalidChange(f"{field} must be text")
    if "\x00" in value or len(value) > MAX_TEXT:
        raise InvalidChange(f"{field} is not valid text")
    value = value.strip()
    if required and not value:
        raise InvalidChange(f"{field} is required")
    return value or None


class DictionaryReviewRepository:
    def __init__(self, session: Session, owner_code: str = "O01") -> None:
        if not re.fullmatch(r"[A-Z][0-9]{2,}", owner_code):
            raise ValueError("owner_code must be a roster code such as O01")
        self.session = session
        self.owner_code = owner_code

    # ------------------------------------------------------------------ reading

    def sense_snapshot(self, sense_id: str, *, lock: bool = False) -> dict[str, Any]:
        statement = select(DictionarySense).where(DictionarySense.id == sense_id)
        if lock:
            statement = statement.with_for_update()
        sense = self.session.scalars(statement).first()
        if sense is None:
            raise UnknownTarget("no such sense")
        entry = self.session.get(DictionaryEntry, sense.entry_id)
        equivalents = self.session.execute(
            select(DictionaryEquivalent.language, DictionaryEquivalent.kind, DictionaryEquivalent.position,
                   DictionaryEquivalent.text)
            .where(DictionaryEquivalent.sense_id == sense_id)
            .order_by(DictionaryEquivalent.language, DictionaryEquivalent.position)
        ).all()
        examples = self.session.execute(
            select(DictionaryExample.kind, DictionaryExample.position, DictionaryExample.english, DictionaryExample.ctd)
            .where(DictionaryExample.sense_id == sense_id)
            .order_by(DictionaryExample.kind, DictionaryExample.position)
        ).all()
        return {
            "entry": {"headword": entry.headword, "part_of_speech": entry.part_of_speech, "entry_type": entry.entry_type},
            "sense": {
                "definition_en": sense.definition_en, "explanation_ctd": sense.explanation_ctd,
                "usage_tier": sense.usage_tier, "domain": sense.domain, "sense_number": sense.sense_number,
            },
            "equivalents": [{"language": l, "kind": k, "position": p, "text": t} for l, k, p, t in equivalents],
            "examples": [{"kind": k, "position": p, "english": e, "ctd": c} for k, p, e, c in examples],
        }

    def state(self, sense_id: str) -> SenseState:
        sense = self.session.get(DictionarySense, sense_id)
        if sense is None:
            raise UnknownTarget("no such sense")
        return SenseState(sense.id, sense.row_version, content_hash(self.sense_snapshot(sense_id)),
                          sense.status, sense.review_status)

    def records(self) -> list[dict[str, Any]]:
        """Every stored record, exactly as recorded, in order."""
        return list(self.session.scalars(
            select(DictionaryReviewRecord.record).order_by(DictionaryReviewRecord.position)))

    def revisions(self, sense_id: str) -> list[DictionaryRevision]:
        return list(self.session.scalars(
            select(DictionaryRevision)
            .where(DictionaryRevision.target_type == "sense", DictionaryRevision.target_id == sense_id)
            .order_by(DictionaryRevision.revision_no)))

    # ------------------------------------------------------------------ records: import and export parity

    def import_records(
        self,
        records: list[dict[str, Any]],
        *,
        source_name: str,
        source_sha256: str,
        request_id: str | None = None,
    ) -> ImportResult:
        """Add the file's records not yet stored, after checking the stored ones still match it."""
        self._lock()
        stored = list(self.session.scalars(
            select(DictionaryReviewRecord.record_id).order_by(DictionaryReviewRecord.position)))
        ids = record_ids(records)
        for position, (stored_id, file_id) in enumerate(zip(stored, ids)):
            if stored_id != file_id:
                raise RecordImportConflict(
                    f"{source_name} record {position + 1} differs from the stored record at the same place; "
                    "the decisions file must only ever be appended to"
                )
        new = list(range(len(stored), len(records)))
        batch = ReviewImport(source_name=source_name, source_sha256=source_sha256,
                             records_in_file=len(records), records_added=len(new))
        self.session.add(batch)
        self.session.flush()
        rows = []
        for position in new:
            record = records[position]
            kind = record.get("kind", "review")
            if kind not in RECORD_KINDS or not SENSE_ID.match(str(record.get("sense_id", ""))):
                raise RecordImportConflict(f"{source_name} record {position + 1} is not a dictionary review record")
            rows.append(self._row(position, ids[position], record, origin="import", import_id=batch.id))
        self.session.add_all(rows)
        self.session.add(AuditEvent(
            action="dictionary_reviews.records_imported", target_type="review_import", target_id=str(batch.id),
            request_id=request_id,
            event_data={"source_name": source_name, "source_sha256": source_sha256, "records_added": len(new),
                        "records_in_file": len(records), "already_stored": len(stored)}))
        self.session.flush()
        return ImportResult(len(records), len(stored), len(new), batch.id)

    # ------------------------------------------------------------------ records: web decisions

    def append_web_record(
        self,
        record: dict[str, Any],
        *,
        expected_row_version: int,
        expected_content_hash: str,
        new_status: str | None = None,
        new_review_status: str | None = None,
        actor_user_id: UUID | None = None,
        request_id: str | None = None,
    ) -> int:
        """Store one owner decision, bound to the version and content the owner saw. Returns its position.

        `new_status` and `new_review_status` are the sense's states after this decision; the state machine that
        chooses them is the caller's (RC-3). Both are applied in the same transaction, and the row version goes up
        by one."""
        kind = record.get("kind", "review")
        if kind not in RECORD_KINDS:
            raise InvalidChange("unknown record kind")
        sense_id = str(record.get("sense_id", ""))
        if not SENSE_ID.match(sense_id):
            raise InvalidChange("sense_id must look like ZD-000123 or ZS-000123")
        actor = record.get("reviewer") if kind == "review" else record.get("approver")
        if actor != self.owner_code:
            raise NotOwner("only the owner can record a decision")
        if kind != "review" and record.get("approval") != OWNER_SOLE:
            raise InvalidChange(f"an owner decision is marked {OWNER_SOLE}")
        if new_status is not None and new_status not in SENSE_STATUSES:
            raise InvalidChange("unknown sense status")
        if new_status == "published":
            raise PublishedReadOnly("the Review Center never publishes")
        if new_review_status is not None and new_review_status not in REVIEW_STATUSES:
            raise InvalidChange("unknown review status")

        self._lock()
        sense = self._locked_sense(sense_id)
        self._check_current(sense, expected_row_version, expected_content_hash)

        position = self._append_record_row(record, content_hash=expected_content_hash,
                                           expected_row_version=expected_row_version)
        if new_status is not None:
            sense.status = new_status
        if new_review_status is not None:
            sense.review_status = new_review_status
        sense.row_version = sense.row_version + 1
        self.session.add(AuditEvent(
            actor_user_id=actor_user_id, action="dictionary.decision_recorded", target_type="dictionary_sense",
            target_id=sense_id, request_id=request_id,
            event_data={"kind": kind, "position": position, "content_hash": expected_content_hash,
                        "row_version": sense.row_version, "status": sense.status, "review_status": sense.review_status}))
        self.session.flush()
        return position

    # ------------------------------------------------------------------ edits and revisions

    def edit_sense(
        self,
        sense_id: str,
        changes: Mapping[str, Any],
        *,
        expected_row_version: int,
        expected_content_hash: str,
        reason: str | None = None,
        actor_user_id: UUID | None = None,
        request_id: str | None = None,
        now: datetime | None = None,
    ) -> DictionaryRevision:
        """Change allow-listed fields of a sense, write a revision, and put the sense back in review.

        Any earlier approval no longer matches the content hash, so it is stale. The imported `raw` data is never
        modified. A change to the Zomi also writes the owner's `revision` record, so the existing review contract
        sees it."""
        unknown = sorted(set(changes) - set(EDITABLE_FIELDS))
        if unknown:
            # Field names come from the caller and are not echoed back.
            raise InvalidChange(f"{len(unknown)} field(s) cannot be edited; the editable fields are {', '.join(EDITABLE_FIELDS)}")
        if not changes:
            raise InvalidChange("nothing to change")

        self._lock()
        sense = self._locked_sense(sense_id)
        if sense.status == "published":
            raise PublishedReadOnly("a published sense is read-only in the Review Center")
        self._check_current(sense, expected_row_version, expected_content_hash)

        before = self.sense_snapshot(sense_id)
        self._apply(sense, changes)
        self.session.flush()
        after = self.sense_snapshot(sense_id)
        fields = sorted(
            [f for f in SCALAR_FIELDS if before["sense"][f] != after["sense"][f]]
            + [f for f in ("equivalents", "examples") if before[f] != after[f]])
        if not fields:
            raise InvalidChange("the change does not alter the sense")

        hash_before, hash_after = content_hash(before), content_hash(after)
        number = (self.session.scalar(
            select(func.coalesce(func.max(DictionaryRevision.revision_no), 0)).where(
                DictionaryRevision.target_type == "sense", DictionaryRevision.target_id == sense_id)) or 0) + 1
        revision = DictionaryRevision(
            target_type="sense", target_id=sense_id, revision_no=number, changed_fields=fields,
            before={f: before["sense"][f] for f in fields if f in SCALAR_FIELDS}
            | {f: before[f] for f in fields if f in ("equivalents", "examples")},
            after={f: after["sense"][f] for f in fields if f in SCALAR_FIELDS}
            | {f: after[f] for f in fields if f in ("equivalents", "examples")},
            content_hash_before=hash_before, content_hash_after=hash_after, actor_code=self.owner_code,
            actor_user_id=actor_user_id, reason=_clean(reason, "reason"), request_id=request_id)
        self.session.add(revision)

        sense.status = "in_review"
        sense.review_status = "in_review"
        sense.row_version = sense.row_version + 1
        self.session.flush()

        stamp = utc_stamp(now)
        if zomi_text(before) != zomi_text(after):
            record = {"kind": "revision", "sense_id": sense_id, "before": zomi_text(before), "after": zomi_text(after),
                      "proposed_by": [self.owner_code], "approver": self.owner_code, "approval": OWNER_SOLE,
                      "approved_on": stamp[:10], "recorded_at": stamp, "batch": "web", "notes": ""}
            self._append_record_row(record, content_hash=hash_after, expected_row_version=sense.row_version)
        self.session.add(AuditEvent(
            actor_user_id=actor_user_id, action="dictionary.sense_edited", target_type="dictionary_sense",
            target_id=sense_id, request_id=request_id,
            event_data={"revision_no": number, "changed_fields": fields, "content_hash_before": hash_before,
                        "content_hash_after": hash_after, "row_version": sense.row_version}))
        self.session.flush()
        return revision

    # ------------------------------------------------------------------ internals

    def _lock(self) -> None:
        self.session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": RECORD_LOCK_KEY})

    def _locked_sense(self, sense_id: str) -> DictionarySense:
        sense = self.session.scalars(
            select(DictionarySense).where(DictionarySense.id == sense_id).with_for_update()).first()
        if sense is None:
            raise UnknownTarget("no such sense")
        return sense

    def _check_current(self, sense: DictionarySense, expected_row_version: int, expected_hash: str) -> None:
        if sense.row_version != expected_row_version:
            raise ReviewConflict("the sense changed since you opened it")
        if content_hash(self.sense_snapshot(sense.id)) != expected_hash:
            raise StaleDecision("the sense content changed since you opened it")

    def _row(self, position: int, record_id: str, record: dict[str, Any], *, origin: str, import_id: UUID | None,
             content_hash: str | None = None, expected_row_version: int | None = None) -> DictionaryReviewRecord:
        kind = record.get("kind", "review")
        is_review = kind == "review"
        return DictionaryReviewRecord(
            position=position, record_id=record_id, import_id=import_id, origin=origin, kind=kind,
            sense_id=record["sense_id"], actor_code=record["reviewer"] if is_review else record["approver"],
            decided_on=record["reviewed_on"] if is_review else record["approved_on"], batch=record.get("batch"),
            content_hash=content_hash, expected_row_version=expected_row_version, record=record)

    def _append_record_row(self, record: dict[str, Any], *, content_hash: str, expected_row_version: int) -> int:
        earlier = self.session.scalar(select(func.count()).select_from(DictionaryReviewRecord).where(
            DictionaryReviewRecord.record == record))
        record_id = hashlib.sha256(f"{canonical(record)}\0{earlier}".encode("utf-8")).hexdigest()
        position = self.session.scalar(select(func.coalesce(func.max(DictionaryReviewRecord.position) + 1, 0)))
        self.session.add(self._row(position, record_id, record, origin="web", import_id=None,
                                   content_hash=content_hash, expected_row_version=expected_row_version))
        return position

    def _apply(self, sense: DictionarySense, changes: Mapping[str, Any]) -> None:
        for field in SCALAR_FIELDS:
            if field in changes:
                value = _clean(changes[field], field)
                if field == "usage_tier" and value is not None and not re.fullmatch(r"[A-Z0-9]{1,2}", value):
                    raise InvalidChange("usage_tier must be one or two capital letters or digits")
                setattr(sense, field, value)
        if "equivalents" in changes:
            rows = self._list(changes["equivalents"], "equivalents")
            self.session.execute(delete(DictionaryEquivalent).where(DictionaryEquivalent.sense_id == sense.id))
            counters: dict[str, int] = {}
            for item in rows:
                language, kind = item.get("language"), item.get("kind", "equivalent")
                if language not in EQUIVALENT_LANGUAGES or kind not in EQUIVALENT_KINDS:
                    raise InvalidChange("an equivalent needs a language (ctd or my) and a kind (equivalent or gloss)")
                counters[language] = counters.get(language, 0) + 1
                self.session.add(DictionaryEquivalent(
                    sense_id=sense.id, language=language, kind=kind, position=counters[language],
                    text=_clean(item.get("text"), "equivalent text", required=True)))
        if "examples" in changes:
            rows = self._list(changes["examples"], "examples")
            self.session.execute(delete(DictionaryExample).where(DictionaryExample.sense_id == sense.id))
            counters = {}
            for item in rows:
                kind = item.get("kind", "example")
                if kind not in EXAMPLE_KINDS:
                    raise InvalidChange("an example kind is example or phrase")
                english, ctd = _clean(item.get("english"), "example"), _clean(item.get("ctd"), "example")
                if english is None and ctd is None:
                    raise InvalidChange("an example needs English or Zomi text")
                counters[kind] = counters.get(kind, 0) + 1
                self.session.add(DictionaryExample(
                    sense_id=sense.id, kind=kind, position=counters[kind], english=english, ctd=ctd))

    @staticmethod
    def _list(value: Any, name: str) -> list[Mapping[str, Any]]:
        if not isinstance(value, list) or not all(isinstance(item, Mapping) for item in value) or len(value) > 100:
            raise InvalidChange(f"{name} must be a list of at most 100 objects")
        return value

