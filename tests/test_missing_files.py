"""Files that a guide names but the project does not have."""

import contextlib
import io
import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

import clash_files
import clash_options

FILES = ("eng/scripts/Update-Solution.ps1", "eng/scripts/Build-Local.ps1", "src/app/main.py", "src/app/views/list.tsx",
         "servers/azure/src/Resources/registry.json", "core/azure/src/Areas/Start.cs", "docs/guide.md",
         "packages/api/src/server.ts", "packages/api/AGENTS.md", "AGENTS.md", "package.json", "test/unit/test_api.py")


def check(text, files=FILES, guide="AGENTS.md", ignored=(), prefix="", **options):
    listing = clash_files.Listing(set(files), clash_files.with_folders(files),
                                  lambda targets: {t for t in targets if t in ignored}, prefix)
    return clash_files.missing_files({guide: text}, listing, **options)


def run(*arguments):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = clash_options.run([str(a) for a in arguments])
        except SystemExit as stop:
            code = stop.code
    return code, out.getvalue(), err.getvalue()


class MissingFileTests(unittest.TestCase):
    def test_wrong_name_with_every_line(self):
        found, = check("Run `eng/scripts/Update-Solutions.ps1 -All`.\n\n```powershell\n"
                       "eng/scripts/Update-Solutions.ps1 -All\n```\n| Solutions | `eng/scripts/Update-Solutions.ps1` |\n")
        self.assertEqual(found["likely"], "eng/scripts/Update-Solution.ps1")
        self.assertEqual(found["lines"], [1, 4, 6])
        self.assertEqual(clash_files.describe(found), (
            "AGENTS.md:1  eng/scripts/Update-Solutions.ps1  (also lines 4, 6)",
            "Did you mean eng/scripts/Update-Solution.ps1?"))

    def test_moved_file_in_a_code_header(self):
        found, = check("```json\n// core/azure/src/Areas/Resources/registry.json\n{}\n```\n")
        self.assertEqual(found["likely"], "servers/azure/src/Resources/registry.json")
        self.assertEqual(check("```ts\n// src/app/other.ts\nexport {}\n```\n"), [])

    def test_missing_without_a_guess(self):
        for text in ("Settings live in `src/app/settings.py`.", "Read src/app/settings.py first.",
                     "- [ ] Docs updated (docs/guide.md, eng/vscode/README.md)", "```sh\ngit add eng/vscode/README.md\n```",
                     "See [setup](docs/setup.md).", "See [setup](docs/setup.md#start \"Title\").", "@docs/setup.md",
                     "Read `/docs/setup.md`.", "Check `docs/setup.md:12`.", "Check `docs\\setup.md`."):
            with self.subTest(text=text):
                found = check(text)
                self.assertEqual([f["likely"] for f in found], [None])

    def test_rules_about_files_that_are_rightly_absent(self):
        for text in ("Never commit `src/app/secrets.yaml`.", "There is no `docs/api.md` yet.", "Do not import `src/app/old.py`.",
                     "Put new helpers in `src/app/strings.py`.", "Keep your plan in `docs/plan.md`.",
                     "Prefer `src/app/main.py` over `src/app/start.py`.", "Never edit `src/app/api_pb2.py`.",
                     "The protobuf code is in `src/app/api.pb.go`.", "The types are in `src/app/schema.gen.ts`.",
                     "Run `npx vitest run src/app/math.test.ts`.", "The server has `/docs/server.js` in the container.",
                     "See [image](/static/logo.png)."):
            with self.subTest(text=text):
                self.assertEqual(check(text), [])
        self.assertEqual(len(check("Never run `eng/scripts/Update-Solutions.ps1` twice.")), 1)

    def test_names_in_the_code_are_no_paths(self):
        for text in ("Use the type `src/app.Settings`.", "Call `src/app/client.formatDate`.", "Branch: `docs/fix.typo`."):
            self.assertEqual(check(text), [], text)

    def test_folder_with_a_space_and_accents(self):
        import unicodedata
        files = FILES + ("my docs/setup.md", unicodedata.normalize("NFD", "docs/r\u00e9sum\u00e9.md"))
        self.assertEqual(check("Read `my docs/setup.md` and `docs/r\u00e9sum\u00e9.md`.", files), [])

    def test_a_sentence_with_not_can_still_name_a_missing_file(self):
        self.assertEqual(len(check("The pair names the feature, not the variant: `src/ui_desktop.go`.")), 1)
        self.assertEqual(check("Use `src/app/main.py`, not `src/app/old.py`."), [])

    def test_ignore_rule_of_a_package(self):
        text = "Read `src/local.json`."
        self.assertEqual(len(check(text, guide="packages/api/AGENTS.md")), 1)
        self.assertEqual(check(text, guide="packages/api/AGENTS.md", ignored=("packages/api/src/local.json",)), [])

    def test_odd_text_is_quick(self):
        start = time.monotonic()
        for line in ("[](" * 1365, "a.a." * 1000, "a/" * 2000, "[a](b " * 600, "`a/b.c" * 600):
            check((line + "\n") * 20)
        self.assertLess(time.monotonic() - start, 10)

    def test_existing_files_from_every_place(self):
        for guide, text in (("AGENTS.md", "`src/app/main.py`, `./docs/guide.md`, `/docs/guide.md`, [x](docs/guide.md)"),
                            ("packages/api/AGENTS.md", "`src/server.ts` and `packages/api/src/server.ts` and `../../docs/guide.md`"),
                            ("AGENTS.md", "The API starts in `src/server.ts` and `api/src/server.ts`."),
                            ("AGENTS.md", "It loads `packages/api/src/server.js`."),
                            ("AGENTS.md", "See SRC/APP/MAIN.PY and `Docs/Guide.md`.")):
            with self.subTest(guide=guide, text=text):
                self.assertEqual(check(text, guide=guide), [])

    def test_words_that_explain_an_absent_file(self):
        for text in ("Create `src/app/new_view.py`.", "It writes src/app/report.json.", "Copy it to `docs/local.md`.",
                     "If `docs/setup.md` exists, read it.", "Do not recreate the removed `src/app/old.py`.",
                     "For example, `src/app/users.py`.", "Name views like `src/app/user_list.py`.",
                     "`src/app/{name}.py`", "`src/app/*.py`", "`src/app/<feature>.py`", "`src/app/...`",
                     "`src/app/my-feature.py`", "`path/to/file.py`", "`src/app/foo.py`", "`src/app/YourView.tsx`",
                     "`docs/plan-YYYY-MM-DD.md`", "`dist/app/index.js`", "`src/app/build/x.js`", "`.env.local`",
                     "https://example.com/docs/setup.md", "`other/place/file.py`", "`numpy/random.rand`", "and/or e.g. this",
                     "> `docs/setup.md`", "~~~python\nopen('docs/setup.md')\n~~~", "```sh\npytest test/unit/test_users.py\n```",
                     "```sh\ncat a.txt > docs/setup.md\n```", "```\nsrc/\n├── app/none.py\n```",
                     "Write links as `[setup](docs/setup.md)`.", "## Examples\n\nOpen `docs/setup.md`.",
                     "Changes in `docs/setup.*` need a review.", "Release notes for `docs/plan-11.0.md`."):
            with self.subTest(text=text):
                self.assertEqual(check(text), [])

    def test_files_of_another_repository(self):
        text = ("Load these files from `github/gh-aw` (they are not available locally).\n"
                "- `.github/aw/syntax.md`\n\n## Later\n\n- Debug: `.github/aw/debug.md`\n")
        self.assertEqual(check(text, files=FILES + (".github/x.yml",)), [])
        self.assertEqual(check("Clone `core/adrs` first.\n\nThen read `core/adrs/INDEX.md`."), [])
        self.assertEqual(check("Read `vendor/lib/notes.md`.", files=FILES + ("vendor/lib",)), [])

    def test_ignored_and_generated_files(self):
        self.assertEqual(check("Read `src/app/local.json`.", ignored={"src/app/local.json"}), [])
        self.assertEqual(len(check("Read `src/app/local.json`.")), 1)

    def test_a_folder_that_is_gone_is_one_entry(self):
        text = "\n".join(f"- `docs/old/page{n}.md`" for n in "abcde")
        found, = check(text)
        self.assertEqual((found["target"], found["count"], found["lines"]), ("docs/old/", 5, [1, 2, 3, 4, 5]))
        self.assertIn("5 files of this folder", clash_files.describe(found)[1])

    def test_guides_about_adding_and_shipped_skills(self):
        self.assertEqual(check("Tests: `src/app/scale.py`", guide=".claude/skills/add-op/SKILL.md"), [])
        self.assertEqual(len(check("Update eng/vscode/README.md.", guide=".claude/skills/add-op/SKILL.md")), 1)
        for path in ("src/start.ts", "scripts/start.sh"):
            self.assertEqual(check(f"Open `{path}`.", guide="packages/api/skills/web/SKILL.md",
                                   files=FILES + ("packages/api/scripts/run.sh",)), [])
        self.assertEqual(len(check("Open `eng/scripts/start.ps1`.", guide="packages/api/skills/web/SKILL.md")), 1)

    def test_only_changed_guides(self):
        self.assertEqual(check("See `docs/setup.md`.", only={"CLAUDE.md"}), [])


