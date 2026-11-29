# Human evaluation set, version 1: blueprint and owner approval workflow

Status: **specification and tooling. No frozen set exists yet, and nothing here is human-verified.** It extends [EVALUATION_SET.md](EVALUATION_SET.md) and [EVALUATION_WORKPLAN.md](EVALUATION_WORKPLAN.md); it replaces neither. Roadmap position: Phase 0 (continuous), gate for Phase 2 ([ROADMAP.md](ROADMAP.md)). It is the first prerequisite of `SI-EVAL-001` ([intelligence/07](intelligence/07-gated-amendment-v1-1.md)).

## What version 1 is

Two sets, `en-zomi-v1` and `zomi-en-v1`, each holding items in six capability categories and the seven existing domains. Both are frozen, hashed and hidden, as in EVALUATION_SET.md.

| Category | Tests |
|---|---|
| `vocabulary` | single words and short terms, including senses that differ by context |
| `grammar` | agreement, tense and aspect, particles, word order, negation, questions |
| `idiom` | fixed and figurative expressions whose meaning is not word for word |
| `contextual_meaning` | the same word or sentence meaning different things in different situations |
| `sentence` | ordinary whole-sentence translation across the domains |
| `cultural_nuance` | politeness, kinship terms, address, customs and references that need cultural knowledge |

The design quotas are in [`data/evaluation/blueprint-v1.json`](../data/evaluation/blueprint-v1.json). They are targets for building the set, the owner's to edit, not results. No quality figure depends on them.

## Who writes what (the rule that keeps this honest)

| Part | Written by | AI may |
|---|---|---|
| Source sentences (English) | a person, or an AI draft that the owner approves item by item (`source_class: ai_drafted`) | draft candidates, always labelled |
| Source text (Zomi, for `zomi-en`) | native speakers, from situations (never sentences to translate) | propose situations |
| **Reference translations** | **a person only** (`reference_origin: human`) | never write, correct or suggest a reference |
| Review and approval | the owner, as sole final reviewer (`owner_sole`); a second reader is optional and recorded | find inconsistencies and prepare sheets, never approve |

An AI-drafted source is **not** human-verified. The validator refuses to freeze a set while any `ai_drafted` source lacks the owner's approval, and refuses a reference that is not `human`.

## Item fields added in version 1

`category`, `source_class` (`human_written`, `published_permitted` or `ai_drafted`), `source_approved_by` (the owner's code, required for `ai_drafted`) and `reference_origin` (`human`). Older files still validate; `--profile v1` makes the first, second and fourth required.

## Review workflow (for the owner's approval)

1. **Choose sources.** Save sentences to `data/evaluation/human/<set>-v1.sources.csv` with a metadata file `<set>-v1.meta.csv` (`id`, `category`, `source_class`, `source_approved_by`). The files stay out of git.
2. **Check sources before translation** (leakage layer 1): `eval_set.py check-sources` against the corpus and the Bibles in the same language. Resolve every overlap by replacing the sentence.
3. **Approve AI-drafted sources.** The owner reads each one and runs `eval_set.py approve-sources META.csv --owner-code E01 --ids ... --out META.approved.csv`. Only the listed ids are touched; nothing is approved by default. Reject a sentence by leaving it out and replacing it.
4. **Translate** by people, with no machine help (workplan rule 10): `worksheets.py testset-sheet` and `testset-import`.
5. **Annotate:** `eval_set.py annotate DRAFT.jsonl --meta META.approved.csv --out ANNOTATED.jsonl --references-human`. The flag is an assertion by the person running it that every reference was written by a person.
6. **Owner review:** `eval_set.py owner-approve` as in EVALUATION_SET.md, item by item, ideally on a different day from writing. The manifest then says `independently_reviewed: false`, and quality claims must say so.
7. **Check the freeze:** `eval_set.py validate SET.jsonl --profile v1 --owner-code E01`, `eval_set.py coverage SET.jsonl --blueprint data/evaluation/blueprint-v1.json`, `eval_set.py leakage SET.jsonl --corpus ...` (layer 2, after translation), and the governance `leakage` check with near-duplicate matching (layer 3, `ml_pipeline/scripts/data_governance.py`, see [DATA_GOVERNANCE.md](DATA_GOVERNANCE.md)).
8. **Freeze:** `eval_set.py manifest SET.jsonl --profile v1 --owner-code E01` and commit only the manifest (counts, SHA-256). A correction makes version 2; a frozen file is never edited.

## Keeping it out of training

- The JSONL, CSV and spreadsheet files are git-ignored. Committing sentences to a public repository would expose a hidden set.
- `build_language_db.py` and `export_datasets.py` already move any pair that matches an evaluation item (exact, normalised, English template variant) to `eval_holdout` and never export it; protection begins when the source is chosen.
- Three leakage layers (above) run before translation, after translation and before release. The release contract rejects an evaluation set whose hash differs from the one a release declares ([DATA_RELEASES.md](DATA_RELEASES.md)).
- Frozen items are never used for training, retrieval, caching, prompts, few-shot examples or filter tuning, and are never sent to a provider without the owner's separate written approval.

## Readiness classification (see [intelligence/08](intelligence/08-capability-readiness-matrix.md))

| Item | State |
|---|---|
| Category and provenance validation, coverage report, owner source approval | **Built — development only** (unit-tested with synthetic data) |
| `en-zomi-v1`, `zomi-en-v1` frozen sets | **Not built** (waiting on human-written references and the owner's review) |
| Use of the sets for any quality or cost claim | **Blocked** until a set is frozen |

## What this does not do

It contains no Zomi sentences, creates no references, approves nothing on the owner's behalf and changes no rights entry.
