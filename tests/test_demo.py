"""Check the browser examples against the local rules and packaged checker."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

from context_clash_review import VERSION, scan_documents


class Demo(HTMLParser):
    """Read the displayed guide excerpts and the shared package.json snippet."""

    def __init__(self):
        super().__init__()
        self.guides = {}
        self.original = self.alias = ""
        self.capture = None
        self.in_guide = False
        self.extra_depth = 0
        self.feed((Path(__file__).resolve().parents[1] / "docs/demo.html").read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag == "div" and dict(attrs).get("class") == "guide":
            self.in_guide = True
        elif tag == "h2" and self.in_guide:
            self.capture = tag
            self.heading = ""
        elif tag == "p" and self.in_guide:
            self.capture = tag
            self.line = ""
        elif tag == "pre":
            self.capture = tag
        elif self.capture == "pre" and (self.extra_depth or dict(attrs).get("class") == "added"):
            self.extra_depth += 1
        elif self.capture == "p" and tag == "code":
            self.line += "`"

    def handle_data(self, text):
        if self.capture == "h2":
            self.heading += text
        elif self.capture == "p":
            self.line += text
        elif self.capture == "pre":
            self.alias += text
            if not self.extra_depth:
                self.original += text

    def handle_endtag(self, tag):
        if tag == "div":
            self.in_guide = False
        if self.extra_depth:
            self.extra_depth -= 1
        if self.capture == "p" and tag == "code":
            self.line += "`"
        if self.capture == "p" and tag == "p":
            path, number = self.heading.split(" Line ")
            self.guides[path] = "\n" * (int(number) - 1) + self.line
        if tag == self.capture:
            self.capture = None


class DemoTests(unittest.TestCase):
    def test_offline_replay_from_two_downloaded_files(self):
        source = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            example = shutil.copy(source / "examples/replay_package.py", root)
            for version in ("0.4.0", VERSION):
                with self.subTest(version=version):
                    checker = shutil.copy(source / f"downloads/v{version}/context-clash-review.pyz", root)
                    command = [sys.executable, "-ISB", Path(example).name, Path(checker).name]
                    output = subprocess.check_output(command, cwd=root, text=True, timeout=30)
                    self.assertEqual([line.split() for line in output.splitlines()[1:]], [
                        ["Missing", "1", "0", "0", "1"],
                        ["Alias", "0", "1", "0", "0"],
                        ["Hook", "1", "0", "0", "1"],
                    ])
                    self.assertEqual(set(root.iterdir()), {Path(example), Path(checker)})

    def test_displayed_examples(self):
        demo = Demo()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = root / "package.json"
            manifest.write_text(demo.original, encoding="utf-8")
            report = scan_documents(demo.guides, [], root=root)
            finding, = report["candidates"]
            self.assertEqual((finding["confidence"], finding["rule"]), ("review", "script-name"))
            self.assertIn("no entry for ‘ui-test’", finding["check"])
            self.assertEqual([(item["path"], item["line"]) for item in finding["evidence"]],
                             [("AGENTS.md", 3), ("CLAUDE.md", 5)])

            manifest.write_text(demo.alias, encoding="utf-8")
            report = scan_documents(demo.guides, [], root=root)
            self.assertFalse(report["candidates"])
            self.assertEqual(len(report["matching_scripts"]), 1)
            self.assertEqual(json.loads(demo.alias)["scripts"],
                             {"test:ui": "playwright test", "ui-test": "playwright test"})
