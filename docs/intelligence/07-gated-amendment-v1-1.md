# Siamsil Intelligence — gated amendment v1.1 (architecture and cost optimisation)

Status: **Directions approved by the owner on 2026-11-29 (D1–D4, section 2.1); draft until merged. Documentation plus one read-only reporting script and its test; no runtime change.** Nothing here is built, integrated, deployed, purchased or approved. It adds requirements and gates to the Phase 1 plan ([README](README.md)); it is **not a new master roadmap**.

## 0. How this amendment relates to existing plans

| Existing document | What this amendment does to it |
|---|---|
| [ROADMAP.md](../ROADMAP.md) (Phases 0–6, Releases 1–5) | Changes nothing. Everything here sits under **Release 4 — Intelligence** / **Phase 6**, and is gated by the Phase 2 model gate and the Phase 5 licensing gate. Phase and release names are unchanged. |
| [QUALITY_OPERATOR_ARCHITECTURE.md](../QUALITY_OPERATOR_ARCHITECTURE.md) (QO-0 … QO-4) | Changes nothing. The Quality Operator stays a separate, proposed QA lane. Requirements below that depend on it name the QO milestone they need (QO-1 provider adapter and caps, QO-3 metering and paid usage). |
| [OWN_MODEL_PLAN.md](../OWN_MODEL_PLAN.md), [PRO_PLAN.md](../PRO_PLAN.md), [TRANSLATION_COST_PLAN.md](../TRANSLATION_COST_PLAN.md), [MOBILE_AI_ARCHITECTURE.md](../MOBILE_AI_ARCHITECTURE.md) | Not rewritten. Their numbers and prices stay as drafts. Where this amendment is stricter (hard caps, measurement before claims), this amendment applies on top. |
| [DATA_RIGHTS.md](../DATA_RIGHTS.md), [RIGHTS_POLICY.md](../RIGHTS_POLICY.md), `data/rights.json`, [DATA_GOVERNANCE.md](../DATA_GOVERNANCE.md), [DATA_RELEASES.md](../DATA_RELEASES.md), [EVALUATION_SET.md](../EVALUATION_SET.md), [REVIEW_CENTER_GOVERNANCE.md](../REVIEW_CENTER_GOVERNANCE.md) | Governing. This amendment may only be stricter than them. If a conflict is found, they win and this document is wrong. |
| Phase 1 plan "1A–1G" in [06](06-roadmap-and-go-no-go.md) | These are **work packages of the Intelligence plan**, not roadmap phases. [06](06-roadmap-and-go-no-go.md) now maps each to a ROADMAP phase. |

New identifiers added here use the prefix `SI-` and never reuse an existing identifier (Phase 0–6, Release 1–5, QO-0–QO-4, OWN_MODEL_PLAN steps).

## 1. Principles that do not change

1. The owner is the sole human reviewer, editor and final approver of Standard Zomi content. Human editorial decisions are final.
2. AI may find errors, propose corrections and prioritise review. It never approves a correction, grants a licence or invents a corpus record.
3. Never fabricate Zomi language data. Generated Zomi stays labelled as generated.
4. `data/raw/` is never modified. Public availability is not training or commercial rights.
5. The OpenAI-assisted application QA lane stays separate from Siamsil's independent model training.
6. No private corpus text goes to an external API without scoped rights, consent, access control and an authorised purpose.
7. No merge, publish, deploy or unpausing of the protected data-release workflow without explicit owner approval.

## 2. Decisions requested from the owner (one line each)

| ID | Decision | Effect if approved |
|---|---|---|
| D1 | Approve the **Approve now** requirements in section 3 as documentation requirements. | They become acceptance criteria for any later implementation PR. Nothing is built by approving them. |
| D2 | Approve RAG as **plan and evaluate only**, on authorised sources (SI-RAG-001). | A measurement design, no retrieval infrastructure and no new data flows. |
| D3 | Confirm the deferred items in section 8 stay deferred. | No work scheduled. |
| D4 | Confirm proprietary Zomi model training stays **Blocked** until the gates in section 9 are met. | Phase 1 plan unchanged. |

### 2.1 Recorded owner decisions (2026-11-29)

The project owner approved **Option A** for each decision, subject to preserving the existing architectural, governance, licensing, privacy and security requirements:

| ID | Approved option | What it means |
|---|---|---|
| D1 | **A** | The "Approve now" requirements in section 3.1 are acceptance criteria for any later implementation PR. |
| D2 | **A** | RAG is planned and evaluated only (SI-RAG-001): evaluation design, no infrastructure. |
| D3 | **A** | The items in section 8 stay deferred under their stated conditions. |
| D4 | **A** | Proprietary Zomi model training stays Blocked until the gates in section 9 are met. |

