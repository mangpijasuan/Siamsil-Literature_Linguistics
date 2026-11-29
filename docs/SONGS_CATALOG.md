# Siamsil Songs: private catalog workflow

Status: **tooling and workflow. No song is approved, no catalog service is deployed, and no lyrics are in this repository.** It builds on the merged reader (PR #108, `/songs` and `/api/songs`) and the private extraction scripts in `siamsil-data` (PR #12: `scripts/extract_galhiam_songs.py`, `scripts/export_approved_songs.py`, `songs/IMPORT_GUIDE.md`).

## Rights position (read first)

`data/rights.json` records `zomi_worship_songs` as `display: cleared` and `train: cleared` on written permission held privately by the owner, and **`redistribute: not_permitted`**. So songs may be *shown* in the app but not offered as a download or dataset. Display permission is also confirmed **per song** by the owner (`siamsil-data/songs/IMPORT_GUIDE.md`, step 3). The tooling therefore never decides permission: it records the owner's answer.

## Rules this workflow keeps

- Lyrics stay **outside every git checkout**. The tool refuses to read or write a lyrics file inside the checkout. The review sheet and every report contain **no lyrics**.
- Text is verbatim: line breaks, spacing, spelling and punctuation are not corrected.
- **Nothing is approved automatically.** A song becomes `approved` only when the owner's sheet says `approve` **and** `permission verified = yes`. `approve` without permission becomes `held`.
- Only approved songs reach the catalog. A deploy, a catalog service and the production setting `SIAMSIL_SONGS_API_URL` are separate owner decisions.

## Steps (`ml_pipeline/scripts/songbook_catalog.py`)

```bash
# 1. in siamsil-data: page-level extraction (already built in PR #12), output outside the checkout
python scripts/extract_galhiam_songs.py --pdf "songs/Galhiam Labu.pdf" --out /secure/pages.jsonl
# 2. split pages into songs; every record is "unreviewed"; prints counts only
python3 ml_pipeline/scripts/songbook_catalog.py structure /secure/pages.jsonl --out /secure/draft.jsonl
# 3. an index for the owner (page range, number, title, key, flags, decision columns; no lyrics)
python3 ml_pipeline/scripts/songbook_catalog.py review-sheet /secure/draft.jsonl --out /secure/review.xlsx
# 4. the owner fills the sheet (decision, permission verified, confirmed number/title, author), then:
python3 ml_pipeline/scripts/songbook_catalog.py apply-review /secure/draft.jsonl /secure/review.xlsx --owner-code E01 --out /secure/reviewed.jsonl
# 5. only approved and permission-verified songs; same {"songs": [...]} contract as the siamsil-data exporter
python3 ml_pipeline/scripts/songbook_catalog.py export /secure/reviewed.jsonl --out /secure/catalog.json
```

The owner compares each sheet row with the PDF page range it names. A text correction is made by fixing the source and re-extracting; the sheet only confirms number, title and author.

## Extraction result on `songs/Galhiam Labu.pdf` (2026-11-29; counts only)

| Measure | Result |
|---|---|
| Pages | 266, all with a selectable text layer (no image-only pages, no OCR used) |
| Fidelity check | two independent extractors (PyMuPDF and poppler `pdftotext`) agree within 3% on word count for 265 of 266 pages (the largest difference is 4.6%); no replacement or control characters |
| Songs found | **257** (227 numbered, 30 unnumbered) across pages 1–258 |
| Numbering | numbers run 1 to 288 with **61 absent** (for example odd numbers early in the book); none duplicated; none out of order |
| Unnumbered | 30 titles with no number: 29 in the unnumbered supplement (pages 229–258) and 1 mid-book (page 13). Numbers are **not guessed**; the owner confirms them |
| Index pages | 8 pages (259–266) of titles, excluded from the songs; used as a cross-check: 247 of 257 song titles appear in it, so **10 are flagged `title_not_in_index`** |
| Key markers | 241 songs print a key such as (F) or (Key: E) |
| Sections | 194 choruses `(Cho)`, 39 numbered verses, 908 unnumbered stanzas (most verses are not numbered in the book) |
| Author credits | **0 found** in the text layer (no credit lines at all); every `author` is empty and needs the owner's input |
| Other flags | 1 song whose first printed verse is not numbered 1 |
| Status | 257 `unreviewed`, 0 approved, 8 index pages `excluded` |

Song boundaries are a heuristic (a numbered ALL-CAPS title, or an ALL-CAPS title alone at the top of a page). The cross-check and the flags are there to aim the owner's review, not to replace it.

## Reader connection (verified locally with synthetic content)

The merged reader reads `SIAMSIL_SONGS_API_URL` (HTTPS only) and optional `SIAMSIL_SONGS_API_TOKEN` through `frontend/app/api/songs/route.ts`. This was verified end to end on the production build with a **synthetic** three-song catalog served over HTTPS with a bearer token (self-signed certificate, test only): the route returned the catalog, the list, search, reader and font controls worked on desktop and mobile, there were no console errors and no horizontal overflow, including a very long title. Screenshots are in `docs/screenshots/songs-reader/` and contain **placeholder text only**. No frontend code changed.

## Remaining blockers and decisions (for the owner)

1. **No song is approved.** The reader shows an empty state until the owner reviews the sheet.
2. **Per-song display permission** must be confirmed by the owner for each approved song.
3. **Catalog service:** an access-controlled HTTPS service (or protected static endpoint) does not exist; hosting it is an owner decision, as is setting the production environment variables.
4. **Bulk exposure.** `/api/songs` returns the whole approved catalog in one response. With `redistribute: not_permitted`, the owner should decide whether that is acceptable or whether to split it into a list endpoint plus one-song-at-a-time reads with rate limits. That is a separate reviewed change.
5. **Credits.** The PDF text has no author credits; the owner supplies them or leaves them empty.
6. **Unnumbered songs and number gaps** need the owner's confirmation against the printed book.

## Readiness

| Item | State |
|---|---|
| Structuring, review sheet, owner apply-review and export (`songbook_catalog.py`, 18 tests, synthetic data) | Built — development only |
| `/songs` reader (merged #108) with a synthetic catalog | Verified locally |
| Approved song catalog | Not built (no song approved) |
| Catalog service in production | Not built |
