# 4. Hardware compatibility, training configurations and cost estimates

Every figure here is an **estimate from parameter counts and published specifications, not a measurement**. The first deliverable of Phase 1B is to replace the estimates with measured numbers from the owner's machine (the 2,000-pair trial in doc 6). Prices are deliberately not quoted: obtain current quotes before any purchase or rental is approved.

## The machine

| Part | Spec given | Consequence |
|---|---|---|
| CPU | Existing Intel Core i7 (generation not stated) | Fine for data loading, tokenisation and CTranslate2 CPU serving tests. Confirm the model. |
| RAM | 32 GB DDR4 | Loads a 3B model in fp32 (12 GB) or a 7B in bf16 (about 15 GB) with room left. Training is GPU-bound, so RAM is not the constraint. |
| Board | ASUS ROG Strix Z390-H | PCIe 3.0 x16. A PCIe 5.0 x8 card (RTX 5060 Ti) will link at 3.0 x8 (about 8 GB/s). That is enough for single-GPU training and inference; it only slows initial weight loading. Check the BIOS is current. |
| GPU, option A | RTX 5060 Ti 16 GB (Blackwell, `sm_120`) | Needs a PyTorch build with CUDA 12.8 or newer and Blackwell kernels (**R**: verify the exact minimum PyTorch version). Memory bandwidth about 448 GB/s (**R**). Low power (about 180 W). |
| GPU, option B | RTX 3090 24 GB (Ampere, `sm_86`) | Mature CUDA/PyTorch support, bf16 supported, no FP8. Bandwidth about 936 GB/s (**R**), roughly twice option A for inference. Large card (about 3 slots) and about 350 W: check case clearance and that the PSU and PCIe cables suit it. |

Compatibility checks to run first (no cost, no data): `nvidia-smi`; `python -c "import torch; print(torch.__version__, torch.version.cuda, torch.cuda.get_device_name(0), torch.cuda.get_device_capability(0))"`; a bf16 matmul and a 2,000-step toy training run to confirm kernels exist for the card.

## Current pipeline on this hardware

`train_mt.py` already selects CUDA (`pick_device`) and uses Adafactor with gradient checkpointing; it was developed on Apple silicon. It trains in fp32 with no LoRA or mixed precision, so on CUDA it is **unvalidated and memory-hungry**. Phase 1B adds, in the same script (no second trainer): a `--precision bf16` option, a `--lora` option (PEFT) with optional 4-bit base weights, and an 8-bit optimiser option. Existing defaults and the existing rights gates stay unchanged.

## Memory model (estimates)

| Regime | Bytes per parameter | 600M | 1.2B | 3B | 7B |
|---|---:|---:|---:|---:|---:|
| Full fine-tune, AdamW, mixed precision (weights + grads + 2 optimiser states + master copy) | ~16 | ~9.6 GB | ~19 GB | ~48 GB | ~112 GB |
| Full fine-tune, Adafactor, bf16 | ~6–8 | ~4–5 GB | ~8–10 GB | ~18–24 GB | – |
| LoRA, bf16 base (weights 2 B/param + small adapters) | ~2 + adapters | ~1.2 GB | ~2.4 GB | ~6 GB | ~14 GB |
| QLoRA, 4-bit base | ~0.5 + adapters | ~0.3 GB | ~0.6 GB | ~1.6 GB | ~3.5 GB |

Add activations (batch × length × layers; reduced by gradient checkpointing) and CUDA overhead, typically a few GB at the micro-batches below.

## Training configurations

Both configurations are research-trial settings for **comparing bases and measuring cost**. They are not approved training runs; the data used must follow the gates in doc 6.

### Configuration 16 GB (RTX 5060 Ti)

| Setting | Value |
|---|---|
| Primary target | MADLAD-400-3B-MT (if it wins doc 3) with **LoRA**, base in bf16; fall back to QLoRA 4-bit if peak memory exceeds ~14.5 GB |
| Small baselines | mBART-50 / M2M-100 418M, full fine-tune with bf16 and Adafactor |
| Precision | bf16 compute, fp32 optimiser state for adapters |
| LoRA | rank 16, alpha 32, dropout 0.05, all attention and feed-forward projections (to confirm per architecture) |
| Max length | 192 tokens source and target; sort-by-length batches (existing `length_batches`) |
| Micro-batch × accumulation | 4 × 8 = 32 sentences per update (matches the existing 32) |
| Gradient checkpointing | On |
| Optimiser | AdamW 8-bit for adapters (or Adafactor); LR 1e-4 for LoRA, cosine, 3% warm-up |
| Epochs | 1 for the trial; 2–3 for a real run, chosen on validation chrF++, not loss |
| Evaluation | Existing `evaluate()` with beams 4 on validation; full gate only on the frozen set |
| Not feasible | Full fine-tune above ~600M; any 7B beyond QLoRA with short sequences |