The read-only reporting script and its test are retained. These approvals authorise no deployment, no paid provider activation and no exposure of restricted data. The pending owner decisions listed in section 7 remain pending and are not approved by this record.

## 3. Requirements added by this amendment

Each requirement has an identifier, the readiness state of its **implementation** (taken from [08](08-capability-readiness-matrix.md)), and what must be true before it can be called done. "Approve now" means approved as a requirement, not as built.

### 3.1 Approve now

| ID | Requirement | Depends on | Acceptance criterion (measurable, no target values assumed) |
|---|---|---|---|
| **SI-GOV-001** | **AI output provenance, licensing and retention.** Every machine-generated output that is stored carries: provider, model and version, prompt/template revision, input hash (never the text), timestamp, the use it was produced for, the provider-terms review that applied, a retention class and a deletion date. | QO-1 (typed schemas, `ProviderUsage`), `rights_policy.py` use `external_llm` | A schema exists; a test proves an output without these fields is rejected; a test proves provider-derived rows are tagged and excluded from any training export. |
| **SI-GOV-002** | **Customer and tenant isolation.** Private customer inputs, outputs and any derived knowledge are scoped to the customer or tenant that created them. Nothing private is read, cached, retrieved or learned across tenants. | `docs/IDENTITY_AND_AUTHORIZATION.md`; no tenant model exists today | Every store, cache key and retrieval index that can hold customer content includes a tenant scope; a test with two tenants proves no cross-read in each store; deletion of a tenant removes its derived data. |
| **SI-ECO-001** | **Token metering and provider-level cost accounting.** Record per call: provider, model, input tokens, output tokens, cost from the provider's published price at call time, latency, outcome, tenant/user, feature. | QO-1 (`ProviderUsage`), QO-3 | Metering rows reconcile with the provider's own usage report for a test period; reconciliation difference is reported, not assumed zero. |
| **SI-ECO-002** | **Hard spending limits, fail-closed.** Per-request (tokens and cost), per-user and system-wide (daily and monthly) limits. When a limit is reached or cannot be read, the call is refused with a clear message; it is never silently routed to a more expensive provider. | SI-ECO-001, `backend/rate_limit.py` (rate only, not spend) | Tests: limit reached → refusal; metering store unavailable → refusal; limit changes need an owner-authorised config change; budget exhaustion is alerted. |
| **SI-CCH-001** | **Authorised exact-match cache, measured.** Cache only exact normalised inputs, scoped by tenant (SI-GOV-002), by source-language/target-language pair, by model/prompt revision and by data-release id. A cached answer is served only if its provenance still permits the use (SI-GOV-001) and its source release is not withdrawn. | SI-GOV-001, SI-GOV-002; [TRANSLATION_COST_PLAN.md](../TRANSLATION_COST_PLAN.md) ("measure hit rate first") | Before enabling: a measurement on real request logs of exact-repeat rate; after enabling: hit rate, tokens avoided, cost avoided, and quality difference on the frozen set (identical answers expected; any difference is a defect). **No hit-rate target is set.** |
| **SI-KNW-001** | **Human-approved knowledge repository.** A store of answers/translations a human approved, with the approval record, scope of approval, and the underlying rights status. Reuse is allowed only per the table in section 4. | SI-GOV-001, Review Center ([REVIEW_CENTER_GOVERNANCE.md](../REVIEW_CENTER_GOVERNANCE.md)), QO-2 | Each entry links to its approval event and rights record; a test proves an AI-generated entry without an approval record cannot be marked verified; a test proves reuse is refused when the underlying rights do not cover the reuse. |
| **SI-EVAL-001** | **Quality-to-cost benchmarking.** Compare every candidate path (deterministic lookup, retrieval, small model, economy model, premium model) on the same frozen, human-reviewed evaluation sets, reporting quality and cost together. | [EVALUATION_SET.md](../EVALUATION_SET.md), [05](05-evaluation-plan.md), `ml_pipeline/scripts/mt_eval.py`, `eval_set.py` | A report per run: evaluation-set hash, path, model/version, native-speaker ratings, automatic metrics labelled as such, cost per accepted answer, latency, tokens. Frozen sets are never used for tuning, caching, retrieval or prompts. **No frozen set exists yet** (70-sentence unreviewed draft only). |
| **SI-PRV-001** | **Provider commercial, privacy and data-processing review** (checklist and per-provider state: [09](09-provider-and-model-verification.md)), one record per provider and per product tier before any use: retention and logging defaults, training-on-customer-data terms, permitted use of outputs (including for training competing models), data-processing agreement, data location, sub-processors, deletion. | [QUALITY_OPERATOR_ARCHITECTURE.md](../QUALITY_OPERATOR_ARCHITECTURE.md) §4, §7 | A dated review record per provider/product that names the terms version and the person who read it. Missing or unverifiable terms are recorded as **unverified**, not assumed. |

