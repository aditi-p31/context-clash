"""Check marked sections only along a traced guide import."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from clash_loading import loading_notes
import clash_options

BLOCK = "<!-- section.A-1:start -->\nRead the private-notes before editing.\n<!-- section.A-1:end -->"
NOTICE = "claude-repeated-block"


def notes(claude, agents=BLOCK, **kwargs):
    return [n for n in loading_notes({"CLAUDE.md": claude, "AGENTS.md": agents}, **kwargs)
            if n["kind"] == NOTICE]


class SectionTests(unittest.TestCase):
    def test_just_one_content_free_notice_with_both_locations(self):
        another = BLOCK.replace("section.A-1", "another")
        text = BLOCK + "\n" + another
        note, = notes("@AGENTS.md\r\n\r\n" + text.replace("\n", "\r\n"), "Intro\n" + text)
        self.assertEqual((note["path"], note["line"], note["end_line"]), ("CLAUDE.md", 3, 5))
        self.assertEqual(note["target"], "AGENTS.md")
        self.assertIn("line 2", note["message"])
        self.assertNotIn("private-notes", str(note))
        self.assertNotIn("section.A-1", str(note))

    def test_requires_an_import_and_a_copy(self):
        for link in ("See AGENTS.md", "[read](AGENTS.md)", "`@AGENTS.md`", "<!-- @AGENTS.md -->", "> @AGENTS.md"):
            self.assertEqual(notes(link + "\n" + BLOCK), [])
        for content in ("", BLOCK.replace("editing", "testing"), BLOCK.replace("A-1", "a-1"),
                        BLOCK.replace("Read", " Read"), BLOCK.replace("Read", "Read  ")):
            self.assertEqual(notes("@AGENTS.md\n" + content), [])

    def test_ignores_examples_and_broken_markers(self):
        for text in ("~~~md\n" + BLOCK + "\n~~~", "<!--\n" + BLOCK + "\n-->",
                     "---\n" + BLOCK + "\n---", "\n".join("    " + line for line in BLOCK.splitlines()),
                     "`\n" + BLOCK + "\n`", BLOCK + "\n" + BLOCK, BLOCK + "\n<!-- stray:end -->",
                     "<!-- tag:start -->\n" + BLOCK + "\n<!-- tag:end -->",
                     BLOCK.replace("A-1:end", "A-2:end"), "<!-- name:start -->\n \n<!-- name:end -->"):
            with self.subTest(example=text):
                self.assertEqual(notes("@AGENTS.md\n" + text, text), [])

    def test_namespaced_markers_need_the_same_name_body_and_import(self):
        for name in ("company:guide", "tool:team.a:shared_1", "a:" + "z" * 62):
            block = BLOCK.replace("section.A-1", name)
            with self.subTest(name=name):
                note, = notes("@AGENTS.md\n" + block, block)
                self.assertNotIn(name, str(note))
                self.assertEqual(notes("@AGENTS.md\n" + block, block.replace(name, "other:guide")), [])
                self.assertEqual(notes("@AGENTS.md\n" + block, block.replace("private", "old")), [])
                self.assertEqual(notes(block, block), [])
                self.assertEqual(notes("@AGENTS.md\n~~~md\n" + block + "\n~~~", block), [])

    def test_placeholder_comments_are_empty_but_commands_count(self):
        for body in ("<!-- empty -->", "<!--\nNo local rules yet.\n-->", " <!-- x -->  <!-- y -->"):
            block = "<!-- team:guide start -->\n" + body + "\n<!-- team:guide end -->"
            self.assertEqual(notes("@AGENTS.md\n" + block, block), [])
        for body in ("<!-- comment --> Run tests.", "`run-tests`", "```sh\nrun-tests\n```"):
            block = "<!-- team:guide start -->\n" + body + "\n<!-- team:guide end -->"
            self.assertEqual(len(notes("@AGENTS.md\n" + block, block)), 1)

    def test_named_sections_with_a_space_before_the_boundary(self):
        for sep in (" ", "  ", "\t"):
            text = f"<!-- team:guide{sep}start -->\nRead the private guide.\n<!-- team:guide{sep}end -->"
            with self.subTest(sep=sep):
                note, = notes("@AGENTS.md\n" + text, text)
                self.assertEqual((note["line"], note["end_line"]), (2, 4))
                self.assertNotIn("team:guide", str(note))
                self.assertNotIn("private", str(note))
                self.assertEqual(notes(text, text), [])
                self.assertEqual(notes("@AGENTS.md\n" + text, text.replace("guide.", "notes.")), [])
                self.assertEqual(notes("@AGENTS.md\n~~~\n" + text + "\n~~~", text), [])

    def test_mixed_boundaries_and_ordinary_comments(self):
        block = "<!-- team:guide start -->\nOne line.\n<!-- team:guide end -->"
        colon = block.replace("guide ", "guide:")
        self.assertEqual(notes("@AGENTS.md\n" + block, colon), [])
        for broken in (block.replace("guide end", "guide:end"), block.replace("guide start", "guide:start"),
                       block.replace("team:guide", "example"), block.replace("team:guide", "team::guide"),
                       block.replace("team:guide", "team:"), block.replace("team:guide", "a:" + "x" * 63),
                       block + "\n" + colon):
            with self.subTest(broken=broken):
                self.assertEqual(notes("@AGENTS.md\n" + broken, broken), [])
        # A plain comment before a previously recognized block must not suppress it.
        self.assertEqual(len(notes("@AGENTS.md\n<!-- example start -->\n" + BLOCK)), 1)

    def test_empty_or_oversized_marker_components_are_ignored(self):
        for name in (":", "team:", ":guide", "a::b", "tool:two:", "three words", "a:" + "z" * 63):
            block = BLOCK.replace("section.A-1", name)
            with self.subTest(name=name):
                self.assertEqual(notes("@AGENTS.md\n" + block, block), [])


    def test_nested_guides_and_changed_import_hop(self):
        docs = {"a/.claude/CLAUDE.md": "@../bridge.md\n" + BLOCK,
                "a/bridge.md": "@AGENTS.md", "a/AGENTS.md": BLOCK}
        for changed in docs:
            note, = [n for n in loading_notes(docs, changes={changed}) if n["kind"] == NOTICE]
            self.assertEqual((note["path"], note["target"]), ("a/.claude/CLAUDE.md", "a/AGENTS.md"))
        self.assertEqual(loading_notes(docs, changes={"other/CLAUDE.md"}), [])

    def test_selected_clients_and_sarif_remain_advisory(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "CLAUDE.md").write_text("@AGENTS.md\n" + BLOCK, encoding="utf-8")
            (root / "AGENTS.md").write_text(BLOCK, encoding="utf-8")
            for agents, expected in [("codex", False), ("codex,claude", True), ("claude", True)]:
                out = io.StringIO()
                target = root / (agents + ".sarif")
                with contextlib.redirect_stdout(out):
                    code = clash_options.run([str(root), "--format", "json", "--agents", agents,
                                              "--fail-on", "any", "--sarif", str(target)])
                self.assertEqual(code, 0 if expected else 2)
                report = json.loads(out.getvalue())
                self.assertEqual(report["candidates"], [])
                self.assertEqual(report["status"], "complete" if expected else "no-comparable-pairs")
                self.assertEqual(NOTICE in [x["kind"] for x in report["coverage_notes"]], expected)
                sarif = target.read_text(encoding="utf-8")
                invocation = json.loads(sarif)["runs"][0]["invocations"][0]
                notices = invocation.get("toolExecutionNotifications", [])
                kinds = [n["descriptor"]["id"] for n in notices]
                self.assertEqual(("coverage/" + NOTICE) in kinds, expected)
                self.assertNotIn("private-notes", sarif)
                self.assertNotIn("section.A-1", sarif)


if __name__ == "__main__":
    unittest.main()
