# 1. Existing architecture audit

Audited at `main` 79715ff, 2026-11-24. Method: read the repository's scripts and documents (listed below) and the built data; nothing was run for training.

## What exists and works (reuse, do not rebuild)

| Capability | Where | State | Notes for Phase 1 |
|---|---|---|---|
| Source of truth for originals | `../siamsil-data` (private), `data/source_files.json` checksums | Built | Builds stop on a changed or missing original. |
| Language database build | `build_language_db.py` | Built | Splits by template family so near-duplicate templates never straddle train and test. Takes `--eval` to hold out evaluation items. |
| Rights register and gate | `data/rights.json`, `rights_policy.py`, [RIGHTS_POLICY.md](../RIGHTS_POLICY.md) | Built | Per-source, per-use (`train`, `display`, `commercial`), three clearance paths, provider-derived handling. |
| Cleared-only export | `export_datasets.py` | Built | Refuses uncleared sources unless `--allow-uncleared`, which is recorded in the manifest. Bible split by whole book: Ruth, Mark, 1 John test; Joel, Jonah, Philippians, Titus validation. |
| Fine-tune | `train_mt.py train` | Built | Default `facebook/nllb-200-distilled-600M`; Adafactor, gradient checkpointing, batch 8 × accumulation 4, length-bucketed batches, writes `train_meta.json` (hashes, rights, settings). Written for Apple-silicon MPS; also runs on CPU. It already picks a CUDA device, but trains in fp32 with no LoRA or mixed precision, so the CUDA path is **unvalidated** (doc 4). |
| Evaluation | `mt_eval.py` (`translate`, `score`, `gate`), `eval_set.py` | Built | chrF++ and BLEU with bootstrap intervals, per-domain chrF++, paired comparison, automatic gate, set SHA-256 recorded. |
| Serving export | `export_mt_serving.py` | Built | CTranslate2 int8, ~630 MB vs 2.4 GB, CPU ~100–350 ms/sentence (per docs; not re-measured here). |
| Serving guard | backend, `SIAMSIL_EXPERIMENTAL_MT_DIR` | Built | Outside development the backend refuses a model whose `serving.json` is not cleared. |
| Review workflow | `corpus_reviews.py`, `corpus_revisions.py`, `review_sample.py`, `review_clusters.py`, `changesets.py`, `proposals.py`, `dictionary_reviews.py`, `sop_quality_gate.py` | Built | Human review with changesets; AI proposals are proposals only. |
| SZSF tooling | `szsf.py`, `szsf_convert.py`, `zolai_standard.py`, `filter_szsf_corpus.py`, `data/zomi_standard_form/` | Built, rules unapproved | `standard.json` v1.1.0 rules carry `adopted_by: creator` and `approved_by: []`. `filter_szsf_corpus.py` only sorts rows; it never edits or approves. |
| Quality Operator | [QUALITY_OPERATOR_ARCHITECTURE.md](../QUALITY_OPERATOR_ARCHITECTURE.md) | **Proposed, not deployed** | Separate lane from model training. |
| Product services | dictionary, translate (retrieval), Bible, learning, library, songs, Siamsil AI | Live in the app | Must keep behaving as they do today. |
| Model backups | `models_backup.py` | Built | Backup of trained checkpoints. Model lineage records come from `train_meta.json`. |

## Models that exist

| Model | Base | Data | Licence status | Serving |
|---|---|---|---|---|
| `nllb-zomi-bible-v1` (trained 2026-10-19) | NLLB-200-distilled-600M, **CC BY-NC 4.0** | Bible versions cleared for training (non-commercial) | Non-commercial only; `docs/PRO_PLAN.md`: "cannot be used" for Pro | Experimental, labelled, development/free app only; not scored on human sets (none frozen) |
| Everyday pilot (2026-10-28) | NLLB-200 | Sources still `needs_review` | Non-commercial; data not cleared | Not servable outside development |

## Gaps (what is missing, in order of importance)

1. **Frozen human evaluation sets.** `data/evaluation/human/en-zomi-v1.draft.jsonl` has 70 draft sentences (one direction); the plan requires 1,000–2,000 per direction. No `zomi-en` set exists. `data/evaluation/translation/sample.jsonl` (400) and `dictionary/sample.jsonl` (200) are machine-generated samples and must never back a quality claim.
2. **Commercially cleared training data:** none (doc 2).
3. **Human-verified corpus records:** none (doc 2).
4. **Baselines:** only `retrieval` is implemented in `mt_eval.py`. A hosted-model baseline is not built, and sending hidden evaluation items to an external provider needs the owner's explicit decision.
5. **CUDA training path** is unvalidated; the pipeline was developed for Apple silicon (doc 4).
6. **SZSF rules unapproved**, so SZSF compliance cannot be measured as a pass/fail yet.
7. **Tokenizer coverage** for Zomi has never been measured on any commercial candidate (doc 3; this container cannot reach Hugging Face).
8. **Stale manifest (resolved after this audit was written):** the language manifest has since been rebuilt and records 50,282 dictionary entries and 1,775,043 parallel sentences (`data/processed/language/manifest.json`, schema-2 release contract: [DATA_RELEASES.md](../DATA_RELEASES.md)). Kept here for the audit trail.

## Reuse decisions

- Extend `train_mt.py` (add a CUDA/bf16/LoRA path and support for T5-style encoder-decoder checkpoints) rather than adding a second trainer.
- Extend `mt_eval.py` (add the metrics in doc 5) rather than adding a second evaluator.
- Add only two small read-only helpers: `data_readiness_report.py` (added with this plan) and a tokenizer-fragmentation measurement (to be added when the owner approves running it on the workstation).
- No new repository.
