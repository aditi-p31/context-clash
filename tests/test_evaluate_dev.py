"""Offline contract tests. Only synthetic fixtures belong in this suite."""

import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from benchmarks import evaluate_dev as dev


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {"pair_id": str(i), "repository_id": str(i % 51)} for i in range(92)
        ]
        self.labels = [
            {"pair_id": str(i), "final_pair_has_conflict": "yes" if i < 2 else "no"}
            for i in range(92)
        ]
        self.labels.append({"pair_id": "unrelated"})  # Must never read this label.
        self.finding = {
            "rule": "example", "confidence": "review", "reason": "private",
            "evidence": [
                {"path": "a", "line": 2, "text": "private <!-- note -->"},
                {"path": "b", "line": 1, "text": "different"},
            ],
        }

    def score(self, outputs=None, details=False):
        def source(folder, row, side):
            return side, "heading\r\nprivate <!-- note -->\n" if side == "a" else "different"

        outputs = outputs or []
        with patch.object(dev, "verified_rows", side_effect=[self.rows, self.labels]), \
                patch.object(dev, "document", side_effect=source), \
                patch.object(dev, "review_pair", side_effect=outputs + [[]] * len(self.rows)):
            return dev.evaluate(Path("development.csv"), Path("gold.csv"), details=details)

    def test_separate_pair_metrics_and_alert_counts(self):
        second = dict(self.finding, rule="another", confidence="strong")
        out = self.score([[self.finding, second], [], [self.finding]], details=True)
        self.assertEqual([out[key] for key in ("tp", "fp", "fn", "tn")], [1, 1, 1, 89])
        self.assertEqual([out[key] for key in ("precision", "recall", "f1")], [0.5] * 3)
        self.assertEqual(out["alert_count"], 3)
        self.assertEqual(out["flagged_pairs"], 2)
        self.assertEqual(out["rule_counts"], {"example": 2, "another": 1})
        self.assertEqual(out["confidence_counts"], {"review": 2, "strong": 1})
        self.assertEqual(out["alerts"][0], {
            "pair_id": "0", "lines": [2, 1], "rule": "example", "confidence": "review"
        })
        self.assertNotIn("private", str(out))

    def test_no_alerts_and_legacy_findings(self):
        out = self.score()
        self.assertIsNone(out["precision"])
        self.assertEqual((out["recall"], out["f1"]), (0, 0))
        self.assertNotIn("alerts", out)
        del self.finding["confidence"]
        self.assertEqual(self.score([[self.finding]])["confidence_counts"], {"unrated": 1})

    def test_reject_invalid_evidence_even_without_details(self):
        original = self.finding["evidence"]
        for change in ({"line": 0}, {"line": 3}, {"line": True}, {"line": 1},
                       {"text": "private"}, {"path": "b"}):
            evidence = [dict(original[0], **change), original[1]]
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "evidence"):
                self.score([[dict(self.finding, evidence=evidence)]])
        with self.assertRaisesRegex(ValueError, "evidence"):
            self.score([[dict(self.finding, evidence=original[:1])]])

    def test_manifest_contract(self):
        self.rows[0]["pair_id"] = "1"
        with self.assertRaisesRegex(ValueError, "unique"):
            self.score()
        self.rows.pop(0)
        with self.assertRaisesRegex(ValueError, "92"):
            self.score()
        self.rows.append({"pair_id": "0", "repository_id": "extra"})
        with self.assertRaisesRegex(ValueError, "51"):
            self.score()

    def test_reject_incomplete_duplicate_and_invalid_labels(self):
        self.labels.pop(1)
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            self.score()
        self.labels.append(self.labels[0])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.score()
        self.labels[-1] = {"pair_id": "1", "final_pair_has_conflict": "maybe"}
        with self.assertRaisesRegex(ValueError, "invalid"):
            self.score()

    def test_file_integrity(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "files" / "project" / "AGENTS.md"
            path.parent.mkdir(parents=True)
            path.write_bytes(b"hello\r\n")
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            row = {"file_a": "files/project/AGENTS.md", "repository_id": "project",
                   "sha256_a": digest}
            self.assertEqual(dev.document(root, row, "a"), ("AGENTS.md", "hello\r\n"))
            path.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "source bytes"):
                dev.document(root, row, "a")
            with self.assertRaisesRegex(ValueError, "benchmark release"):
                dev.verified_rows(path, digest)
