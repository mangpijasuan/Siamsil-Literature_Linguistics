# Quality Operator QO-1 foundation: metering, spending caps, provenance, tenant scope

Status: **Built — development only.** Milestone **QO-1** of [QUALITY_OPERATOR_ARCHITECTURE.md](QUALITY_OPERATOR_ARCHITECTURE.md), step 1 and part of step 3 (typed schemas and the budget/metering layer). The provider adapter, the admin endpoints and the Review Center integration are **not built**. It implements the owner-approved requirements `SI-GOV-001`, `SI-GOV-002`, `SI-ECO-001` and `SI-ECO-002` ([intelligence/07](intelligence/07-gated-amendment-v1-1.md)) as library code only.

**Disabled by default** (`SIAMSIL_QUALITY_OPERATOR_ENABLED=false`). It is not imported by `main.py`, adds no route, makes no network call, ships no provider adapter and contains no real price. Nothing in production behaviour changes.

## What exists (`backend/quality_operator/`)

| Module | Purpose |
|---|---|
| `schemas.py` | Typed `Scope` (tenant and user), `PriceCard`, `TokenUsage`, `Provenance`, `UsageEvent`, and the refusal exceptions. Money is integer micro-USD. |
| `pricing.py` | `PriceBook`: cost from a dated price card, rounded **up**. An unknown model has no price and is refused. |
| `budget.py` | `BudgetPolicy`: per-request, per-user daily and monthly, per-tenant monthly, system daily and monthly caps, plus input/output token limits. **Every limit is required and positive**, and they must be consistent, so a missing limit cannot mean unlimited. |
| `ledger.py` | Append-only usage ledger (`InMemoryLedger` for tests, `SqliteLedger` for a durable file). Check-and-reserve is atomic (`BEGIN IMMEDIATE`). Update and delete are blocked by trigger. Reads are scoped to one tenant. |
| `guard.py` | `SpendGuard`: disabled check, input validation, rights check, worst-case reservation, provider call through a provider-independent `Provider` protocol, settlement, provenance. |

## How a call is controlled

1. Refused unless enabled, with a non-empty prompt and purpose, `max_output_tokens` within policy and the prompt within the input limit.
2. Every source whose text is in the prompt must be cleared for `external_llm` in `data/rights.json` (`external_llm_rights_check`, default deny; unknown means no).
3. **Worst-case cost** (estimated input plus the full `max_output_tokens`) is **reserved** against all six limits atomically. Over any limit: refused, audited as `refused`, provider never called.
4. The provider is called; its reported tokens are metered. If it reports none, tokens are **estimated and flagged `estimated`**.
5. The reservation is settled at true cost. If true cost exceeds the reservation the event is marked `overrun`, the true cost is recorded, and later calls see it.
6. A provider error is settled at the estimated **input** cost only (an assumption; reconcile with the provider's own usage report, `SI-ECO-001`).

Fail closed: no price card, an unreadable ledger, an invalid policy, a missing tenant or user, an uncleared source: **refuse**. A reservation that was never settled (a crash) keeps counting at its worst case.

## What is stored

Only hashes, token counts, costs, tenant, user, provider, model, outcome and timestamps. **Never the prompt or the output** (a test greps the database file for marker strings). `Provenance` records provider, model and version, prompt revision, input and output SHA-256, purpose, the terms-review reference (`SI-PRV-001`), retention class and delete date, and the knowledge class (`C_third_party_ai`). `training_eligible` is always `False`.

## Acceptance evidence (`backend/tests/test_quality_operator_foundation.py`, 25 tests, synthetic data and mocks, sockets blocked)

| Criterion | Test |
|---|---|
| Disabled by default; disabled means no provider call and no ledger write | `DisabledByDefault` |
| Cost is integer micro-USD from reported tokens; estimated usage is flagged; rounding up | `Metering` |
| No raw text stored | `test_raw_prompt_and_output_are_never_stored` |
| Per-request, per-user daily/monthly, system caps enforced; reset at midnight and month end | `HardCaps` |
| Concurrent reservations cannot exceed a cap | `test_concurrent_reservations_never_exceed_the_cap` |
| Unknown price, unavailable ledger, incomplete policy refuse | `FailClosed` |
| Tenant isolation of reads; one tenant's spend never reduces another's user cap; append-only | `TenantIsolationAndAudit` |
| Provenance validation; uncleared or unknown sources refused; blocked corpus refused by the real register | `ProvenanceAndRights` |

## Limits and assumptions (read before relying on it)

- **Not a tenant system.** The caller supplies the `Scope`. The application has no tenant model or billing yet, so this does not isolate customers by itself; it gives every stored record and read a mandatory tenant scope. `SI-GOV-002` stays **Not built** at application level.
- **SQLite ledger is a single-file store.** A PostgreSQL ledger (QO-1 schemas "to PostgreSQL") is a later step and needs a migration, which this PR does not add.
- **The token estimate is crude** (one token per three UTF-8 bytes, rounded up). It only sizes the worst-case reservation; settled cost uses provider-reported tokens when given.
- **Prices are configuration.** No price is shipped. A price card must cite the dated review record where it was read.
- **No reconciliation job yet** against a provider's usage report, and no alerting.
- Provider calls remain impossible from this code: there is no adapter. `backend/services/hosted_mt.py` (development-only) is untouched and does not use this guard.

## Readiness (updates the matrix in [intelligence/08](intelligence/08-capability-readiness-matrix.md))

| Capability | State |
|---|---|
| Typed provenance and usage schemas | Built — development only |
| Provider-independent token metering; provider-level cost accounting (by provider and model) | Built — development only |
| Per-request, per-user, system-wide caps; fail-closed controls; usage audit trail | Built — development only |
| Tenant scoping of stored data | Built — development only (library level); application tenant model **Not built** |
| Provider adapter, admin endpoints, reconciliation, PostgreSQL ledger | Not built |

## Runbook (development)

```bash
python3 -m unittest backend.tests.test_quality_operator_foundation
```

No configuration is needed to run it. To experiment, build a `PriceBook` with synthetic cards, a `BudgetPolicy` and an `InMemoryLedger`, and pass a mock provider to `SpendGuard.call`. Keep `SIAMSIL_QUALITY_OPERATOR_ENABLED` unset in every deployed environment.
