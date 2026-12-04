from html.parser import HTMLParser
from pathlib import Path
import tempfile
import unittest

from context_clash_review import scan_documents
from review_packet import write_packet


class Anchors(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.links = []
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        values = dict(attrs)
        if "id" in values:
            self.ids.append(values["id"])
        if tag == "a":
            self.links.append(values["href"])


class PacketTests(unittest.TestCase):
    def test_local_report_covers_unmatched_pairs_and_handles_source_as_text(self):
        docs = {"AGENTS.md": "Run `npm test`.\n<script>example</script>",
                "CLAUDE.md": "Never run `npm test`.", "GEMINI.md": "Use Python."}
        report = scan_documents(docs, [])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "review.html"
            write_packet(path, docs, report["pairs"], report["candidates"])
            html = path.read_text(encoding="utf-8")
        parser = Anchors()
        parser.feed(html)
        self.assertEqual(parser.tags.count("article"), 6)
        self.assertNotIn("script", parser.tags)
        self.assertIn("&lt;script&gt;", html)
        self.assertEqual(len(parser.ids), len(set(parser.ids)))
        self.assertTrue(all(target[1:] in parser.ids for target in parser.links))
        self.assertIn("No rule matches in this pair.", html)

    def test_report_never_creates_instruction_file_or_overwrites_previous_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            with self.assertRaises(ValueError):
                write_packet(directory / "GEMINI.md", {}, [], [])
            self.assertFalse((directory / "GEMINI.md").exists())
            page = directory / "report.html"
            write_packet(page, {}, [], [], skipped=[{"path": "GEMINI.md", "reason": "unreadable"}])
            self.assertIn("Files skipped", page.read_text(encoding="utf-8"))
            with self.assertRaises(FileExistsError):
                write_packet(page, {}, [], [])