class ProjectTests(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.root = Path(os.path.realpath(holder.name))
        for name in ("scripts/build.sh", "docs/guide.md", "apps/web/main.ts", ".claude/skills/ship/SKILL.md"):
            self.write(name, "x\n")

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def git(self, *arguments):
        subprocess.run(["git", "-c", "init.defaultBranch=main", *arguments], cwd=str(self.root), check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def test_one_guide_is_enough(self):
        self.write("AGENTS.md", "Run `scripts/builds.sh`.\n")
        code, out, _ = run(self.root, "--missing-files")
        self.assertEqual(code, 0)
        self.assertIn("AGENTS.md:1  scripts/builds.sh\n    Did you mean scripts/build.sh?", out)
        self.assertEqual(run(self.root, "--missing-files", "--fail-on", "any")[0], 1)
        code, out, _ = run(self.root, "--missing-files", "--format", "json")
        self.assertEqual(json.loads(out)["missing_files"][0]["likely"], "scripts/build.sh")

    def test_linked_guide_is_no_gap_if_its_text_was_read(self):
        self.write("AGENTS.md", "Read `docs/gone.md`.\n")
        self.write("docs/a.md", "x\n")
        try:
            os.symlink("AGENTS.md", str(self.root / "CLAUDE.md"))
        except (OSError, NotImplementedError):
            self.skipTest("This account cannot create symbolic links")
        code, out, err = run(self.root, "--missing-files")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("docs/gone.md", out)
        self.assertNotIn("incomplete", run(self.root)[1])
        os.symlink("../docs/a.md", str(self.root / "docs/CLAUDE.md"))
        code, out, err = run(self.root, "--missing-files")
        self.assertEqual(code, 2)
        self.assertIn("Skipped docs/CLAUDE.md", err)

    def test_skills_of_the_project_are_read(self):
        self.write(".claude/skills/ship/SKILL.md", "Run `scripts/builds.sh`.\n")
        self.assertIn(".claude/skills/ship/SKILL.md:1", run(self.root, "--missing-files")[1])

    def test_quiet_project_and_no_guide(self):
        self.write("AGENTS.md", "Run `scripts/build.sh`.\n")
        code, out, _ = run(self.root, "--missing-files", "--fail-on", "any")
        self.assertEqual(code, 0)
        self.assertIn("No missing file was found", out)
        (self.root / "AGENTS.md").unlink()
        (self.root / ".claude/skills/ship/SKILL.md").unlink()
        self.assertEqual(run(self.root, "--missing-files")[0], 2)

    def test_normal_scan_shows_the_section_and_keeps_its_exit_code(self):
        self.write("AGENTS.md", "Run `scripts/builds.sh`.\n")
        self.write("CLAUDE.md", "Be kind.\n")
        code, out, _ = run(self.root, "--fail-on", "any")
        self.assertEqual(code, 0)
        self.assertIn("Files that a guide names but the project does not have: 1.", out)
        self.assertEqual(len(json.loads(run(self.root, "--format", "json")[1])["missing_files"]), 1)
        page = self.root / "report.html"
        run(self.root, "--html", page)
        self.assertIn("Did you mean scripts/build.sh?", page.read_text(encoding="utf-8"))

    def test_git_ignore_rules_and_a_subfolder(self):
        self.write("apps/web/AGENTS.md", "Run `scripts/build.sh`, read `docs/secret.json` and `docs/none.md`.\n")
        self.write("docs/.gitignore", "secret.json\n")
        self.git("init")
        self.git("add", "-A")
        for folder in (self.root, self.root / "apps/web"):
            found = json.loads(run(folder, "--missing-files", "--format", "json")[1])["missing_files"]
            self.assertEqual([f["target"] for f in found], ["docs/none.md"])

    def test_unsupported_mixes_are_refused(self):
        self.write("AGENTS.md", "x\n")
        for more in (("--sarif", "x.sarif"), ("--counts-only",), ("--semantic", "x"), ("--pair", "a", "b")):
            self.assertEqual(run(self.root, "--missing-files", *more)[0], 2)


if __name__ == "__main__":
    unittest.main()
