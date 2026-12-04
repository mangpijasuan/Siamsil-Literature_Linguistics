# SZSD intake audit pilot

Run only as owner on authorized local data, outside AI-accessible folders. Develop and test with synthetic fixtures only.

CSV pilot: export a local UTF-8 CSV copy without modifying the original workbook; preserve both hashes locally. Choose actual headword and meaning columns after inspecting the workbook yourself. Example using synthetic column names:

```sh
python3 ml_pipeline/scripts/szsd_intake_audit.py /private/master.csv --headword word --meaning meaning --entry-id id
python3 -m unittest discover -s ml_pipeline/scripts -p test_szsd_intake_audit.py
```

Requires Python 3.11+. Output contains aggregate counts and input hash, no source text or paths. Review before sharing; remove hash if necessary. Duplicate headword/meaning is a candidate, not proof of duplicate sense. Casefold counts are approximate; no linguistic correctness or rights decision is made. IDs are checked only if mapped; no IDs are assigned. CSV export may change workbook values; workbook adapter and mapping await actual schema. This pilot does not import into the live database, approve records, or create a release. Reuse existing dictionary_reviews.py and build_language_db.py contracts for later integration. Exit 0 is structural pilot success only, 1 indicates flagged structural issues, 2 input/mapping failure. No external calls.
