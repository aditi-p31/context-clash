"""Exercise advisory coverage through the real CLI, Git and offline reports."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / "context_clash_review.py"
NEXT = ("<!-- BEGIN:nextjs-agent-rules -->\n"
        "Read the bundled documentation before changing routing.\n"
        "<!-- END:nextjs-agent-rules -->\n")
LOCAL = "Run `npm test`.\n"
MANAGED = "nextjs-generated"
REVERSE = "codex-no-auto-load"


class CoverageReview(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_CEILING_DIRECTORIES=str(self.root.parent), PYTHONIOENCODING="utf-8")

    def put(self, path, body):
        dest = self.root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(body, encoding="utf-8")
        return dest

    def run_cli(self, *args, code=0, output="json"):
        command = [sys.executable, "-B", str(CLI), "--format", output, "--fail-on", "any", *args]
        result = subprocess.run(command, cwd=self.root, env=self.env, encoding="utf-8",
                                capture_output=True, timeout=20, check=False)
        self.assertEqual(result.returncode, code, result.stderr or result.stdout)
        self.assertNotIn(str(self.root), result.stdout + result.stderr)
        return json.loads(result.stdout) if output == "json" else result.stdout

    def baseline(self):
        if not shutil.which("git"):
            self.skipTest("Git unavailable")
        for args in (["init", "-q"], ["add", "."], ["commit", "-qm", "Initial guides"]):
            subprocess.run(["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                            "-c", "core.hooksPath=" + os.devnull, *args], cwd=self.root, env=self.env,
                           check=True, capture_output=True, timeout=15)

    def html(self):
        report = self.root / "review.html"
        if os.name == "posix":
            self.assertEqual(report.stat().st_mode & 0o077, 0)
        page = report.read_text(encoding="utf-8")
        self.assertNotIn(str(self.root), page)
        links = re.findall(r'href="#([^"]+)"', page)
        ids = re.findall(r' id="([^"]+)"', page)
        self.assertTrue(links)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertFalse(set(links) - set(ids))
        return page

    def test_no_candidates_on_default_broad_and_changed_scans(self):
        self.put("CLAUDE.md", LOCAL)
        self.baseline()
        self.put("AGENTS.md", NEXT)
        for args in ((), ("--broad",), ("--changed-since", "HEAD")):
            with self.subTest(args=args):
                report = self.run_cli(*args)
                self.assertEqual(report["status"], "complete")
                self.assertEqual(report["pairs_reviewed"], 1)
                self.assertEqual(report["candidates"], [])
                self.assertEqual({n["kind"] for n in report["coverage_notes"]},
                                 {MANAGED, "claude-no-import", REVERSE})
                self.assertEqual(report["guide_imports"], [])

    def test_import_only_is_recognized_in_text_json_and_html(self):
        self.put("AGENTS.md", NEXT)
        self.put("CLAUDE.md", "# Shared guidance\n@./AGENTS.md\n")
        result = self.run_cli("--html", "review.html")
        self.assertEqual(result["guide_imports"], [{"path": "CLAUDE.md", "target": "AGENTS.md", "wrapper": True}])
        self.assertEqual([n["kind"] for n in result["coverage_notes"]], [MANAGED])
        text = self.run_cli(output="text")
        page = self.html()
        for surface in (text, page):
            self.assertIn("CLAUDE.md → AGENTS.md", surface)
            self.assertIn("Next.js", surface)
            self.assertNotIn("No recognized instructions", surface)
        self.assertIn("AGENTS.md:1–3", text)

    def test_only_changed_claude_keeps_managed_context_for_its_own_project(self):
        for app in ("web", "docs"):
            self.put(app + "/AGENTS.md", NEXT)
            self.put(app + "/CLAUDE.md", LOCAL)
        self.baseline()
        unchanged = self.run_cli("--changed-since", "HEAD")
        self.assertEqual(unchanged["status"], "no-policy-changes")
        self.assertEqual(unchanged["coverage_notes"], [])
        self.assertEqual(unchanged["guide_imports"], [])
        for extra in ("", LOCAL):
            with self.subTest(extra=extra):
                self.put("web/CLAUDE.md", "@AGENTS.md\n" + extra)
                report = self.run_cli("--changed-since", "HEAD")
                self.assertEqual(report["changed_policies"], ["web/CLAUDE.md"])
                self.assertEqual(report["guide_imports"], [
                    {"path": "web/CLAUDE.md", "target": "web/AGENTS.md", "wrapper": not extra}])
                notes = report["coverage_notes"]
                self.assertEqual({n["kind"] for n in notes}, {MANAGED, REVERSE} if extra else {MANAGED})
                self.assertEqual({n["path"] for n in notes}, {"web/AGENTS.md"})
                if extra:
                    self.assertIn("outside", next(n["check"] for n in notes if n["kind"] == REVERSE))

    def test_real_conflict_still_trips_failure_gate_and_preserves_line_numbers(self):
        self.put("AGENTS.md", NEXT + "\n" + LOCAL)
        self.put("CLAUDE.md", "@AGENTS.md\nNever run `npm test`.\n")
        report = self.run_cli("--html", "review.html", code=1)
        conflict, = report["candidates"]
        self.assertEqual(conflict["rule"], "command-polarity")
        self.assertEqual({p["path"]: p["line"] for p in conflict["evidence"]}, {"AGENTS.md": 5, "CLAUDE.md": 2})
        self.assertEqual({n["kind"] for n in report["coverage_notes"]}, {MANAGED, REVERSE})
        page = self.html()
        self.assertIn("Guide coverage", page)
        self.assertIn("AGENTS.md:5", page)

    def test_explicit_pair_does_not_assume_co_location(self):
        agents = self.put("one/AGENTS.md", NEXT)
        claude = self.put("two/CLAUDE.md", "@AGENTS.md\n" + LOCAL)
        report = self.run_cli("--pair", agents, claude)
        self.assertEqual(report["guide_imports"], [])
        self.assertEqual([n["kind"] for n in report["coverage_notes"]], [MANAGED])

    def test_solo_block_has_an_escaped_linked_source_but_no_comparable_pair(self):
        payload = '<script>throw new Error("sample")</script>'
        self.put("app&docs/AGENTS.md", "# Guide\n" + NEXT.replace("Read the bundled documentation", payload))
        result = self.run_cli("--html", "review.html", code=2)
        self.assertEqual(result["status"], "no-comparable-pairs")
        self.assertEqual(result["candidates"], [])
        self.assertNotIn("throw new Error", json.dumps(result))
        page = self.html()
        self.assertNotIn("<script>", page)
        self.assertIn("&lt;script&gt;", page)
        link = re.search(r'href="#([^"]+)">app&amp;docs/AGENTS.md:2–4</a>', page)
        self.assertIsNotNone(link)
        self.assertIn(f'<mark id="{link[1]}">2  &lt;!-- BEGIN:nextjs-agent-rules --&gt;', page)

    def test_shared_source_layout_keeps_every_coverage_anchor(self):
        self.put("AGENTS.md", NEXT)
        self.put("CLAUDE.md", LOCAL)
        for i in range(5):
            self.put(f".claude/rules/rule-{i}.md", "Review deployment notes.\n")
        report = self.run_cli("--html", "review.html")
        self.assertGreater(report["pairs_reviewed"], 12)
        self.assertIn("AGENTS.md:1–3", self.html())
