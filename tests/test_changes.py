"""End-to-end review of added lines in a synthetic worktree."""

import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import context_clash_review as cli
from clash_changes import related_changes


class Vectors:
    def fits(self, text):
        return True

    def vectors(self, texts):
        return texts

    def neighbors(self, left, right, floor):
        for i, a in enumerate(left):
            for j, b in enumerate(right):
                if "catalog" in a and "catalog" in b:
                    yield i, j, 0.85


class ChangeLookup(unittest.TestCase):
    def test_queries_keep_line_numbers_and_merge_pair_references(self):
        docs = {"AGENTS.md": "# Files\nUpdate the catalog.\nLog your work.",
                "CLAUDE.md": "Check the catalog when editing."}
        selected = {"AGENTS.md": {1, 2, 3}, "CLAUDE.md": {1}}
        result = related_changes(docs, [], "abc", selected, Vectors())
        self.assertEqual(result["pairs_reviewed"], 1)
        self.assertEqual([q["matches"] for q in result["queries"]], [1, 0, 1])
        self.assertEqual(result["changed_line_count"], 4)
        self.assertEqual(len(result["matches"]), 2)
        self.assertNotIn("candidates", result)
        self.assertEqual([e["line"] for e in result["matches"][0]["evidence"]], [2, 1])
        with redirect_stdout(io.StringIO()) as stream:
            cli.print_text(result)
        self.assertIn("No close match for AGENTS.md:3", stream.getvalue())

    def test_no_changes_and_query_limit(self):
        docs = {"AGENTS.md": "Check the catalog.\n" * 27, "CLAUDE.md": "Read the catalog."}
        empty = related_changes(docs, [], "abc", {}, Vectors())
        self.assertEqual(empty["status"], "no-searchable-changes")
        limited = related_changes(docs, [], "abc", {"AGENTS.md": set(range(1, 28))}, Vectors())
        self.assertEqual(limited["status"], "incomplete")
        self.assertEqual(len(limited["queries"]), 24)
        self.assertIn("24", limited["skipped"][0]["reason"])

    @unittest.skipUnless(shutil.which("git"), "requires Git")
    def test_cli_only_searches_changed_lines_and_never_blocks_on_a_match(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(
                cli, "semantic_reviewer", return_value=SimpleNamespace(models=Vectors())):
            root = Path(tmp).resolve()
            guide = root / "AGENTS.md"
            guide.write_text("# Index\nCheck the catalog.\n", encoding="utf-8")
            (root / "CLAUDE.md").write_text("Read the catalog.", encoding="utf-8")
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
            for args in (["init", "-q"], ["add", "."],
                         ["-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                          "commit", "-qm", "Initial"]):
                subprocess.run(["git", *args], cwd=root, env=env, check=True, timeout=15)
            args = [str(root), "--related-since", "HEAD", "--semantic", "local", "--format", "json"]
            with redirect_stdout(io.StringIO()) as stream:
                self.assertEqual(cli.main(args), 0)
                self.assertEqual(json.loads(stream.getvalue())["status"], "no-searchable-changes")
            guide.write_text("# Index\nCheck the catalog.\nUpdate the catalog.", encoding="utf-8")
            html = root / "review.html"
            with redirect_stdout(io.StringIO()) as stream:
                self.assertEqual(cli.main([*args, "--html", str(html)]), 0)
            report = json.loads(stream.getvalue())
            self.assertEqual(report["queries"], [{"path": "AGENTS.md", "line": 3, "matches": 1}])
            self.assertIn(len(report["base_commit"]), (40, 64))
            self.assertIn("AGENTS.md:3", html.read_text(encoding="utf-8"))
            self.assertNotIn("Flagged pairs", html.read_text(encoding="utf-8"))
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                cli.main([*args, "--fail-on", "any"])
