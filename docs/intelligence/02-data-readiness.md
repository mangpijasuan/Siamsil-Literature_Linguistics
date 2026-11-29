# 2. Data-readiness report and rights/provenance report

> **Historical snapshot (2026-11-24).** The figures below were not regenerated for v1.1: the database available when the amendment was written does not match the committed language manifest, so a new run would not describe the current release. Treat them as dated, not as current evidence, and refresh with the script where the matching database is present.

Numbers are produced by `python3 ml_pipeline/scripts/data_readiness_report.py` (read-only, aggregate output, committed as [data-readiness.json](data-readiness.json)). Rights come from `data/rights.json` / [DATA_RIGHTS.md](../DATA_RIGHTS.md); **this report grants nothing.** Public availability does not establish commercial training rights.

## Headline

| Question | Answer |
|---|---|
| Records eligible for **commercial** training today | **0** (as of the 2026-11-24 figures; `essential_3000` is since `train: cleared` in `data/rights.json` as owner-original data, but its `commercial` use remains `needs_review`, so it does not change this row) |
| Records eligible for **non-commercial** research training today | Bible verses (212,197 across 7 versions) and worship songs; the parallel corpus and dictionaries are **not** |
| Human-verified corpus pairs | **0 of 1,775,043** |
| Human-reviewed dictionary senses | **0 of 50,282** |
| Provider-derived Zomi pairs | **1,769,117 of 1,775,043** (Gemini); the other 5,926 record no model |
| Frozen human evaluation sets | **0** (70-sentence English→Zomi draft only) |

## A. Parallel corpus (the "1.78 million")

Source: OPUS/Tatoeba English + machine-translated Zomi; one source, `data/processed/language/siamsil_language.sqlite`.

| Measure | Count |
|---|---:|
| Source rows in the CSV | 1,777,002 |
| Duplicates dropped at build | 1,959 |
| **Records kept** | **1,775,043** |
| Unique English sentences | 1,775,040 |
| Unique Zomi sentences | 1,658,081 |
| Zomi sentences reused for more than one English sentence | 96,159 |
| English sentences with more than one Zomi version | 3 |
| Human-verified | 0 |
| Passed automatic quality checks ("clean") | 1,708,112 |
| Flagged by quality checks ("needs review") | 66,931 |
| Splits (by template family, not random) | train 1,597,924 · validation 88,645 · test 88,474 |

Quality flags (counts overlap): number mismatch 4,324 · target reused 42,553 · length-ratio outlier 15,634 · possible language mismatch 3,437 · extremely short 759 · identical 1,492 · extremely long 55 · html/script 7 · suspicious repeat 3.

Provenance of the Zomi side, by recorded generator: `gemini-3-flash-preview` 906,543 · `gemini-pro` 450,619 · `gemini-2.5-flash` 403,972 · `gemini-3-pro-preview` 7,983 · none recorded 5,926.

**Alignment and quality assessment.** The English side is human-written Tatoeba text. The Zomi side is unverified machine output, so every "pair" is English plus a Gemini translation. The build note says: "Zomi side is machine-translated and unverified. Do not treat as gold data." The test split measures agreement with the generator, not correctness, so it can never back a quality claim. Beyond the flags above, nothing in this audit measures whether the Zomi is right; only the owner's review can.

**Rights**

| Part | train | display | commercial |
|---|---|---|---|
| Combined corpus (`parallel_corpus`) | blocked | blocked | blocked |
| English side, Tatoeba (`parallel_corpus_english_tatoeba`) | needs_review | needs_review | needs_review |
| Zomi side, Gemini (`parallel_corpus_zomi_gemini`) | needs_review | needs_review | needs_review |

The combined corpus has been `blocked` since 2026-11-18 on the owner's instruction. [RIGHTS_POLICY.md](../RIGHTS_POLICY.md) treats the Gemini side as `provider_derived`: it stays out of competitive-model training unless the provider terms in force when it was generated explicitly permit it, recorded per use, and clearance goes through Path C with an independent verifier. **Eligible for commercial training: 0. Eligible for any training: 0.** Everything in this table needs the owner's decision and the evidence listed in DATA_RIGHTS.md.

## B. Dictionary headwords (the "50,000+")

Source: English–Zomi–Burmese Translation Master v1.0.1 (`translation_master_50k`) in the language database.

| Measure | Count |
|---|---:|
| Senses | 50,282 |
| Unique normalised headwords | 47,060 |
| Reviewed by a human | 0 (all `unreviewed`) |
| Usage tier A / B / C / D | 21,633 / 24,582 / 4,065 / 2 |

