"""Exercise optional edit review with deterministic model scores and a temporary Git repository."""
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from collections import defaultdict
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import context_clash_review as cli
from benchmarks.evaluate_edits import MANIFESTS, inserted
from clash_semantic import SemanticReviewer

KEEP = "Keep the account details after closing the account."
ERASE = "Permanently erase all account details after closing it."
DOCS = {"AGENTS.md": KEEP, "CLAUDE.md": ERASE}


class Model:
    def __init__(self):
        self.calls = []

    def fits(self, text):
        return True

    def vectors(self, texts):
        return texts

    def neighbors(self, left, right, floor):
        for i, x in enumerate(left):
            for j, y in enumerate(right):
                if "account" in x and "account" in y:
                    score = 0.38 if "alternative" in x + y else 0.40
                    if score >= floor:
                        yield i, j, score

    def contradiction(self, x, y):
        self.calls.append((x, y))
        return 0.984, 0.998


class EditTests(unittest.TestCase):
    def setUp(self):
        self.model = Model()
        self.reviewer = SemanticReviewer(self.model)

    def review(self, docs, changes=None, missing=()):
        if changes is None:
            changes = {"AGENTS.md": {1}}
        return cli.review_edits(docs, list(missing), "abc", changes, self.reviewer)

    def test_first_neighbor_only_and_related_separate(self):
        docs = {**DOCS, "GEMINI.md": "Save alternative account credentials before an update."}
        self.assertFalse(cli.scan_documents(docs, [], semantic=self.reviewer)["candidates"])
        result = self.review(docs)
        candidate, = result["candidates"]
        self.assertEqual(candidate["rule"], "edit-contrast")
        self.assertEqual([e["text"] for e in candidate["evidence"]], [KEEP, ERASE])
        self.assertEqual(len(self.model.calls), 1)
        self.assertEqual(result["semantic"]["additional_edit_alerts"], 1)
        self.assertEqual([x["rank"] for x in result["related"]], [2])
        self.assertEqual(result["status"], "complete")

    def test_no_double_counting_when_editing_both_sides(self):
        for vote in (True, False):
            model = Model()
            if not vote:
                model.contradiction = lambda *_: (0.01, 0.5)
            self.reviewer = SemanticReviewer(model)
            r = self.review(DOCS, {k: {1} for k in DOCS})
            self.assertEqual(len(r["candidates"]), int(vote))
            self.assertEqual(len(r["related"]), int(not vote))
            self.assertEqual(r["semantic"]["passage_pairs_scored"], 1)
            self.assertEqual(len(r["queries"]), 2)

    def test_changed_evidence_precedes_grouping_even_if_duplicated(self):
        for first, edit, other in (
            ("Use Node.js 18 for development.", "Use Node.js 22 for production.", "Use Node.js 20."),
            ("Run `python -m pytest`.", "Run `python -m pytest`.", "Never run `python -m pytest`."),
            ("Edit docs/api.md.", "Edit docs/api.md.", "Never edit docs/api.md."),
        ):
            docs = {"AGENTS.md": first + "\n" + edit, "CLAUDE.md": other}
            for renamed in (docs, dict(reversed(list(docs.items())))):
                with self.subTest(first=first, order=list(renamed)):
                    findings = self.review(renamed, {"AGENTS.md": {2}})["candidates"]
                    self.assertTrue(findings)
                    for item in findings:
                        self.assertEqual({e["path"]: e["line"] for e in item["evidence"]},
                                         {"AGENTS.md": 2, "CLAUDE.md": 1})

    def test_existing_findings_do_not_appear_again(self):
        docs = {"AGENTS.md": "Use Node.js 20.\n" + KEEP, "CLAUDE.md": "Use Node.js 22.\n" + ERASE}
        hit, = self.review(docs, {"AGENTS.md": {2}})["candidates"]
        self.assertEqual(hit["rule"], "edit-contrast")

    def test_suppresses_copies_conditions_and_different_directories(self):
        for docs, changes in [
            ({"AGENTS.md": KEEP, "CLAUDE.md": KEEP}, None),
            ({"AGENTS.md": KEEP, "CLAUDE.md": ERASE + "\n" + KEEP}, None),
            ({"AGENTS.md": "Keep the account after a failed migration.",
              "CLAUDE.md": "Erase the account after a successful migration."}, None),
            ({"AGENTS.md": "# Local\n" + KEEP, "CLAUDE.md": "# CI\n" + ERASE}, {"AGENTS.md": {2}}),
            ({"app/AGENTS.md": KEEP, "lib/CLAUDE.md": ERASE}, {"app/AGENTS.md": {1}}),
            ({"AGENTS.md": KEEP, "CLAUDE.md": "For example, " + ERASE}, None),
        ]:
            with self.subTest(changes=changes):
                self.assertFalse(self.review(docs, changes)["candidates"])
        self.assertEqual(self.model.calls, [])

    def test_padding_does_not_hide_the_match(self):
        for n in (0, 12, 32):
            pad = "".join(f"Read the appendix for module {i}.\n" for i in range(n))
            alerts = self.review({p: pad + s for p, s in DOCS.items()}, {"AGENTS.md": {n+1}})["candidates"]
            self.assertEqual([e["line"] for e in alerts[0]["evidence"]], [n+1, n+1])

    def test_incomplete_scan_keeps_lookup_evidence_reachable(self):
        docs = {"AGENTS.md": "Use Node.js 20.\n" + KEEP, "CLAUDE.md": "Use Node.js 22.", "GEMINI.md": ERASE}
        with patch.object(cli, "MAX_ALERTS", 0):
            r = self.review(docs, {"AGENTS.md": {1, 2}})
        self.assertEqual(r["status"], "incomplete")
        self.assertEqual(r["pairs_reviewed"], 2)
        self.assertIn(["AGENTS.md", "GEMINI.md"], r["pairs"])

    def test_status_limits_and_model_exceptions(self):
        self.assertEqual(self.review(DOCS, {})["status"], "no-searchable-changes")
        missing = self.review({}, {}, [{"path": "CLAUDE.md", "reason": "removed"}])
        self.assertEqual(missing["status"], "incomplete")
        with patch("clash_changes.MAX_QUERIES", 1):
            result = self.review(DOCS, {k: {1} for k in DOCS})
            self.assertEqual(len(result["queries"]), 1)
            self.assertEqual(result["status"], "incomplete")
        with patch.object(self.reviewer, "review_neighbor", side_effect=RuntimeError("private message")):
            with self.assertRaisesRegex(ValueError, "edit review") as caught:
                self.review(DOCS)
            self.assertNotIn("private message", str(caught.exception))

    def test_cannot_block_a_build_or_silently_skip_models(self):
        for flags in ([], ["--semantic", "models", "--fail-on", "any"], ["--setup-semantic", "local"]):
            with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                cli.main(["--review-since", "HEAD", *flags])

    @unittest.skipUnless(shutil.which("git"), "requires Git")
    def test_import_deletion_only_reports_loss_of_coverage(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(cli, "semantic_reviewer", return_value=self.reviewer):
            root = Path(tmp).resolve()
            guide = root / "CLAUDE.md"
            guide.write_text("@AGENTS.md\nRun checks.\n", encoding="utf-8")
            (root / "AGENTS.md").write_text("Use pnpm only.\n", encoding="utf-8")
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
            for cmd in (["init", "-q"], ["add", "."],
                        ["-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                         "commit", "-qm", "Initial"]):
                subprocess.run(["git", *cmd], cwd=root, env=env, check=True, timeout=15)
            guide.write_text("Run checks.\n", encoding="utf-8")
            with redirect_stdout(io.StringIO()) as stream:
                self.assertEqual(cli.main([str(root), "--review-since", "HEAD", "--semantic", "local",
                                           "--format", "json", "--html", str(root / "report.html")]), 0)
                report = json.loads(stream.getvalue())
            self.assertEqual(report["changed_line_count"], 0)
            self.assertEqual(report["candidates"], [])
            self.assertIn("claude-no-import", [item["kind"] for item in report["coverage_notes"]])
            self.assertIn("No import of AGENTS.md", (root / "report.html").read_text(encoding="utf-8"))

    @unittest.skipUnless(shutil.which("git"), "requires Git")
    def test_git_cli_links_real_lines_and_keeps_alternatives_folded(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(cli, "semantic_reviewer", return_value=self.reviewer):
            base = Path(tmp).resolve()
            (base / "AGENTS.md").write_text("# Account\n", encoding="utf-8")
            (base / "CLAUDE.md").write_text(ERASE + "\nSave alternative account credentials.", encoding="utf-8")
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
            for cmd in (["init", "-q"], ["add", "."],
                        ["-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                         "commit", "-qm", "Initial"]):
                subprocess.run(["git", *cmd], cwd=base, env=env, check=True, timeout=15)
            args = [str(base), "--review-since", "HEAD", "--semantic", "local", "--format", "json"]
            with redirect_stdout(io.StringIO()) as stream:
                self.assertEqual(cli.main(args), 0)
                self.assertEqual(json.loads(stream.getvalue())["status"], "no-searchable-changes")
            (base / "AGENTS.md").write_text("# Account\n" + KEEP, encoding="utf-8")
            html = base / "review.html"
            with redirect_stdout(io.StringIO()) as stream:
                self.assertEqual(cli.main([*args, "--html", str(html)]), 0)
                report = json.loads(stream.getvalue())
            self.assertEqual(report["candidates"][0]["evidence"][0]["line"], 2)
            page = html.read_text(encoding="utf-8")
            self.assertIn("Review edited instructions", page)
            self.assertIn('<details class="box"><summary>Other related passages', page)
            self.assertNotIn(tmp, page)
            self.assertTrue(set(re.findall(r'href="#([^"]+)"', page)) <= set(re.findall(r'id="([^"]+)"', page)))
            (base / "CLAUDE.md").unlink()
            with redirect_stdout(io.StringIO()) as stream:
                self.assertEqual(cli.main(args), 2)
                self.assertEqual(json.loads(stream.getvalue())["status"], "incomplete")


class EditManifest(unittest.TestCase):
    def test_paired_mid_file_manifest(self):
        data = MANIFESTS["mid-file"].read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(hashlib.sha256(data).hexdigest(),
                         "e09584db40fcd309c8afd4287dae7c95d37b42fd2e23feffedc4fcdbd6566c0d")
        pairs = defaultdict(list)
        for case in json.loads(data):
            for change in case["edits"]:
                k = case["repository"], change["source"], change["line"], change["after"]
                pairs[k].append(change["expected"])
        self.assertEqual(len(pairs), 32)
        for labels in pairs.values():
            self.assertEqual(sorted(labels), [False, True])

    def test_insertions_use_original_line_numbers(self):
        docs = {"a": "abc\ndef\n", "b": "ghi\njkl\n"}
        change = {"source": "a", "line": 1, "after": 1, "addition": "new", "expected": True}
        out, path, line = inserted(docs, change)
        self.assertEqual((path, line, out["b"]), ("b", 2, "ghi\nnew\njkl\n"))
        self.assertEqual(docs["b"], "ghi\njkl\n")
        with self.assertRaises(ValueError):
            inserted(docs, {**change, "after": 3})
