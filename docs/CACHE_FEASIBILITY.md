# Cache feasibility assessment (exact-match first)

Status: **assessment and measurement tooling. No repeat rate and no saving has been measured, and none is claimed.** It supports requirement `SI-CCH-001` ([intelligence/07](intelligence/07-gated-amendment-v1-1.md), owner-approved Option A) and the cost plan's rule "count its hit rate on real traffic before relying on it" ([TRANSLATION_COST_PLAN.md](TRANSLATION_COST_PLAN.md)). Redis and semantic caching stay **Deferred**.

## Findings (from the repository, 2026-11-29)

1. **There is no authorised request data to measure.** No production traffic, request log or customer text was available to this work, and none was read. No figure below is a measurement.
2. **Today's logs cannot answer the question, by design.** The access log records the route pattern, status and duration only, "never query strings or bodies" (`backend/http_contract.py`, enforced by `backend/tests/test_api_privacy_limits.py`). Exact repeats cannot be derived from it. Measuring them needs new instrumentation, which is a runtime and privacy change that needs the owner's approval first.
3. **No production request reaches a paid provider today.** Siamsil AI is retrieval-only (`backend/routers/ai.py`) and the only hosted-model path is development-only (`backend/services/hosted_mt.py`). Provider cost that an exact-match cache could avoid is therefore **zero by construction** until a paid path exists. An exact lookup against reviewed rows is already how deterministic translation works (`backend/tests/test_translate_exact_lookup.py`).
4. **What a cache could still change today** is latency and database load for repeated local lookups. That is not measured either, and there is no evidence it is a problem.

So the question "what would an exact-match cache save?" cannot be answered yet, and an estimate made now would be invented.

## What must be true before a saving can be estimated

| Condition | State |
|---|---|
| A paid provider path exists in production | Not built (`SI-PRV-001` reviews and QO-1 adapter come first) |
| Request data the owner authorises for measurement, with a stated purpose | Not provided |
| Requests that would reach the provider are separable from those answered locally | Not built |
| A dated provider price and measured tokens per request | Not available |
| Reuse is allowed for those outputs (`SI-GOV-001`, knowledge class C) and tenant-scoped (`SI-GOV-002`) | Not built at application level |

## Measurement options (neither is run)

**A. Owner-supplied sample (available now).** The owner exports a sample of requests they are authorised to analyse and runs the script locally. The text never leaves the owner's machine and is not committed.

```bash
python3 ml_pipeline/scripts/repeat_rate_report.py requests.jsonl --ttl-hours 24
```

Input lines are `{"direction": "en-zomi", "text": "...", "at": "2026-03-10T12:00:00Z"}`, or `{"direction": ..., "digest": "<64 hex>"}` when the text must not be handled at all. Output is **aggregates only**: requests, unique requests, exact repeats and rate, repeats within a time-to-live, counts of keys by frequency, and the share of requests in the most repeated keys. It never prints or stores text or digests. Text is reduced in memory to a keyed digest with a per-run random key. It reports a cost figure only if every price and token input is supplied with a dated source, and labels it "arithmetic on operator-supplied inputs, not a measurement or a forecast".

**B. Opt-in aggregate counters (proposal; not built).** Off by default and enabled only with the owner's approval and a published purpose. Reduce each normalised request to an HMAC with a daily-rotating key held server-side, count occurrences only, keep no text, no user or tenant identifier and no timestamp finer than the hour, and delete after a short retention. Export counts to the same report. A runtime change, so its own PR.

## What the measurement would and would not say

- It measures **exact** repeats of the same direction and normalised text, which is what an exact-match cache answers. It says **nothing about paraphrases**, so it cannot justify semantic caching.
- It measures the file given. It cannot tell whether that file is representative of future traffic.
- A repeat rate alone is not a saving. Saving is the repeated requests that would have gone to a paid provider, times their cost, minus the cost of running the cache; the first term is zero until condition 1 holds.
- Reused answers must pass the same quality check as fresh ones on the frozen evaluation sets. A cached answer that differs from a fresh one is a defect, not a trade-off.

## Decision rule for building an exact-match cache

Build only when **all** hold: the conditions above are met; a measured exact-repeat rate on provider-bound requests exists; the owner has set a threshold for "worth building" after seeing the measurement; and tenant scoping and provenance checks pass. This document sets **no threshold**, because any number would be invented.

Redis requires a measured need that the existing database and in-process structures cannot meet ([ARCHITECTURE.md](ARCHITECTURE.md)). Semantic caching requires evidence that paraphrase matches preserve meaning for Zomi and that exact-match misses are mostly paraphrases. Neither is justified by anything measured.

## Readiness

| Item | State |
|---|---|
| Repeat-rate report (`ml_pipeline/scripts/repeat_rate_report.py`, 11 tests, synthetic data) | Built — development only |
| Measured exact-repeat rate | Not built (no authorised data) |
| Opt-in aggregate counters | Proposed |
| Exact-match cache | Proposed |
| Redis, semantic cache | Deferred |

## Open items for the owner

1. Do you want option A (a sample you export and run locally), option B (an opt-in counter, as a separate reviewed PR), or neither until a paid path exists? My recommendation: neither yet. The cheapest honest answer is that nothing is at stake until a paid provider path ships; measure then.
2. If a sample is run, which requests are authorised, for what stated purpose, and who may see the aggregate output?
