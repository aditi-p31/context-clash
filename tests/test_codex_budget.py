"""Synthetic, offline project instruction chains through the installed CLI entry point."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

import clash_options


class BudgetTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()

    def put(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def call(self, *options, expected=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = clash_options.run([str(self.root), *options])
            except SystemExit as exc:
                code = exc.code
        stream = out.getvalue() + err.getvalue()
        self.assertEqual(code, expected, stream)
        self.assertNotIn(str(self.root), stream)
        self.assertNotIn("secret-instruction", stream)
        return out.getvalue()

    def estimate(self, directory, *options, expected=0):
        return json.loads(self.call("--codex-budget", directory, "--format", "json", *options, expected=expected))

    def test_parent_growth_can_clip_an_unchanged_leaf(self):
        parent = self.put("AGENTS.md", b"a" * 7300)
        self.put("lib/AGENTS.md", b"b" * 24000)
        self.put("lib/src/bench/AGENTS.md", b"x\n" * 516 + b"x")
        self.put("lib/other/AGENTS.md", b"secret-instruction" * 2000)
        self.assertEqual(self.estimate("lib/src/bench")["status"], "fits")
        parent.write_bytes(b"a" * 8000)
        result = self.estimate("lib/src/bench")
        self.assertEqual((result["status"], result["limit_bytes"], result["over_bytes"]), ("overflow", 32768, 265))
        leaf = result["files"][-1]
        self.assertEqual((leaf["counted_bytes"], leaf["first_omitted_line"], leaf["omitted_bytes"]), (768, 385, 265))
        self.estimate("lib/src/bench", "--fail-on", "any", expected=1)
        control = self.estimate("lib/src/bench", "--project-doc-max-bytes=33033", "--fail-on", "any")
        self.assertEqual((control["status"], control["remaining_bytes"]), ("fits", 0))

    def test_local_overrides_and_blank_guides(self):
        self.put("AGENTS.md", b"secret-instruction")
        self.put("AGENTS.override.md", b"")
        self.put("a/AGENTS.override.md", b" \n\t")
        self.put("a/AGENTS.md", b"still shadowed")
        self.put("a/b/AGENTS.override.md", b"abcd")
        self.put("a/b/AGENTS.md", b"longer")
        data = self.estimate("a/b", "--project-doc-max-bytes", "4")
        self.assertEqual([f["status"] for f in data["files"]], ["blank", "blank", "full"])
        self.assertTrue(all(f["path"].endswith("AGENTS.override.md") for f in data["files"]))
        self.assertEqual(data["required_bytes"], 4)

    def test_default_conflict_scan_is_independent(self):
        self.put("AGENTS.md", b"Hello.\n")
        self.put("app/AGENTS.md", b"Run tests.\n")
        self.estimate("app", "--project-doc-max-bytes", "8", "--fail-on", "any", expected=1)
        normal = json.loads(self.call("--format", "json", "--agents", "codex", "--fail-on", "any"))
        self.assertNotIn("over_bytes", normal)
        self.assertEqual((normal["status"], normal["coverage_notes"]), ("complete", []))

    def test_missing_files_and_budget_are_separate_checks(self):
        self.put("AGENTS.md", b"Run `scripts/builds.sh`.\n")
        self.put("scripts/build.sh", b"")
        self.assertEqual(self.estimate(".")["status"], "fits")
        missing = json.loads(self.call("--missing-files", "--format", "json", "--fail-on", "any", expected=1))
        self.assertEqual(missing["missing_files"][0]["likely"], "scripts/build.sh")
        self.assertNotIn("over_bytes", missing)
        for args in (("--codex-budget", ".", "--missing-files"),
                     ("--missing-files", "--codex-budget=."),
                     ("--missing-files", "--project-doc-max-bytes", "40"),
                     ("--missing-files", "--fail-on", "any", "--fail-on", "never")):
            self.assertEqual(self.call(*args, expected=2), "")

    def test_exact_boundary_omits_child_and_includes_no_wrapper_bytes(self):
        self.put("AGENTS.md", b"abc")
        self.put("src/AGENTS.md", b"d")
        self.put("src/ui/AGENTS.md", b"secret-instruction")
        row = self.estimate("src/ui", "--project-doc-max-bytes", "4")["files"][-1]
        self.assertEqual((row["status"], row["counted_bytes"], row["first_omitted_line"]), ("omitted", 0, 1))

    def test_byte_offsets_include_bom_crlf_and_a_split_character(self):
        self.put("AGENTS.md", b"\xef\xbb\xbfA\r\n" + "語".encode())
        result = self.estimate(".", "--project-doc-max-bytes", "7")
        row, = result["files"]
        self.assertEqual((row["bytes"], row["first_omitted_line"], row["split_utf8"]), (9, 2, True))
        self.assertIn("inside a UTF-8 character", self.call("--codex-budget", ".", "--project-doc-max-bytes", "7"))

    def test_blank_prefix_consumes_nothing(self):
        self.put("AGENTS.md", b"    private")
        self.put("app/AGENTS.md", b"abc")
        result = self.estimate("app", "--project-doc-max-bytes", "3")
        self.assertEqual([row["counted_bytes"] for row in result["files"]], [0, 3])
        self.assertEqual(result["status"], "overflow")

    def test_no_guides_and_counts_only(self):
        empty = self.estimate(".", expected=2)
        self.assertEqual((empty["status"], empty["files"]), ("no-guides", []))
        self.put("not-public/AGENTS.md", b"secret-instruction")
        text = self.call("--codex-budget", "not-public", "--counts-only", "--agents", "codex")
        self.assertNotIn("not-public", text)
        self.assertNotIn("AGENTS.md", text)
        self.assertIn("18 bytes needed", text)

    def test_conflicting_or_invalid_arguments_and_unsafe_paths(self):
        self.put("AGENTS.md", b"secret-instruction")
        for path in ("..", "../a", "/root", "C:\\outside", "a\\..\\outside", "not-here", "line\nbreak", ""):
            self.call("--codex-budget", path, expected=2)
        self.call("--project-doc-max-bytes", "20", expected=2)
        for options in (("--project-doc-max-bytes", "0"), ("--codex-budget", "."), ("--broad",),
                        ("--sarif", "x.sarif"), ("--agents", "claude"), ("--fail-on", "strong"),
                        ("--counts-only", "--format", "json"), ("--fail-on", "any", "--fail-on", "never")):
            self.call("--codex-budget", ".", *options, expected=2)
        self.put("inner/.git", b"gitdir: elsewhere")
        self.call("--codex-budget", "inner", expected=2)

    def test_does_not_guess_through_an_unreadable_override(self):
        self.put("AGENTS.md", b"secret-instruction")
        self.put("AGENTS.override.md", b"\xff")
        self.call("--codex-budget", ".", expected=2)
        self.put("AGENTS.override.md", b"x" * (1024 * 1024 + 1))
        self.call("--codex-budget", ".", expected=2)

    def test_links_are_refused(self):
        target = self.put("src/AGENTS.md", b"secret-instruction")
        try:
            (self.root / "src/AGENTS.override.md").symlink_to(target)
            (self.root / "link").symlink_to(target.parent, target_is_directory=True)
        except OSError as exc:
            self.skipTest(str(exc))
        self.call("--codex-budget", "src", expected=2)
        self.call("--codex-budget", "link", expected=2)
