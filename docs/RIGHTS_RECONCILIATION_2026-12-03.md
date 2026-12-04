# December 3 owner rights reconciliation

O01 supplied data_rights_all_cleared.json on 2026-12-03, requesting clearance of all seven uses for 26 sources (182 decisions). The companion [decision ledger](owner-rights-decisions-2026-12-03.json) records the authorization intent, not a license or effective runtime decision. Existing evidence, restrictions and checker remain unchanged.

## Resolution requirements

- Parallel corpus: verify English source licenses and attribution and generation-time provider terms for each use; combined pairs require both components.
- Bible editions, songs, Haokip-Lind, grammar and literature: verify grantor authority and written scope; preserve explicit commercial and redistribution exclusions unless new evidence changes them. KJV territorial limits remain.
- TongDot: obtain written scope including commercial use if requested.
- 50K and earlier dictionary, daily phrases, Paumkim and owner headwords: establish authorship, source lineage and applicable clearance path. Essential 3000: preserve existing training decision; assess other uses separately.
- WEB: preserve existing documented public-domain decisions.
- Zolai Standard Format and church website: retain current restrictions; privacy and copyright require separate assessment.
- Forthcoming SZSD master: no inherited clearance. Record exact input hash, source-level provenance, owner-original attestations where applicable, and per-use evidence. O01 linguistic review is independent of rights.

## Acceptance

Reconcile each source/use under RIGHTS_POLICY.md, including independent verification where required. Do not replace the active register with blanket cleared statuses. Run the existing checker and regression tests before any effective status change. No raw corpus access, external transfer, training, redistribution or deployment authorized by this documentation PR.
