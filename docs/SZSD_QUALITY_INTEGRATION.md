# SZSD quality integration contract

Status: proposed implementation gate; no new engine claimed. The owner-approved architecture is in [SZSF_INSTITUTIONAL_ARCHITECTURE.md](SZSF_INSTITUTIONAL_ARCHITECTURE.md); the structural intake pilot is in [SZSD_INTAKE_AUDIT.md](SZSD_INTAKE_AUDIT.md).

## Reuse, do not duplicate

Existing dictionary_audit.py detects duplicate headwords, Zomi variants, English inflections, missing Zomi/POS and nonstandard forms using adopted rules. DICTIONARY_AUDIT.md documents private findings and owner-only accept/reject/defer. DICTIONARY.md documents PostgreSQL editorial senses and backend/scripts/dictionary_review.py owner-decides workflow. Preserve stable ZE/ZD/ZS IDs and append-only decisions; do not create a competing approval store.

## Integration gates

1. Owner runs structural intake on authorized local copy and supplies sanitized aggregate counts and column names (no text). Confirm headword language, sense granularity, POS, equivalents, examples and stable source identifiers. Map to existing import contracts, with explicit dry run, hash pin and rollback. No production source switch.
2. Adapt existing reference import to the actual SZSD schema. Run existing audit on isolated local reference database. Check that all findings remain candidates and that homonyms and distinct senses are preserved. Keep raw and standardized text separate.
3. Prioritize review: missing required values and invalid identifiers first; adopted-rule violations and duplicate candidates next; missing optional examples and POS separately. No automated semantic correctness claim.
4. AI assistance is optional and disabled for restricted sources. Any future local model must propose only, identify model/rule version, evidence and uncertainty, and bind proposals to source/sense revision. External model use requires explicit per-use rights and owner authorization. Synthetic fixtures only during assistant development.
5. Route accepted linguistic corrections through existing owner-only review/revision flow; stale text invalidates prior approval. Rights eligibility is independent. No bulk approval based on a score.
6. Before release, verify source hash, audit counts, owner decisions, rights checks, benchmark isolation, reproducible release build, rollback and API regression. No release or deployment without owner approval.

## Pilot acceptance

Use synthetic examples of duplicate labels with distinct senses, missing values, adopted-rule variants, stale review hashes and rejected proposals. Confirm no mutation of source or live DB, no external calls, no automatic approval, and no raw text in shared reports. Owner runs a bounded local pilot before scaling; actual schema and corpus rights are blockers. Existing audit output contains text and must stay private; share only reviewed aggregate summaries.