### 3.2 Plan and evaluate

| ID | Requirement | Gate |
|---|---|---|
| **SI-RAG-001** | **RAG evaluation on authorised sources only.** Design (not build) an evaluation of retrieval-augmented answering: which sources are allowed for `retrieval` per `data/rights.json`, how chunks are attributed and cited, how withdrawn sources are removed, and how retrieval accuracy and answer quality are measured against the frozen sets. | Measure retrieval accuracy (hit@k against human-labelled relevant passages), groundedness (answer supported by cited passage, human-rated), answer accuracy, latency and cost against the deterministic baseline. A vector store (pgvector or other) is considered only if the measured need exists (section 8). |

## 4. Knowledge classes and reuse rules (policy)

Distinguish **where content came from** and **who may see it**. Human approval establishes *linguistic quality only*. It never creates commercial usage rights and never overrides a third-party licence or provider term.

| Class | Description | Eligible for the verified repository | Reuse across customers | Training of Siamsil-owned models |
|---|---|---|---|---|
| A. Siamsil-owned or commercially licensed knowledge | Owner-original content and sources whose licence covers the use | Yes, after validation | Yes, within the licence scope | Only for uses `cleared` in `data/rights.json` |
| B. Human-approved Zomi knowledge | Content a human reviewer approved | Yes, as to linguistic quality | Only if the underlying rights also permit it | Only if the underlying rights also permit it |
| C. Third-party AI-generated responses | Output of an external provider | **No**, unless provider terms, privacy and the owner's approval all allow it, recorded per use | **No** by default | **No** for competitive models unless the provider's current terms explicitly permit it, recorded per use |
| D. Private customer knowledge | A customer's inputs, outputs, documents | Never enters the shared repository | **Never** across tenants | **No**, unless that customer gave scoped, revocable consent |
| E. Public knowledge | Public-domain or openly licensed material | Per its licence; "public" is not "cleared" | Per licence | Per licence and `rights.json` |
| F. Machine-generated Zomi | Any Zomi produced by a model, including the 1.775M-pair corpus | **Never automatically.** Stays labelled generated; enters the verified repository or training corpus only through human approval **and** a clear rights record | No | The Gemini-generated corpus is `blocked` today (rights register) |

Governance rules that follow:

1. The owner remains the only approver of Standard Zomi content.
2. AI-generated Zomi must not automatically enter the verified knowledge repository or the training corpus.
3. Human approval does not override third-party licensing.
4. Private customer responses are never reused across tenants.
5. Provider outputs under restricted terms are never used to train competitive models.
6. The first four classes in this table align with the existing `rights_policy.py` uses (`display`, `train`, `redistribute`, `commercial_inference`, `retrieval`, `external_llm`); this amendment adds no new use values.

## 5. Proposed request-handling hierarchy (not verified, not built)

A *proposed* order in which a request could be answered, cheapest and most trustworthy first. It is a hypothesis to be tested under SI-EVAL-001, not a design commitment. Each step is allowed only if its own gate in [08](08-capability-readiness-matrix.md) is met.

1. Deterministic database lookup (dictionary, exact translation memory). *Exists in part: `backend/tests/test_translate_exact_lookup.py`.*
2. Authorised exact-match cache (SI-CCH-001).
3. Retrieval of verified knowledge (SI-KNW-001, SI-RAG-001).
4. Small commercially authorised language model (needs a rights-cleared base and data; Blocked today).
5. External economy model (needs SI-PRV-001, SI-ECO-001/002).
6. External premium model (same, plus stricter per-request cap).

Rules for the hierarchy: no step may bypass tenant isolation; no step may exceed the caps; escalation to a later step is explicit and logged; **generated Zomi is always labelled**; the system may answer "not verified" instead of escalating.

## 6. Metrics to measure (no targets)

Record and report the following. This amendment sets **no** target values, savings figures, cache hit rates, profitability projections or routing percentages; targets may be proposed only after a measured baseline and need the owner's approval.

- cost per accepted answer; cost per successful translation
- input and output tokens, per provider, per model
- cache hit rate (exact-match), tokens and cost avoided, and quality difference vs uncached
- answer quality and accuracy on frozen human-reviewed sets (reviewer ratings, not only BLEU/chrF)
- retrieval accuracy (SI-RAG-001) and groundedness
- latency (p50 and p95)
- provider-specific cost, error rate and refusal rate