Flags carried by the source import: working reference 24,582 · native editorial review required 4,065 · translation conflict 3,184 · standard Zomi review required 481 · English editorial review required 418 · Burmese review required 360 · foreign-script contamination 2 · do not use automatically 2.

Rights: train / display / commercial all `needs_review`. The Zomi Standard Dictionary and the other reference works are `needs_review` for training (several `not_permitted` for commercial; the SZSF 2018 format source is `not_permitted` for everything). Dictionary senses are word-level glosses, so they are useful for terminology and checks, not as sentence-level translation data.

## C. Bible and songs

| Version | Language | Verses | train | commercial |
|---|---|---:|---|---|
| TDB | Zomi (ctd) | 30,712 | cleared | not_permitted |
| TB77 | Zomi (ctd) | 30,485 | cleared | not_permitted |
| FCL | Falam (cfm) | 29,661 | cleared | not_permitted |
| HCL06 | Hakha (cnh) | 28,201 | cleared | not_permitted |
| BJB | Burmese (mya) | 30,938 | cleared | not_permitted |
| KJV | English | 31,102 | cleared | needs_review |
| WEB | English | 31,098 | cleared | **cleared** |
| Worship songs | Zomi | – | cleared | not_permitted |

Total 212,197 verses. Cleared-for-training Bible pairs are tiny next to the corpus: an estimate of roughly 120,000 verse pairs if both Zomi versions are paired with both English versions (the export script is the authority; merged verse ranges are not paired and held-out books are removed). **Zomi-side commercial rights are `not_permitted` for every Bible version and the songs.** The only commercially cleared text is English (WEB), which does not help a Zomi model.

## D. Rights summary across the register

Counts of sources by status, from `data/rights.json`: see `rights_status_counts_by_use` in [data-readiness.json](data-readiness.json). No Zomi-language source is `cleared` for `commercial`.

## E. SZSF compliance

Not measured, and not measurable as pass/fail yet. `data/zomi_standard_form/standard.json` (v1.1.0) rules are `adopted_by: creator` with `approved_by: []`, and `proposed_rules.json` is v0.1.0. The owner is the sole approver of SZSF; until the rules are approved the tooling can report **candidate** mismatches for the owner to review, not violations. `filter_szsf_corpus.py` will sort the SZSF master file into kept, quarantined and review-queue rows when run on the private data repository; that file is not in this checkout, so its counts are not reported here.

## F. Review demand

| Need the owner's (or delegated reviewers') review | Records |
|---|---:|
| Corpus pairs flagged by automatic checks | 66,931 |
| Dictionary senses flagged for native / standard-Zomi review | 4,065 + 481 |
| Dictionary senses in translation conflict | 3,184 |
| Whole corpus (to make any of it gold) | 1,775,043 |

Reviewing 1.78 million pairs one by one is not feasible for a single reviewer. The plan therefore uses AI only to **prioritise and group** (`review_clusters.py`, `review_sample.py`) and asks for human decisions on a statistically sized sample plus rule-level decisions that fix whole families of errors. At about 10 seconds per record, 100,000 reviewed records is roughly 280 reviewer-hours (an assumption to measure on the first batch, not a promise).

## G. What would make data eligible (in priority order)

1. **Owner-original data (Path A).** Owner-written dictionary entries and sentences (`owner_additions`) can be cleared for training and commercial use by the owner with a provenance record. This is the fastest route to commercially usable Zomi text and is already supported by the rights checker.
2. **Written permissions (Path B).** Bible publishers and other holders: a written grant whose scope names the use (training, commercial). Verbal reports and publisher claims go to Path C.
3. **Newly written native-speaker sentences** with recorded consent, translated or written by Zomi speakers.
4. **Provider-derived data (Path C).** Needs the Gemini terms in force at generation time, per model and account, to explicitly allow training another translation model, plus an independent verifier. Until that evidence exists, the safe assumption is that it cannot be used for competitive-model training.
5. **Tatoeba English side.** Needs Tatoeba's licence and attribution requirements recorded per sentence group; CC BY 2.0 FR needs attribution, and some sentences may carry other terms.

## H. Provenance and lineage requirements for any training run

Every run records, in `train_meta.json` and a model card: dataset manifest hash, per-source rights at run time, base-model repository and **commit SHA**, a hash of the base model's licence text, tokenizer version, seed, hyperparameters, hardware and library versions, evaluation-set hash, and the output checkpoint hash. A model's commercial eligibility is the intersection of its base licence and every training source's `commercial` right.
