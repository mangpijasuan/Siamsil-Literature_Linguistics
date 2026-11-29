# Siamsil Intelligence — capability and readiness matrix

Status: **DRAFT.** Repository-backed: every "evidence" path was checked to exist on `main` (da8ba7f) when this was written. Absence is recorded too ("no match" means a search of the repository found nothing). This matrix describes the repository, not intentions.

## States (each capability has exactly one)

| State | Meaning |
|---|---|
| **Proposed** | Described in a document; no code, schema or decision record. |
| **Not built** | Required by this plan; nothing exists, and it is not yet only a proposal in another document. |
| **Built — development only** | Code exists and runs in development or tests; not verified for production use, or deliberately guarded off outside development. |
| **Verified** | Built, covered by tests that fail when the behaviour breaks, and exercised on real data or a real environment, with the result recorded. Not the same as production ready. |
| **Production ready** | Verified, deployed under an approved release, with monitoring and rollback. **Nothing in this matrix is in this state.** |
| **Deferred** | Deliberately postponed by the owner's instruction; not scheduled. |
| **Blocked** | Cannot proceed until a named external condition (usually rights) is met. |

## A. Existing foundations

| Capability | State | Evidence in the repository | Gap before the next state |
|---|---|---|---|
| Rights register and per-use policy (`display`, `train`, `redistribute`, `commercial`, `retrieval`, `external_llm` …) | **Verified** | `data/rights.json`, `backend/services/rights_policy.py`, `ml_pipeline/scripts/rights_policy.py`, `docs/RIGHTS_POLICY.md`, `docs/DATA_RIGHTS.md` | Not production-deployed as a runtime gate for AI calls; `external_llm` use is registered but no code path calls an external model in production. |
| Data governance checks (registry, data-repo, exports, release, leakage) | **Verified** | `ml_pipeline/scripts/data_governance.py`, `data/governance.json` (owner_review: pending), `docs/DATA_GOVERNANCE.md` | Owner approval of `governance.json`; private-repo workflow not enabled. |
| Release contract (schema 2) and staging drill | **Built — development only** | `backend/scripts/release_contract.py`, `backend/scripts/staging_drill.py`, `docs/DATA_RELEASES.md`, `docs/RELEASE_VERIFICATION.md` | First schema-2 release not approved or run in production. |
| Deterministic lookup (exact translation / dictionary) | **Built — development only** | `backend/tests/test_translate_exact_lookup.py`, `backend/routers/ai.py` (retrieval-only, "no generated Zomi") | Not production-verified under an approved release; dictionary senses are unreviewed (50,282). |
| Per-client request rate limiting | **Built — development only** | `backend/rate_limit.py` | Limits request rate only. It does not meter tokens or spend. |
| Development-only hosted translation adapter (single provider) | **Built — development only** | `backend/services/hosted_mt.py`, `backend/settings.py`, `backend/tests/test_experimental_mt.py`, `docs/EXPERIMENTAL_TRANSLATION.md` | Guarded by serving clearance; not a gateway; no metering, no caps beyond a per-call `max_output_tokens` value. |
| Experimental MT serving guard | **Verified** | `backend/tests/test_experimental_mt.py`, `docs/EXPERIMENTAL_TRANSLATION.md` | Serving only for development; model weights are non-commercial. |
| Cleared-only dataset export and training scripts | **Built — development only** | `ml_pipeline/scripts/export_datasets.py`, `ml_pipeline/scripts/train_mt.py`, `ml_pipeline/scripts/mt_eval.py` | No commercially cleared Zomi data; trained models are non-commercial (see [01](01-architecture-audit.md)). |
| Evaluation-set tooling | **Built — development only** | `ml_pipeline/scripts/eval_set.py`, `docs/EVALUATION_SET.md`, `docs/EVALUATION_WORKPLAN.md` | No frozen human-reviewed set exists; a 70-sentence unreviewed draft only ([02](02-data-readiness.md)). |
| Human review workflow for Zomi corrections | **Built — development only** | `docs/REVIEW_CENTER_GOVERNANCE.md`, `ml_pipeline/scripts/dictionary_reviews.py`, `ml_pipeline/scripts/corpus_reviews.py`, `backend/reviews/` | Owner is the sole approver; further alignment of two-person wording is a separate planned change. |

## B. Capabilities of this amendment

