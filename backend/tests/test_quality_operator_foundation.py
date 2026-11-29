"""QO-1 foundation: metering, hard caps, fail-closed controls, provenance, audit trail and tenant isolation.

Synthetic data and mocked providers only. No network (sockets are blocked), no real prices, no real provider."""
from __future__ import annotations

import socket
import sqlite3
import sys
import tempfile
import threading
import unittest
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from quality_operator.budget import BudgetPolicy  # noqa: E402
from quality_operator.guard import (CallSpec, ProviderResult, SpendGuard, estimate_tokens,  # noqa: E402
                                    external_llm_rights_check)
from quality_operator.ledger import InMemoryLedger, SqliteLedger  # noqa: E402
from quality_operator.pricing import PriceBook  # noqa: E402
from quality_operator.schemas import (BudgetExceeded, ControlUnavailable, Disabled, InvalidInput,  # noqa: E402
                                      PriceCard, Provenance, RetentionClass, RightsRefused, Scope, TokenUsage)

# Synthetic price: 1 micro-USD per token in and 2 per token out (1,000,000 and 2,000,000 per million tokens).
CARD = PriceCard("mock", "m1", 1_000_000, 2_000_000, "2026-01-01", "synthetic test record")
POLICY = BudgetPolicy(per_request_micro_usd=500, per_user_daily_micro_usd=1_000, per_user_monthly_micro_usd=3_000,
                      per_tenant_monthly_micro_usd=5_000, system_daily_micro_usd=2_500, system_monthly_micro_usd=8_000,
                      max_input_tokens=400, max_output_tokens=100)
ALICE, BOB, OTHER = Scope("t1", "alice"), Scope("t1", "bob"), Scope("t2", "carol")
T0 = datetime(2026, 3, 10, 12, 0, tzinfo=timezone.utc)


class MockProvider:
    name = "mock"

    def __init__(self, text: str = "synthetic output", usage: TokenUsage | None = TokenUsage(10, 20), fail: bool = False):
        self.calls, self.text, self.usage, self.fail = 0, text, usage, fail

    def complete(self, request):
        self.calls += 1
        if self.fail:
            raise RuntimeError("provider down")
        return ProviderResult(self.text, self.usage, "mock-2026-01")


def spec(scope: Scope = ALICE, prompt: str = "x" * 30, max_out: int = 20, **over) -> CallSpec:
    base = dict(scope=scope, model="m1", prompt=prompt, purpose="application_qa", prompt_revision="r1",
                terms_review_ref="SYNTHETIC-REVIEW-1", max_output_tokens=max_out)
    base.update(over)
    return CallSpec(**base)


def make(ledger=None, enabled=True, policy=POLICY, rights=lambda ids: None, now=lambda: T0, cards=(CARD,)):
    ledger = ledger if ledger is not None else InMemoryLedger()
    return SpendGuard(enabled=enabled, ledger=ledger, prices=PriceBook(list(cards)), policy=policy,
                      rights_check=rights, now=now), ledger


class NoNetwork(unittest.TestCase):
    def setUp(self) -> None:
        patcher = patch.object(socket.socket, "connect", side_effect=AssertionError("network used"))
        patcher.start()
        self.addCleanup(patcher.stop)


class DisabledByDefault(NoNetwork):
    def test_the_setting_defaults_to_off(self) -> None:
        from settings import Settings
        self.assertFalse(Settings(_env_file=None).quality_operator_enabled)

    def test_a_disabled_guard_neither_calls_the_provider_nor_writes_the_ledger(self) -> None:
        guard, ledger = make(enabled=False)
        provider = MockProvider()
        with self.assertRaises(Disabled):
            guard.call(provider, spec())
        self.assertEqual(provider.calls, 0)
        self.assertEqual(ledger.events_for(ALICE), [])


