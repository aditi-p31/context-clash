"""Priority line retrieval past the per-guide budget, without model downloads."""

import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import context_clash_review as cli
from clash_changes import MAX_QUERIES, related_changes
from clash_semantic import MAX_PASSAGES, SemanticReviewer, focus_documents

PAD = "".join(f"Validate the inventory for warehouse {i}.\n" for i in range(MAX_PASSAGES))
RETAIN = "Keep the account details after closing the account."
ERASE = "Permanently erase all account details after closing it."
SOURCE = PAD + "# Local\n" + RETAIN
TARGET = "# Local\n" + ERASE
EDIT = MAX_PASSAGES + 2


class LocalScores:
    """A weak retrieval match that only the extra edit check can promote."""

    def __init__(self, similarity=0.40):
        self.scored = []
        self.batches = []
        self.similarity = similarity

    def fits(self, text):
        return True

    def vectors(self, texts):
        self.batches.append(len(texts))
        return list(texts)

    def neighbors(self, left, right, floor):
        if floor <= self.similarity:
            for i, a in enumerate(left):
                for j, b in enumerate(right):
                    if "account" in a and "account" in b:
                        yield i, j, self.similarity

    def contradiction(self, first, second):
        self.scored.append({first, second})
        return 0.98, 0.99


class LateEdits(unittest.TestCase):
    def setUp(self):
        self.models = LocalScores()
        self.docs = {"AGENTS.md": SOURCE, "CLAUDE.md": TARGET}

    def check_evidence(self, match):
        self.assertEqual([(e["path"], e["line"], e["text"]) for e in match["evidence"]],
                         [("AGENTS.md", EDIT, RETAIN), ("CLAUDE.md", 2, ERASE)])

    def test_explicit_source_is_searchable_even_after_full_budget(self):
        report = focus_documents(self.docs, [], f"AGENTS.md:{EDIT}", self.models)
        self.check_evidence(report["matches"][0])
        self.assertFalse(self.models.scored)

    def test_late_heading_and_history_do_not_become_queries(self):
        self.docs["AGENTS.md"] = PAD + "# History\n" + ERASE + "\n# Local\n" + RETAIN
        report = related_changes(self.docs, [], "abc", {"AGENTS.md": {EDIT - 1, EDIT, EDIT + 1, EDIT + 2}},
                                 self.models)
        self.assertEqual([q["line"] for q in report["queries"]], [EDIT + 2])
        self.assertEqual(report["matches"][0]["evidence"][0]["line"], EDIT + 2)
        self.assertFalse(self.models.scored)

    def test_keep_all_segments_on_a_line_crossing_the_budget(self):
        paragraph = "Validate " + ("the full warehouse inventory " * 13).rstrip() + ". " + RETAIN
        docs = {"AGENTS.md": PAD.rsplit("\n", 2)[0] + "\n" + paragraph, "CLAUDE.md": ERASE}
        report = cli.review_edits(docs, [], "abc", {"AGENTS.md": {MAX_PASSAGES}}, SemanticReviewer(self.models))
        self.assertEqual(report["candidates"][0]["evidence"][0]["text"], paragraph)
        self.assertEqual(self.models.scored, [{RETAIN, ERASE}])

    def test_changed_duplicate_keeps_the_selected_source_anchor(self):
        docs = {"AGENTS.md": RETAIN + "\n" + RETAIN, "CLAUDE.md": ERASE}
        report = cli.review_edits(docs, [], "abc", {"AGENTS.md": {2}}, SemanticReviewer(self.models))
        self.assertEqual(report["candidates"][0]["evidence"][0]["line"], 2)

    def test_unsearched_line_cannot_displace_an_earlier_match(self):
        lines = [RETAIN] + [f"Save the catalog for module {i}." for i in range(1, MAX_QUERIES)]
        lines.append("Validate the inventory for warehouse items.")
        docs = {"AGENTS.md": "\n".join(lines), "CLAUDE.md": PAD + ERASE}
        report = related_changes(docs, [], "abc", {"AGENTS.md": set(range(1, len(lines) + 1))}, self.models)
        self.assertEqual(len(report["queries"]), MAX_QUERIES)
        self.assertEqual(report["queries"][0]["matches"], 1)
        self.assertEqual(report["status"], "incomplete")

    def test_edit_contrast_preserves_incomplete_whole_scan(self):
        whole = cli.scan_documents(self.docs, [], semantic=SemanticReviewer(self.models))
        self.assertEqual(whole["status"], "incomplete")
        self.assertFalse(whole["candidates"])
        result = cli.review_edits(self.docs, [], "abc", {"AGENTS.md": {EDIT}}, SemanticReviewer(self.models))
        self.assertEqual(result["status"], "incomplete")
        self.assertIn("AGENTS.md", [skip["path"] for skip in result["skipped"]])
        self.assertEqual([c["rule"] for c in result["candidates"]], ["edit-contrast"])
        self.check_evidence(result["candidates"][0])
        self.assertEqual(self.models.scored, [{RETAIN, ERASE}])

    def test_preserves_late_section_scope_on_neighbor_review(self):
        self.docs["CLAUDE.md"] = "# CI\n" + ERASE
        result = cli.review_edits(self.docs, [], "abc", {"AGENTS.md": {EDIT}}, SemanticReviewer(self.models))
        self.assertEqual([q["line"] for q in result["queries"]], [EDIT])
        self.assertFalse(result["candidates"])
        self.assertFalse(self.models.scored)

    def test_target_prioritizes_late_relevant_line_within_passage_limit(self):
        self.docs["AGENTS.md"] = RETAIN
        self.docs["CLAUDE.md"] = PAD + ERASE
        report = focus_documents(self.docs, [], "AGENTS.md:1", self.models)
        self.assertEqual(self.models.batches, [1, MAX_PASSAGES])
        self.assertEqual(report["matches"][0]["evidence"][1]["line"], MAX_PASSAGES + 1)
        self.assertEqual(report["status"], "incomplete")
        self.assertIn("CLAUDE.md", [skip["path"] for skip in report["skipped"]])
        reviewed = cli.review_edits(self.docs, [], "abc", {"AGENTS.md": {1}}, SemanticReviewer(self.models))
        self.assertEqual(reviewed["status"], "incomplete")
        self.assertEqual(reviewed["candidates"][0]["evidence"][1]["line"], MAX_PASSAGES + 1)

    def test_wrapped_explanation_can_be_found_but_does_not_trigger_an_edit_alert(self):
        fragment = "account details for returning customers."
        for a, b in (("AGENTS.md", "CLAUDE.md"), ("CLAUDE.md", "AGENTS.md")):
            docs = {a: "This paragraph explains the\n" + fragment, b: ERASE}
            for changes in ({a: {2}}, {b: {1}}):
                with self.subTest(changes=changes):
                    lookup = related_changes(docs, [], "abc", changes, self.models)
                    self.assertEqual(len(lookup["matches"]), 1)
                    reviewed = cli.review_edits(docs, [], "abc", changes, SemanticReviewer(self.models))
                    self.assertFalse(reviewed["candidates"])
                    self.assertFalse(self.models.scored)
            strong = LocalScores(0.86)
            self.assertFalse(cli.scan_documents(docs, [], semantic=SemanticReviewer(strong))["candidates"])
            self.assertFalse(strong.scored)

    def test_lowercase_command_keeps_its_meaning_even_after_unpunctuated_line(self):
        docs = {"AGENTS.md": "Default policy\n" + RETAIN.lower(), "CLAUDE.md": ERASE}
        reviewed = cli.review_edits(docs, [], "abc", {"AGENTS.md": {2}}, SemanticReviewer(self.models))
        self.assertEqual([c["rule"] for c in reviewed["candidates"]], ["edit-contrast"])

    @unittest.skipUnless(shutil.which("git"), "requires Git")
    def test_cli_late_replacement_reaches_all_three_modes(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work).resolve()
            src = root / "AGENTS.md"
            src.write_text(PAD + "# Local\nReview the retention policy.\n", encoding="utf-8")
            (root / "CLAUDE.md").write_text(TARGET, encoding="utf-8")
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
            for args in (["init", "-q"], ["add", "."],
                         ["-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                          "commit", "-qm", "Initial"]):
                subprocess.run(["git", *args], cwd=root, env=env, check=True, timeout=15)
            src.write_text(SOURCE + "\n", encoding="utf-8")
            for flag, value, field in (("--focus", f"AGENTS.md:{EDIT}", "matches"),
                                       ("--related-since", "HEAD", "matches"),
                                       ("--review-since", "HEAD", "candidates")):
                with self.subTest(flag=flag), patch.object(
                        cli, "semantic_reviewer", return_value=SemanticReviewer(self.models)):
                    with redirect_stdout(io.StringIO()) as output:
                        code = cli.main([str(root), flag, value, "--semantic", "local", "--format", "json"])
                    report = json.loads(output.getvalue())
                    self.check_evidence(report[field][0])
                    self.assertEqual(code, 2 if report["status"] == "incomplete" else 0)
