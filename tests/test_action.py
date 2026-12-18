"""Exercise the composite's isolated Python process with a separate, untrusted checkout."""

import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ACTION = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.name == "posix", "The action targets hosted Ubuntu runners")
class ActionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.runner = Path(temp.name)
        self.project = self.runner / "untrusted checkout"
        self.project.mkdir()
        self.output = self.runner / "outputs"
        self.summary = self.runner / "summary"

    def put(self, relative, text):
        path = self.project / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def review(self, gate="never", code=0, **overrides):
        self.output.write_bytes(b"")
        self.summary.write_bytes(b"")
        env = dict(os.environ, GITHUB_WORKSPACE=str(self.project), GITHUB_ACTION_PATH=str(ACTION),
                   GITHUB_STEP_SUMMARY=str(self.summary), GITHUB_OUTPUT=str(self.output), CLASH_FAIL_ON=gate,
                   PYTHONPATH=str(self.project), PATH=str(self.project) + os.pathsep + os.environ["PATH"])
        env.update(overrides)
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-B", str(ACTION / "scripts/action_review.py")],
            cwd=self.project, env=env, capture_output=True, text=True, timeout=20, check=False,
        )
        self.log = result.stdout + result.stderr
        self.assertEqual(result.returncode, code, self.log)
        self.markdown = self.summary.read_text(encoding="utf-8")
        output = self.output.read_text(encoding="utf-8")
        self.assertNotIn(str(self.runner), self.log + self.markdown + output)
        self.assertNotIn("Traceback", self.log)
        return dict(line.split("=", 1) for line in output.splitlines())

    def test_manifest_isolates_action_code_and_passes_input_as_data(self):
        manifest = (ACTION / "action.yml").read_text(encoding="utf-8")
        self.assertIn("working-directory: ${{ github.action_path }}", manifest)
        self.assertIn("CLASH_FAIL_ON: ${{ inputs.fail-on }}", manifest)
        self.assertIn("default: never", manifest)
        commands = [line.strip() for line in manifest.splitlines() if line.strip().startswith("run:")]
        self.assertEqual(commands, ['run: python3 -I -S -B "$GITHUB_ACTION_PATH/scripts/action_review.py"'])
        for name in ("status", "files", "pairs", "candidates", "strong", "coverage_notes", "skipped"):
            self.assertIn("value: ${{ steps.review.outputs." + name + " }}", manifest)

    def test_uses_trusted_modules_and_never_runs_checkout_or_git(self):
        trap = "from pathlib import Path\nPath('executed').touch()\nraise RuntimeError('private')\n"
        for name in ("sitecustomize.py", "context_clash_review.py", "clash_inputs.py", "json.py",
                     "clash_generated.py", "clash_loading.py",
                     "scripts/action_review.py"):
            self.put(name, trap)
        self.put("git", "#!/bin/sh\ntouch executed\nexit 1\n").chmod(0o755)
        self.put(".git/config", "[core]\n fsmonitor = touch executed\n")
        self.put("AGENTS.md", "# Private title\n\nRun `python -m pytest`. <!-- ::warning::private -->\n")
        self.put("CLAUDE.md", "Never run `python -m pytest`.\n")
        self.put("package.json", '{"scripts":{"test":"touch executed"}}')
        before = set(self.project.rglob("*"))
        self.assertEqual(self.review(), {
            "status": "complete", "files": "2", "pairs": "1", "strong": "1", "candidates": "1", "skipped": "0",
            "coverage_notes": "2",
        })
        self.assertIn("`AGENTS.md:3`", self.markdown)
        self.assertIn("`CLAUDE.md:1`", self.markdown)
        self.assertIn("command-polarity", self.markdown)
        self.assertNotIn("AGENTS.md", self.log)
        for hidden in ("private", "::warning", "pytest", "touch executed"):
            self.assertNotIn(hidden, (self.markdown + self.log).lower())
        self.review("strong", code=1)
        self.assertEqual(set(self.project.rglob("*")), before)

    def test_manifest_aware_review_and_gate_thresholds(self):
        shutil.copytree(ACTION / "examples/change-review", self.project, dirs_exist_ok=True)
        result = self.review("strong")
        self.assertEqual((result["pairs"], result["candidates"], result["strong"]), ("5", "2", "0"))
        self.assertIn("script-name", self.markdown)
        self.assertIn("runtime-version", self.markdown)
        self.assertNotIn("test:ui", self.markdown)
        self.assertEqual(self.review("any", code=1), result)

    def test_linked_package_scripts_cannot_suppress_review(self):
        self.put("AGENTS.md", "Run `npm run test:ui` before submitting a change.")
        self.put("CLAUDE.md", "Run `npm run ui-test` for the interface tests.")
        outside = self.runner / "external-manifest"
        outside.write_text('{"scripts":{"test:ui":"touch executed","ui-test":"touch executed"}}',
                           encoding="utf-8")
        (self.project / "package.json").symlink_to(outside)
        self.assertEqual(self.review()["candidates"], "1")
        self.assertIn("script-name", self.markdown)
        self.assertFalse((self.project / "executed").exists())

    def test_no_pairs_differs_from_complete_without_alerts(self):
        self.put("app/AGENTS.md", "Use Node.js 20.")
        self.put("server/CLAUDE.md", "Use Node.js 22.")
        result = self.review()
        self.assertEqual(result["status"], "no-comparable-pairs")
        self.assertEqual(result["coverage_notes"], "0")
        self.assertIn("No comparison was possible", self.markdown)
        self.assertEqual(self.review("strong", code=2), result)
        self.put("GEMINI.md", "Document the change.")
        complete = self.review("any")
        self.assertEqual((complete["status"], complete["candidates"]), ("complete", "0"))

    def test_coverage_is_advisory_even_when_gating_on_any_conflict(self):
        self.put("web app/AGENTS.md", "# App\n<!-- BEGIN:nextjs-agent-rules -->\n"
                 "Read the bundled docs canary first.\n<!-- END:nextjs-agent-rules -->\n")
        self.put("web app/CLAUDE.md", "Review the diagrams.\n")
        counts = self.review("any")
        self.assertEqual((counts["coverage_notes"], counts["candidates"], counts["skipped"]), ("3", "0", "0"))
        self.assertIn("3 coverage notes", self.log)
        self.assertIn("`web app/AGENTS.md:2-4`", self.markdown)
        self.assertIn("`web app/CLAUDE.md`", self.markdown)
        self.assertIn("No AGENTS.md import", self.markdown)
        self.assertIn("Codex does not load", self.markdown)
        self.assertIn("Next.js", self.markdown)
        self.assertNotIn("canary", self.log + self.markdown)
        self.assertNotIn("web app", self.log)
        self.assertEqual(self.review("strong"), counts)
        self.put("web app/CLAUDE.md", "@AGENTS.md\n")
        self.assertEqual(self.review("any")["coverage_notes"], "1")
        self.assertNotIn("No AGENTS.md import", self.markdown)
        self.assertNotIn("Codex does not load", self.markdown)

    def test_coverage_withholds_unsafe_names_and_import_targets(self):
        self.put("ui`|![canary](url)/AGENTS.md", "<!-- BEGIN:nextjs-agent-rules -->\nRead the guide.\n")
        self.put("ui`|![canary](url)/CLAUDE.md", "@docs/canary.md\n")
        self.assertEqual(self.review()["coverage_notes"], "3")
        self.assertIn("`path withheld:1`", self.markdown)
        self.assertIn("could not be traced", self.markdown)
        self.assertIn("opening and closing", self.markdown)
        self.assertNotIn("canary", self.markdown + self.log)

    def test_summary_does_not_render_unknown_kind_or_arbitrary_note_fields(self):
        with patch.object(sys, "path", sys.path.copy()):
            summary = runpy.run_path(str(ACTION / "scripts/action_review.py"))["summary"]
        note = {"kind": "nextjs-generated", "path": "AGENTS.md", "line": 1,
                "target": "canary.md", "check": "canary", "message": "canary", "end_line": "canary"}
        notes = [note, dict(note, kind="canary", line="canary")] + [note] * 9
        counts = {"status": "complete", "files": 2, "pairs": 1, "candidates": 0,
                  "strong": 0, "coverage_notes": len(notes)}
        markdown = summary({"coverage_notes": notes}, counts)
        self.assertNotIn("canary", markdown)
        self.assertEqual(markdown.count("Next.js can rewrite"), 9)
        self.assertIn("Review this guide locally", markdown)
        self.assertIn("Showing the first 10 coverage notes", markdown)

    def test_partial_scan_keeps_valid_results_and_does_not_follow_links(self):
        self.put("AGENTS.md", "Use Node.js 20.")
        self.put("CLAUDE.md", "Use Node.js 22.")
        outside = self.runner / "outside-canary"
        outside.write_text("Use Node.js 18.", encoding="utf-8")
        (self.project / "GEMINI.md").symlink_to(outside)
        (self.project / ".cursorrules").write_bytes(b"\xff")
        result = self.review()
        self.assertEqual((result["status"], result["skipped"]), ("incomplete", "2"))
        self.assertEqual((result["files"], result["pairs"], result["candidates"]), ("2", "1", "1"))
        self.assertIn("Partial results", self.markdown)
        self.assertIn("runtime-version", self.markdown)
        self.assertNotIn("outside-canary", self.log + self.markdown)
        self.assertEqual(self.review("any", code=2), result)

    def test_untrusted_paths_are_withheld_and_summary_is_bounded(self):
        self.put("AGENTS.md", "Use Node.js 20.")
        for i in range(12):
            self.put(f"app{i}`|![private](url)/CLAUDE.md", "Use Node.js 22.")
        self.assertEqual(self.review()["candidates"], "12")
        self.assertEqual(self.markdown.count("`path withheld:1`"), 10)
        self.assertIn("Showing the first 10", self.markdown)
        self.assertNotIn("private", self.markdown + self.log)

    def test_scan_limit_is_partial_even_without_any_findings(self):
        self.put("AGENTS.md", "x" * 20_000)
        self.put("CLAUDE.md", "Verify the change.")
        result = self.review()
        self.assertEqual((result["status"], result["skipped"], result["candidates"]), ("incomplete", "1", "0"))
        self.assertEqual(self.review("strong", code=2), result)

    def test_bad_input_and_runner_paths_fail_without_echoing_values(self):
        self.assertEqual(self.review("any\n::warning::private", code=2), {})
        self.assertIn("Invalid fail-on", self.log)
        self.assertNotIn("private", self.log)
        self.assertFalse(self.markdown)
        file = self.put("private", "original")
        link = self.runner / "fake-summary"
        link.symlink_to(file)
        for key, path in (("GITHUB_STEP_SUMMARY", link), ("GITHUB_OUTPUT", file),
                          ("GITHUB_WORKSPACE", ACTION), ("GITHUB_WORKSPACE", self.runner / "missing")):
            with self.subTest(key=key, path=path):
                self.assertEqual(self.review(code=2, **{key: str(path)}), {})
                self.assertIn("could not finish", self.log)
                self.assertEqual(file.read_text(encoding="utf-8"), "original")