class Metering(NoNetwork):
    def test_cost_is_integer_micro_usd_from_reported_tokens(self) -> None:
        guard, ledger = make()
        result = guard.call(MockProvider(usage=TokenUsage(10, 20)), spec())
        self.assertEqual(result.cost_micro_usd, 10 * 1 + 20 * 2)
        self.assertEqual([e.kind for e in ledger.events_for(ALICE)], ["reserved", "settled"])
        settled = ledger.events_for(ALICE)[-1]
        self.assertEqual((settled.input_tokens, settled.output_tokens, settled.estimated), (10, 20, False))

    def test_missing_provider_usage_is_estimated_and_flagged(self) -> None:
        guard, ledger = make()
        result = guard.call(MockProvider(usage=None, text="abcdef"), spec(prompt="y" * 30))
        self.assertTrue(result.usage.estimated)
        self.assertEqual(result.usage.input_tokens, estimate_tokens("y" * 30))
        self.assertTrue(ledger.events_for(ALICE)[-1].estimated)

    def test_cost_rounds_up_so_a_cap_is_never_undercounted(self) -> None:
        book = PriceBook([PriceCard("mock", "m1", 1, 1, "2026-01-01", "synthetic")])
        self.assertEqual(book.cost("mock", "m1", TokenUsage(1, 0)), 1)

    def test_raw_prompt_and_output_are_never_stored(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "usage.sqlite"
            guard, _ = make(ledger=SqliteLedger(path))
            guard.call(MockProvider(text="SECRET_OUTPUT_MARKER"), spec(prompt="SECRET_PROMPT_MARKER " * 3))
            raw = path.read_bytes()
            self.assertNotIn(b"SECRET_PROMPT_MARKER", raw)
            self.assertNotIn(b"SECRET_OUTPUT_MARKER", raw)

    def test_provider_error_bills_the_input_only_and_re_raises(self) -> None:
        guard, ledger = make()
        with self.assertRaises(RuntimeError):
            guard.call(MockProvider(fail=True), spec(prompt="z" * 30))
        last = ledger.events_for(ALICE)[-1]
        self.assertEqual((last.kind, last.outcome, last.output_tokens), ("settled", "provider_error", 0))
        self.assertEqual(last.amount_micro_usd, estimate_tokens("z" * 30))


class HardCaps(NoNetwork):
    def test_a_request_over_the_per_request_cap_is_refused_before_the_provider_and_audited(self) -> None:
        guard, ledger = make()
        provider = MockProvider()
        # 300 chars = 100 input tokens; worst case 100 + 2 x 100 = 300 is under 500, so ask for a bigger one:
        with self.assertRaises(BudgetExceeded) as raised:
            guard.call(provider, spec(prompt="x" * 1_200, max_out=100))  # 400 in + 200 out = 600 > 500
        self.assertEqual(raised.exception.scope, "per-request")
        self.assertEqual(provider.calls, 0)
        self.assertEqual([e.kind for e in ledger.events_for(ALICE)], ["refused"])
        self.assertEqual(ledger.events_for(ALICE)[0].outcome, "BudgetExceeded")

    def test_per_user_daily_cap_counts_settled_spend(self) -> None:
        guard, _ = make()
        provider = MockProvider(usage=TokenUsage(100, 200))  # 100 + 400 = 500 each
        guard.call(provider, spec())
        guard.call(provider, spec())
        with self.assertRaises(BudgetExceeded) as raised:  # 1,000 is spent: the cap is reached
            guard.call(provider, spec())
        self.assertEqual(raised.exception.scope, "per-user daily")

    def test_daily_caps_reset_at_midnight_but_monthly_caps_do_not(self) -> None:
        clock = {"now": T0}
        guard, _ = make(now=lambda: clock["now"])
        provider = MockProvider(usage=TokenUsage(100, 200))
        guard.call(provider, spec())
        guard.call(provider, spec())  # alice has used her 1,000 daily
        with self.assertRaises(BudgetExceeded) as same_day:
            guard.call(provider, spec())
        self.assertEqual(same_day.exception.scope, "per-user daily")
        clock["now"] = datetime(2026, 3, 11, 9, 0, tzinfo=timezone.utc)
        guard.call(provider, spec())  # a new day: allowed
        guard.call(provider, spec())  # 2,000 this month
        clock["now"] = datetime(2026, 3, 12, 9, 0, tzinfo=timezone.utc)
        guard.call(provider, spec())
        guard.call(provider, spec())  # 3,000 this month: alice's monthly cap
        clock["now"] = datetime(2026, 3, 13, 9, 0, tzinfo=timezone.utc)
        with self.assertRaises(BudgetExceeded) as monthly:
            guard.call(provider, spec())
        self.assertEqual(monthly.exception.scope, "per-user monthly")
        clock["now"] = datetime(2026, 4, 1, 9, 0, tzinfo=timezone.utc)
        guard.call(provider, spec())  # a new month: allowed

    def test_system_wide_cap_counts_every_tenant(self) -> None:
        guard, _ = make()
        provider = MockProvider(usage=TokenUsage(100, 200))
        for scope in (ALICE, BOB, OTHER, Scope("t3", "dave"), Scope("t4", "erin")):  # 5 x 500 = the system daily cap
            guard.call(provider, spec(scope))
        with self.assertRaises(BudgetExceeded) as raised:
            guard.call(provider, spec(Scope("t5", "frank")))
        self.assertEqual(raised.exception.scope, "system daily")

    def test_overrun_is_recorded_at_true_cost_and_counts_against_the_cap(self) -> None:
        guard, ledger = make()
        guard.call(MockProvider(usage=TokenUsage(400, 100)), spec(prompt="x" * 30, max_out=20))  # reserved 50, billed 600
        settled = ledger.events_for(ALICE)[-1]
        self.assertEqual((settled.outcome, settled.amount_micro_usd), ("overrun", 400 + 200))
        with self.assertRaises(BudgetExceeded):  # 600 spent, a 500 reservation would pass the 1,000 daily cap
            guard.call(MockProvider(), spec(prompt="x" * 1_200, max_out=70))

    def test_limits_on_input_and_output_size(self) -> None:
        guard, _ = make()
        with self.assertRaises(InvalidInput):
            guard.call(MockProvider(), spec(prompt="x" * 3_000))
        with self.assertRaises(InvalidInput):
            guard.call(MockProvider(), spec(max_out=101))


class FailClosed(NoNetwork):
    def test_a_model_with_no_price_is_refused(self) -> None:
        guard, _ = make()
        provider = MockProvider()
        with self.assertRaises(ControlUnavailable):
            guard.call(provider, replace(spec(), model="unpriced"))
        self.assertEqual(provider.calls, 0)

    def test_an_unavailable_ledger_refuses_the_call(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ledger = SqliteLedger(Path(tmp) / "usage.sqlite")
            guard, _ = make(ledger=ledger)
            ledger.path = tmp  # a directory cannot be opened as a database
            provider = MockProvider()
            with self.assertRaises(ControlUnavailable):
                guard.call(provider, spec())
            self.assertEqual(provider.calls, 0)

    def test_a_budget_policy_cannot_leave_a_limit_unset_or_inconsistent(self) -> None:
        for bad in ({"per_request_micro_usd": 0}, {"system_daily_micro_usd": -1}, {"max_output_tokens": True},
                    {"per_request_micro_usd": 2_000}, {"system_daily_micro_usd": 9_000}):
            with self.assertRaises(InvalidInput, msg=str(bad)):
                replace(POLICY, **bad)
        with self.assertRaises(TypeError):
            BudgetPolicy(per_request_micro_usd=1)  # type: ignore[call-arg]

    def test_concurrent_reservations_never_exceed_the_cap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ledger = SqliteLedger(Path(tmp) / "usage.sqlite")
            guard, _ = make(ledger=ledger)
            outcomes: list[str] = []
            lock = threading.Lock()

            def work() -> None:
                try:
                    guard.call(MockProvider(usage=TokenUsage(100, 100)), spec(ALICE, prompt="x" * 300, max_out=100))
                    result = "ok"
                except BudgetExceeded:
                    result = "refused"
                with lock:
                    outcomes.append(result)

            threads = [threading.Thread(target=work) for _ in range(8)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            # each reservation is 100 + 200 = 300; the per-user daily cap of 1,000 admits three
            self.assertEqual(outcomes.count("ok"), 3)
            self.assertEqual(outcomes.count("refused"), 5)


class TenantIsolationAndAudit(NoNetwork):
    def test_a_tenant_reads_only_its_own_events(self) -> None:
        guard, ledger = make()
        guard.call(MockProvider(), spec(ALICE))
        guard.call(MockProvider(), spec(OTHER))
        self.assertTrue(ledger.events_for(ALICE))
        self.assertTrue(all(e.tenant_id == "t1" for e in ledger.events_for(ALICE)))
        self.assertTrue(all(e.tenant_id == "t2" for e in ledger.events_for(OTHER)))
        self.assertEqual(ledger.events_for(Scope("t3", "nobody")), [])

    def test_sqlite_ledger_isolates_tenants_and_is_append_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "usage.sqlite"
            ledger = SqliteLedger(path)
            guard, _ = make(ledger=ledger)
            guard.call(MockProvider(), spec(ALICE))
            guard.call(MockProvider(), spec(OTHER))
            self.assertEqual({e.tenant_id for e in ledger.events_for(ALICE)}, {"t1"})
            db = sqlite3.connect(path)
            try:
                with self.assertRaises(sqlite3.DatabaseError):
                    db.execute("update usage_events set amount_micro_usd = 0")
                with self.assertRaises(sqlite3.DatabaseError):
                    db.execute("delete from usage_events")
            finally:
                db.close()

    def test_one_tenants_spend_never_reduces_anothers_user_cap(self) -> None:
        guard, _ = make()
        provider = MockProvider(usage=TokenUsage(100, 200))
        guard.call(provider, spec(OTHER))
        guard.call(provider, spec(OTHER))
        guard.call(provider, spec(ALICE))  # alice has her own per-user allowance

    def test_a_scope_needs_a_tenant_and_a_user(self) -> None:
        for args in (("", "u"), ("t", " "), ("t" * 200, "u")):
            with self.assertRaises(InvalidInput):
                Scope(*args)


class ProvenanceAndRights(NoNetwork):
    def test_provenance_records_hashes_never_text_and_is_never_training_eligible(self) -> None:
        guard, _ = make()
        provenance = guard.call(MockProvider(), spec(prompt="p" * 30)).provenance
        self.assertEqual(len(provenance.input_hash), 64)
        self.assertEqual((provenance.provider, provenance.model, provenance.model_version, provenance.purpose),
                         ("mock", "m1", "mock-2026-01", "application_qa"))
        self.assertFalse(provenance.training_eligible)
        self.assertEqual(provenance.knowledge_class.value, "C_third_party_ai")

    def test_provenance_validation(self) -> None:
        good = dict(provider="a", model="b", model_version="c", prompt_revision="d", input_hash="0" * 64,
                    output_hash="1" * 64, purpose="e", terms_review_ref="f", retention_class=RetentionClass.AUDIT,
                    delete_after=None)
        Provenance(**good)
        for bad in ({"input_hash": "short"}, {"terms_review_ref": " "}, {"retention_class": RetentionClass.SHORT}):
            with self.assertRaises(InvalidInput):
                Provenance(**{**good, **bad})

    def test_uncleared_sources_are_refused_before_any_reservation(self) -> None:
        def deny(ids):
            if ids:
                raise RightsRefused("not cleared")

        guard, ledger = make(rights=deny)
        provider = MockProvider()
        with self.assertRaises(RightsRefused):
            guard.call(provider, spec(source_ids=("parallel_corpus",)))
        self.assertEqual(provider.calls, 0)
        self.assertEqual([e.kind for e in ledger.events_for(ALICE)], ["refused"])

    def test_the_real_rights_register_denies_the_blocked_corpus_for_external_llm(self) -> None:
        from services import rights_policy
        check = external_llm_rights_check(rights_policy.load_rights())
        with self.assertRaises(RightsRefused):
            check(("parallel_corpus",))
        with self.assertRaises(RightsRefused):
            check(("no_such_source",))  # unknown means no
        check(())  # a prompt with no corpus text needs no clearance


if __name__ == "__main__":
    unittest.main()
