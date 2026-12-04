# Siamsil Intelligence — Phase 1 plan (model selection and data readiness)

Status: **plan for owner review. Nothing here is trained, deployed, purchased or approved.**
Prepared: 2026-11-24; amended (v1.1, draft) 2026-11-29. The amendment is not a competing master roadmap: see [07](07-gated-amendment-v1-1.md) §0. Builds on, and does not replace, [OWN_MODEL_PLAN.md](../OWN_MODEL_PLAN.md).

## One-paragraph answer

Siamsil already has the machine-learning plumbing (export, fine-tune, evaluate, serve, rights gates). What it does **not** have is data that may be used to train a commercial model: today **0** records are cleared for commercial training, **0** of the 1,775,043 corpus pairs are human-verified, and the hidden human evaluation sets are a 70-sentence draft in one direction. Hardware and model choice are not the bottleneck; **cleared, human-reviewed Zomi data and a frozen human evaluation set are.** Phase 1 therefore spends its effort on data rights, the evaluation set and measurement, and only then on a commercial base-model trial on the owner's own GPU.

## Documents

| # | Document | Directive deliverable |
|---|---|---|
| 1 | [01-architecture-audit.md](01-architecture-audit.md) | Existing architecture audit |
| 2 | [02-data-readiness.md](02-data-readiness.md) | Data-readiness report; dataset rights and provenance report |
| 3 | [03-model-comparison.md](03-model-comparison.md) | Commercial model comparison matrix |
| 4 | [04-hardware-and-training.md](04-hardware-and-training.md) | GPU compatibility and resource estimates; 16 GB and 24 GB training configurations; cost estimates |
| 5 | [05-evaluation-plan.md](05-evaluation-plan.md) | Reproducible evaluation plan |
| 6 | [06-roadmap-and-go-no-go.md](06-roadmap-and-go-no-go.md) | SI Translate roadmap; go/no-go criteria |
| 7 | [07-gated-amendment-v1-1.md](07-gated-amendment-v1-1.md) | **v1.1 amendment (draft):** architecture and cost-optimisation requirements, knowledge classes, gates, deferred and blocked items |
| 8 | [08-capability-readiness-matrix.md](08-capability-readiness-matrix.md) | Repository-backed capability and readiness matrix (seven states) |
| 9 | [09-provider-and-model-verification.md](09-provider-and-model-verification.md) | Per-provider and per-model licensing, privacy and data-processing verification requirements (all unverified) |
| 10 | [10-speech-real-time-translation-v1-2.md](10-speech-real-time-translation-v1-2.md) | Proposed gated speech and real-time translation extension; no runtime authorization |
| – | [data-readiness.json](data-readiness.json) | **Historical snapshot (2026-11-24).** Machine-generated numbers (aggregate only) from `ml_pipeline/scripts/data_readiness_report.py` |

## Rules this plan keeps (from CLAUDE.md, the rights policy and the directive)

- The owner is the **sole designated human linguistic reviewer, editor and final approver of SZSF**. AI may find errors, propose corrections, group similar records and prioritise review. It never approves a correction, grants a licence, invents a corpus record or publishes an unapproved standard.
- NLLB-based weights (CC BY-NC 4.0) stay in non-commercial research use only. No commercial deployment of non-commercial weights.
- The Quality Operator (OpenAI-assisted QA) stays a separate lane from Siamsil's own model training. Provider-derived outputs and labels are excluded from competitive-model training unless the provider's current terms explicitly permit it, recorded per use.
- No private corpus text goes to an external API without scoped rights, consent, access control and an authorised purpose. The reports here contain aggregate numbers only.
- Public availability is not training or commercial rights.
- Evaluation data stays separate from training, retrieval and prompt optimisation.
- No automatic model publication or production deployment. `data/raw/` is never modified.

## Future architecture (documented, not built)

These names describe a possible long-term direction. **None is implemented. None is a claim of current capability.** Only SI Translate is scheduled in this plan, and only up to the gates in document 6.

| Component | Intended role | Reuses today | Status |
|---|---|---|---|
| SI Tokenizer | Zomi-aware tokenizer / vocabulary extension | The base model's tokenizer plus the language codes in `train_mt.py` | Not started; needs the fragmentation measurement in doc 3 |
| SI Neural | Research training stack (small from-scratch Transformers, ablations) | `train_mt.py` | Research only; no product claim |
| **SI Translate** | English↔Zomi neural translation on a commercially licensed base | Export, train, eval, serve, rights gates | **Phase 1 target** (document 6) |
| SI Standard | SZSF rules applied to data and output | `szsf.py`, `zolai_standard.py`, `filter_szsf_corpus.py`, `data/zomi_standard_form/` | Rules still awaiting the owner's approval |
| SI Knowledge | Verified dictionary / literature knowledge | Dictionary, Bible and library services | Data unreviewed |
| SI Memory | Contextual retrieval over reviewed pairs | Translation memory (retrieval) | Retrieval exists; contextual part not started |
| SI Chat | Original English–Zomi conversation | – | Not started; premature before translation quality is proven |
| SI Reason | Bilingual reasoning and tool use | – | Not started |
| SI Core | Orchestration of the above | Backend modular monolith | Not started |
