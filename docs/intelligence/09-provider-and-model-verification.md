# Provider and model verification requirements

Status: **DRAFT. Every row is `unverified` unless it says otherwise.** Information that could not be read is **not** treated as permission. No provider is integrated by this document, and listing a provider here is not a recommendation or approval to use it. This implements requirement `SI-PRV-001` in [07](07-gated-amendment-v1-1.md).

## Rule

A provider or model may be used for a given purpose only when a dated verification record exists that names the terms version, the product tier, the person who read it and the owner's decision. A missing record means **not authorised**.

## A. Checks required for every external AI provider (per product tier)

| # | Check | Evidence to record |
|---|---|---|
| 1 | Commercial use of outputs in a paid product | Terms clause and version |
| 2 | Whether outputs may be stored, cached and reused (exact-match cache, knowledge repository) | Clause; the answer decides the knowledge class in [07](07-gated-amendment-v1-1.md) §4 |
| 3 | Whether outputs may train Siamsil-owned models, and whether any competing-model restriction applies | Clause; default is **no** until recorded |
| 4 | Whether the provider trains on submitted inputs or outputs; opt-out and default for this tier | Clause, account setting screenshot or API setting |
| 5 | Retention and logging defaults, abuse-monitoring retention, zero-retention eligibility | Clause; do not claim zero retention without evidence |
| 6 | Data-processing agreement, sub-processors, data location, transfer terms | Signed DPA or its absence |
| 7 | Handling of personal information and children's data; deletion and export on request | Clause |
| 8 | Whether private Zomi corpus text may be sent (needs `external_llm` cleared for that source in `data/rights.json`, plus consent and access control) | Rights entry; default is **no** |
| 9 | Price per input and output token at the time of use, rate limits, batch and cache pricing | Published price page and date; feeds SI-ECO-001 |
| 10 | Service terms: availability, deprecation notice, data-export, price-change notice | Clause |
| 11 | Safety: prompt-injection exposure of any tools; untrusted-output handling | Design note |

## B. Providers named in this repository or the owner's proposals

| Provider / product | Where it appears | Current use | Verification state | Specific points to resolve |
|---|---|---|---|---|
| OpenAI API | `backend/services/hosted_mt.py`, `backend/settings.py`, `docs/QUALITY_OPERATOR_ARCHITECTURE.md` | Development-only experimental translation adapter; proposed Quality Operator | **Unverified** | Checks 1–11 for the exact API product; separation of the application-QA lane from model training (QO §4); whether QA labels may feed any training |
| Google Gemini API | Provenance of the generated 1.775M-pair corpus (`data/rights.json`: `parallel_corpus_zomi_gemini`) | Historical generator, not a current integration | **Unverified**; corpus use is `blocked` by the owner | Terms that applied when the corpus was generated (version, tier); whether outputs may be used for training; this decides if any of that corpus can ever be cleared |
| Other commercial provider(s) the owner chooses | Not in the repository | None | **Not started** | Checks 1–11, before any adapter is written |

## C. Model licences

| Model | State | What is recorded | What is still required |
|---|---|---|---|
| MADLAD-400-3B-MT | Licence read as Apache-2.0 from the model card ([03](03-model-comparison.md)); **not pinned, not a clearance** | Card statement only | Pin checkpoint commit; save licence text and SHA-256; owner's written decision; Zomi tokenizer and quality measurement |
| NLLB-200 family | CC BY-NC 4.0 (non-commercial) | Existing trained experimental models | Stays non-commercial research only |
| Gemma family | Custom terms and prohibited-use policy; derivative definition includes models trained on its outputs | Read from the terms page per [03](03-model-comparison.md) | Counsel-level reading of pass-through and derivative clauses before any use |
| Qwen3, mT5, ByT5, Llama 3.x and others | Mostly recalled, **unverified** (Hugging Face unreachable from the authoring environment) | Nothing reliable | Full per-checkpoint verification as for MADLAD |

## D. What unavailable information means

A terms page, model card or agreement that could not be read is recorded as `unverified`. It is never read as "permitted", "probably fine" or "standard terms". Commercial use of any provider or model waits for its record.

## E. Not done here

No provider contract, account, key or adapter is created. No private text is sent anywhere. No terms are summarised from memory as if verified.
