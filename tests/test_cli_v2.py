"""Exercise the installed-style CLI against temporary, synthetic projects."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / "context_clash_review.py"
ALLOW = "Run `npm test`.\n"
DENY = "Never run `npm test`.\n"


class CliTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_CEILING_DIRECTORIES=str(self.root.parent),
                        GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="")

    def put(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def cli(self, *args, expected=0):
        result = subprocess.run([sys.executable, "-B", str(CLI), "--format", "json", *args],
                                cwd=self.root, env=self.env, capture_output=True,
                                text=True, timeout=20, check=False)
        self.assertEqual(result.returncode, expected, result.stderr or result.stdout)
        self.assertNotIn(str(self.root), result.stdout + result.stderr)
        self.assertNotIn(self.root.name, result.stdout + result.stderr)
        return result

    def report(self, *args, expected=0):
        return json.loads(self.cli(*args, expected=expected).stdout)

    def test_conflicting_thresholds_cannot_relax_a_shared_job(self):
        self.put("AGENTS.md", "Run `npm run test:ui`.")
        self.put("CLAUDE.md", "Run `npm run ui-test`.")
        self.report("--fail-on", "any", "--fail-on=any", expected=1)
        for a, b in (("any", "never"), ("strong", "any"), ("never", "strong")):
            result = self.cli("--fail-on", a, "--fail-on=" + b, "--html", "report.html", expected=2)
            self.assertIn("conflicting --fail-on thresholds", result.stderr)
            self.assertEqual(result.stdout, "")
            self.assertFalse((self.root / "report.html").exists())

    def test_repeated_pair_cannot_hide_a_conflict(self):
        a = self.put("first guide.md", ALLOW)
        b = self.put("conflict.md", DENY)
        c = self.put("compatible.md", ALLOW)
        self.report("--pair", a, b, "--fail-on", "any", expected=1)
        self.report("--pair", a, c, "--fail-on", "any")
        for left, right in ((b, c), (c, b), (b, b)):
            result = self.cli("--pair", a, left, "--fail-on", "any", "--pair", a, right,
                              "--html", "report.html", expected=2)
            self.assertIn("Give --pair only once.", result.stderr)
            self.assertEqual(result.stdout, "")
            self.assertFalse((self.root / "report.html").exists())

    def test_repeated_review_scope_fails_before_reading_guides(self):
        for name in ("--focus", "--changed-since", "--related-since", "--review-since"):
            result = self.cli(name, "first", name + "=second", expected=2)
            self.assertIn("Give " + name + " only once.", result.stderr)
            self.assertEqual(result.stdout, "")

    def test_pair_and_strong_gate(self):
        left = self.put("personal notes/release guide.txt", ALLOW)
        right = self.put("draft/rules.md", DENY)
        self.put("AGENTS.md", "A different policy.")
        args = ("--pair", left, right)
        advisory = self.report(*args)
        self.assertEqual(advisory["files"], [left.name, right.name])
        self.assertEqual(advisory["status"], "complete")
        finding, = advisory["candidates"]
        self.assertEqual(finding["confidence"], "strong")
        self.assertEqual(finding["rule"], "command-polarity")
        self.assertEqual(self.report(*args, "--fail-on", "strong", expected=1), advisory)
        self.put("draft/rules.md", ALLOW)
        self.assertEqual(self.report(*args, "--fail-on", "any")["candidates"], [])

    def test_missing_input_and_incompatible_options_are_usage_errors(self):
        source = self.put("policy.md", ALLOW)
        result = self.cli("--pair", source, self.root / "absent", expected=2)
        self.assertTrue(result.stderr)
        self.assertEqual(result.stdout, "")
        self.cli("--pair", source, source, "--changed-since", "HEAD", expected=2)

    def test_incomplete_scan_has_priority_over_failure_gate(self):
        self.put("AGENTS.md", ALLOW)
        self.put("CLAUDE.md", DENY)
        self.put("GEMINI.md", "\0")
        report = self.report(self.root, "--fail-on", "any", expected=2)
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual([entry["path"] for entry in report["skipped"]], ["GEMINI.md"])
        self.assertEqual(len(report["candidates"]), 1)

    def git(self, *args):
        result = subprocess.run(
            ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
             "-c", "core.hooksPath=" + os.devnull, *args],
            cwd=self.root, env=self.env, capture_output=True, text=True, check=True, timeout=15,
        )
        return result.stdout.strip()

    def baseline(self):
        if not shutil.which("git"):
            self.skipTest("Git unavailable")
        self.git("init", "-q")
        self.put("AGENTS.md", ALLOW)
        self.put("web/CLAUDE.md", "# Tests\n" + ALLOW)
        self.put("web/GEMINI.md", "Use descriptive names.\n")
        self.git("add", ".")
        self.git("commit", "-qm", "Original policies")
        return self.git("rev-parse", "HEAD")

    def test_changed_root_still_compares_unchanged_nested_guide(self):
        base = self.baseline()
        self.put("AGENTS.md", DENY)
        args = (self.root, "--changed-since", "HEAD")
        report = self.report(*args, "--fail-on", "strong")
        self.assertEqual(report["base_commit"], base)
        self.assertEqual(report["changed_policies"], ["AGENTS.md"])
        self.assertEqual(report["pairs_reviewed"], 2)
        self.assertTrue(all("AGENTS.md" in pair for pair in report["pairs"]))
        finding, = report["candidates"]
        self.assertEqual(finding["confidence"], "review")
        self.assertEqual({e["path"]: e["line"] for e in finding["evidence"]},
                         {"AGENTS.md": 1, "web/CLAUDE.md": 2})
        self.assertEqual(self.report(*args, "--fail-on", "any", expected=1), report)

    def test_no_changes_or_unrelated_changes_do_not_run_full_scan(self):
        self.baseline()
        for new_file in (False, True):
            if new_file:
                self.put("web/README.md", DENY)
            report = self.report("--changed-since", "HEAD", "--fail-on", "any")
            self.assertEqual(report["status"], "no-policy-changes")
            self.assertEqual(report["pairs_reviewed"], 0)
            self.assertEqual(report["changed_policies"], [])

    def test_rename_reports_both_paths_and_compares_only_current_sources(self):
        self.baseline()
        self.git("mv", "web/CLAUDE.md", "web/AGENTS.md")
        report = self.report("--changed-since", "HEAD")
        self.assertEqual(report["changed_policies"], ["web/AGENTS.md", "web/CLAUDE.md"])
        self.assertEqual(report["absent_or_unreadable"], ["web/CLAUDE.md"])
        self.assertNotIn("web/CLAUDE.md", report["files"])
        self.assertIn(["AGENTS.md", "web/AGENTS.md"], report["pairs"])

    def test_deletion_is_distinct_from_no_policy_changes(self):
        self.baseline()
        (self.root / "web/CLAUDE.md").unlink()
        report = self.report("--changed-since", "HEAD")
        self.assertEqual(report["changed_policies"], ["web/CLAUDE.md"])
        self.assertEqual(report["absent_or_unreadable"], ["web/CLAUDE.md"])
        self.assertEqual(report["status"], "no-comparable-pairs")
        self.assertEqual(report["pairs"], [])

    def test_non_repository_and_invalid_ref_fail_clearly(self):
        for ref in ("HEAD", "missing-branch"):
            if ref == "missing-branch":
                self.baseline()
            result = self.cli("--changed-since", ref, expected=2)
            self.assertIn("Git", result.stderr)
            self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
