# 3. Commercial model comparison matrix

Scope: base checkpoints that could carry a **commercial** English↔Zomi translation model (SI Translate), plus the non-commercial ones we must keep out of it. Selection is by measured English↔Zomi quality, tokenizer coverage and exact checkpoint licence, not by size or popularity.

## How to read the evidence

| Mark | Meaning |
|---|---|
| **V** | Verified in this session from a cited page or a repository document |
| **R** | Recalled from general knowledge; **not verified here**. Hugging Face was unreachable from this container, so model cards could not be opened |
| **M** | Must be **measured** on the owner's workstation; no number exists yet |

**Nothing below is a licence clearance.** Before any candidate is used for commercial work, pin the exact repository **commit SHA**, save the licence text and its SHA-256, and have the owner record the decision (path B/C in [RIGHTS_POLICY.md](../RIGHTS_POLICY.md)). A model card or family name is not enough; checkpoints in one family can carry different terms.

## Matrix

| Candidate | Type / size | Licence (exact checkpoint to be pinned) | Zomi / Chin coverage | Fits 16 GB | Fits 24 GB | CPU / mobile path | Verdict for Phase 1 |
|---|---|---|---|---|---|---|---|
| **MADLAD-400-3B-MT** (Google) | T5 encoder-decoder, MT-trained, ~3B (11.8 GB fp32 file) | **Apache-2.0 — V** ([model card](https://huggingface.co/google/madlad400-3b-mt)); confirm per checkpoint commit | Card says 419 languages; MT parallel data covers 157 languages (V). Whether Tedim (`ctd`) or a close Chin language is present: **M** | LoRA/QLoRA, bf16, gradient checkpointing: probable (est.) **M** | Comfortable for LoRA; full fine-tune doubtful (est.) | Community CTranslate2 conversions exist (V); int8 CPU serving plausible **M** | **Lead candidate**: already an MT model, commercial licence, CT2 serving fits our existing export path |
| MADLAD-400 7B / 10B | T5 enc-dec, MT | Same family; per-checkpoint **R** | As above **M** | QLoRA only (est.) | QLoRA/LoRA (est.) | Heavier for CPU | Second stage only if 3B shows the ceiling is capacity |
| mT5-base / large | T5 enc-dec, **not** MT-trained (pre-trained LM) | Apache-2.0 **R** | Pre-trained on mC4 (101 languages) **R**; Zomi unlikely **M** | Yes | Yes | CT2 supported **R** | Needs far more parallel data than we can clear; fallback only |
| mBART-50 many-to-many | Enc-dec, ~611M, MT-trained | MIT **R** | 50 languages incl. Burmese **R**; no Zomi **R** | Yes (full fine-tune) | Yes | CT2 supported **R** | Candidate for **small** commercial baseline; weak prior for Zomi |
| M2M-100 (418M / 1.2B) | Enc-dec MT | MIT **R** | 100 languages incl. Burmese **R**; no Zomi **R** | 418M full; 1.2B LoRA | Yes | CT2 supported **R** | Same as mBART-50; older |
| ByT5-base / large | Byte-level T5 | Apache-2.0 **R** | No tokenizer, so no fragmentation problem **R** | Yes | Yes | Slow decoding (long sequences) | Worth one ablation: byte-level removes the tokenizer-coverage risk |
| Qwen3-4B / 8B | Decoder-only LLM | **Apache-2.0 — V for 4B** (official card metadata); 8B only indirectly confirmed, **verify** | General LLM; Zomi support **M**, likely poor | 4B: QLoRA/LoRA; 8B: QLoRA (est.) | 4B LoRA, 8B QLoRA/LoRA (est.) | GGUF/llama.cpp available **R** | SI Chat candidate **later**, not SI Translate |
| Gemma (2/3 family) | Decoder-only | **Custom Gemma Terms + Prohibited Use Policy — V.** "Model Derivatives" includes models trained by transfer of patterns from Gemma's weights **or outputs**, and use restrictions must be passed on contractually | Zomi **M** | Small sizes yes | Yes | Yes | **Do not adopt without owner/legal review**: the derivative and output-training clauses conflict with our "independent model" and provider-output rules |
| Llama 3.x | Decoder-only | Meta community licence (acceptable-use, scale and naming conditions) **R** | Zomi unlikely **M** | 3B yes | 8B QLoRA | Yes | Not first choice; licence conditions |
| Aya / Command-family | Decoder-only/multilingual | CC BY-NC **R** | Wide, Zomi unknown | – | – | – | **Excluded** (non-commercial) |
| **NLLB-200 (600M, 1.3B, 3.3B)** | Enc-dec MT | **CC BY-NC 4.0 — V** ([PRO_PLAN.md](../PRO_PLAN.md), [ROADMAP.md](../ROADMAP.md)) | Used as base for `nllb-zomi-bible-v1` | 600M yes | Yes | CT2 int8 (630 MB) | **Research and free-app only. Never a commercial base.** Keep as a labelled non-commercial reference |
| Small from-scratch Transformer (SI-Neural-100M) | Enc-dec, ~100M | Ours | None (no pre-training) | Yes | Yes | Yes | **Research only**. With ≲10⁵ cleared pairs it will not beat a pre-trained MT model; value is learning the stack and ablations, not product quality |

"est." marks a rough memory estimate from parameter counts (doc 4), not a measurement.

## Why MADLAD-400-3B-MT first

1. It is already a translation model, so fine-tuning starts from translation ability rather than raw language modelling.
2. Its licence was verified as Apache-2.0 on the model card (commit still to be pinned and saved).
3. A CTranslate2 conversion path exists, matching the app's existing `export_mt_serving.py` int8 serving approach.
4. 3B parameters is within reach of 16 GB (LoRA) and comfortable on 24 GB.

This is a reasoned starting hypothesis, **not a selection**. It is dropped if the measurements below show the tokenizer fragments Zomi badly or a smaller model matches it on our evaluation set.

## Measurements required before selecting (all on the owner's workstation; none done)

1. **Tokenizer fragmentation (fertility).** On a cleared held-out Zomi text sample (TDB books Ruth, Mark, 1 John, which are already test books) and on the owner-written text, report tokens per whitespace word, share of single-character fallback pieces, `<unk>` rate and average sequence length for each candidate tokenizer. Rule of thumb to apply: fertility above about 3 tokens/word or a high byte-fallback share predicts slower training, higher cost and worse quality. Run it for the English side too, so the comparison is fair.
2. **Zero-shot and few-shot quality** of each candidate on the frozen human evaluation set (doc 5): chrF++ both directions. Zero-shot is expected to be poor for Zomi; its value is the starting point and the ranking.
3. **Short fine-tune** (e.g. 2,000 cleared pairs, 1 epoch; the existing `--limit 2000` trial) for the top two or three candidates: time per step, peak VRAM, loss curve, chrF++ delta. Non-commercial data is acceptable for **comparing base models** in a research trial; the resulting weights are labelled non-commercial and are not deployed.
4. **Inference benchmark** of the best candidate after int8/4-bit conversion: time to first token, tokens/s, latency under concurrency (doc 5).
5. **Licence record** for the winner: commit SHA, licence text hash, owner's written decision.

## Related-language transfer (to evaluate, not assume)

The data includes Falam (FCL) and Hakha (HCL06) Chin Bibles that are cleared for non-commercial training. Related languages can help a multilingual model share structure with Tedim Zomi, but those texts are `not_permitted` for commercial use, so any model that uses them cannot be commercial. Treat this as a research ablation only unless the owner obtains written permission.

## Decision rule

Select the candidate with the best chrF++ on the frozen human sets **subject to**: licence verified for commercial use, fits the owner's GPU for training and inference, meets the latency target in doc 5, and has tokenizer fertility within the stated limit. If no candidate passes, the answer is "no commercial model yet", and effort stays on data (doc 6).