## 7. Dependencies and prerequisites

| Prerequisite | State today (repository evidence in [08](08-capability-readiness-matrix.md)) |
|---|---|
| Frozen, human-reviewed evaluation sets | Not built; 70-sentence unreviewed draft only |
| Quality Operator QO-1 (typed schemas, provider adapter behind a flag, caps) | Proposed; not built |
| Review Center integration (QO-2) for approval records | Proposed; not built |
| Tenant/customer model | Not built |
| Billing and quotas (QO-3) | Not built; plans only |
| Provider terms reviews (SI-PRV-001) | Not done; some terms unreachable from the build environment, so unverified |
| Commercial rights for Zomi training data | 0 records cleared for `commercial`; `essential_3000` is `train: cleared` as owner-original, `commercial: needs_review` |
| Owner decisions pending | `data/governance.json` (`owner_review: pending`), church-capture migration option, private-repo governance workflow, first schema-2 release approval |

## 8. Deferred or demonstrated-need capabilities

| Capability | Position | Condition to reconsider |
|---|---|---|
| Multi-provider AI gateway | **Deferred** | After at least one provider has a completed SI-PRV-001 review and SI-ECO-001/002 exist for it. One adapter behind a flag (QO-1) comes first. |
| Cost-aware model routing | **Deferred** | After SI-EVAL-001 shows per-path quality-to-cost on the frozen sets. No routing percentages are assumed. |
| Semantic caching | **Deferred** | After SI-CCH-001 results show where exact-match misses are paraphrases, and after an evaluation shows semantic matches do not change meaning for Zomi. Higher risk (wrong-answer reuse) than exact-match. |
| Subscription and profitability engine | **Deferred** | After QO-3 conditions (billing, quotas, commercial rights). [PRO_PLAN.md](../PRO_PLAN.md) prices stay illustrative; no profitability projection is made here. |
| Redis | **Requires demonstrated need** | A measured bottleneck that the existing database and in-process limits cannot meet. [ARCHITECTURE.md](../ARCHITECTURE.md) already defers it. |
| pgvector (or any vector store) | **Requires demonstrated need** | SI-RAG-001 shows retrieval accuracy gains that full-text search does not provide, on authorised sources. |
| Commercially licensed open-weight models, local and cloud inference | **Deferred** | A licence review, a Zomi tokenizer measurement ([03](03-model-comparison.md)), cleared training data. |
| Siamsil-owned knowledge infrastructure | **Proposed** (SI-KNW-001) | As in section 3. |

## 9. Blocked

**Proprietary Zomi model training** stays **Blocked**. Unblocking needs all of: commercially cleared Zomi training data of sufficient, measured volume; a commercially licensed base model verified from its licence text; frozen human-reviewed evaluation sets; the go/no-go gates in [06](06-roadmap-and-go-no-go.md); and the owner's explicit approval. This does **not** block other authorised value-added AI applications (for example retrieval-grounded features, application QA, and labelled use of third-party models for non-Zomi-training purposes), which are subject to their own gates above.

## 10. Long-term direction (future capabilities, not approved milestones)

The business progression is preserved as a direction, **not** as a schedule or commitment:

1. API-powered → 2. Cost-optimised → 3. Hybrid (own + external) → 4. Proprietary → 5. Intelligence as a Service.

Future capabilities consistent with it: multi-provider commercial APIs; cost-aware routing; RAG; Siamsil-owned knowledge infrastructure; commercially licensed open-weight models; local plus cloud inference; subscription AI services; proprietary models when data and licensing allow. The business objective is unchanged: start with commercially authorised AI services, reduce operating cost through verified-knowledge retrieval and routing, and gradually build Siamsil-owned intelligence infrastructure. Also within this direction, all gated: commercially authorised multi-provider access; token metering, customer credits and subscription management; affordable services with sustainable economics (to be shown by measurement, not asserted); exact-match and later semantic caching; local and cloud inference. None carries a date, a cost saving, a profitability figure or a quality claim. Each becomes a milestone only if the owner approves it after its gate is met.

## 11. Definition of done for this amendment

- Documentation and read-only reporting tooling only (`ml_pipeline/scripts/data_readiness_report.py` and its test): no application code, schema, workflow, dependency, provider integration or production behaviour changes.
- Every capability in [08](08-capability-readiness-matrix.md) has exactly one of the seven states and a repository evidence path that exists.
- No cost-saving, hit-rate, profitability or routing figure appears as a target.
- Existing decisions, milestone identifiers and safety boundaries are unchanged.
- The owner reviews and decides D1–D4. This document is not merged by the author.
