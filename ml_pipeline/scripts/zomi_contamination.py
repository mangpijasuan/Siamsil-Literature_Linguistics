#!/usr/bin/env python3
"""Find machine pairs whose Zomi borrows words from other Chin languages (Falam, Hakha), and score the corpus.

The machine-made Zomi in the parallel corpus sometimes uses Falam (FCL, cfm) or Hakha (HCL06, cnh) words in a
Tedim sentence. The owner corrected 40 such pairs by hand. This tool finds them without guessing any Falam or
Hakha: the Bible database holds human Bibles in all three languages, so a word that is frequent in Falam or
Hakha text and absent or rare in human Tedim text (TDB, TB77, the book and the primer; not the owner's
corrections, which are the test set) is a *marker*.

  lexicon   build the marker list from the human texts and write it for the owner to confirm
  score     score every pair of the language database and report, validated on the owner's corrections

Nothing here edits a pair, approves anything or clears any right. A flag means "look at this", not "wrong".
Outputs hold words and pair hashes, never whole sentences, and belong in the private data repository.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path

TOKEN = re.compile(r"[a-z]+(?:'[a-z]+)*")
APOSTROPHES = str.maketrans({"’": "'", "‘": "'", "ʼ": "'", "`": "'"})
TEDIM = ("tdb", "tb77")
FOREIGN = {"fcl": "falam", "hcl06": "hakha"}
STRONG_MIN_FOREIGN = 8       # a strong marker is seen at least this often in Falam or Hakha, and never in Tedim
WEAK_MIN_FOREIGN = 20        # a weak marker is far more common (per million words) in Falam or Hakha, and rare in Tedim
WEAK_RATIO = 30.0
WEAK_MAX_TEDIM = 3
SUSPECT_OOV = 0.5            # share of a pair's words never seen in human Tedim text
SUSPECT_MIN_TOKENS = 4
DECISIONS = ("confirm", "reject", "unsure")


def tokens(text: str) -> list[str]:
    return TOKEN.findall((text or "").translate(APOSTROPHES).lower())


def count(texts) -> Counter:
    counts: Counter = Counter()
    for text in texts:
        counts.update(tokens(text))
    return counts


def bible_texts(db: Path, version: str):
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as con:
        for (text,) in con.execute("SELECT text FROM verses WHERE version_id = ?", (version,)):
            yield text


def build_lexicon(tedim: Counter, foreign: dict[str, Counter]) -> dict[str, dict]:
    """token -> {"class": "strong"|"weak", per-language counts, tedim count}. Pure function of the counts."""
    t_total = max(sum(tedim.values()), 1)
    markers: dict[str, dict] = {}
    candidates = set().union(*[set(c) for c in foreign.values()])
    for token in candidates:
        t = tedim.get(token, 0)
        per = {name: c.get(token, 0) for name, c in foreign.items()}
        best = max(per.values())
        if t == 0 and best >= STRONG_MIN_FOREIGN:
            kind = "strong"
        elif t <= WEAK_MAX_TEDIM and best >= WEAK_MIN_FOREIGN:
            f_total = max(sum(foreign[max(per, key=per.get)].values()), 1)
            ratio = (best / f_total) / (max(t, 0.5) / t_total)
            if ratio < WEAK_RATIO:
                continue
            kind = "weak"
        else:
            continue
        markers[token] = {"class": kind, "tedim": t, **per}
    return markers


def score_text(text: str, markers: dict[str, dict], tedim: Counter, source: str = "") -> dict:
    """Score one Zomi sentence. A word that also stands in the English `source` (a name such as Sami or Felix, copied
    across) is not a borrowed Chin word, so it is neither a marker hit nor an unknown word."""
    toks = tokens(text)
    # "Sami's" in the English must match "sami" in the Zomi, so the part before an apostrophe counts as copied too.
    copied = {part for token in tokens(source) for part in {token, token.split("'")[0]}}
    strong = sorted({t for t in toks if markers.get(t, {}).get("class") == "strong" and t not in copied})
    weak = sorted({t for t in toks if markers.get(t, {}).get("class") == "weak" and t not in copied})
    oov = sum(1 for t in toks if t not in tedim and t not in markers and t not in copied)
    rate = oov / len(toks) if toks else 0.0
    if strong:
        label = "contaminated"
    elif weak or (len(toks) >= SUSPECT_MIN_TOKENS and rate >= SUSPECT_OOV):
        label = "suspect"
    else:
        label = "no_marker"
    return {"label": label, "strong": strong, "weak": weak, "tokens": len(toks), "oov_rate": round(rate, 3)}


def human_tedim(bible_db: Path, data_repo: Path, extra_sentences: list[str]) -> Counter:
    counts: Counter = Counter()
    for version in TEDIM:
        counts.update(count(bible_texts(bible_db, version)))
    book = data_repo / "books" / "derived" / "zokam-le-zolai.txt"
    if book.is_file():
        counts.update(count(book.read_text(encoding="utf-8").splitlines()))
    primer = data_repo / "grammar" / "derived" / "zomi-en-primer.sources.csv"
    if primer.is_file():
        with primer.open(encoding="utf-8", newline="") as handle:
            counts.update(count(row.get("zomi", "") for row in csv.DictReader(handle)))
    counts.update(count(extra_sentences))
    return counts


def owner_corrections(data_repo: Path) -> list[dict]:
    rows: list[dict] = []
    for path in sorted((data_repo / "reviews" / "owner-corrections").glob("*-batch-[12].jsonl")):
        rows += [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [r for r in rows if r.get("zomi_corrected")]


def load_decisions(path: Path | None) -> dict[str, str]:
    """Owner decisions from a markers.csv: token -> confirm | reject | unsure (blank rows are ignored)."""
    if path is None:
        return {}
    with path.open(encoding="utf-8", newline="") as handle:
        rows = csv.DictReader(handle)
        return {r["token"]: r["owner_decision"].strip().lower() for r in rows
                if (r.get("owner_decision") or "").strip().lower() in DECISIONS}


def apply_decisions(markers: dict[str, dict], decisions: dict[str, str]) -> dict[str, dict]:
    """reject drops a marker (fine Tedim, a name or a loanword); confirm keeps it and makes it strong; unsure changes nothing."""
    out = {}
    for token, m in markers.items():
        decision = decisions.get(token)
        if decision == "reject":
            continue
        out[token] = {**m, "class": "strong"} if decision == "confirm" else m
    return out


def make_lexicon(bible_db: Path, data_repo: Path, decisions: dict[str, str] | None = None):
    corrections = owner_corrections(data_repo)
    # The corrections are the test: they are kept out of the vocabulary, so a fixed sentence is not "known" by construction.
    tedim = human_tedim(bible_db, data_repo, [])
    foreign = {name: count(bible_texts(bible_db, version)) for version, name in FOREIGN.items()}
    return tedim, apply_decisions(build_lexicon(tedim, foreign), decisions or {}), corrections


def run_lexicon(args) -> int:
    tedim, markers, _ = make_lexicon(args.bible_db, args.data_repo)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    path = args.out_dir / "markers.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["token", "class", "tedim_count", *FOREIGN.values(), "owner_decision", "notes"])
        for token, m in sorted(markers.items(), key=lambda kv: (-max(kv[1][n] for n in FOREIGN.values()), kv[0])):
            writer.writerow([token, m["class"], m["tedim"], *[m[n] for n in FOREIGN.values()], "", ""])
    strong = sum(1 for m in markers.values() if m["class"] == "strong")
    print(f"{len(markers):,} markers ({strong:,} strong, {len(markers) - strong:,} weak) from {sum(tedim.values()):,} human Tedim words → {path}")
    return 0


def run_score(args) -> int:
    decisions = load_decisions(args.decisions)
    tedim, markers, corrections = make_lexicon(args.bible_db, args.data_repo, decisions)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    # Validation on the owner's own corrections: the machine Zomi should be flagged, the corrected Zomi should not.
    flagged_machine = sum(1 for r in corrections if score_text(r["zomi_machine"], markers, tedim, r.get("english", ""))["label"] != "no_marker")
    flagged_fixed = sum(1 for r in corrections if score_text(r["zomi_corrected"], markers, tedim, r.get("english", ""))["label"] == "contaminated")
    validation = {"owner_corrections": len(corrections), "machine_flagged_contaminated_or_suspect": flagged_machine,
                  "corrected_flagged_contaminated": flagged_fixed}

    by_label: Counter = Counter()
    by_model: dict[str, Counter] = {}
    seen_markers: Counter = Counter()
    scores_path = args.out_dir / "pair-scores.jsonl"
    with sqlite3.connect(f"file:{args.db}?mode=ro", uri=True) as con, scores_path.open("w", encoding="utf-8") as out:
        for pair_hash, text, model, verified, source in con.execute(
                "SELECT pair_hash, raw_target_text, model, verified, raw_source_text FROM parallel_sentences"):
            s = score_text(text, markers, tedim, source)
            by_label[s["label"]] += 1
            by_model.setdefault(model or "unknown", Counter())[s["label"]] += 1
            seen_markers.update(s["strong"])
            if s["label"] != "no_marker" or verified:
                out.write(json.dumps({"pair_hash": pair_hash, "model": model, "verified": bool(verified), **s}) + "\n")
    top = [{"token": t, "pairs": n, **{k: markers[t][k] for k in ("class", "tedim", *FOREIGN.values())}}
           for t, n in seen_markers.most_common(50)]
    total = sum(by_label.values())
    summary = {"pairs": total, "by_label": dict(by_label), "by_model": {m: dict(c) for m, c in by_model.items()},
               "markers": len(markers), "owner_decisions": dict(Counter(decisions.values())), "human_tedim_words": sum(tedim.values()),
               "validation": validation, "top_strong_markers_in_corpus": top,
               "note": "Flags mean look at this, not wrong. No pair was changed or approved."}
    (args.out_dir / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("pairs", "by_label", "validation")}, indent=2))
    return 0


def main(argv=None) -> int:
    root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("lexicon", "score"))
    parser.add_argument("--bible-db", type=Path, default=root / "data/processed/bible/bible_versions.sqlite")
    parser.add_argument("--db", type=Path, default=root / "data/processed/language/siamsil_language.sqlite")
    parser.add_argument("--data-repo", type=Path, default=root.parent / "siamsil-data")
    parser.add_argument("--decisions", type=Path, help="markers.csv with the owner_decision column filled in (confirm / reject / unsure)")
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    return run_lexicon(args) if args.command == "lexicon" else run_score(args)


if __name__ == "__main__":
    sys.exit(main())