### Configuration 24 GB (RTX 3090)

| Setting | Value |
|---|---|
| Primary target | MADLAD-400-3B-MT, LoRA rank 32 (bf16 base); optional second-stage 7B QLoRA |
| Small baselines | mBART-50 / M2M-100 1.2B full fine-tune with bf16 + Adafactor (about 8–10 GB estimated) |
| Max length | 256 |
| Micro-batch × accumulation | 8 × 4 = 32 |
| Gradient checkpointing | On for 3B and 7B; optional for ≤1.2B |
| Optimiser, LR, epochs | As above; LR may use 2e-4 for LoRA |
| Extra | Room for evaluation with larger beam batches while training state is resident |

Both: seed fixed and recorded; `train_meta.json` extended with CUDA, driver, PyTorch, PEFT and bitsandbytes versions; checkpoints written to a local path, never uploaded.

## Time estimates (order of magnitude)

Compute ≈ 6·N·D FLOPs for full fine-tuning and ≈ 4·N·D for LoRA, where N is parameters and D is training tokens. Phase 1 cleared data is small: if about 120,000 verse pairs plus owner-original data are used in both directions at about 70 tokens per sentence, D ≈ 20 million tokens per epoch.

| Run | FLOPs per epoch | At 25 TFLOP/s sustained | At 40 TFLOP/s sustained |
|---|---:|---:|---:|
| 600M full fine-tune | 7.2×10¹⁶ | ~48 min | ~30 min |
| 3B LoRA | 2.4×10¹⁷ | ~2.7 h | ~1.7 h |
| 7B QLoRA | 5.6×10¹⁷ | ~6.2 h | ~3.9 h |

Sustained TFLOP/s on these cards is **unmeasured** (**M**); real numbers are often lower because of checkpointing, short sequences and dequantisation. The point is that Phase 1 training is hours, not weeks. Data and review time dominate the schedule.

## Inference estimates

Single-stream decoding is memory-bandwidth bound: tokens per second ≈ bandwidth ÷ bytes of weights read per token.

| Model, format | Weights | Upper bound on RTX 5060 Ti | Upper bound on RTX 3090 |
|---|---:|---:|---:|
| 3B, int8 | ~3 GB | ~150 tok/s | ~300 tok/s |
| 3B, 4-bit | ~1.6 GB | ~280 tok/s | ~580 tok/s |
| 600M, int8 | ~0.6 GB | ~750 tok/s | ~1,500 tok/s |

These are ceilings; real throughput is lower, and batching raises aggregate throughput at the cost of per-request latency. CPU serving (the existing CTranslate2 int8 path, 100–350 ms per sentence for a 600M model per the docs) is the intended deployment target for mobile-class and low-cost serving; a 3B model on CPU needs measurement before any claim.

## Cost estimates (formulas and placeholders)

| Item | Formula | Notes |
|---|---|---|
| Local electricity per run | (system watts ÷ 1000) × hours × tariff | e.g. 330 W × 10 h × tariff. At any plausible tariff this is cents to a few dollars per run. |
| Rented GPU, only if justified | hourly rate × measured hours | **Quote required.** Use only for measured needs: model needs >24 GB (full-parameter 7B+), a run exceeds an agreed number of local days, or a required measurement cannot be done locally. Needs an approved budget; training data must stay on machines the owner controls unless the rights allow otherwise. |
| Hardware purchase | owner quote | Not estimated here. Decision between A and B in doc 6. |
| Inference cost per million tokens | (hourly serving cost ÷ tokens per hour) × 10⁶ | Hourly cost = electricity + amortised hardware (or rental). Throughput measured by the benchmark in doc 5. |
| Human review | records × seconds ÷ 3,600 | The largest cost by far. 100,000 records at 10 s each ≈ 280 hours (assumption, measure on the first batch). |

## Choosing A or B

- **24 GB (3090)** is the better research card: more headroom for 3B and 7B, roughly double the decode bandwidth, mature CUDA. Costs: power, size, no warranty if second-hand, older architecture.
- **16 GB (5060 Ti)** is cheaper to run and quieter; fits the 3B LoRA and all small baselines; needs a recent PyTorch for Blackwell, and may force QLoRA or shorter sequences at 7B.
- Recommendation: decide after the compatibility checks and doc 3 measurements, using the first measured trial. If doc 3's lead candidate is 3B and quality is data-limited, 16 GB is enough for Phase 1. If the tokenizer measurements point to a 7B-class model, 24 GB is justified. Do not buy ahead of that evidence.
