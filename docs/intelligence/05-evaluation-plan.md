# 5. Reproducible evaluation plan

Extends [MODEL_EVALUATION.md](../MODEL_EVALUATION.md) and [EVALUATION_SET.md](../EVALUATION_SET.md); it does not replace them. `mt_eval.py` already provides chrF++ and BLEU with 95% bootstrap intervals, per-domain chrF++, paired bootstrap comparison, missing/empty counts, the set SHA-256 and the automatic gate.

## Separation rules (unchanged, restated because everything depends on them)

1. Evaluation items never appear in training data, retrieval indexes, prompts, few-shot examples, glossaries or tuning runs. `eval_set.py leakage` must report **zero** overlap with the corpus before a set is frozen, and the build takes `--eval` to hold items out.
2. Hyper-parameter and base-model selection use **validation** data only. The frozen sets are scored once per candidate at the end, and every scoring run is logged.
3. The machine-generated test split and the 400-item `translation/sample.jsonl` measure agreement with a generator, never correctness, and are not used for any quality claim.
4. The hidden sets are not sent to any external API (hosted baseline included) without the owner's explicit decision and scoped authority.

## The sets (the main gap)

| Set | Content | Size | Status |
|---|---|---:|---|
| `en-zomi-v1` | Original English, human Zomi reference | 1,000–2,000 | **70-sentence draft**, not frozen, not reviewed |
| `zomi-en-v1` | Original Zomi written by native speakers, human English reference | 1,000–2,000 | **Does not exist** |
| `szsf-terms-v1` | Term and spelling checklist for SZSF compliance | a few hundred terms | Does not exist; depends on approved rules |
| `short-hard-v1` | Names, numbers, dates, negation, questions, idioms | ~300 | Does not exist |

**Human authority and independence.** The owner is the sole designated linguistic reviewer, editor and final approver of SZSF and approves the sets. EVALUATION_SET.md also asks for an independent translator and an independent reviewer per item, so that the reference is not produced by the person who tuned the system. A single person cannot be independent of themselves, so the practical rule is: **the owner approves; independent native speakers translate and review where possible; the owner adjudicates.** If no independent speakers are available, the sets are labelled "single-authority" in the model card and reported with that caveat. This is a decision for the owner, not something this plan changes.

AI may propose candidate source sentences, flag likely errors in drafts, group items by domain, and compute agreement statistics. It may not decide a reference translation, accept a correction or freeze a set.

## Metrics

| Aspect | Metric | How it is computed | Status |
|---|---|---|---|
| Translation quality, both directions | **chrF++** (primary), **BLEU** (for comparison only) | `mt_eval.py score`, sacreBLEU pinned | Implemented |
| Uncertainty | 95% bootstrap CI; paired bootstrap between systems | `mt_eval.py score` | Implemented |
| Human linguistic accuracy | Blinded rating of a sample, 1–5, by native reviewers, with error classes | New rating sheet; owner-approved | To build |
| Meaning preservation | Same rating, adequacy question: is the meaning kept? | Same sheet | To build |
| SZSF terminology compliance | Share of required SZSF terms rendered per approved rules, over `szsf-terms-v1` | Extend `szsf.py` rule checks to score outputs | Blocked until rules are approved |
| Hallucination and omission | Reviewer flags on the sample: added content, missing content; plus a cheap automatic length-ratio and entity/number check as a screening aid | Flags in the rating sheet; automatic checks only prioritise | To build |
| Throughput | Output tokens per second | Benchmark script | To build |
| Time to first token | Median and p95 over requests | Benchmark script | To build |
| Concurrent inference | Latency p50/p95/p99 and total tokens/s at 1, 2, 4, 8, 16 concurrent requests | Benchmark script | To build |
| Cost per million tokens | (hourly serving cost ÷ tokens per hour) × 10⁶, from measured throughput | Formula in doc 4 | To build |

Learned metrics (COMET and similar) are not used until shown to agree with Zomi speakers' judgements, as MODEL_EVALUATION.md already states.

## Reproducibility record

Each evaluation writes one JSON record containing: evaluation-set SHA-256 and item count; model identifier, base-model commit SHA and licence text hash; dataset manifest hash; tokenizer version; decoding settings (beam, max length, temperature, seed); hardware and library versions; scores with confidence intervals; and the run command. Hypothesis files stay out of git (`*.jsonl`); score files (`.json`, numbers only) may be committed. Runs with identical inputs must reproduce the same score on the same hardware (greedy or fixed-seed beam search); differences across GPUs are reported, not hidden.

## Baselines

| System | Why |
|---|---|
| `retrieval` (current app behaviour) | The product's existing floor; implemented |
| Zero-shot candidate base models | Shows what fine-tuning adds |
| `nllb-zomi-bible-v1` | Non-commercial reference only; labelled |
| Hosted LLM, untuned | **Evaluation reference only, and only if the owner approves sending the items**; never a training source |

## Human review of model output

Passing the automatic gate is necessary, not sufficient. Before any model is served, native reviewers rate a blinded sample (system names hidden, order shuffled). The owner approves the result. Reviewer disagreement is recorded and adjudicated, not averaged away.

## Benchmark protocol for speed and cost

Fixed prompt set of 200 sentences (a mix of short, medium and long), warm-up excluded, 3 repetitions, fixed beam, fixed max length, same machine state (clocks and power recorded), the serving format that would ship (CTranslate2 int8 or a 4-bit build), and CPU-only and GPU runs reported separately.
