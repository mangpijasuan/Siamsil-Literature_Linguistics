"""Repeat-rate report (docs/CACHE_FEASIBILITY.md): aggregate-only, text never emitted, nothing assumed.
Synthetic requests only."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "ml_pipeline" / "scripts" / "repeat_rate_report.py"
MARK = "REQUEST_TEXT_THAT_MUST_NEVER_BE_PRINTED"


def run(lines: list[dict], *args: str) -> tuple[int, str, dict | None]:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "requests.jsonl"
        path.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
        done = subprocess.run([sys.executable, "-I", str(SCRIPT), str(path), *args], capture_output=True, text=True)
        try:
            return done.returncode, done.stdout, json.loads(done.stdout)
        except json.JSONDecodeError:
            return done.returncode, done.stdout, None


def req(text: str, direction: str = "en-zomi", at: str | None = None) -> dict:
    row = {"direction": direction, "text": text}
    if at:
        row["at"] = at
    return row


class RepeatRate(unittest.TestCase):
    def test_counts_exact_repeats_after_the_corpus_normalisation(self) -> None:
        code, _, report = run([req(f"{MARK} one"), req(f"  {MARK.lower()}   ONE! "), req(f"{MARK} two"), req(f"{MARK} one")])
        self.assertEqual(code, 0)
        self.assertEqual((report["requests"], report["unique_requests"], report["exact_repeat_requests"]), (4, 2, 2))
        self.assertAlmostEqual(report["exact_repeat_rate"], 0.5)

    def test_direction_is_part_of_the_key(self) -> None:
        _, _, report = run([req("hello", "en-zomi"), req("hello", "zomi-en")])
        self.assertEqual(report["unique_requests"], 2)
        self.assertEqual(report["by_direction"]["en-zomi"]["unique"], 1)

    def test_output_never_contains_request_text_or_digests(self) -> None:
        digest = "ab" * 32
        _, out, _ = run([req(f"{MARK} a"), req(f"{MARK} a"), {"direction": "en-zomi", "digest": digest}])
        self.assertNotIn(MARK, out)
        self.assertNotIn(digest, out)

    def test_digest_only_input_works_without_text(self) -> None:
        d1, d2 = "01" * 32, "02" * 32
        _, _, report = run([{"direction": "en-zomi", "digest": d} for d in (d1, d1, d2)])
        self.assertEqual((report["requests"], report["exact_repeat_requests"]), (3, 1))

    def test_frequency_buckets_and_concentration_are_counts_only(self) -> None:
        rows = [req("a")] * 12 + [req("b")] * 3 + [req("c")]
        _, _, report = run(rows)
        self.assertEqual(report["distinct_keys_by_frequency"], {"1": 1, "2": 0, "3-5": 1, "6-10": 0, "11+": 1})
        self.assertAlmostEqual(report["share_of_requests_in_top_1_percent_of_keys"], 12 / 16)

    def test_ttl_counts_only_recent_repeats(self) -> None:
        rows = [req("a", at="2026-03-10T00:00:00Z"), req("a", at="2026-03-10T01:00:00Z"), req("a", at="2026-03-12T01:00:00Z")]
        _, _, report = run(rows, "--ttl-hours", "24")
        self.assertEqual(report["exact_repeat_requests"], 2)
        self.assertEqual(report["repeats_within_ttl"], 1)

    def test_ttl_is_not_computed_without_timestamps(self) -> None:
        _, _, report = run([req("a"), req("a")], "--ttl-hours", "24")
        self.assertIsNone(report["repeat_rate_within_ttl"])

    def test_bad_lines_are_counted_not_echoed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "r.jsonl"
            path.write_text(f"not json {MARK}\n{json.dumps(req('a'))}\n{json.dumps({'direction': 'xx', 'text': MARK})}\n", encoding="utf-8")
            done = subprocess.run([sys.executable, "-I", str(SCRIPT), str(path)], capture_output=True, text=True)
        report = json.loads(done.stdout)
        self.assertEqual(report["skipped_lines"], {"invalid_json": 1, "bad_direction": 1})
        self.assertNotIn(MARK, done.stdout)

    def test_no_cost_figure_unless_every_input_is_supplied(self) -> None:
        _, _, report = run([req("a"), req("a")])
        self.assertNotIn("cost_arithmetic", report)
        _, _, partial = run([req("a"), req("a")], "--avg-input-tokens", "10")
        self.assertIn("error", partial["cost_arithmetic"])
        _, _, full = run([req("a"), req("a")], "--avg-input-tokens", "10", "--avg-output-tokens", "20",
                         "--price-input-micro-per-million", "1000000", "--price-output-micro-per-million", "2000000",
                         "--price-source", "synthetic test record")
        arithmetic = full["cost_arithmetic"]
        self.assertEqual(arithmetic["cost_per_request_micro_usd"], 10 + 40)
        self.assertEqual(arithmetic["cost_that_repeats_would_have_added_micro_usd"], 50)
        self.assertIn("not a measurement or a forecast", arithmetic["label"])

    def test_missing_file_and_empty_file(self) -> None:
        done = subprocess.run([sys.executable, "-I", str(SCRIPT), "/nonexistent/requests.jsonl"], capture_output=True, text=True)
        self.assertEqual(done.returncode, 1)
        _, _, report = run([])
        self.assertEqual(report["requests"], 0)

    def test_the_script_does_not_write_unless_asked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "r.jsonl"
            path.write_text(json.dumps(req("a")) + "\n", encoding="utf-8")
            subprocess.run([sys.executable, "-I", str(SCRIPT), str(path)], capture_output=True, text=True, check=True)
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["r.jsonl"])


if __name__ == "__main__":
    unittest.main()
