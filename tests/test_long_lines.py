"""Long physical lines must keep their original evidence and Markdown context."""

import unittest

from clash_markdown import MAX_LINE, MAX_PARAGRAPH, passages
from clash_semantic import LOOKUP_LINE_LIMIT, statements
from context_clash_review import scan_documents

DETAIL = "The handbook describes the project layout. "
PADDING = DETAIL * 100
RUN = "Run `npm ci`."
BAN = "Never run `npm ci`."


def scan(text, counterpart=BAN):
    return scan_documents({"AGENTS.md": text, "CLAUDE.md": counterpart}, [])


class LongLines(unittest.TestCase):
    def test_directive_at_start_middle_and_end(self):
        for text in (RUN + " " + PADDING, PADDING + RUN + " " + PADDING, PADDING + RUN):
            line = "- " + text
            report = scan("# Install\n\n" + line)
            self.assertEqual(report["status"], "complete")
            match, = report["candidates"]
            self.assertEqual(match["evidence"][0], {
                "path": "AGENTS.md", "line": 3, "text": line, "section": "Install"})
            self.assertEqual(match["confidence"], "strong")
            statement, = (s for s in statements(line) if s.text == "Run npm ci.")
            self.assertEqual(statement.passage.original, line)

    def test_physical_limit_and_recovery_on_following_line(self):
        line = PADDING + RUN
        line = line.ljust(MAX_PARAGRAPH)
        self.assertEqual(scan(line)["status"], "complete")
        self.assertEqual(len(scan(line)["candidates"]), 1)
        report = scan(line + "x\n" + RUN)
        self.assertEqual(report["status"], "incomplete")
        skipped, = report["skipped"]
        self.assertEqual(skipped["path"], "AGENTS.md")
        match, = report["candidates"]
        self.assertEqual(match["evidence"][0]["line"], 2)

    def test_no_splitting_at_arbitrary_word_or_character_boundaries(self):
        sentence = "Read " + "the detailed notes on " * 300 + "release procedures."
        item, = passages([sentence])
        self.assertEqual(item.body, sentence)
        for text in ("x" * (MAX_LINE + 1), "## " + PADDING, "| " + PADDING + " | " + RUN + " |",
                     "```bash\n" + PADDING + RUN + "\n```"):
            report = scan(text)
            self.assertEqual(report["status"], "incomplete")
            self.assertFalse(report["candidates"])

    def test_do_not_turn_context_into_directives(self):
        for prefix, suffix in [
            ("Example: ", ""), ("# Examples\n", ""), ("For example:\n", ""),
            ("Previously, ", ""), ("# Deprecated\n", ""), ("If approved: ", ""),
            ("When testing locally, ", ""), ("Avoid this: ", ""), ("Never do this: ", ""),
            ("Do not:\n- ", ""), ("Do not:\n", ""), ("## Never\n- ", ""), ("> ", ""), ("    ", ""),
            ("<!-- ", " -->"), ("The manual quotes “", "”"), ('They wrote "', '"'),
            ("The literal is `", "`"), ("", " only if approved."),
        ]:
            with self.subTest(prefix=prefix, suffix=suffix):
                text = prefix + PADDING + RUN.rstrip(".") + suffix
                self.assertFalse(scan(text)["candidates"])
                self.assertFalse(any(s.text.startswith("Run npm ci") for s in statements(text)))

    def test_qualified_sentences_do_not_hide_independent_rules(self):
        lead = "Overview: " + "the release notes describe " * 240
        text = lead + 'what to do when a test fails. The display reads "pending". ' + RUN
        item, = passages([text])
        self.assertEqual((item.body, item.original), (RUN, text))
        report = scan(text)
        self.assertEqual(report["status"], "complete")
        self.assertEqual(len(report["candidates"]), 1)

    def test_negative_command_keeps_polarity(self):
        text = PADDING + BAN
        self.assertFalse(scan(text)["candidates"])
        match, = scan(text, RUN)["candidates"]
        self.assertEqual(match["rule"], "command-polarity")
        self.assertEqual(match["evidence"][0]["text"], text)

    def test_normal_boundaries_and_explicit_lookup_are_unchanged(self):
        short = (DETAIL + RUN).ljust(MAX_LINE)
        single, = passages([short])
        self.assertEqual(single.body, short.strip())
        long = "If approved: " + PADDING + RUN
        lookup, = passages([long], line_limit=LOOKUP_LINE_LIMIT)
        self.assertEqual(lookup.body, long)
