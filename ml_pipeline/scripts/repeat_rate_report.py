#!/usr/bin/env python3
"""Exact-repeat rate report for the cache feasibility assessment (docs/CACHE_FEASIBILITY.md).

Reads a file of requests the owner is authorised to analyse, one JSON object per line:
  {"direction": "en-zomi", "text": "...", "at": "2026-03-10T12:00:00Z"}     # "at" is optional
or, when the text must not be handled at all, already-keyed digests:
  {"direction": "en-zomi", "digest": "<64 hex>", "at": "..."}

It prints AGGREGATE NUMBERS ONLY: counts, rates and frequency buckets. It never prints, writes or stores any
request text, never writes a digest, and never reads anything but the file named. Text is reduced in memory to a
keyed digest (HMAC-SHA-256 with a random per-run key that is discarded), so even the in-memory keys cannot be
compared across runs.

It measures how often the SAME normalised request (same direction, same text after the corpus normalisation)
appears again. That is exactly what an exact-match cache could answer. It does not measure paraphrases, so it
says nothing about semantic caching. It reports no cost saving unless the operator supplies measured token
counts and a dated price, and it labels such a figure as arithmetic on those inputs.

  python3 ml_pipeline/scripts/repeat_rate_report.py REQUESTS.jsonl [--ttl-hours 24] [--out report.json]
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the repository's own scripts; works under python -I
from build_language_db import normalize_word  # noqa: E402

DIRECTIONS = {"en-zomi", "zomi-en"}
HEX64 = re.compile(r"^[0-9a-f]{64}$")
BUCKETS = (("1", 1, 1), ("2", 2, 2), ("3-5", 3, 5), ("6-10", 6, 10), ("11+", 11, 10**12))
MICRO = 1_000_000


def parse_time(value: object) -> float | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)).timestamp()


def read_requests(path: Path, key: bytes):
    """Yield (direction, keyed_digest, timestamp or None). Counts malformed lines without echoing them."""
    skipped = Counter()
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                skipped["invalid_json"] += 1
                continue
            if not isinstance(row, dict) or row.get("direction") not in DIRECTIONS:
                skipped["bad_direction"] += 1
                continue
            digest = row.get("digest")
            if isinstance(digest, str):
                if not HEX64.match(digest):
                    skipped["bad_digest"] += 1
                    continue
                token = hmac.new(key, digest.encode(), hashlib.sha256).hexdigest()
            else:
                text = normalize_word(row.get("text") if isinstance(row.get("text"), str) else "")
                if not text:
                    skipped["empty_text"] += 1
                    continue
                token = hmac.new(key, f"{row['direction']}\t{text}".encode(), hashlib.sha256).hexdigest()
            rows.append((row["direction"], token, parse_time(row.get("at"))))
    return rows, skipped


def analyse(rows: list[tuple[str, str, float | None]], ttl_hours: float | None) -> dict:
    total = len(rows)
    if total == 0:
        return {"requests": 0}
    counts = Counter(token for _, token, _ in rows)
    unique = len(counts)
    by_direction = {}
    for direction in sorted(DIRECTIONS):
        subset = [token for d, token, _ in rows if d == direction]
        by_direction[direction] = {"requests": len(subset), "unique": len(set(subset))}
    ranked = sorted(counts.values(), reverse=True)

    def share_of_top(fraction: float) -> float:
        top = max(1, int(len(ranked) * fraction))
        return sum(ranked[:top]) / total

    buckets = {name: sum(1 for c in counts.values() if low <= c <= high) for name, low, high in BUCKETS}
    report = {
        "requests": total,
        "unique_requests": unique,
        "exact_repeat_requests": total - unique,
        "exact_repeat_rate": (total - unique) / total,
        "note_on_rate": "an unbounded cache with no expiry would answer this share from the second occurrence on",
        "by_direction": by_direction,
        "distinct_keys_by_frequency": buckets,
        "share_of_requests_in_top_1_percent_of_keys": share_of_top(0.01),
        "share_of_requests_in_top_10_percent_of_keys": share_of_top(0.10),
    }
    timed = [(t, token) for _, token, t in rows if t is not None]
    report["requests_with_timestamp"] = len(timed)
    if ttl_hours and len(timed) == total:
        last: dict[str, float] = {}
        hits = 0
        for moment, token in sorted(timed):
            if token in last and moment - last[token] <= ttl_hours * 3600:
                hits += 1
            last[token] = moment
        report["ttl_hours"] = ttl_hours
        report["repeats_within_ttl"] = hits
        report["repeat_rate_within_ttl"] = hits / total
    elif ttl_hours:
        report["ttl_hours"] = ttl_hours
        report["repeat_rate_within_ttl"] = None
        report["ttl_note"] = "not computed: every request needs a timestamp"
    return report


def cost_arithmetic(report: dict, args: argparse.Namespace) -> dict | None:
    """Arithmetic on operator-supplied inputs. Refuses to guess any of them."""
    supplied = [args.avg_input_tokens, args.avg_output_tokens, args.price_input_micro_per_million,
                args.price_output_micro_per_million]
    if all(v is None for v in supplied):
        return None
    if any(v is None for v in supplied) or not args.price_source:
        return {"error": "give all four of --avg-input-tokens, --avg-output-tokens, --price-input-micro-per-million, "
                         "--price-output-micro-per-million and --price-source; nothing is assumed"}
    per_request = (args.avg_input_tokens * args.price_input_micro_per_million
                   + args.avg_output_tokens * args.price_output_micro_per_million) / MICRO
    repeats = report.get("repeats_within_ttl", report.get("exact_repeat_requests", 0))
    return {
        "label": "arithmetic on operator-supplied inputs, not a measurement or a forecast",
        "population": "valid only if every request in the file would have gone to the priced provider",
        "price_source": args.price_source,
        "cost_per_request_micro_usd": per_request,
        "repeat_requests_counted": repeats,
        "cost_that_repeats_would_have_added_micro_usd": per_request * repeats,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("requests", type=Path)
    parser.add_argument("--ttl-hours", type=float, help="count a repeat only if the previous occurrence was this recent")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--avg-input-tokens", type=float)
    parser.add_argument("--avg-output-tokens", type=float)
    parser.add_argument("--price-input-micro-per-million", type=float)
    parser.add_argument("--price-output-micro-per-million", type=float)
    parser.add_argument("--price-source", help="where the price was read, with its date")
    args = parser.parse_args(argv)
    if not args.requests.is_file():
        print(f"error: {args.requests} is not a file")
        return 1
    key = os.urandom(32)  # discarded at exit: keyed digests cannot be linked across runs
    rows, skipped = read_requests(args.requests, key)
    report = analyse(rows, args.ttl_hours)
    report["skipped_lines"] = dict(skipped)
    report["population_note"] = "the file as given; the report cannot tell whether it is representative"
    arithmetic = cost_arithmetic(report, args)
    if arithmetic is not None:
        report["cost_arithmetic"] = arithmetic
    text = json.dumps(report, indent=2, sort_keys=True)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
