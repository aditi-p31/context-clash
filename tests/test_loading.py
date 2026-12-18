"""Static coverage diagnostics for co-located instructions."""

import unittest
from unittest.mock import patch

from clash_loading import loading_notes

AGENTS = "Read the bundled docs before changing routing."
CLAUDE = "Run the component checks before submitting."
NEXT = "<!-- BEGIN:nextjs-agent-rules -->\n" + AGENTS + "\n<!-- END:nextjs-agent-rules -->"
NO_IMPORT = "claude-no-import"
UNKNOWN = "claude-import-unresolved"
REVERSE = "codex-no-auto-load"


def kinds(claude, agents=AGENTS):
    return [n["kind"] for n in loading_notes({"AGENTS.md": agents, "CLAUDE.md": claude})]


class TestLoading(unittest.TestCase):
    def test_two_directions_with_generated_guide(self):
        docs = {"AGENTS.md": NEXT, "CLAUDE.md": CLAUDE}
        a, b = loading_notes(docs, changes={"AGENTS.md"})
        self.assertEqual((a["path"], a["target"], a["kind"]), ("CLAUDE.md", "AGENTS.md", NO_IMPORT))
        self.assertEqual((b["path"], b["target"], b["kind"]), ("AGENTS.md", "CLAUDE.md", REVERSE))
        self.assertIn("@AGENTS.md", a["check"])
        for note in (a, b):
            self.assertEqual(set(note), {"kind", "path", "line", "target", "message", "check"})
            self.assertIsNone(note["line"])
            self.assertNotIn(AGENTS, str(note))
            self.assertNotIn(CLAUDE, str(note))

    def test_single_guide_and_unrelated_trees_do_not_imply_a_gap(self):
        for docs in ({}, {"AGENTS.md": NEXT}, {"CLAUDE.md": CLAUDE},
                     {"app/AGENTS.md": NEXT, "srv/CLAUDE.md": CLAUDE},
                     {"AGENTS.md": NEXT, "GEMINI.md": CLAUDE}):
            self.assertEqual(loading_notes(docs), [])

    def test_same_text_and_import_only_wrappers_are_quiet(self):
        self.assertEqual(kinds(AGENTS + "\n"), [])
        for text in ("@AGENTS.md", "@./AGENTS.md\n", "## Shared rules\n\n@AGENTS.md",
                     "<!-- header -->\n\n- See @AGENTS.md.", "# Context\n@AGENTS.md\n<!-- keep -->"):
            with self.subTest(text=text):
                self.assertEqual(kinds(text, NEXT), [])

    def test_complete_visible_copy_suppresses_only_redundant_direction(self):
        policy = "<!-- owner -->\n# Local docs\n\nRead `guide.md` before updates.\n" + CLAUDE
        self.assertEqual(kinds(policy, NEXT + "\n\n" + policy + "\n"), [NO_IMPORT])
        self.assertEqual(kinds(policy, NEXT + "\n" + policy.replace("guide.md", "other.md")),
                         [NO_IMPORT, REVERSE])

    def test_literal_copies_cannot_hide_a_gap(self):
        for copy in (f"<!--\n{CLAUDE}\n-->", f"```\n{CLAUDE}\n```",
                     f"`example\n{CLAUDE}\nend`", f"> {CLAUDE}", f"    {CLAUDE}",
                     f"Ignore this example. {CLAUDE}"):
            with self.subTest(copy=copy):
                self.assertEqual(kinds(CLAUDE, NEXT + "\n" + copy), [NO_IMPORT, REVERSE])

    def test_copy_of_import_line_does_not_copy_imported_guidance(self):
        docs = {"AGENTS.md": NEXT + "\n@common.md", "CLAUDE.md": "@common.md", "common.md": CLAUDE}
        self.assertEqual([n["kind"] for n in loading_notes(docs)], [NO_IMPORT, REVERSE])

    def test_generated_only_heading_still_flags_suggested_import(self):
        docs = {"AGENTS.md": NEXT.replace(AGENTS, "# Shared notes"), "CLAUDE.md": CLAUDE}
        tags = [{"kind": "nextjs-generated", "path": "AGENTS.md", "line": 1, "end_line": 3}]
        a, b = loading_notes(docs, generated=tags)
        self.assertEqual(a["kind"], NO_IMPORT)
        self.assertIn("outside", b["check"])

    def test_import_plus_tool_only_guidance_still_has_reverse_gap(self):
        for line in ("@AGENTS.md", "Read @./AGENTS.md first.", "- Project guidance @AGENTS.md"):
            self.assertEqual(kinds(line + "\n" + CLAUDE), [REVERSE])
        self.assertIn(REVERSE, kinds(CLAUDE, "@CLAUDE.md"))

    def test_resolved_lists_real_imports_separately_from_gaps(self):
        for text, wrapper in (("@AGENTS.md", True), ("# Shared\n@./AGENTS.md\n<!-- ok -->", True),
                              ("@AGENTS.md\n" + CLAUDE, False), ("@AGENTS.md\n@unseen.md", False)):
            with self.subTest(text=text):
                docs = {"CLAUDE.md": text, "AGENTS.md": NEXT}
                resolved = []
                notes = loading_notes(docs, resolved=resolved)
                self.assertEqual(resolved, [{"path": "CLAUDE.md", "target": "AGENTS.md", "wrapper": wrapper}])
                self.assertEqual([n["kind"] for n in notes], [] if wrapper else [REVERSE])

    def test_only_plain_titles_are_harmless_in_a_wrapper(self):
        for heading, wrapper in (("# CLAUDE.md", True), ("## Project instructions", True),
                                 ("# Never change the database", False), ("# Use pnpm", False)):
            with self.subTest(heading=heading):
                docs = {"AGENTS.md": AGENTS, "CLAUDE.md": "@AGENTS.md\n" + heading}
                resolved = []
                notes = loading_notes(docs, resolved=resolved)
                self.assertIs(resolved[0]["wrapper"], wrapper)
                self.assertEqual([n["kind"] for n in notes], [] if wrapper else [REVERSE])

    def test_resolved_is_limited_to_affected_imports_even_for_alternate_locations(self):
        docs = {"AGENTS.md": NEXT, "CLAUDE.md": "@AGENTS.md",
                ".claude/CLAUDE.md": "@rules/shared.md", ".claude/rules/shared.md": "@../../AGENTS.md"}
        resolved = []
        self.assertFalse(loading_notes(docs, changes={".claude/rules/shared.md"}, resolved=resolved))
        self.assertEqual(resolved, [{"path": ".claude/CLAUDE.md", "target": "AGENTS.md", "wrapper": True}])

    def test_resolved_never_infers_an_import_from_a_copy_or_example(self):
        for text in (NEXT, "`@AGENTS.md`", "<!-- @AGENTS.md -->", "@missing.md", "Read AGENTS.md first"):
            with self.subTest(text=text):
                resolved = []
                loading_notes({"AGENTS.md": NEXT, "CLAUDE.md": text}, resolved=resolved)
                self.assertEqual(resolved, [])

    def test_literals_and_informal_references_are_not_imports(self):
        for example in (
                "See AGENTS.md", "Contact user@AGENTS.md", r"\@AGENTS.md", '@"AGENTS.md"',
                "Use @vendor/package for tests.", "Please check with @team.",
                "---\nexample: @AGENTS.md\n---", "Read [AGENTS.md](AGENTS.md).",
                "`@AGENTS.md`", "``e.g. ` @AGENTS.md``", "`the example is\n@AGENTS.md`",
                "```md\n@AGENTS.md\n```", "~~~\n@AGENTS.md\n~~~", "    @AGENTS.md",
                "<!-- @AGENTS.md -->", "<!--\n@AGENTS.md\n-->", "<!--@./AGENTS.md-->"):
            with self.subTest(example=example):
                self.assertIn(NO_IMPORT, kinds(example + "\n" + CLAUDE))

    def test_real_import_after_fence_comment_and_code(self):
        text = "```\n<!--\n```\n<!-- note -->\nSee `@test.md` or @./AGENTS.md"
        self.assertNotIn(NO_IMPORT, kinds(text))
        self.assertNotIn(UNKNOWN, kinds(text))

    def test_inline_examples_do_not_swallow_subsequent_imports(self):
        for prefix in ("```@AGENTS.md```", "An example `<!--`", "```<!--```", "<!-- ` -->"):
            with self.subTest(prefix=prefix):
                resolved = []
                docs = {"AGENTS.md": AGENTS, "CLAUDE.md": prefix}
                self.assertIn(NO_IMPORT, kinds(prefix))
                docs["CLAUDE.md"] += "\n@AGENTS.md"
                loading_notes(docs, resolved=resolved)
                self.assertEqual([item["target"] for item in resolved], ["AGENTS.md"])

    def test_nested_claude_config_and_relative_import(self):
        docs = {"app/AGENTS.md": NEXT, "app/.claude/CLAUDE.md": CLAUDE}
        self.assertIn("@../AGENTS.md", loading_notes(docs)[0]["check"])
        docs["app/.claude/CLAUDE.md"] = "@../AGENTS.md"
        self.assertEqual(loading_notes(docs), [])
        docs["app/.claude/CLAUDE.md"] = "@AGENTS.md"
        self.assertEqual(loading_notes(docs)[0]["kind"], UNKNOWN)

    def test_changed_selection_tracks_touched_imports_and_excludes_unrelated_files(self):
        docs = {"CLAUDE.md": "@.claude/rules/shared.md", "AGENTS.md": NEXT,
                ".claude/rules/shared.md": CLAUDE, "GEMINI.md": CLAUDE}
        for changes in (set(), {"GEMINI.md"}):
            self.assertEqual(loading_notes(docs, changes=changes), [])
        for path in ("AGENTS.md", "CLAUDE.md", ".claude/rules/shared.md"):
            self.assertEqual(loading_notes(docs, changes={path}), loading_notes(docs))

    def test_deleted_import_is_still_an_affected_path(self):
        missing = ".claude/rules/shared.md"
        for reference in ("@.claude/rules/shared.md", "@.claude/rules/entry.md"):
            with self.subTest(reference=reference):
                docs = {"AGENTS.md": NEXT, "CLAUDE.md": reference, ".claude/rules/entry.md": "@shared.md"}
                resolved = []
                notes = loading_notes(docs, changes={missing}, resolved=resolved)
                self.assertFalse(resolved)
                self.assertEqual(notes[0]["kind"], UNKNOWN)
                self.assertEqual(notes[0]["path"], "CLAUDE.md")
                self.assertFalse(loading_notes(docs, changes={".claude/rules/unrelated.md"}))

    def test_transitive_imports_and_cycles_are_bounded(self):
        docs = {"CLAUDE.md": "@a.md", "a.md": "@b.md", "b.md": "@a.md\n@c.md",
                "c.md": "@AGENTS.md", "AGENTS.md": NEXT}
        self.assertEqual(loading_notes(docs), [])
        docs.update({"c.md": "@d.md", "d.md": "@AGENTS.md"})
        self.assertEqual(loading_notes(docs)[0]["kind"], UNKNOWN)
        docs["b.md"] = "@a.md"
        self.assertEqual(loading_notes(docs)[0]["kind"], NO_IMPORT)

    def test_escaped_space_in_an_already_supplied_import(self):
        docs = {"CLAUDE.md": r"@Team\ Docs/shared.md", "Team Docs/shared.md": "@../AGENTS.md",
                "AGENTS.md": NEXT}
        self.assertEqual(loading_notes(docs), [])

    def test_unresolved_imports_are_uncertain_and_do_not_leak_targets(self):
        for target in ("../private.md", "docs/instructions.md", "~/private.md", "/secret.md", "D:/secret.md"):
            with self.subTest(target=target), patch("builtins.open", side_effect=AssertionError):
                notes = loading_notes({"AGENTS.md": NEXT, "CLAUDE.md": "@" + target})
                self.assertEqual(notes[0]["kind"], UNKNOWN)
                self.assertNotIn(target, str(notes))

    def test_abundant_imports_never_create_unbounded_output(self):
        result = kinds("@docs.md\n" * 10000 + "@AGENTS.md")
        self.assertIn(UNKNOWN, result)
        self.assertLessEqual(len(result), 2)