| Capability | ID | State | Evidence (what exists) | Needs first |
|---|---|---|---|---|
| AI output provenance, licensing, retention | SI-GOV-001 | **Built — development only** | `backend/quality_operator/schemas.py` (`Provenance`), `backend/tests/test_quality_operator_foundation.py`; [QUALITY_OPERATOR_FOUNDATION.md](../QUALITY_OPERATOR_FOUNDATION.md). Disabled by default, not wired to any route | Provider reviews (SI-PRV-001); persistence of provenance beside outputs |
| Customer and tenant data isolation | SI-GOV-002 | **Not built** | Application: no tenant model (`docs/IDENTITY_AND_AUTHORIZATION.md` covers identity only). Library level: a mandatory `Scope` and tenant-scoped ledger reads exist in `backend/quality_operator/` (tests: `TenantIsolationAndAudit`) | Application tenant model; isolation tests for every store, cache and index that holds customer content |
| Token metering and provider cost accounting | SI-ECO-001 | **Built — development only** | `backend/quality_operator/pricing.py`, `ledger.py`, `guard.py`; tests in `test_quality_operator_foundation.py`; no real prices shipped | Reconciliation against a provider's usage report; PostgreSQL ledger |
| Hard per-request, per-user, system-wide spending limits | SI-ECO-002 | **Built — development only** | `backend/quality_operator/budget.py`, `guard.py` (fail-closed, atomic reservation); `backend/rate_limit.py` is rate only | Alerting; owner-approved limit values; production ledger |
| Exact-match cache with measurement | SI-CCH-001 | **Proposed** | `docs/TRANSLATION_COST_PLAN.md` (draft; "measure hit rate first"); no cache code; assessment and a read-only repeat-rate report exist (`docs/CACHE_FEASIBILITY.md`, `ml_pipeline/scripts/repeat_rate_report.py`) but nothing has been measured | SI-GOV-001/002; request-log measurement |
| Human-approved knowledge repository | SI-KNW-001 | **Proposed** | Review workflow above covers dictionary and corpus review records; no repository for approved AI answers | SI-GOV-001; Review Center (QO-2) |
| Quality-to-cost benchmarking | SI-EVAL-001 | **Not built** | Evaluation tooling above; no frozen sets, no cost fields in evaluation output | Frozen sets; SI-ECO-001 |
| Provider commercial/privacy/DPA reviews | SI-PRV-001 | **Not built** (requirements written in [09](09-provider-and-model-verification.md); every provider unverified) | `QUALITY_OPERATOR_ARCHITECTURE.md` §4 states the requirement; no completed provider record; provider terms pages not reachable from the build environment | Owner-chosen provider list |
| RAG evaluation on authorised sources | SI-RAG-001 | **Proposed** | `docs/TRANSLATION_COST_PLAN.md` lists RAG as a lever; `retrieval` use exists in `rights.json` (for example `bible_web`: `retrieval` cleared); no retrieval pipeline or evaluation | Frozen sets; authorised source list |

## C. Deferred, demonstrated-need and blocked

| Capability | State | Evidence | Condition |
|---|---|---|---|
| Multi-provider AI gateway | **Deferred** | One passing mention in docs; no code | [07](07-gated-amendment-v1-1.md) §8 |
| Cost-aware model routing | **Deferred** | "model routing": no match in the repository | §8 |
| Semantic caching | **Deferred** | "semantic cache": no match in the repository | §8 |
| Subscription and profitability engine | **Deferred** | `docs/PRO_PLAN.md`, `docs/PRO_BUDGET.md`, QO-3 are plans only; billing has no code | §8 |
| Redis | **Deferred** (requires demonstrated need) | `docs/ARCHITECTURE.md` defers it; no Redis in code | Measured bottleneck |
| pgvector / vector store | **Deferred** (requires demonstrated need) | no match for "pgvector" anywhere in the repository | SI-RAG-001 result |
| Commercially licensed open-weight models; local + cloud inference | **Deferred** | `docs/intelligence/03-model-comparison.md`: one candidate's licence verified as a lead hypothesis; most licences unverified (host unreachable) | Licence review, tokenizer measurement, cleared data |
| Proprietary Zomi model training | **Blocked** | 0 records cleared for `commercial`; Gemini-generated corpus `blocked` in `data/rights.json`; `docs/OWN_MODEL_PLAN.md`; [06](06-roadmap-and-go-no-go.md) gates | [07](07-gated-amendment-v1-1.md) §9 |
| Using the Gemini-generated corpus for training | **Blocked** | `data/rights.json` (`parallel_corpus`: blocked, owner's instruction 2026-11-18) | Owner decision with evidence |
| Siamsil Chat / Siamsil Intelligence as products | **Deferred** | `docs/ROADMAP.md` Phase 6, Release 4 | Phase 2 gate |

## D. How to keep this matrix honest

- A state changes only with a pull request that links the evidence (test names, report, release id).
- "Verified" needs recorded results; "Production ready" needs an approved release. Neither is claimed here for any item of section B.
- Re-run the existence check on the paths above when files move (a plain `test -e` over the listed paths is enough).
