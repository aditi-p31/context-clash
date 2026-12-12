"""Offline HTML report behavior, including nested and filtered input sets."""

import itertools
import os
import re
import tempfile
import unittest
from pathlib import Path

from review_packet import write_packet


def match(left, right, *, confidence="review", reason="Check both instructions."):
    return {
        "confidence": confidence, "rule": "test-rule", "reason": reason,
        "check": "Do these commands apply to the same suite?",
        "evidence": [
            {"path": left, "line": 2, "section": "Tests"},
            {"path": right, "line": 1, "section": ""},
        ],
    }


class PacketV2Tests(unittest.TestCase):
    @unittest.skipUnless(os.name == "posix", "POSIX file permissions")
    def test_report_private_at_creation(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "private.html"
            write_packet(output, {"a": "one", "b": "two"}, [["a", "b"]], [])
            self.assertEqual(output.stat().st_mode & 0o077, 0)
            with self.assertRaises(FileExistsError):
                write_packet(output, {}, [], [])

    def render(self, documents, pairs, findings, **kwargs):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "report.htm"
            write_packet(output, documents, pairs, findings, **kwargs)
            page = output.read_text(encoding="utf-8")
        ids = re.findall(r' id="([^"]+)"', page)
        self.assertEqual(len(ids), len(set(ids)))
        for href in re.findall(r' href="([^"]+)"', page):
            self.assertTrue(href.startswith("#"))
            self.assertIn(href[1:], ids)
        return page

    def test_ranking_excerpts_and_context(self):
        docs = {"a": "Tests\r\n- Run `npm test`. <!-- CI -->", "b": "Use bun.", "c": "Never run `npm test`."}
        findings = [match("a", "b", reason="Review only."),
                    match("a", "c", confidence="strong", reason="Check this first.")]
        page = self.render(docs, [["b", "c"], ["a", "b"], ["c", "a"]], findings,
                           context={"Git base": "0bafe23"})
        self.assertLess(page.index("Check this first."), page.index("Review only."))
        self.assertLess(page.index("Review only."), page.index("Pairs without matches"))
        self.assertIn("Do these commands apply to the same suite?", page)
        self.assertIn("<dt>Git base</dt><dd>0bafe23</dd>", page)
        self.assertIn('<a href="#p1-1-2">a:2</a>', page)
        self.assertIn('<a href="#p1-0-1">c:1</a>', page)
        self.assertIn("<pre>- Run `npm test`. &lt;!-- CI --&gt;</pre>", page)
        self.assertIn("<pre>Never run `npm test`.</pre>", page)
        self.assertIn("<dt>Flagged pairs</dt><dd>2</dd>", page)

    def test_source_markup_and_metadata_are_literal(self):
        unsafe = '</pre><script>alert("x")</script><img src="x">'
        docs = {unsafe: "head\n" + unsafe, "b": unsafe}
        finding = match(unsafe, "b", reason=unsafe)
        finding.update(rule=unsafe, check=unsafe, confidence=unsafe)
        finding["evidence"][0]["section"] = unsafe
        page = self.render(docs, [(unsafe, "b")], [finding], context={unsafe: unsafe},
                           skipped=[{"path": unsafe, "reason": unsafe}])
        self.assertNotIn("<script", page)
        self.assertNotIn("<img", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertIn("default-src 'none'", page)
        self.assertIn("Files skipped (1)", page)
        self.assertIn("Review scope", page)

    def test_no_comparison_is_distinct_from_no_alerts(self):
        empty = self.render({"read.md": "a"}, [], [])
        self.assertIn("No files compared", empty)
        self.assertIn("Provide two readable instruction files", empty)
        self.assertNotIn("No rule matches", empty)
        docs = {"read.md": "a", "other.md": "b"}
        filtered = self.render(docs, [], [])
        self.assertIn("selection criteria", filtered)
        page = self.render(docs, [list(docs)], [])
        self.assertIn("No rule matches", page)
        self.assertIn("scanner can miss", page)
        self.assertNotIn("No files compared", page)

    def test_shared_source_once_per_compared_file(self):
        docs = {f"pkg{i}/AGENTS.md": f"Title\nunique start {i}" for i in range(7)}
        pairs = list(itertools.combinations(docs, 2))
        docs["unrelated"] = "source outside the selected pairs"
        page = self.render(docs, pairs, [match(*pairs[0]), match(*pairs[1])])
        self.assertEqual(page.count("unique start 6"), 1)
        self.assertEqual(page.count("<article "), 7)
        self.assertNotIn("source outside the selected pairs", page)
        self.assertEqual(page.count('href="#file-1-2"'), 2)
        self.assertEqual(page.count('id="file-1-2"'), 1)

    def test_invalid_evidence_cannot_produce_broken_or_injected_links(self):
        for bad in [0, -1, 99, '1" onclick="alert(0)']:
            with self.subTest(line=bad):
                finding = match("a", "b")
                finding["evidence"][0]["line"] = bad
                with self.assertRaises(ValueError):
                    self.render({"a": "a\nb", "b": "c"}, [("a", "b")], [finding])
        with self.assertRaises(ValueError):
            self.render({"a": "a\nb", "b": "c"}, [], [match("a", "b")])
