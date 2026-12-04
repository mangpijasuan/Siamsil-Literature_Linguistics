# SZSF institutional linguistic architecture

Decision: approved by the project owner (O01), 2026-12-03. Implementation pending. Proposed specification release: 1.0.0.

## Authority and terminology

| Standard | Responsibility |
|---|---|
| SZSF — Siamsil Zomi Standard Form | Umbrella linguistic authority and adopted rules |
| SZSD — Siamsil Zomi Standard Dictionary | Lexical entries, senses, definitions and examples |
| SZST — Siamsil Zomi Standard Translation | Contextual equivalence, translation quality and evaluation |
| SZSG — Siamsil Zomi Standard Grammar | Morphology, syntax and grammatical rules |
| SZSO — Siamsil Zomi Standard Orthography | Spelling, punctuation and writing conventions |

The existing Siamsil Zomi Standard Format (also historically abbreviated SZSF) remains the versioned interchange schema documented in SZSF.md. In new governance prose SZSF means Standard Form; refer to the existing schema as the SZSF interchange format. Do not rename schema fields, CLI commands, paths or identifiers. The third-party Zolai Standard Format is distinct.

## Dictionary source transition

The forthcoming owner-supplied 75,000+ headword SZSD Master File is designated the intended primary dictionary. It has not been received, counted, validated or released. Keep the current 50K Translation Master build input until an explicit release cutover; retain previous sources unchanged as references with their own rights. Essential 3000 remains a learner resource. No automatic merge of third-party sources.

Proposed logical entry contract: stable entry and sense IDs; explicit headword language and direction; original and normalized text; English, Zomi and optional Burmese equivalents; part of speech, definitions, examples, dialect and source references; per-use rights keys; review status, owner approval timestamp, revision and rule version. Map actual workbook columns to the existing dictionary and interchange contracts after inspection; no schema migration is authorized by this document.

## Editorial and rights governance

O01 is the sole required linguistic authority under GOVERNANCE.md and the 2026-11-19 decision in SZSF.md. AI proposes changes only. Record explicit individual or scoped batch decisions, immutable input hashes, before/after revisions and audit history. Never infer approval from upload, automatic validation or model output. Preserve existing tier rules. Optional independent review remains valuable.

The owner supplied a rights register on 2026-12-03 expressing clearance intent for seven uses across the listed sources. This decision is distinct from evidence of third-party grants, provider terms, attribution and privacy. Reconcile separately under RIGHTS_POLICY.md; no active rights flags or checker changes in this PR. No raw restricted data in app Git, AI prompts or logs. Existing privacy exclusions remain.

## Translation, grammar and orthography

SZST uses eligible SZSD lexical knowledge and approved contextual examples, not word substitution alone. Evaluate adequacy, fluency, terminology, negation, numbers, entities and dialect; use independent held-out benchmarks with exact and near-duplicate checks. Do not claim neural generation is implemented. SZSG and SZSO rules need stable IDs, examples, scope, exceptions, owner decisions and regression tests; reuse adopted ZS rules and preserve original text. No automatic adoption of external spelling guides.

## Release and integration

Private siamsil-data retains masters, provenance, reviews and manifests. The existing controlled pipeline produces immutable SQLite language releases for FastAPI and Next.js; PostgreSQL retains mutable state. Keep existing API contracts and public product names. Independently version standards and datasets; pin compatible rule, schema, source and rights versions in manifests. Record SHA-256, unique headword/sense counts, approval and exclusion counts, build revision and validation results. Only rights-eligible and appropriately reviewed records enter each new release/use. Retain rollback artifacts.

Acceptance gates: owner upload and schema mapping; structural audit with synthetic fixtures and local authorized execution; review workflow verification; rights reconciliation; reproducible build and regression tests; owner release approval. No production deployment, model training, external corpus transfer or source relocation authorized. PR #139 remains separate.
