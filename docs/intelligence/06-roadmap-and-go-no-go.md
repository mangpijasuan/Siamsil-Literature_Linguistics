# 6. SI Translate roadmap, cost summary and go/no-go criteria

Scope: English↔Zomi neural translation on a **commercially licensed** base model, built on the existing pipeline. This is a plan for the owner's review. **No step below starts without the owner's approval, and nothing changes production behaviour.**

## Principle

The order is dictated by what is blocking: rights and reviewed data first, evaluation second, measurement third, training fourth, serving last. Skipping ahead produces a model that cannot legally ship or cannot be shown to work.

## Mapping to the existing roadmap (added in v1.1)

The labels 1A–1G below are **work packages of this Intelligence plan**. They are not roadmap phases and do not rename [ROADMAP.md](../ROADMAP.md) Phases 0–6 or Releases 1–5. Gates in the roadmap and the milestones QO-0 to QO-4 in [QUALITY_OPERATOR_ARCHITECTURE.md](../QUALITY_OPERATOR_ARCHITECTURE.md) are unchanged.

| Work package | ROADMAP phase it belongs to | Release |
|---|---|---|
| 1A Rights and data | Phase 0 (runs continuously) and Phase 1 | Release 1 and ongoing |
| 1B Evaluation sets | Phase 0 | Release 1 and ongoing |
| 1C Workstation readiness | Phase 2 (preparation) | Release 4 |
| 1D Base-model selection | Phase 2 | Release 4 |
| 1E First commercial-eligible run | Phase 2 | Release 4 |
| 1F Human evaluation and shadow mode | Phase 2 exit gate | Release 4 |
| 1G Labelled experimental release | Phase 2 → Phase 3 (labelled experimental mode only) | Release 4 |

The v1.1 amendment ([07](07-gated-amendment-v1-1.md)) adds requirement identifiers `SI-*`; none changes this table.

## Phases

| Phase | Work | Output | Needs from the owner | Cost class |
|---|---|---|---|---|
| **1A. Rights and data** | Record the evidence for the sources that can realistically be cleared (owner-original data first); decide what to do with the Gemini corpus; correct the stale `manifest.json`; keep the readiness report current | Updated `rights.json` and DATA_RIGHTS.md (by the owner, with evidence); a list of commercially eligible records, expected to be small at first | Rights decisions; owner-original data; permissions from holders | Human time only |
| **1B. Evaluation sets** | Write guidelines; build and freeze `en-zomi-v1`, `zomi-en-v1`, `szsf-terms-v1`, `short-hard-v1`; zero leakage | Frozen sets with SHA-256 and agreement figures | Approval of guidelines and sets; independent native speakers if available; SZSF rules approval | Human time |
| **1C. Workstation readiness** | CUDA/PyTorch compatibility checks; add bf16, LoRA and 8-bit optimiser options to `train_mt.py`; benchmark script; tokenizer-fragmentation script | Measured VRAM, throughput, fertility for the candidates (non-commercial data allowed for **comparison**, weights labelled non-commercial and not deployed) | GPU purchase decision after the checks (doc 4) | Hardware + electricity |
| **1D. Base-model selection** | Run the measurements in doc 3 on 3–4 candidates; record licence commit SHAs and texts | Signed selection memo or "no commercial candidate passes" | Written licence decision | Electricity |
| **1E. First commercial-eligible run** | Fine-tune the selected base on **only** commercial-cleared data; evaluate on frozen sets vs baselines | Model card, scores, lineage | Go decision (below) | Electricity; rented GPU only if justified |
| **1F. Human evaluation and shadow mode** | Blinded native-speaker rating; offline shadow comparison, not user-visible | Reviewer report | Reviewer time; owner approval | Human time |
| **1G. Labelled experimental release** | Serve as the existing labelled experimental mode, CTranslate2 int8, only if every deployment gate passes | Experimental translation, clearly labelled machine translation | Explicit deployment approval | Serving cost |

SI Tokenizer, SI Standard and SI Memory work (vocabulary extension, SZSF scoring, contextual retrieval) enter only as measured improvements to SI Translate, after 1D. SI Chat, SI Reason and SI Core are **out of scope** of Phase 1.

## Cost summary (estimates; replace with measurements and quotes)

