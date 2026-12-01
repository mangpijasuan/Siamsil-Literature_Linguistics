# SI Speech and Real-Time Translation — gated extension v1.2

Status: **Proposed; owner review required.** Extends [v1.1](07-gated-amendment-v1-1.md), not a competing roadmap. Release 1 remains the current target. No runtime feature, provider, collection, training, expenditure, or deployment is authorized by this document.

## Scope and placement
Phase 0 retains speech rights, consent and evaluation preparation through the existing [Speech Data Lab](../SPEECH_DATA_LAB.md), PRs 1–6. Phase 4 Translate may evaluate debounced live text using the existing authorized translation path; generated text remains experimental until Phase 2 passes. Phase 6 / Release 4 owns live speech, captions, conversation and interpretation; Phase 5 licensing gates apply to paid use. Native clients belong to Release 5. Existing phase, release, QO and Speech Data Lab identifiers remain unchanged.

## Baseline and dependencies
The Speech Data Lab documents PR 1 rights/consent records and default-deny eligibility; its later ingestion, segmentation, review, release and baseline work must be checked against current code before claiming completion. [Audio consent](../AUDIO_CONSENT.md) is a draft, not authority to collect. The [QO-1 foundation](../QUALITY_OPERATOR_FOUNDATION.md) is development-only token metering and caps, not streaming metering or a production tenant system. Existing translation quality, commercial rights and frozen evaluation gates remain binding. This extension is a proposal, not a complete speech code audit.

## Proposed requirements and acceptance evidence
All entries below are **Proposed** unless explicitly deferred or blocked; identifiers describe requirements, not new roadmap phases.

| ID | Requirement | Acceptance evidence / gate |
|---|---|---|
| SI-SP-001 | Live text translation, debounce, cancellation, sequence IDs, latest result wins | Test rapid typing, stale results, Unicode, reconnect, input bounds and cost; preserve originals and model labels |
| SI-SP-002 | Speech data and consent | Reuse Lab PRs 1–6; current per-use rights and all-speaker consent, lawful intake, private storage, withdrawal and export-denial tests; no collection until approved |
| SI-SP-003 | Streaming session protocol | Authenticated server-scoped session, bounded audio frames and queues, sequence/timestamps, partial/final transcript revisions, backpressure, idle and maximum duration, reconnect and cancellation; tests for loss, replay, duplication and cross-tenant access |
| SI-SP-004 | English ASR → Zomi captions | Compare approved ASR and MT against frozen human references; report latency, quality, cost and failures; machine output visibly labeled |
| SI-SP-005 | Zomi ASR → English captions | Native-speaker evaluation on speaker-disjoint Tedim audio; report WER/CER, names, noise and code switching; abstain on unreliable speech |
| SI-SP-006 | Zomi and English TTS | Verify model and voice rights separately; owner-reviewed pronunciation, intelligibility and naturalness, time to first audio; generic voices by default; no cloning without specific consent |
| SI-SP-007 | Audio economics | Extend QO-1 reservation/settlement to audio duration, generated characters or audio tokens, compute and concurrency; reserve bounded chunks before dispatch, reconcile retries/cancellation/disconnect, stop streams at cap or unavailable ledger; no duplicate charges |
| SI-SP-008 | Privacy and security | Explicit microphone permission and participant notice; no recording or transcript retention by default; scoped opt-in, deletion, encryption, redacted logs, tenant isolation and short-lived session credentials; never reuse customer audio for training by default |
| SI-SP-009 | Evaluation and observability | Frozen human-reviewed speech/text sets, versioned reports, p50/p95 end-to-end latency, time to first partial/final caption/audio, real-time factor, revision rate, WER/CER, semantic adequacy, omissions, noise robustness, cost per accepted minute and concurrency/load results |
| SI-SP-010 | Two-way conversation | Separate speaker turns, language direction, echo suppression, playback cancellation and fallback to text; only after directional ASR/MT/TTS gates |
| SI-SP-011 | Live events | Church, education and meeting captions: authorized host, audience access, scoped stream, reconnect, fan-out, explicit retention, load and isolation tests; after caption quality and operations gates |
| SI-SP-012 | Simultaneous speech-to-speech | Deferred until incremental translation stability, voice quality, bounded lag, safety and economics demonstrated; offline/native modes also deferred until measured need |

## Architecture hypothesis
Web/PWA microphone or typed input → authenticated session and budget guard → audio preprocessing (noise handling, voice activity detection) → streaming ASR → incremental MT with authorized terminology/context → captions → optional streaming TTS. Reuse deterministic lookup, verified terminology and rights checks from v1.1; RAG remains evaluation-only under SI-RAG-001. Use short bounded context; do not send the entire conversation or corpus to a provider. Evaluate WebSocket first for client/server streaming; evaluate WebRTC for interactive media when measurements justify it. Maintain existing Next.js/FastAPI architecture; no new service, Redis, vector database or dependency is approved. Partial hypotheses are replaceable, final segments are versioned; do not silently rewrite original speech. Explicit fallback to text or a clear unavailable state, not silent premium-provider escalation.

## Model research (unverified candidates)
Evaluate Whisper for English ASR, Meta MMS-ASR for potential Tedim coverage, facebook/mms-tts-ctd for Tedim synthesis, SeamlessStreaming architecture for simultaneous interpretation, and commercially eligible alternatives. Verify exact checkpoint, supported language/direction, license, dataset provenance, provider terms and privacy independently under SI-PRV-001 before any use. Noncommercial weights are research-only within applicable terms; no assumption that Tedim support or commercial permission exists. Compare local GPU experiments with hosted options only after authorization. Proprietary training remains blocked until applicable model/data rights and evaluation gates pass.

## Data governance
Use ctd for Tedim per existing policy; Zomi in UI. Preserve speaker-disjoint and source-family-disjoint evaluation; no frozen references in training, prompts, retrieval or cache. Owner remains sole linguistic approver; reconcile older Lab transcript-review wording separately without weakening independent rights verification. AI transcripts/translations remain machine drafts; human approval does not create rights. Do not scrape media, copy recordings from public platforms, or store personal audio in Git. Existing consent policy, separate ASR/TTS/commercial permissions, adults-only initial intake and withdrawal rules apply. Live-session consent is separate from corpus contribution consent. No high-stakes medical/legal interpretation claims.

## Gated sequence (not scheduled)
1. Phase 0: confirm Lab readiness, rights, consent, frozen text and speech evaluation design; prepare authorized pilot only with separate approval.
2. Phase 4: measure existing text path, propose live-text UX behind disabled flag.
3. Phase 6: English speech → Zomi captions prototype after applicable text/model/provider gates; use synthetic or authorized test audio.
4. Phase 6: Zomi speech → English captions and TTS evaluated separately.
5. Phase 6: two-way conversation and event captions after directional quality, cost, privacy, load and rollback gates.
6. Phase 6: simultaneous audio interpretation after measured feasibility; Phase 5 commercial gate before any paid offering; Release 5 for native clients.

Each implementation is a separate owner-approved PR with tests, dated evidence, feature flags, rollback and no production activation by default. Establish latency, quality and cost targets only after measured baselines and owner approval. No promises of real-time accuracy, savings, dataset size or throughput. Do not interrupt QO-1, frozen evaluation, existing rights decisions or protected release work.

## Owner checkpoint
Approve this as documentation direction only; separately approve any provider/model evaluation, recording collection, infrastructure, runtime implementation, commercial pricing, deployment or publication. Update the existing readiness matrix only with evidence; do not infer readiness from this proposal.
