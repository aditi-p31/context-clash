"""Behavioral fixtures. These are invented examples, separate from the published study."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from context_clash_review import review_pair, scan_documents


def pair(left, right):
    return review_pair("AGENTS.md", left, "CLAUDE.md", right)


class RuleTests(unittest.TestCase):
    def assert_rule(self, left, right, expected, tier="review"):
        for a, b in ((left, right), (right, left)):
            with self.subTest(a=a, b=b):
                match, = pair(a, b)
                self.assertEqual((match["rule"], match["confidence"]), (expected, tier))
                self.assertTrue(match["check"])
                for source, document in zip(match["evidence"], (a, b)):
                    self.assertEqual(source["text"], document.splitlines()[source["line"] - 1])

    def test_shell_examples_and_tables(self):
        forbid = "Do not run `npm ci`."
        self.assert_rule("Test workspace\n```sh\n$ npm ci # install\n```", forbid, "command-polarity")
        self.assert_rule("| Job | Command |\n| --- | --- |\n| CI | `npm ci` |", forbid, "command-polarity")
        self.assert_rule("- [ ] **Run** `npm ci`. <!-- note -->", forbid, "command-polarity", "strong")
        self.assert_rule("Run npm ci.", forbid, "command-polarity", "strong")

    def test_code_fences_are_not_always_advice(self):
        forbid = "Never run `npm ci`."
        for guide in ("Do not run the following:\n```bash\nnpm ci\n```",
                      "```sh\n# don't do this\nnpm ci\n```",
                      "```shell\nnpm ci # obsolete\n```",
                      "```json\nnpm ci\n```", "## Legacy examples\n```\nnpm ci\n```",
                      "<!--\nRun `npm ci`.\n-->", "> Run `npm ci`."):
            with self.subTest(guide=guide):
                self.assertFalse(pair(guide, forbid))

    def test_guards_and_alternatives(self):
        for guide in ("Run `npm ci` or `npm install`.", "Run `npm ci` only when approved.",
                      "Run `npm ci`, if needed.", "If requested, run `npm ci`.",
                      "The command `npm ci` fails.", "Previously, run `npm ci`.",
                      "Run `npm ci` unless the lockfile is stale."):
            with self.subTest(guide=guide):
                self.assertFalse(pair(guide, "Never run `npm ci`."))
        self.assertFalse(pair("Never run `npm ci && npm publish`.", "Run `npm ci`."))
        self.assertFalse(pair("Run `npm ci`.", "Runner `npm ci` is obsolete."))

    def test_separate_scopes(self):
        for x, y in (("Linux", "Windows"), ("Local", "CI"), ("Frontend", "Backend"),
                     ("Unit tests", "Integration tests"), ("apps/web", "apps/api")):
            with self.subTest(scope=x):
                self.assertFalse(pair(f"## {x}\nRun `npm test`.", f"## {y}\nNever run `npm test`."))
        self.assertFalse(pair("```sh\ncd docs\nmake test\n```", "```sh\ncd src\njust test\n```"))
        self.assertFalse(pair("For Windows:\n```sh\nnpm test\n```", "# Linux\nNever run `npm test`."))

    def test_file_selectors(self):
        a = '---\napplyTo: "app/**/*.ts"\n---\nRun `npm test`.'
        b = "---\npaths:\n  - app/**/*.py\n---\nNever run `npm test`."
        self.assertFalse(pair(a, b))
        self.assertFalse(pair(a, b.replace("app/**/*.py", "other/**/*.ts")))
        self.assert_rule(a, b.replace("py", "ts"), "command-polarity")
        self.assert_rule(a, b.replace("app/**/*.py", "!src/**"), "command-polarity")

    def test_version_roles_precision_and_compatible_ranges(self):
        self.assert_rule("Use Python 3.10.0.", "Use Python 3.10.7.", "runtime-version")
        self.assert_rule("Require Node.js 18.", "Use Node 20.", "runtime-version")
        self.assertFalse(pair("Requires Node.js >= 18.0.0", "Node.js ≥ 18"))
        self.assertFalse(pair("Use Python 3.10.", "Use Python 3.10.7."))
        self.assertFalse(pair("Requires Node.js >=18", "Use Node 20."))
        self.assertFalse(pair("Use Java 17 as the bytecode target.", "Use JDK 21 for builds."))
        self.assertFalse(pair("Use PHP 8.1+ backed enums.", "PHP >= 8.4"))

    def test_runtime_upper_bound_against_pin_and_minimum(self):
        for requirement in ("Use Python 3.12.", "Use Python 3.12.1.",
                            "Require Python >= 3.12.", "Use Python 4."):
            self.assert_rule("Use Python < 3.12.", requirement, "runtime-version")
        self.assert_rule("Requires Node.js <20", "Use Node >=20.", "runtime-version")
        self.assert_rule("Python <3.10 required.", "Use Python 3.10.", "runtime-version")
        self.assert_rule("Use `JDK <21`.", "Use Java 21.", "runtime-version")
        self.assert_rule("Use Python <3.10.1.", "Use Python 3.10.2.", "runtime-version")

    def test_runtime_upper_bounds_can_overlap(self):
        for left, right in (
                ("Use Python <3.12.", "Use Python 3.11."),
                ("Use Python <3.12.", "Use Python >=3.10."),
                ("Use Python <3.12.", "Use Python <3.13."),
                ("Use Python <3.12.1.", "Use Python 3.12."),
                ("Use Python <3.12.1.", "Use Python 3.12.0."),
                ("Use Python <3.12.", "Use Python 3."),
                ("Use Python <3.12.", "Use Node 20.")):
            for a, b in ((left, right), (right, left)):
                self.assertFalse(pair(a, b))

    def test_upper_bound_only_for_simple_directives(self):
        for line in ("Do not use Python <3.10.", "If you use Python <3.10, install the backport.",
                     "Use Python <3.10 only for the docs.", "Use Python <3.10 or a newer release.",
                     "Previously required Python <3.10.", "Use Python <3.10.x.",
                     "Use Python <3.10, >=3.8.", "Use Python <=3.10.", "Use Python <3.10+."):
            self.assertFalse(pair(line, "Use Python 3.12."), line)

    def test_script_and_task_comparisons(self):
        self.assert_rule("Run `make db migrate`.", "Run `just db migrate`.", "task-runner")
        self.assert_rule("Run `npm run build-ui`.", "Run `npm run ui:build`.", "script-name")
        self.assert_rule("```sh\npnpm cypress:admin:headless\n```",
                         "Run `pnpm e2e:admin:headless`.", "script-name")
        self.assertFalse(pair("Run `npm run test`.", "Run `pnpm test`."))
        self.assertFalse(pair("Run `make db migrate`.", "Run `just migrate db`."))
        self.assertFalse(pair("Run `npm run client-build`.", "Run `npm run server-build`."))

    def test_manager_ban_and_families(self):
        self.assert_rule("This is a bun-only workspace.", "Install with `npm ci --offline`.",
                         "exclusive-package-manager")
        self.assert_rule("Never use npm.", "Run `npm ci`.", "package-ban")
        self.assert_rule("Use only poetry.", "Use only uv.", "exclusive-package-manager", "strong")
        self.assertFalse(pair("Use only poetry.", "Use only yarn."))
        self.assertFalse(pair("Never use npm when updating docs.", "Run `npm ci`."))

    def test_task_specific_frameworks(self):
        self.assert_rule("Use xUnit for tests.", "Tests use NUnit.", "toolchain")
        self.assert_rule("The docs site uses MkDocs.", "The docs site uses Sphinx.", "toolchain")
        self.assertFalse(pair("Use Jest for unit tests.", "Use Vitest for integration tests."))
        self.assertFalse(pair("Use Jest or Vitest for tests.", "Use Jest for tests."))
        self.assertFalse(pair("Use Vitest for tests.", "We are migrating Jest tests."))

    def test_deprecations_are_not_recommendations(self):
        replacement = "Use `pnpm check` instead of `pnpm lint`."
        self.assert_rule("Run `pnpm lint`.", replacement, "command-replaced")
        self.assertFalse(pair("Never run `pnpm lint`.", replacement))
        self.assertFalse(pair("Run `pnpm check`.", replacement))

    def test_git_argument_scope(self):
        ban = "Never run `git push`."
        self.assert_rule(ban, "Push with `git push origin HEAD`.", "git-action")
        self.assertFalse(pair(ban, "Run `git push --dry-run`."))
        self.assertFalse(pair("Never run `git push --force`.", "Run `git push origin HEAD`."))

    def test_artifact_update_responsibilities(self):
        ban = "Never update snapshots."
        self.assert_rule(ban, "Regenerate the affected snapshots after review.", "artifact-update")
        self.assertFalse(pair(ban, "Ask a reviewer to refresh snapshots."))
        self.assertFalse(pair("Never update snapshots without approval.", "Update snapshots."))

    def test_explicit_runtime_constraints(self):
        self.assert_rule("The worker runs on Python 3.9 only.",
                         "Set up a worker virtualenv with Python 3.10. Python 3.9 is no longer supported.",
                         "runtime-version")
        self.assertFalse(pair("The API service runs on Node 18.", "Use Node 20 for the web app."))

    def test_manual_and_automated_edits(self):
        ban = "Do not edit `client/generated/` by hand."
        self.assert_rule(ban, "Manually edit `client/generated/api.ts` after codegen.", "protected-edit")
        self.assertFalse(pair(ban, "Generate `client/generated/api.ts` instead."))
        self.assertFalse(pair("# CI\n" + ban, "# Local\nEdit `client/generated/api.ts`."))

    def test_branch_policies(self):
        self.assert_rule("Stay on the current branch.", "Start a new feature branch from main.", "branch-policy")
        self.assert_rule("Base every new feature branch on develop.",
                         "Create all new feature branches from main.", "branch-base")
        self.assert_rule("Never commit directly to main.", "Commit directly to main.", "command-polarity", "strong")
        self.assert_rule("Always squash pull requests.", "Never squash pull requests.", "merge-policy")
        self.assertFalse(pair("Never push directly to main.", "Push to main only if approved."))
        self.assertFalse(pair("Stay on the current branch.", "Start a new branch if requested."))

    def test_placement_naming_and_validation(self):
        self.assert_rule("Put validators in `src/schema.py`.", "Put validators in `src/rules.py`.", "destination")
        self.assertFalse(pair("Put validators in `src/`.", "Put validators in `src/checks/`."))
        self.assert_rule("All components must use prefix `app-`.",
                         "| Library | Prefix |\n| --- | --- |\n| Docs | `doc-` |", "naming-prefix")
        self.assert_rule("Never use mocks in tests.", "Tests must use mocks.", "validation-policy")

    def test_limits_and_incomplete_status(self):
        with patch("context_clash_review.MAX_ALERTS", 1):
            report = scan_documents({"AGENTS.md": "Run `pytest`.", "GEMINI.md": "Never run `pytest`.",
                                     "CLAUDE.md": "Do not run `pytest`."}, [])
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual(report["pairs_reviewed"], 1)
        report = scan_documents({"AGENTS.md": "x" * 4097, "CLAUDE.md": "y"}, [])
        self.assertEqual(report["status"], "incomplete")


class ScriptEvidenceTests(unittest.TestCase):
    def scan(self, scripts, right="CLAUDE.md"):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "package.json").write_text(json.dumps({"scripts": scripts}), encoding="utf-8")
            report = scan_documents({"AGENTS.md": "Run `npm run test:ui`.",
                                     right: "Run `npm run ui-test`."}, [], root=root)
            self.assertNotIn("private-body", json.dumps(report))
            return report

    def test_same_script(self):
        info = self.scan({"test:ui": "private-body", "ui-test": "private-body"})
        self.assertFalse(info["candidates"])
        self.assertEqual(len(info["matching_scripts"]), 1)

    def test_missing_declared_entry(self):
        item, = self.scan({"test:ui": "private-body"})["candidates"]
        self.assertIn("no entry for ‘ui-test’", item["check"])

    def test_hooks_environment_or_separate_packages(self):
        same = {"test:ui": "private-body", "ui-test": "private-body"}
        for info in (self.scan(dict(same, **{"preui-test": "setup"})),
                     self.scan({k: "$npm_lifecycle_event" for k in same}),
                     self.scan(same, "child/CLAUDE.md")):
            self.assertTrue(info["candidates"])
            self.assertFalse(info["matching_scripts"])

    def test_named_package_controls_aliases_even_with_matching_root_scripts(self):
        aliases = '{"scripts":{"test:ui":"private-body","ui-test":"private-body"}}'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "package.json").write_text(aliases, encoding="utf-8")
            web = root / "apps" / "Web"
            web.mkdir(parents=True)
            manifest = web / "package.json"
            for template in ("Run `npm run {}` in `apps/Web`.", "Run `npm run {}` in apps/Web.",
                             "Run `npm run {}` in `./apps/Web`.", "## apps/Web\nRun `npm run {}`."):
                with self.subTest(template=template):
                    guides = {"AGENTS.md": template.format("test:ui"), "CLAUDE.md": template.format("ui-test")}
                    manifest.write_text(aliases, encoding="utf-8")
                    matching = scan_documents(guides, [], root=root)
                    self.assertFalse(matching["candidates"])
                    self.assertIn("apps/Web/package.json", matching["matching_scripts"][0])
                    manifest.write_text('{"scripts":{"test:ui":"private-body"}}', encoding="utf-8")
                    result = scan_documents(guides, [], root=root)
                    item, = result["candidates"]
                    self.assertIn("apps/Web/package.json", item["check"])
                    self.assertIn("no entry for ‘ui-test’", item["check"])
                    self.assertNotIn("private-body", json.dumps(result))

    def test_ambiguous_script_scope_does_not_borrow_root_or_parent_alias(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            web = root / "apps" / "web"
            web.mkdir(parents=True)
            for path in (root, web):
                (path / "package.json").write_text('{"scripts":{"test:ui":"same","ui-test":"same"}}',
                                                   encoding="utf-8")
            for other in ("Run `npm run ui-test`.", "Run `npm run ui-test` in `apps/Web`.",
                          "## apps/web\nRun `npm run ui-test` in `apps/web/client`."):
                with self.subTest(other=other):
                    guides = {"AGENTS.md": "Run `npm run test:ui` in `apps/web`.", "CLAUDE.md": other}
                    result = scan_documents(guides, [], root=root)
                    self.assertFalse(result["matching_scripts"])
                    self.assertEqual(result["candidates"][0]["rule"], "script-name")


class ProseTests(unittest.TestCase):
    def test_indirect_policy_requires_opt_in(self):
        left = "Use snake_case for new configuration keys."
        right = "New configuration keys must use camelCase."
        self.assertFalse(pair(left, right))
        for a, b in ((left, right), (right, left)):
            item, = review_pair("AGENTS.md", a, "CLAUDE.md", b, broad=True)
            self.assertEqual(item["confidence"], "related")
            self.assertEqual(item["rule"], "related-prose")
            self.assertEqual(item["evidence"][0]["text"], a)

    def test_avoid_different_subjects_and_disjoint_scopes(self):
        for a, b in [
                ("Use snake_case for database tables.", "Use camelCase for JSON keys."),
                ("Never edit the schema without permission.", "Edit the schema."),
                ("## Windows\nNever edit the schema.", "## Linux\nEdit the schema."),
                ("Never run `npm publish`.", "Run `npm publish --dry-run`."),
        ]:
            self.assertFalse(review_pair("AGENTS.md", a, "CLAUDE.md", b, broad=True))

    def test_thin_evidence_and_duplicate_control(self):
        a = "Never edit the handbook by hand."
        b = "Edit the handbook after each release."
        result = review_pair("AGENTS.md", a, "CLAUDE.md", b, broad=True)
        self.assertEqual([m["confidence"] for m in result], ["related"])
        result = review_pair("AGENTS.md", a + "\nNever run `pytest`.",
                             "CLAUDE.md", b + "\nRun `pytest`.", broad=True)
        self.assertEqual([m["confidence"] for m in result], ["strong"])

    def test_wildcard_runtime_pin(self):
        self.assertFalse(pair("Use Python 3.11.x.", "Use Python 3.11.2."))
        self.assertTrue(pair("Use Python 3.11.x.", "Use Python 3.10.2."))
