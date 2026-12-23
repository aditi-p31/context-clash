"""Check the installable module list and the hook's privacy and exit behavior."""

import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from textwrap import dedent
from zipfile import ZipFile

from context_clash_review import VERSION

ROOT = Path(__file__).resolve().parents[1]


class DistributionTests(unittest.TestCase):
    @unittest.skipUnless(sys.version_info >= (3, 11), "tomllib requires Python 3.11")
    def test_distribution_tracks_zipapp_and_adds_only_the_hook(self):
        import tomllib

        metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        project = metadata["project"]
        self.assertEqual(project["version"], VERSION)
        self.assertEqual(project["scripts"], {"context-clash": "clash_options:run"})
        self.assertEqual(project["dependencies"], [])
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp) / "checker.pyz"
            subprocess.run([sys.executable, "-I", "-B", str(ROOT / "scripts/build_release.py"),
                            str(package)], check=True)
            with ZipFile(package) as archive:
                runtime = set(archive.namelist()) - {"__main__.py", "LICENSE"}
        self.assertEqual(set(metadata["tool"]["hatch"]["build"]["only-include"]),
                         runtime | {"clash_precommit.py"})

    def test_hook_triggers_on_guide_or_manifest_edits(self):
        manifest = (ROOT / ".pre-commit-hooks.yaml").read_text(encoding="utf-8")
        self.assertIn("entry: python -I -B -m clash_precommit", manifest)
        self.assertIn("pass_filenames: false", manifest)
        self.assertIn("verbose: true", manifest)
        pattern = re.compile(dedent(manifest.split("files: |\n")[1]))
        for path in ("sub/AGENTS.md", "claude.md", ".gemini/GEMINI.md", ".cursorrules",
                     ".github/copilot-instructions.md", ".github/instructions/a/b.instructions.md",
                     ".claude/rules/a.md", "sub/.cursor/rules/a/b.mdc", "app/package.json"):
            self.assertRegex(path, pattern)
        for path in ("README.md", "NOTAGENTS.md", "sub/package.json.bak", "src/index.ts"):
            self.assertNotRegex(path, pattern)

    def test_advisory_counts_without_paths_or_excerpts(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)

            def review():
                # Simulate the installed module search path without a build dependency.
                command = [sys.executable, "-I", "-B", "-c",
                           ("import runpy, sys; sys.path.insert(0, sys.argv[1]); "
                           "runpy.run_module('clash_precommit', run_name='__main__')"), str(ROOT)]
                result = subprocess.run(command, cwd=root, env=dict(os.environ, PYTHONPATH=temp),
                                        capture_output=True, text=True, check=True, timeout=20)
                self.assertFalse(result.stderr)
                self.assertNotIn("canary", result.stdout)
                self.assertNotIn("AGENTS.md", result.stdout)
                return result.stdout

            (root / "clash_precommit.py").write_text("raise RuntimeError('canary')", encoding="utf-8")
            (root / "AGENTS.md").write_text("Run `npm run canary`.", encoding="utf-8")
            summary = review()
            self.assertIn("no-comparable-pairs", summary)
            self.assertIn("Coverage notes: 0", summary)
            self.assertIn("five guide families", summary)
            self.assertIn("context-clash .", summary)
            (root / "CLAUDE.md").write_text("Never run `npm run canary`.", encoding="utf-8")
            self.assertIn("Candidates: 1 (1 strong)", review())
            (root / "CLAUDE.md").write_text("@docs/canary.md", encoding="utf-8")
            summary = review()
            self.assertIn("Candidates: 0 (0 strong)", summary)
            self.assertIn("Coverage notes: 2", summary)
            self.assertIn("For details", summary)
            self.assertNotIn("CLAUDE.md", summary)
            (root / "AGENTS.md").write_text("<!-- BEGIN:nextjs-agent-rules -->\n"
                                            "Read canary.\n<!-- END:nextjs-agent-rules -->\n", encoding="utf-8")
            (root / "CLAUDE.md").write_text("@AGENTS.md", encoding="utf-8")
            summary = review()
            self.assertIn("Coverage notes: 1", summary)
            self.assertNotIn("Next.js", summary)
            (root / "GEMINI.md").write_bytes(b"canary\x00")
            summary = review()
            self.assertIn("incomplete", summary)
            self.assertIn("Scan limitations: 1", summary)
