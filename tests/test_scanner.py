import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from context_clash_review import (
    MAX_BYTES,
    discover_documents,
    review_pair,
    scan_documents,
)

ROOT = Path(__file__).resolve().parents[1]


def pair(left, right):
    return review_pair("AGENTS.md", left, ".github/copilot-instructions.md", right)


class MatchingTests(unittest.TestCase):
    def test_polarity_evidence_is_exact_and_one_based(self):
        left = "# Tests\r\n\r\n- Do not run `npm test`.\r\n"
        right = "Quick start\n\nRun `npm test`.\nRun `npm test`."
        result, = pair(left, right)
        self.assertEqual(result["rule"], "command-polarity")
        self.assertEqual(result["evidence"], [
            {"path": "AGENTS.md", "line": 3, "text": "- Do not run `npm test`.", "section": "Tests"},
            {"path": ".github/copilot-instructions.md", "line": 3, "text": "Run `npm test`.", "section": ""},
        ])

    def test_required_package_manager_and_compatible_usage(self):
        result, = pair("Use only `npm`.", "This project requires pnpm.")
        self.assertEqual(result["rule"], "exclusive-package-manager")
        for left, right in [
            ("Use only npm.", "Only use `npm`."),
            ("You can use npm.", "This project requires bun."),
            ("Only use npm in the examples.", "Always use yarn for dependencies."),
            ("Only use npm.", "Run `yarn build`."),
        ]:
            with self.subTest(left=left, right=right):
                self.assertEqual(pair(left, right), [])

    def test_exact_argument_preservation_and_local_examples(self):
        positive = "Run `python setup.py`."
        for negative in [
            "Never run `python SETUP.py`.", "Never run `python setup.py --help`.",
            "If you use the API, never run `python setup.py`.",
            "> Never run `python setup.py`.", "    Never run `python setup.py`.",
            "````markdown\n```\nNever run `python setup.py`.\n````",
            "<!--\nNever run `python setup.py`.\n-->",
        ]:
            with self.subTest(negative=negative):
                self.assertEqual(pair(positive, negative), [])

    def test_scope_excludes_disjoint_named_platforms(self):
        self.assertFalse(pair("# Windows\n## Tests\nRun `pytest`.", "# Linux\nNever run `pytest`."))
        found = pair("# Windows\nRun `pytest`.\n# Linux\nRun `pytest`.",
                     "# Linux\nNever run `pytest`.")
        self.assertEqual(found[0]["evidence"][0]["line"], 4)

    def test_duplicate_files_and_same_tool(self):
        body = "Run `npm test`.\nNever run `npm test`."
        self.assertEqual(pair(body, body), [])
        self.assertEqual(review_pair("CLAUDE.md", body, ".claude/CLAUDE.md", body + "\n"), [])
        with self.assertRaises(ValueError):
            review_pair("README.md", body, "CLAUDE.md", body)


class RepositoryTests(unittest.TestCase):
    def test_root_priority_and_file_pair_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ["CLAUDE.md", ".claude/CLAUDE.md", "AGENTS.md", ".gemini/GEMINI.md",
                         "src/AGENTS.md", "README.md"]:
                file = root / name
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text("# Info\n", encoding="utf-8")
            docs, skipped = discover_documents(root)
            self.assertEqual(skipped, [])
            report = scan_documents(docs, skipped)
            self.assertEqual(report["pairs"], [
                ["AGENTS.md", "CLAUDE.md"], ["AGENTS.md", ".gemini/GEMINI.md"],
                ["CLAUDE.md", ".gemini/GEMINI.md"],
            ])
            self.assertEqual(report["candidates"], [])

    def test_read_errors_are_visible_and_other_pairs_survive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "AGENTS.md").write_bytes(b"x" * (MAX_BYTES + 1))
            (root / "CLAUDE.md").write_bytes(b"\xff")
            (root / "GEMINI.md").write_text("Never run `pytest`.", encoding="utf-8")
            (root / ".cursorrules").write_text("Run `pytest`.", encoding="utf-8")
            result = subprocess.run([sys.executable, str(ROOT / "context_clash_review.py"), tmp,
                                     "--format", "json"], check=False, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            report = json.loads(result.stdout)
            self.assertEqual({s["path"] for s in report["skipped"]}, {"AGENTS.md", "CLAUDE.md"})
            self.assertEqual(len(report["candidates"]), 1)

    def test_linked_source_and_directory_are_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inner = root / "config"
            inner.mkdir()
            (inner / "copilot-instructions.md").write_text("Run `pytest`.", encoding="utf-8")
            (root / ".github").symlink_to(inner, target_is_directory=True)
            (root / "GEMINI.md").symlink_to(inner / "copilot-instructions.md")
            docs, skipped = discover_documents(root)
            self.assertEqual(docs, {})
            self.assertEqual({s["path"] for s in skipped}, {"GEMINI.md", ".github/copilot-instructions.md"})

    def test_demo_from_another_working_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = [sys.executable, str(ROOT / "context_clash_review.py"), str(ROOT / "examples/demo")]
            text = subprocess.check_output(args, cwd=tmp, text=True)
            self.assertIn("Cross-tool file pairs compared: 1", text)
            self.assertIn("AGENTS.md:3", text)
            report = json.loads(subprocess.check_output(args + ["--format", "json"], cwd=tmp))
            self.assertEqual(report["pairs_reviewed"], 1)
            self.assertEqual(sorted(x["rule"] for x in report["candidates"]),
                             ["command-polarity", "exclusive-package-manager"])


if __name__ == "__main__":
    unittest.main()
