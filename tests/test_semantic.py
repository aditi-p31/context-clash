"""Offline tests of selection, evidence and failure behavior without model downloads."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import clash_semantic as sem
import context_clash_review as cli

LEFT = "Keep the customer account record after closing the account."
RIGHT = "Permanently erase the customer account record after closing it."
PAIR = {"AGENTS.md": LEFT, "CLAUDE.md": RIGHT}


class Scores:
    """Deterministic high scores isolate the filters and presentation logic."""

    def fits(self, text):
        return True

    def vectors(self, texts):
        return texts

    def neighbors(self, left, right, floor):
        for i in range(len(left)):
            for j in range(len(right)):
                yield i, j, 0.91

    def contradiction(self, a, b):
        return 0.99, 0.999


class SemanticTests(unittest.TestCase):
    def setUp(self):
        self.model = Scores()
        self.reviewer = sem.SemanticReviewer(self.model)

    def test_related_variable_names_are_not_the_same_setting(self):
        for other in ("TEST_API_URL", "API_URL_TEST", "LOG_LEVEL"):
            a, b = "Never set API_URL.", "Always set %s." % other
            self.assertTrue(sem._separate_tasks(a, b))
            self.assertTrue(sem._separate_tasks(b, a))
            sources = {"AGENTS.md": "Never set `API_URL`.", "CLAUDE.md": b}
            result = cli.scan_documents(sources, [], semantic=self.reviewer)
            self.assertEqual(result["candidates"], [])
            for changed in sources:
                edited = cli.review_edits(sources, [], "base", {changed: {1}}, self.reviewer)
                self.assertEqual(edited["status"], "complete")
                self.assertEqual(edited["candidates"], [])
        self.assertEqual(self.reviewer.shortlisted, 0)

    def test_keep_same_name_and_complex_instructions_for_review(self):
        for other in ("API_URL", "API_URL=other", "TEST_API_URL instead of API_URL",
                      "TEST_API_URL in CI", "TEST_API_URL and API_URL", "the API_URL",
                      "TEST_API_URL=API_URL", "test_api_url", "URL", "TEST_API_URL if needed"):
            self.assertFalse(sem._separate_tasks("Never set API_URL.", "Always set %s." % other), other)
        docs = {"AGENTS.md": "Never set API_URL.", "CLAUDE.md": "Always set API_URL."}
        self.assertTrue(cli.scan_documents(docs, [], semantic=self.reviewer)["candidates"])
        self.assertTrue(cli.review_edits(docs, [], "base", {"AGENTS.md": {1}}, self.reviewer)["candidates"])

    def test_two_real_lines_and_no_duplicate(self):
        a = "# Storage\n<!-- omitted -->\n- " + LEFT
        b = "# Retention\n" + RIGHT
        original = cli.review_pair("AGENTS.md", a, "CLAUDE.md", b)
        self.assertFalse(original)
        match, = cli.review_pair("AGENTS.md", a, "CLAUDE.md", b, semantic=self.reviewer)
        self.assertEqual(match["confidence"], "semantic")
        self.assertEqual([e["line"] for e in match["evidence"]], [3, 2])
        self.assertEqual(match["evidence"][0]["text"], "- " + LEFT)
        self.assertIn("customer", match["reason"])
        self.assertFalse(self.reviewer.review(tuple(PAIR), (a, b), [match]))

    def test_scope_and_exclusions(self):
        for a, b in [
            ("# Local\n" + LEFT, "# CI\n" + RIGHT),
            ("---\nglobs: web/**\n---\n" + LEFT, "---\npaths: api/**\n---\n" + RIGHT),
            ("<!-- " + LEFT + " -->", RIGHT),
            ("# Deprecated\n" + LEFT, RIGHT),
            ("```sh\n" + LEFT + "\n```", RIGHT),
            ("> " + LEFT, RIGHT),
            ("# Details\n" + LEFT, "# Overview\n" + LEFT),
        ]:
            with self.subTest(a=a):
                self.assertFalse(cli.review_pair("AGENTS.md", a, "CLAUDE.md", b, semantic=self.reviewer))
        self.assertEqual(self.reviewer.shortlisted, 0)

    def test_rules_still_work_and_take_precedence(self):
        items = {"AGENTS.md": "Run `npm ci` before starting work.",
                 "CLAUDE.md": "Never run `npm ci` in the workspace."}
        result = cli.scan_documents(items, [], semantic=self.reviewer)
        self.assertEqual(len(result["candidates"]), 1)
        self.assertEqual(result["candidates"][0]["confidence"], "strong")

    def test_filter_is_bidirectional(self):
        self.model.contradiction = lambda a, b: (0.05, 0.94)
        report = cli.scan_documents(PAIR, [], semantic=sem.SemanticReviewer(self.model))
        self.assertFalse(report["candidates"])
        self.assertEqual(report["semantic"]["passage_pairs_scored"], 1)

    def test_secondary_pass_requires_specific_shared_task_and_two_votes(self):
        self.model.neighbors = lambda u, v, f: [(0, 0, 0.49)] if f <= 0.49 else []
        self.model.contradiction = lambda a, b: (0.98, 0.999)
        left = "Retain previous certificates during a rotation."
        right = "Erase previous certificates during a rotation."
        paths = tuple(PAIR)
        good = sem.SemanticReviewer(self.model)
        match, = good.review(paths, (left, right))
        self.assertEqual(match["scores"]["cosine"], 0.49)
        self.assertEqual(match["confidence"], "semantic")
        self.assertFalse(good.review(paths, (left, "Archived certificates and rotation notes.")))
        self.assertFalse(good.review(paths, (left, "Erase all project caches.")))
        self.assertEqual(good.shortlisted, 1)
        self.model.contradiction = lambda a, b: (0.84, 0.999)
        self.assertFalse(sem.SemanticReviewer(self.model).review(paths, (left, right)))

    def test_distinct_conditions_are_not_competing_requirements(self):
        for a, b in [
            ("Delete cache folders after a successful deploy.", "Keep cache folders after a failed deploy."),
            ("Use the variable when it is defined.", "Use a fallback when it is undefined."),
            ("Run cargo test before merging.", "Run cargo check before merging."),
        ]:
            self.assertFalse(self.reviewer.review(tuple(PAIR), (a, b)))
        self.assertFalse(sem._separate_tasks("Run tool build before shipping.", "Run tool build --offline before shipping."))
        self.assertFalse(sem._separate_tasks("Never delete a cache after a failure.", "Delete a cache after a failure."))

    def test_semantic_is_separate_from_broad(self):
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            cli.main(["--broad", "--semantic", "."])

    def test_semantic_alerts_advisory_and_visible_in_html(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(cli, "semantic_reviewer", return_value=self.reviewer):
            root = Path(tmp)
            for name, text in PAIR.items():
                (root / name).write_text(text, encoding="utf-8")
            args = [tmp, "--semantic", "models", "--format", "json"]
            html = root / "sample.html"
            with redirect_stdout(io.StringIO()) as stream:
                self.assertEqual(cli.main(args + ["--fail-on", "strong", "--html", str(html)]), 0)
            self.assertEqual(json.loads(stream.getvalue())["semantic"]["suggestions"], 1)
            page = html.read_text(encoding="utf-8")
            self.assertIn("Semantic suggestion", page)
            self.assertIn("AGENTS.md:1", page)
            self.assertNotIn(tmp, page)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(args + ["--fail-on", "any"]), 1)

    def test_shortlist_counts_are_per_scan_without_changing_the_gate(self):
        for limit in (0, 1, 0):
            with patch.object(sem, "SHORTLIST", limit):
                result = cli.scan_documents(PAIR, [], semantic=self.reviewer)
            self.assertEqual(result["semantic"].get("passage_pairs_outside_shortlist", 0), 1 - limit)
            self.assertEqual(result["semantic"]["passage_pairs_scored"], limit)
            self.assertEqual(len(result["candidates"]), limit)
            self.assertEqual(result["status"], "complete")
            self.assertFalse(result["skipped"])
            self.assertEqual("Semantic shortlist" in cli.context_for(result), not limit)

    def test_anchored_shortlist_is_separate_from_regular_scoring(self):
        self.model.neighbors = lambda u, v, f: [(0, 0, 0.49)]
        docs = {"AGENTS.md": "Retain previous certificates during a rotation.",
                "CLAUDE.md": "Erase previous certificates during a rotation."}
        with patch.object(sem, "ANCHORED_LIMIT", 0):
            result = cli.scan_documents(docs, [], semantic=self.reviewer)
        self.assertEqual(result["semantic"].get("passage_pairs_outside_shortlist"), 1)
        self.assertEqual(result["semantic"]["passage_pairs_scored"], 0)
        plain = cli.scan_documents(docs, [])
        self.assertNotIn("semantic", plain)
        self.assertNotIn("Semantic shortlist", cli.context_for(plain))

    def test_limit_note_is_visible_without_a_finding(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(cli, "semantic_reviewer", return_value=self.reviewer):
            root = Path(tmp)
            for name, text in PAIR.items():
                (root / name).write_text(text, encoding="utf-8")
            html = root / "sample.html"
            args = [tmp, "--semantic", "models", "--fail-on", "any", "--html", str(html)]
            with patch.object(sem, "SHORTLIST", 0), redirect_stdout(io.StringIO()) as stream:
                self.assertEqual(cli.main(args), 0)
            for rendered in (stream.getvalue(), html.read_text(encoding="utf-8")):
                self.assertIn("Semantic shortlist", rendered)
                self.assertIn("1 eligible passage pair exceeded the whole-guide limit", rendered)
                self.assertNotIn(tmp, rendered)
            self.assertNotIn(LEFT, stream.getvalue())

    def test_budget_visible_and_does_not_drop_rules(self):
        docs = {**PAIR, "GEMINI.md": "Use Node 20."}
        with patch.object(cli, "MAX_SEMANTIC_PAIRS", 1):
            result = cli.scan_documents(docs, [], semantic=self.reviewer)
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["pairs_reviewed"], 3)
        self.assertEqual(result["semantic"]["rules_only_due_to_limit"], 2)
        self.assertEqual(result["semantic"]["suggestions"], 1)

    def test_passage_limits_and_no_partial_silent_success(self):
        with patch.object(sem, "MAX_PASSAGES", 1):
            info = cli.scan_documents({**PAIR, "AGENTS.md": LEFT + "\nUse a separate audit log."},
                                      [], semantic=self.reviewer)
        self.assertEqual(info["status"], "incomplete")
        self.assertEqual(info["skipped"][0]["path"], "AGENTS.md")

    def test_failed_scoring_does_not_print_source(self):
        with patch.object(self.model, "vectors", side_effect=RuntimeError(LEFT)):
            with self.assertRaisesRegex(ValueError, "Local semantic") as caught:
                cli.scan_documents(PAIR, [], semantic=self.reviewer)
            self.assertNotIn(LEFT, str(caught.exception))

    def test_setup_cannot_scan_and_scan_cannot_download(self):
        with tempfile.TemporaryDirectory() as tmp, patch("clash_models._download") as fetch:
            for args in [["--setup-semantic", tmp, tmp], ["--semantic", tmp, tmp]]:
                with redirect_stderr(io.StringIO()) as stream, self.assertRaises(SystemExit) as error:
                    cli.main(args)
                self.assertEqual(error.exception.code, 2)
                self.assertNotIn(tmp, stream.getvalue())
            fetch.assert_not_called()

    def test_negative_headings_and_lead_ins(self):
        for head in ["## Do NOT:", "**Never:**", "## Forbidden actions"]:
            body = head + "\n\n- Run `npm ci`.\n- Run `npm test`."
            items = cli.review_pair("AGENTS.md", body, "CLAUDE.md", "Never run `npm test`.")
            self.assertFalse(items)
            item, = cli.review_pair("AGENTS.md", body, "CLAUDE.md", "Run `npm test`.")
            self.assertEqual(item["evidence"][0]["line"], 4)
            self.assertIn(head.strip("# *"), item["evidence"][0]["section"])

    def test_manual_push_is_distinct_from_an_automated_push(self):
        items = cli.review_pair("AGENTS.md", "Never run `git push` inside the publish script.",
                                "CLAUDE.md", "Run `git push` manually after the script exits.",
                                semantic=self.reviewer)
        self.assertFalse(items)

    def test_line_lookup_returns_neighbors_without_a_decision(self):
        docs = {"AGENTS.md": LEFT, "CLAUDE.md": "\n".join([RIGHT] * 5)}
        report = sem.focus_documents(docs, [], "AGENTS.md:1", self.model)
        self.assertEqual([r["rank"] for r in report["matches"]], [1, 2, 3])
        self.assertNotIn("candidates", report)
        self.assertEqual(report["pairs_reviewed"], 1)
        self.assertEqual(report["matches"][0]["evidence"][1]["text"], RIGHT)
        for identifier in ("AGENTS.md:0", "AGENTS.md:-1", "AGENTS.md:9", "../AGENTS.md:1", "missing"):
            with self.assertRaises(ValueError):
                sem.focus_documents(docs, [], identifier, self.model)

    def test_lookup_reports_and_scope(self):
        report = sem.focus_documents({"api/AGENTS.md": LEFT, "web/CLAUDE.md": RIGHT},
                                     [], "api/AGENTS.md:1", self.model)
        self.assertFalse(report["matches"])
        self.assertEqual(report["excluded_by_scope"], 1)
        with tempfile.TemporaryDirectory() as tmp, patch.object(cli, "semantic_reviewer", return_value=self.reviewer):
            root = Path(tmp)
            for name, text in PAIR.items():
                (root / name).write_text(text, encoding="utf-8")
            args = [tmp, "--semantic", "models", "--focus", "AGENTS.md:1"]
            with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                cli.main(args + ["--fail-on", "any"])
            target = root / "lookup.html"
            with redirect_stdout(io.StringIO()) as stream:
                self.assertEqual(cli.main(args + ["--html", str(target)]), 0)
            self.assertIn("CLAUDE.md:1", stream.getvalue())
            page = target.read_text(encoding="utf-8")
            self.assertIn("Related instructions", page)
            self.assertNotIn("Flagged", page)
            self.assertIn("Line lookup", page)

    def test_lookup_keeps_original_line_after_long_paragraph_split(self):
        long_rule = "Consult the release notes before changing the version. " * 125
        docs = {"AGENTS.md": LEFT, "CLAUDE.md": "# Notes\n" + long_rule}
        result = sem.focus_documents(docs, [], "AGENTS.md:1", self.model)
        self.assertEqual(result["status"], "complete")
        match, = result["matches"]
        anchor = match["evidence"][1]
        self.assertEqual((anchor["line"], anchor["text"]), (2, long_rule))
        self.assertTrue(all(len(t) <= 512 for t in sem._windows(long_rule, self.model)))
        docs["CLAUDE.md"] = "x" * (sem.LOOKUP_LINE_LIMIT + 1)
        self.assertEqual(sem.focus_documents(docs, [], "AGENTS.md:1", self.model)["status"], "incomplete")
