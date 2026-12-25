"""Check that a clean zipapp reproduces the CLI outside the checkout."""

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from context_clash_review import VERSION

ROOT = Path(__file__).resolve().parents[1]


class ReleaseTests(unittest.TestCase):
    def test_archived_prose_mode(self):
        runtime = ROOT / "downloads" / ("v" + VERSION) / "context-clash-review.pyz"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "AGENTS.md").write_text("Use snake_case for public JSON keys.", encoding="utf-8")
            (root / "CLAUDE.md").write_text("Use camelCase for public JSON keys.", encoding="utf-8")
            args = [sys.executable, "-I", "-B", str(runtime), ".", "--format", "json", "--broad"]
            result = subprocess.run([*args, "--fail-on", "any", "--html", "report.html"],
                                    cwd=tmp, capture_output=True, check=False)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(json.loads(result.stdout)["candidates"][0]["confidence"], "related")
            self.assertIn("Related prose", (root / "report.html").read_text(encoding="utf-8"))
            subprocess.run([*args, "--fail-on", "strong"], cwd=tmp, capture_output=True, check=True)

    def test_synthetic_exercise_identifies_every_case(self):
        from benchmarks.evaluate_contrast import evaluate
        for broad in (False, True):
            result = evaluate(broad=broad, details=True)
            self.assertEqual([r["case"] for r in result["results"]], list(range(1, 49)))
            self.assertEqual(result["tp"] + result["fn"], 24)
            self.assertEqual(result["fp"] + result["tn"], 24)
            self.assertEqual(sum(bool(r["rules"]) for r in result["results"]), result["tp"] + result["fp"])

    def test_build_and_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            launcher = [sys.executable, "-I", "-B"]
            packages = [Path(tmp) / name for name in ("one.pyz", "two.pyz")]
            for package in packages:
                subprocess.run([*launcher, str(ROOT / "scripts/build_release.py"), str(package)],
                               cwd=tmp, check=True)
            self.assertEqual(*(hashlib.sha256(path.read_bytes()).digest() for path in packages))
            with ZipFile(packages[0]) as archive:
                self.assertEqual(set(archive.namelist()), {
                    "__main__.py", "LICENSE", "context_clash_review.py", "clash_agents.py", "clash_sarif.py", "clash_options.py", "clash_files.py",
                    "review_packet.py",
                    "clash_commands.py", "clash_inputs.py", "clash_markdown.py",
                    "clash_generated.py", "clash_loading.py",
                    "clash_compare.py", "clash_facts.py", "clash_paths.py", "clash_contrast.py",
                    "clash_models.py", "clash_semantic.py", "clash_policies.py", "clash_artifacts.py", "clash_changes.py",
                })
            for runtime in (packages[0], ROOT / "downloads" / ("v" + VERSION) / "context-clash-review.pyz"):
                with ZipFile(runtime) as archive, ZipFile(packages[0]) as reference:
                    self.assertEqual(archive.namelist(), reference.namelist())
                    for name in archive.namelist():
                        self.assertEqual(archive.read(name), reference.read(name))
                cli = [*launcher, str(runtime), str(ROOT / "examples/change-review"),
                       "--format", "json", "--html", runtime.stem + ".html"]
                report = json.loads(subprocess.check_output(cli, cwd=tmp))
                self.assertEqual(report["version"], VERSION)
                self.assertEqual(report["pairs_reviewed"], 5)
                self.assertEqual(report["excluded_by_scope"], 1)
                self.assertEqual(len(report["matching_scripts"]), 1)
                self.assertEqual({c["rule"] for c in report["candidates"]}, {"script-name", "runtime-version"})
                html = (Path(tmp) / (runtime.stem + ".html")).read_text(encoding="utf-8")
                self.assertNotIn("playwright test", html)
                self.assertEqual(html, (ROOT / "downloads" / ("v" + VERSION) / "context-clash-demo.html")
                                 .read_text(encoding="utf-8"))
