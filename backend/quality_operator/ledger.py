"""Append-only, tenant-scoped usage ledger. The amount of a call is its latest event, so reserving, settling
and releasing never rewrite history."""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Protocol

from .budget import BudgetPolicy
from .schemas import BudgetExceeded, ControlUnavailable, Scope, UsageEvent


class Ledger(Protocol):
    def reserve(self, event: UsageEvent, policy: BudgetPolicy, day: str, month: str) -> None: ...
    def append(self, event: UsageEvent) -> None: ...
    def events_for(self, scope: Scope) -> list[UsageEvent]: ...


def _limits(policy: BudgetPolicy, event: UsageEvent, spent: dict[str, int]) -> None:
    amount = event.amount_micro_usd
    checks = (
        ("per-request", policy.per_request_micro_usd, amount),
        ("per-user daily", policy.per_user_daily_micro_usd, spent["user_day"] + amount),
        ("per-user monthly", policy.per_user_monthly_micro_usd, spent["user_month"] + amount),
        ("per-tenant monthly", policy.per_tenant_monthly_micro_usd, spent["tenant_month"] + amount),
        ("system daily", policy.system_daily_micro_usd, spent["system_day"] + amount),
        ("system monthly", policy.system_monthly_micro_usd, spent["system_month"] + amount),
    )
    for scope_name, limit, would_be in checks:
        if would_be > limit:
            raise BudgetExceeded(scope_name, limit, would_be)


def _final_amounts(events: list[UsageEvent]) -> dict[str, UsageEvent]:
    latest: dict[str, UsageEvent] = {}
    for event in events:  # events are in append order
        if event.kind != "refused":
            latest[event.call_id] = event
    return latest


def _spent(events: list[UsageEvent], event: UsageEvent, day: str, month: str) -> dict[str, int]:
    totals = {"user_day": 0, "user_month": 0, "tenant_month": 0, "system_day": 0, "system_month": 0}
    for e in _final_amounts(events).values():
        in_day, in_month = e.at.startswith(day), e.at.startswith(month)
        totals["system_day"] += e.amount_micro_usd if in_day else 0
        totals["system_month"] += e.amount_micro_usd if in_month else 0
        if e.tenant_id == event.tenant_id:
            totals["tenant_month"] += e.amount_micro_usd if in_month else 0
            if e.user_id == event.user_id:
                totals["user_day"] += e.amount_micro_usd if in_day else 0
                totals["user_month"] += e.amount_micro_usd if in_month else 0
    return totals


class InMemoryLedger:
    """For tests and development. One lock makes check-and-reserve atomic."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: list[UsageEvent] = []

    def reserve(self, event: UsageEvent, policy: BudgetPolicy, day: str, month: str) -> None:
        with self._lock:
            _limits(policy, event, _spent(self._events, event, day, month))
            self._events.append(event)

    def append(self, event: UsageEvent) -> None:
        with self._lock:
            self._events.append(event)

    def events_for(self, scope: Scope) -> list[UsageEvent]:
        with self._lock:
            return [e for e in self._events if e.tenant_id == scope.tenant_id]


class SqliteLedger:
    """Durable ledger in a local SQLite file, append-only by trigger. check-and-reserve runs in one
    BEGIN IMMEDIATE transaction, so concurrent processes cannot overspend. A PostgreSQL ledger is a later step."""

    FIELDS = ("call_id", "kind", "tenant_id", "user_id", "provider", "model", "amount_micro_usd",
              "input_tokens", "output_tokens", "estimated", "outcome", "at")

    def __init__(self, path: Path | str) -> None:
        self.path = str(path)
        self._lock = threading.Lock()
        with self._connect() as db:
            db.executescript(
                "create table if not exists usage_events (seq integer primary key autoincrement, "
                "call_id text not null, kind text not null, tenant_id text not null, user_id text not null, "
                "provider text not null, model text not null, amount_micro_usd integer not null, "
                "input_tokens integer not null, output_tokens integer not null, estimated integer not null, "
                "outcome text not null, at text not null);"
                "create index if not exists usage_tenant on usage_events (tenant_id, call_id);"
                "create trigger if not exists usage_no_update before update on usage_events "
                "begin select raise(abort, 'usage_events is append-only'); end;"
                "create trigger if not exists usage_no_delete before delete on usage_events "
                "begin select raise(abort, 'usage_events is append-only'); end;")

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            yield db
        finally:
            db.close()

    def _insert(self, db: sqlite3.Connection, event: UsageEvent) -> None:
        row = asdict(event)
        row["estimated"] = int(row["estimated"])
        db.execute(f"insert into usage_events ({','.join(self.FIELDS)}) values ({','.join('?' * len(self.FIELDS))})",
                   [row[f] for f in self.FIELDS])

    def _all(self, db: sqlite3.Connection) -> list[UsageEvent]:
        rows = db.execute(f"select {','.join(self.FIELDS)} from usage_events order by seq").fetchall()
        return [UsageEvent(**{**dict(r), "estimated": bool(r["estimated"])}) for r in rows]

    def reserve(self, event: UsageEvent, policy: BudgetPolicy, day: str, month: str) -> None:
        try:
            with self._lock, self._connect() as db:
                db.execute("begin immediate")
                try:
                    _limits(policy, event, _spent(self._all(db), event, day, month))
                    self._insert(db, event)
                except BaseException:
                    db.execute("rollback")
                    raise
                db.execute("commit")
        except sqlite3.Error as exc:
            raise ControlUnavailable(f"the usage ledger is unavailable: {exc}") from exc

    def append(self, event: UsageEvent) -> None:
        try:
            with self._lock, self._connect() as db:
                self._insert(db, event)
        except sqlite3.Error as exc:
            raise ControlUnavailable(f"the usage ledger is unavailable: {exc}") from exc

    def events_for(self, scope: Scope) -> list[UsageEvent]:
        try:
            with self._lock, self._connect() as db:
                return [e for e in self._all(db) if e.tenant_id == scope.tenant_id]
        except sqlite3.Error as exc:
            raise ControlUnavailable(f"the usage ledger is unavailable: {exc}") from exc