| Item | Estimate | Basis |
|---|---|---|
| Training compute per run (3B LoRA, ~20M tokens/epoch) | about 2–3 GPU-hours per epoch | FLOP estimate, doc 4 (unmeasured) |
| Electricity per run | cents to a few dollars | watts × hours × tariff |
| Rented GPU | $0 planned | Only if measurement shows a need; needs an approved budget and a quote |
| Hardware | Owner's quote for the 5060 Ti 16 GB or 3090 24 GB | Not estimated here |
| Inference per million tokens | Formula in doc 4; to be measured | Depends on measured throughput and amortisation |
| Human review | The dominant cost: about 280 reviewer-hours per 100,000 records at 10 s each (assumption) | Doc 2 |

## Go / no-go criteria

A gate is **go** only when every box is checked and the owner records the decision. Any unchecked box is **no-go**.

### Gate 1: start any training run that uses non-commercial data (research only)

- [ ] Run is labelled non-commercial research; output weights are labelled and never deployed
- [ ] Every source used has `train` cleared in `data/rights.json`; `uncleared_sources_included` is empty in the export manifest
- [ ] Hardware compatibility checks pass; a 2,000-pair trial completes with recorded memory and throughput
- [ ] No private text leaves the owner's machines

### Gate 2: select a commercial base model

- [ ] Exact checkpoint commit SHA pinned; licence text saved with its hash; owner's written decision recorded
- [ ] Licence reviewed for commercial use, derivative redistribution and use of outputs (Gemma-style derivative clauses reviewed explicitly)
- [ ] Tokenizer fertility measured on cleared Zomi text and within the agreed limit
- [ ] Zero-shot and short fine-tune scores on the **frozen** sets recorded for the candidates
- [ ] Fits the chosen GPU for training and meets the latency target on the intended serving format

### Gate 3: train a model intended for commercial use

- [ ] Gate 2 passed
- [ ] **Every** training record is commercial-cleared; second-person verification where Path C applies
- [ ] No provider-derived output or labels in the training data unless the provider's terms in force at generation time explicitly permit it, recorded per use
- [ ] No data from the Quality Operator lane; no AI-approved corrections (every correction approved by the owner)
- [ ] Frozen evaluation sets exist, with zero leakage, and are excluded from training, retrieval, prompts and tuning
- [ ] Budget approved if any rented GPU is used; data stays under the owner's control unless rights allow otherwise

### Gate 4: serve any neural translation to users

- [ ] Automatic gate passed in both directions: beats retrieval and any approved baseline on chrF++ with paired-bootstrap p < 0.05
- [ ] SZSF terminology compliance meets the owner's threshold on `szsf-terms-v1` (requires approved rules)
- [ ] Blinded human rating completed; hallucination and omission rates below thresholds the owner sets before seeing results
- [ ] Latency, time to first token and concurrency meet targets on the shipped format
- [ ] Model card complete: base model and licence, every data source with rights, training date, scores, known failure modes
- [ ] `serving.json` cleared; the backend's existing refusal of uncleared models stays on
- [ ] Output labelled as machine translation until reviewers approve; no silent replacement of the existing retrieval behaviour

### Gate 5: commercial (paid) use

- [ ] Gates 2–4 passed with a commercially licensed base and commercial-cleared data only
- [ ] Owner's signed Pro decision recorded (PRO_PLAN.md)
- [ ] Production deployment approved explicitly by the owner; no auto-publish

## What would stop the plan

- Doc 3 measurements show no commercial candidate handles Zomi tokenisation acceptably: do not train; invest in tokenizer work or a byte-level option first.
- The cleared, commercially usable Zomi data stays too small to improve on retrieval: no model ships; the effort stays on data clearance and owner-original data.
- The Gemini terms do not permit training another translation model: the 1.77M corpus remains unusable for training; it can still serve as a **review queue** and a source of English sentences to translate by hand.

## Decisions requested from the owner

1. Approve Phase 1A–1B as the next work (rights evidence, evaluation sets), with owner-original data as the first commercial-clearance route.
2. Say whether independent native speakers will be available for the evaluation sets, or whether the sets are labelled "single-authority".
3. Approve the workstation compatibility checks and the doc 3 measurements using non-commercial data for comparison only.
4. Confirm GPU choice only after those measurements (16 GB vs 24 GB).
5. Confirm that no hosted model receives any hidden evaluation item unless separately approved.
