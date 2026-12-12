"""Offline checks for the synthetic semantic benchmark."""

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks import evaluate_semantic as benchmark


def finding(a, left, b, right, **options):
    return {"rule": "example", "evidence": [
        {"path": a, "line": 1, "text": left.splitlines()[0]},
        {"path": b, "line": 1, "text": right.splitlines()[0]},
    ]}


class SemanticBenchmarkTests(unittest.TestCase):
    def test_offline_balanced_groups_and_modes(self):
        with patch.object(benchmark, "semantic_reviewer") as load:
            for broad in (False, True):
                result = benchmark.evaluate(broad=broad)
                self.assertEqual(result["pairs"], 60)
                self.assertNotIn("results", result)
                self.assertEqual(set(result["groups"]), {"prose", "markdown"})
                for group in result["groups"].values():
                    self.assertEqual(group["tp"] + group["fn"], 15)
                    self.assertEqual(group["tn"] + group["fp"], 15)
            load.assert_not_called()

    def test_local_model_pair_scoring_and_safe_details(self):
        model = SimpleNamespace(truncated=set())
        calls = []

        def score(*args, **kwargs):
            self.assertIs(kwargs["semantic"], model)
            self.assertFalse(kwargs["broad"])
            calls.append(args)
            return [finding(*args)] * 2 if len(calls) <= 30 else []

        output = io.StringIO()
        with patch.object(benchmark, "semantic_reviewer", return_value=model) as load, \
                patch.object(benchmark, "review_pair", side_effect=score), redirect_stdout(output):
            benchmark.main(["--semantic", "local", "--details"])
        load.assert_called_once_with(Path("local"))
        report = json.loads(output.getvalue())
        self.assertEqual([report[k] for k in ("tp", "fp", "fn", "tn")], [15] * 4)
        self.assertEqual((report["precision"], report["recall"]), (0.5, 0.5))
        self.assertEqual(report["groups"]["prose"]["recall"], 1)
        self.assertIsNone(report["groups"]["markdown"]["precision"])
        self.assertEqual(len(report["results"]), 60)
        self.assertEqual(report["results"][0], {"case": 1, "group": "prose", "outcome": "tp",
                                               "rules": ["example", "example"]})
        self.assertNotIn(calls[0][1], output.getvalue())

    def test_every_finding_checked_without_details(self):
        def bad_evidence(*args, **kwargs):
            invalid = finding(*args)
            invalid["evidence"][1]["text"] += " "
            return [finding(*args), invalid]

        with patch.object(benchmark, "review_pair", side_effect=bad_evidence), \
                self.assertRaisesRegex(ValueError, "evidence"):
            benchmark.evaluate()

    def test_reject_truncated_scans_and_incompatible_options(self):
        model = SimpleNamespace(truncated={"AGENTS.md"})
        with patch.object(benchmark, "review_pair", return_value=[]), \
                self.assertRaisesRegex(ValueError, "truncated"):
            benchmark.evaluate(semantic=model)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
            benchmark.main(["--semantic", "local", "--broad"])
        self.assertEqual(error.exception.code, 2)

    def test_normalized_checksum(self):
        raw = benchmark.SOURCE.read_bytes().replace(b"\r\n", b"\n")
        with patch.object(Path, "read_bytes", return_value=raw.replace(b"\n", b"\r\n")):
            self.assertEqual(benchmark.evaluate()["pairs"], 60)
        with patch.object(Path, "read_bytes", return_value=raw + b" "), \
                self.assertRaisesRegex(ValueError, "changed"):
            benchmark.evaluate()
