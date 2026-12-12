import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch

import clash_inputs as inputs


class Tree(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def put(self, name, content=b"Run tests."):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path


class ProjectInputs(Tree):
    def test_discovers_nested_policies_and_only_recognized_rules(self):
        expected = {
            "AGENTS.md", "service/agents.md", "ui/GEMINI.md", "app/CLAUDE.md",
            "app/.claude/CLAUDE.md", ".gemini/GEMINI.md", ".github/copilot-instructions.md",
            ".github/instructions/deploy.instructions.md", ".cursorrules",
            "app/.cursor/rules/test.mdc", ".claude/rules/code/test.md",
        }
        ignored = {
            "node_modules/app/AGENTS.md", "web/build/GEMINI.md", ".cache/CLAUDE.md",
            ".git/AGENTS.md", ".github/workflows/AGENTS.md", "vendor/AGENTS.md",
            ".claude/agents/scratch.md", ".cursor/debug.mdc", ".github/instructions/notes.md",
            ".claude/rules/.ignored.md", ".cursor/rules/other.md", "docs/rules.mdc",
        }
        for name in expected | ignored:
            self.put(name)
        documents, skipped = inputs.load_project(self.root)
        self.assertEqual(skipped, [])
        self.assertEqual(set(documents), expected)
        for name in expected | ignored | {"../AGENTS.md", "/CLAUDE.md"}:
            self.assertEqual(inputs.is_policy_path(name), name in expected, name)

    def test_rejects_unreadable_files_without_hiding_valid_ones(self):
        for path, content in [
            ("AGENTS.md", b"A" * (inputs.MAX_BYTES + 1)),
            ("tools/GEMINI.md", b"\xff"), (".cursorrules", b"a\0b"),
            ("CLAUDE.md", b"\xef\xbb\xbfTesting\r\n"),
        ]:
            self.put(path, content)
        docs, skipped = inputs.load_project(self.root)
        self.assertEqual(docs, {"CLAUDE.md": "Testing\r\n"})
        self.assertEqual({s["path"] for s in skipped}, {"AGENTS.md", "tools/GEMINI.md", ".cursorrules"})
        self.assertNotIn(str(self.root), str(skipped))

    def test_safety_limits_report_incomplete_scan(self):
        self.put("AGENTS.md")
        self.put("CLAUDE.md")
        for setting in ("MAX_FILES", "MAX_TOTAL_BYTES", "MAX_ENTRIES"):
            with self.subTest(setting=setting), patch.object(inputs, setting, 1):
                documents, skipped = inputs.load_project(self.root)
                self.assertEqual(documents, {})
                self.assertIn("smaller directory", skipped[0]["reason"])

    def test_links_cannot_import_other_files(self):
        source = self.put(".ignored/AGENTS.md")
        try:
            (self.root / "GEMINI.md").symlink_to(source)
            for name in ("linked", ".github"):
                (self.root / name).symlink_to(source.parent, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        docs, skipped = inputs.load_project(self.root)
        self.assertFalse(docs)
        self.assertEqual({s["path"] for s in skipped}, {"GEMINI.md", ".github"})
        with self.assertRaises(ValueError):
            inputs.load_project(self.root / "linked")
        with self.assertRaises(ValueError):
            inputs.load_pair(self.root / "linked" / "AGENTS.md", self.put("notes.md"))

    def test_explicit_paths_do_not_disclose_their_directories(self):
        left = self.put("private-a/policy.txt", b"A")
        right = self.put("private-b/policy.txt", b"B")
        self.assertEqual(inputs.load_pair(left, right), {"left/policy.txt": "A", "right/policy.txt": "B"})
        self.assertEqual(inputs.load_pair(left, self.put("brief", b"Hi")), {"policy.txt": "A", "brief": "Hi"})
        for invalid in (left, self.root, self.root / "missing", self.put("raw", b"\xff")):
            with self.assertRaises(ValueError) as caught:
                inputs.load_pair(left, invalid)
            self.assertNotIn(str(self.root), str(caught.exception))


@unittest.skipUnless(shutil.which("git"), "Git unavailable")
class ChangedInputs(Tree):
    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                        "-c", "commit.gpgsign=false", "-c", "core.hooksPath=" + os.devnull, *args],
                       cwd=self.root, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def setUp(self):
        super().setUp()
        self.git("init", "-q")
        for filename in ("AGENTS.md", "CLAUDE.md", "web/GEMINI.md", ".cursorrules", "other/AGENTS.md"):
            self.put(filename)
        self.put(".gitignore", b"ignored/\n")
        self.git("add", ".")
        self.git("commit", "-qm", "Fixture")

    def test_changed_paths_include_both_sides_of_rename_and_net_edits(self):
        self.assertEqual(inputs.changed_paths(self.root, "HEAD"), set())
        self.put("AGENTS.md", b"New rules")
        self.put("CLAUDE.md", b"Staged")
        self.git("add", "CLAUDE.md")
        self.git("mv", "web/GEMINI.md", "web/AGENTS.md")
        (self.root / ".cursorrules").unlink()
        self.put("web/.cursor/rules/web rules.mdc")
        self.put("ignored/AGENTS.md")
        self.assertEqual(inputs.changed_paths(self.root, "HEAD"), {
            "AGENTS.md", "CLAUDE.md", "web/GEMINI.md", "web/AGENTS.md", ".cursorrules",
            "web/.cursor/rules/web rules.mdc",
        })
        self.assertEqual(inputs.changed_paths(self.root / "web", "HEAD"), {
            "GEMINI.md", "AGENTS.md", ".cursor/rules/web rules.mdc",
        })

    def test_missing_or_unsafe_base_is_distinct_from_no_changes(self):
        for revision in ("", "-h", "does-not-exist", "HEAD\0", "HEAD; echo unexpected"):
            with self.subTest(revision=revision), self.assertRaises(ValueError):
                inputs.changed_paths(self.root, revision)

    def lines(self, root=None):
        root = root or self.root
        documents, skipped = inputs.load_project(root)
        self.assertEqual(skipped, [])
        return inputs.changed_lines(root, "HEAD", documents)

    def test_line_lookup_combines_staged_worktree_and_untracked_guides(self):
        self.assertEqual(self.lines()[1:], ({}, []))
        self.put("AGENTS.md", b"first\nsecond\nthird\nfourth\nfifth\n")
        self.git("commit", "-qam", "Several lines")
        self.put("AGENTS.md", b"first\nnew\nthird\nfourth\nfifth\n")
        self.git("add", "AGENTS.md")
        self.put("AGENTS.md", b"first\nnew\nthird\nfourth\nreplacement\nlast")
        self.put("staged guide/CLAUDE.md", b"first\nsecond\n")
        self.git("add", "staged guide/CLAUDE.md")
        self.put("brand new/AGENTS.md", b"one\n\ntwo\n")
        self.put("ignored/AGENTS.md")
        self.put("docs/README.md")
        with patch.dict(os.environ, {"GIT_DIFF_OPTS": "--unified=50"}):
            revision, selected, skipped = self.lines()
        self.assertEqual(revision, inputs.changed_paths(self.root, "HEAD", with_revision=True)[0])
        self.assertEqual(skipped, [])
        self.assertEqual(selected, {
            "AGENTS.md": {2, 5, 6}, "staged guide/CLAUDE.md": {1, 2},
            "brand new/AGENTS.md": {1, 2, 3},
        })

    def test_nested_line_lookup_uses_literal_relative_paths(self):
        for name in ("a[bc]", "ab"):
            self.put(f"web/{name}/AGENTS.md", b"a\nb\nc\n")
        self.git("add", "web")
        self.git("commit", "-qm", "Nested guides")
        self.put("web/a[bc]/AGENTS.md", b"one\nb\nc\n")
        self.put("web/ab/AGENTS.md", b"a\nb\nthree\n")
        self.put("web/new rules/CLAUDE.md", b"new\n")
        self.put("AGENTS.md", b"out of scope")
        _, selected, skipped = self.lines(self.root / "web")
        self.assertEqual(skipped, [])
        self.assertEqual(selected, {"a[bc]/AGENTS.md": {1}, "ab/AGENTS.md": {3},
                                    "new rules/CLAUDE.md": {1}})

    def test_line_lookup_reports_unavailable_sources_and_no_deleted_lines(self):
        (self.root / "AGENTS.md").unlink()
        self.put("CLAUDE.md", b"Missing from snapshot")
        self.put("web/GEMINI.md", b"")
        _, selected, skipped = inputs.changed_lines(self.root, "HEAD", {"web/GEMINI.md": ""})
        self.assertEqual(selected, {})
        self.assertEqual([item["path"] for item in skipped], ["AGENTS.md", "CLAUDE.md"])

    def test_stale_snapshot_or_limits_do_not_return_partial_file(self):
        self.put("AGENTS.md", b"one\ntwo\nthree\n")
        _, selected, skipped = inputs.changed_lines(self.root, "HEAD", {"AGENTS.md": "one\ntwo\nold\n"})
        self.assertEqual(selected, {})
        self.assertEqual(skipped[0]["path"], "AGENTS.md")
        for setting in ("MAX_CHANGED_LINES", "MAX_GIT_DIFF_BYTES"):
            with self.subTest(setting=setting), patch.object(inputs, setting, 2):
                _, selected, skipped = self.lines()
                self.assertEqual(selected, {})
                self.assertEqual(skipped[0]["path"], "AGENTS.md")

    def test_git_budgets_span_both_lists_and_never_return_partial_results(self):
        self.put("AGENTS.md", b"Updated")
        self.put("web/new rules.md")
        expected = {"AGENTS.md", "web/new rules.md"}
        size = sum(len(os.fsencode(path)) + 1 for path in expected)
        with patch.object(inputs, "MAX_GIT_PATH_BYTES", size), patch.object(inputs, "MAX_ENTRIES", 2):
            revision, paths = inputs.changed_paths(self.root, "HEAD", with_revision=True)
            self.assertEqual(paths, expected)
            self.assertRegex(revision, r"^[a-f0-9]{40,64}$")
        for setting, limit in (("MAX_GIT_PATH_BYTES", size - 1),
                               ("MAX_GIT_PATH_BYTES", 1), ("MAX_ENTRIES", 1)):
            failure = self.assertRaisesRegex(ValueError, "smaller directory")
            with self.subTest(setting=setting, limit=limit), patch.object(inputs, setting, limit), failure:
                inputs.changed_paths(self.root, "HEAD")

    def test_git_timeout_terminates_stalled_reader(self):
        released = Event()
        with patch.object(inputs, "_GIT_TIMEOUT", 0.05), patch.object(subprocess, "Popen") as popen:
            child = popen.return_value
            child.poll.return_value = None
            child.stdout.__enter__.return_value.read.side_effect = lambda size: released.wait(2) and b""
            child.kill.side_effect = released.set
            with self.assertRaisesRegex(ValueError, "cannot inspect changes"):
                inputs.changed_paths(self.root, "HEAD")
            child.kill.assert_called_once_with()
            child.wait.assert_called_once_with()

    def test_does_not_pick_up_another_repository_from_environment(self):
        self.put("new rules/CLAUDE.md")
        with patch.dict(os.environ, {"GIT_DIR": str(self.root / ".unrelated")}):
            self.assertEqual(inputs.changed_paths(self.root, "HEAD"), {"new rules/CLAUDE.md"})


if __name__ == "__main__":
    unittest.main()
