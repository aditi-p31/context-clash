"""Synthetic workspace fixtures. Each command and script body is inert text."""
import json
from pathlib import Path
import tempfile
import unittest

from context_clash_review import scan_documents


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.aliases = {"test:ui": "private-body", "ui-test": "private-body"}
        for folder in ("", "web", "apps/web", "apps/admin"):
            self.manifest(folder, self.aliases)

    def manifest(self, folder, scripts):
        path = self.root / folder / "package.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"scripts": scripts}), encoding="utf-8")
        return path

    def scan(self, left, right=None):
        guides = {"AGENTS.md": left.replace("CMD", "test:ui"),
                  "CLAUDE.md": (right or left).replace("CMD", "ui-test")}
        report = scan_documents(guides, [], root=self.root)
        self.assertNotIn("private-body", json.dumps(report))
        return report

    def check_location(self, left, right=None):
        self.manifest("apps/web", self.aliases)
        ok = self.scan(left, right)
        self.assertFalse(ok["candidates"])
        self.assertEqual(len(ok["matching_scripts"]), 1)
        self.assertTrue(ok["matching_scripts"][0].startswith("apps/web/package.json "))
        self.manifest("apps/web", {"test:ui": "private-body"})
        changed = self.scan(left, right)
        self.assertFalse(changed["matching_scripts"])
        item, = changed["candidates"]
        self.assertEqual((item["rule"], item["confidence"]), ("script-name", "review"))
        self.assertIn("apps/web/package.json", item["check"])
        self.assertIn("no entry for", item["check"])

    def test_simple_shell_directory_survives_comments_quotes_and_chains(self):
        for step in ("cd apps/web # frontend", "$ cd apps/web # UI", "$\tcd apps/web",
                     'cd "apps/web/"', "cd './apps/web'", "cd apps\ncd web",
                     "cd apps/web\ncd .", "cd apps/web && npm ci"):
            with self.subTest(step=step):
                self.check_location("```sh\n" + step + "\nnpm run CMD\n```")

    def test_inline_cd_and_fence_use_same_directory(self):
        self.check_location("Run `cd apps/web && npm run CMD`.",
                            "```sh\ncd apps && cd web && npm run CMD\n```")
        self.check_location("Run `npm run CMD` in `apps/web`.",
                            "```sh\ncd ./apps/web/\nnpm run CMD\n```")

    def test_directory_change_has_no_effect_outside_its_fence(self):
        result = self.scan("```sh\ncd apps/web\n```\n\n```sh\nnpm run CMD\n```")
        alias, = result["matching_scripts"]
        self.assertTrue(alias.startswith("package.json "))

    def test_complex_or_uncertain_directory_never_confirms_a_root_alias(self):
        for step in ('cd "$WORKSPACE"', 'cd "$APP"\ncd web', "cd /apps/web", "cd ../web",
                     "cd apps/web # avoid this location", "cd", "cd -", "cd apps/*",
                     "cd " + "d/" * 35, "cd " + "x" * 1025):
            with self.subTest(step=step):
                report = self.scan("```sh\n" + step + "\nnpm run CMD\n```")
                self.assertFalse(report["matching_scripts"])
                self.assertEqual([c["rule"] for c in report["candidates"]], ["script-name"])

    def test_mismatched_caption_and_cd_cannot_verify_alias(self):
        report = self.scan("In `apps/admin`:\n```sh\ncd apps/web\nnpm run CMD\n```")
        self.assertFalse(report["matching_scripts"])

    def test_named_directory_in_caption_or_parent_heading(self):
        for label in ("In `apps/web`:", "In ./apps/web, run:", "From `./apps/web/`:"):
            with self.subTest(label=label):
                self.check_location(label + "\n\n```sh\n# check this\nnpm run CMD\n```")
        self.check_location("## Packages\n### apps/web\nRun `npm run CMD`.")
        self.check_location("## `./apps/web`\n### Unit tests\nRun `npm run CMD`.")

    def test_relative_scopes_avoid_an_unrelated_strong_finding(self):
        first = "Run `npm test` in `./apps/web`."
        other = "Never run `npm test` in `./apps/admin`."
        self.assertFalse(self.scan(first, other)["candidates"])
        same, = self.scan(first, other.replace("./apps/admin", "apps/web"))["candidates"]
        self.assertEqual((same["rule"], same["confidence"]), ("command-polarity", "strong"))

    def test_command_locations_do_not_depend_on_a_workspace_naming_convention(self):
        for parent in ("tools", "company-sdk/assets.v2", "apps/shared", ".build/suites"):
            for template in ("{verb} `npm ci` in `{path}`.", "{verb} `npm ci` from {path}.",
                             "In `{path}`, {verb} `npm ci`.", "## {path}\n{verb} `npm ci`.",
                             "## In `{path}`\n{verb} `npm ci`.", "{verb} npm ci in {path}."):
                with self.subTest(parent=parent, template=template):
                    here = template.format(verb="Run", path=parent + "/red")
                    other = template.format(verb="Never run", path=parent + "/blue")
                    self.assertFalse(self.scan(here, other)["candidates"])
                    same, = self.scan(here, other.replace("/blue", "/red"))["candidates"]
                    self.assertEqual((same["rule"], same["confidence"]), ("command-polarity", "strong"))

    def test_arbitrary_workspace_names_survive_mixed_formats_and_deduplication(self):
        ban = "Never run `npm ci` in `./tools/blue/`."
        self.assertFalse(self.scan("Run `cd tools/red && npm ci`.", ban)["candidates"])
        here = "Run `npm ci` in `tools/red`.\nRun `npm ci` in `tools/blue`."
        match, = self.scan(here, ban)["candidates"]
        self.assertEqual(match["evidence"][0]["line"], 2)
        self.assertEqual(match["confidence"], "strong")
        self.manifest("tools/blue", {"test:ui": "private-body"})
        script, = self.scan("In `tools/blue`:\n```sh\nnpm run CMD\n```")["candidates"]
        self.assertIn("tools/blue/package.json", script["check"])

    def test_incomplete_locations_must_not_silence_a_possible_conflict(self):
        ban = "Never run `npm ci` in `tools/blue`."
        for location in ("`tools/red/../blue`", "`tools/*`", "`tools/red` and `tools/blue`"):
            with self.subTest(location=location):
                item, = self.scan("Run `npm ci` in " + location + ".", ban)["candidates"]
                self.assertEqual((item["rule"], item["confidence"]), ("command-polarity", "review"))
        item, = self.scan("Run `npm ci` in `apps/red/../blue`.", ban.replace("tools/", "apps/"))["candidates"]
        self.assertEqual(item["confidence"], "review")

    def test_literal_short_locations_and_mixed_directives(self):
        require = "Run npm ci in ./red."
        self.assertFalse(self.scan(require, "Never run `npm ci` in `blue/`.")["candidates"])
        same, = self.scan(require, "Never run `npm ci` in `red/`.")["candidates"]
        self.assertEqual(same["confidence"], "strong")
        nested, = self.scan(require, "Never run `npm ci` in `red/sub`.")["candidates"]
        self.assertEqual(nested["confidence"], "review")

    def test_second_workspace_with_repeated_command_keeps_its_own_evidence(self):
        guides = "Run `npm run CMD` in `./apps/admin`.\n\nRun `npm run CMD` in `./apps/web`."
        self.manifest("apps/web", {"test:ui": "private-body"})
        result = self.scan(guides)
        item, = result["candidates"]
        self.assertIn("apps/web/package.json", item["check"])
        self.assertEqual([e["line"] for e in item["evidence"]], [3, 3])

    def test_admin_alternative_cannot_hide_a_web_alias_in_mixed_formats(self):
        named = ("Run `npm run test:ui` in `./apps/admin`.\n\n"
                 "Run `npm run ui-test` in `apps/web`.")
        for command in ("Run `cd apps/{} && npm run test:ui`.",
                        "```sh\ncd apps\ncd '{}'\nnpm run test:ui\n```"):
            shell = command.format("admin") + "\n\n" + command.format("web")
            for left, right in ((shell, named), (named, shell)):
                with self.subTest(left=left, right=right):
                    self.check_location(left, right)

    def test_literal_cd_and_named_sibling_do_not_share_a_prohibition(self):
        web = "Run `cd apps/web && npm test`."
        ban = "Never run `npm test` in `apps/admin`."
        self.assertFalse(self.scan(web, ban)["candidates"])
        for lead in (web.replace("web", "admin"), "Run `npm test`.",
                     '```sh\ncd "$APP"\nnpm test\n```'):
            with self.subTest(lead=lead):
                item, = self.scan(lead, ban)["candidates"]
                self.assertEqual(item["rule"], "command-polarity")
        # Relative paths from different guide roots need manual review.
        report = scan_documents({"sub/AGENTS.md": web, "CLAUDE.md": ban}, [])
        self.assertEqual([c["rule"] for c in report["candidates"]], ["command-polarity"])

    def test_malformed_evidence_cannot_establish_aliases(self):
        path = self.root / "package.json"
        scripts = json.dumps(self.aliases)
        for text in ('{"scripts":{}, "scripts":' + scripts + '}',
                     '{"scripts":{"ui-test":"other","ui-test":"x","test:ui":"x"}}',
                     '{"scripts":' + scripts + ', "private":NaN}',
                     '{"scripts":' + scripts + ', "private":Infinity}',
                     json.dumps({"scripts": dict(self.aliases, **{"preui-test": None})}),
                     json.dumps({"scripts": dict(self.aliases, other=0)})):
            with self.subTest(text=text):
                path.write_text(text, encoding="utf-8")
                result = self.scan("Run `npm run CMD`.")
                self.assertFalse(result["matching_scripts"])
                item, = result["candidates"]
                self.assertEqual(item["rule"], "script-name")
                self.assertIn("Could not verify", item["check"])
