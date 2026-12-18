"""Framework metadata is advisory. Marker text is data, never a command."""

import unittest
from unittest.mock import patch

from clash_generated import generated_notes

START = "<!-- BEGIN:nextjs-agent-rules -->"
END = "<!-- END:nextjs-agent-rules -->"
RULES = f"{START}\nRead the bundled docs first.\n{END}"
FEEDBACK = RULES.replace("agent-rules", "agent-feedback")


def notes(body):
    return generated_notes({"AGENTS.md": body})


class GeneratedNotes(unittest.TestCase):
    def test_block_does_not_absorb_handwritten_neighbors(self):
        source = "# Project\n\n" + RULES + "\nRun checks before submitting.\n"
        item, = notes(source)
        self.assertEqual(set(item), {"kind", "path", "line", "end_line", "target", "message", "check"})
        self.assertEqual(item["kind"], "nextjs-generated")
        self.assertEqual((item["path"], item["line"], item["end_line"]), ("AGENTS.md", 3, 5))
        self.assertIsNone(item["target"])
        self.assertIn("Next.js", item["message"])
        self.assertIn("next dev", item["message"])
        self.assertIn("outside", item["check"])

    def test_crlf_bom_and_minor_indentation(self):
        item, = notes("\ufeff  " + START + "\r\n\r\nGuide.\r\n " + END + "\t\r\n")
        self.assertEqual((item["line"], item["end_line"]), (1, 4))

    def test_multiple_managed_sections_keep_distinct_names_and_ranges(self):
        body = "\n\n".join((RULES, FEEDBACK, RULES.replace("agent-rules", "agent-upgrade")))
        result = notes(body)
        self.assertEqual([(n["line"], n["end_line"]) for n in result], [(1, 3), (5, 7), (9, 11)])
        for item, word in zip(result, ("rules", "feedback", "upgrade")):
            self.assertEqual(item["kind"], "nextjs-generated")
            self.assertIn(word, item["message"])
        self.assertIn("experimental.agentFeedback", result[1]["check"])

    def test_legacy_codemod(self):
        item, = notes("<!-- NEXT-AGENTS-MD-START -->\nDocs index\n<!-- NEXT-AGENTS-MD-END -->")
        self.assertEqual(item["kind"], "nextjs-generated")
        self.assertIn("legacy", item["message"])

    def test_legacy_single_line_index_including_oversized_content(self):
        index = "<!-- NEXT-AGENTS-MD-START -->[Next.js Docs Index]|root: .next-docs|" + "entry|" * 2000
        item, = notes("# Guide\n" + index + "<!-- NEXT-AGENTS-MD-END -->\n")
        self.assertEqual((item["kind"], item["line"], item["end_line"]), ("nextjs-generated", 2, 2))
        self.assertEqual(notes(index)[0]["kind"], "nextjs-marker")

    def test_changes_filter_limits_notes_to_modified_projects(self):
        files = {"app/AGENTS.md": RULES, "AGENTS.md": RULES, "app/CLAUDE.md": RULES,
                 "archive/docs.md": RULES, "other-agents.md": RULES}
        self.assertEqual([n["path"] for n in generated_notes(files)], ["AGENTS.md", "app/AGENTS.md"])
        changed, = generated_notes(files, changes={"app/AGENTS.md", "deleted/AGENTS.md"})
        self.assertEqual(changed["path"], "app/AGENTS.md")
        self.assertEqual(generated_notes(files, changes=set()), [])

    def test_quoted_or_documented_markers_do_not_claim_ownership(self):
        for sample in ("```md\n" + RULES + "\n```", "~~~~\n~~~\n" + RULES + "\n~~~~",
                       "---\n" + RULES + "\n---", "<!-- example\n" + RULES + "\n-->",
                       "`" + START + "`", "For example " + END,
                       *("\n".join(prefix + line for line in RULES.splitlines())
                         for prefix in ("    ", "\t", "  >", "> "))):
            with self.subTest(sample=sample):
                self.assertFalse(notes(sample))

    def test_unrelated_examples_and_comments_do_not_break_following_detection(self):
        item, = notes("```html\n<!-- unclosed in sample\n```\n<!--\n```\n-->\n" + RULES)
        self.assertEqual((item["kind"], item["line"]), ("nextjs-generated", 7))

    def test_inline_example_does_not_open_a_fenced_block(self):
        item, = notes("```" + START + "```\n" + RULES)
        self.assertEqual((item["kind"], item["line"]), ("nextjs-generated", 2))

    def test_no_inference_from_keywords_or_different_marker_families(self):
        for body in ("Read the Next.js docs in node_modules/next/dist/docs/ before coding.",
                     RULES.replace("agent-rules", "agent-rules-example"), RULES.upper(),
                     RULES.replace("nextjs", "example")):
            self.assertFalse(notes(body))

    def test_malformed_marker_sequences_never_claim_a_valid_managed_block(self):
        for body in (START, END, END + "\n" + START, START + "\n" + RULES,
                     START + "\n" + FEEDBACK + "\n" + END, RULES + "\n" + RULES,
                     START + "\n" + END.replace("rules", "feedback")):
            with self.subTest(body=body):
                result = notes(body)
                self.assertEqual({n["kind"] for n in result}, {"nextjs-marker"})
                self.assertTrue(all(1 <= n["line"] <= n["end_line"] <= len(body.splitlines()) for n in result))

    def test_duplicate_flood_is_bounded_and_other_families_remain_visible(self):
        broken, valid = notes((RULES + "\n") * 1000 + FEEDBACK)
        self.assertEqual((broken["kind"], broken["line"], broken["end_line"]), ("nextjs-marker", 1, 3000))
        self.assertEqual((valid["kind"], valid["line"]), ("nextjs-generated", 3001))

    def test_no_reads_execution_or_guide_text_in_notes(self):
        with patch("builtins.open", side_effect=AssertionError), patch("subprocess.Popen", side_effect=AssertionError):
            result = notes(f"{START}\n@unknown-file\n```sh\necho private-sample\n```\n{END}")
        self.assertEqual(len(result), 1)
        self.assertNotIn("private-sample", str(result))
        self.assertNotIn("unknown-file", str(result))
