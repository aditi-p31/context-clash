"""Exclusive JavaScript manager policies and script instructions."""

import unittest

from clash_compare import compare
from clash_facts import parse_document
from context_clash_review import review_pair


POLICY = "- **Package manager:** pnpm only. Use `pnpm install`. Never use npm or yarn."
RUN = "Run `yarn lint`."


class ScriptManagerTests(unittest.TestCase):
    def check(self, policy, command, expected=True, paths=("AGENTS.md", ".cursorrules")):
        for i, j in ((0, 1), (1, 0)):
            texts = (policy, command)
            with self.subTest(policy=policy, command=command, first=paths[i]):
                findings = review_pair(paths[i], texts[i], paths[j], texts[j])
                if not expected:
                    self.assertFalse([f for f in findings if f["rule"] == "script-manager"])
                    continue
                self.assertEqual([f["rule"] for f in findings], ["script-manager"])
                result, = findings
                self.assertEqual(result["confidence"], "review")
                self.assertIn("package.json", result["check"])
                for item, original in zip(result["evidence"], (texts[i], texts[j])):
                    self.assertEqual(item["text"], original.splitlines()[item["line"] - 1])

    def test_advice_and_checklists(self):
        for policy in (POLICY, "## Package manager\n`pnpm` only.", "Package manager: pnpm only (never npm or yarn).",
                       "Always use pnpm for scripts.", "This is a pnpm-only workspace.",
                       "This repo uses only pnpm.", "Only pnpm is allowed in this repo.",
                       "Use pnpm only for all scripts."):
            for guide in ("## Scripts\n- `yarn ios` / `yarn android` for builds",
                          "## Scripts\n- `yarn test:e2e:ios`", "Run `yarn lint` to check for violations.",
                          "- [ ] Run lint: `yarn lint`", "- [ ] `yarn test`",
                          "```sh\n$ yarn run build\n```", "Run yarn test.", "Run `npm run report`."):
                self.check(policy, guide)
        self.check("Package manager: yarn only.", "Run `pnpm run check`.")
        self.check("Only use npm for scripts.", "Run `bun run dev`.")
        self.check("This project only uses bun.", "Run `npm test`.")

    def test_preferences_and_install_policies_are_insufficient(self):
        for policy in ("Use pnpm.", "Package manager: pnpm", "Prefer pnpm.", "Only use pnpm.",
                       "## Dependency installation\nPackage manager: pnpm only.",
                       "For installs:\n- Package manager: pnpm only.",
                       "Package manager: pnpm only. Yarn is allowed for scripts.",
                       "Package manager: pnpm only.\nExcept for scripts.",
                       "Package manager: pnpm only.\n- Yarn is permitted for scripts.",
                       "Always use pnpm for dependencies.", "Use pnpm only for installs.",
                       "If possible, use only pnpm.", "Package manager: pnpm only. Except when testing.",
                       "Package manager: pnpm only. But yarn is allowed for tests.",
                       "## Example\nPackage manager: pnpm only.", "Use only uv.", "Use only yarn."):
            self.check(policy, RUN, False)

    def test_mentions_prohibitions_and_conditional_examples(self):
        for guide in ("Do not run `yarn lint`.", "Never run yarn test.", "Run `yarn test` only if needed.",
                      "## Prohibited commands\n- `yarn test`", "## Scripts\n- `yarn test` is no longer allowed.",
                      "## Scripts\n- `yarn lint` was replaced by `pnpm lint`.",
                      "## Scripts\n- `yarn lint` is disabled.", "Run `bun test`.",
                      "In app:\n```sh\nyarn test\n```", "Run `npm lint`.", "Run `npm dev`.", "Run `npm build`.",
                      "## Warnings\n- [ ] `yarn test`", "## Legacy\nRun `yarn lint`.",
                      "For example:\n```sh\nyarn test\n```", "```sh\nyarn lint # deprecated\n```",
                      "Run `pnpm lint` instead of `yarn lint`.", "Use `yarn lint` or `pnpm lint`.",
                      "Yarn is available.", "Run `yarn --version`.", "Run `yarn config`.",
                      "Run `yarn run $TASK`.", "The command `yarn lint` failed.", "Run `make test`.",
                      "Run `yarn test` in app.", "Run `yarn test` in `docs`."):
            self.check(POLICY, guide, False)

    def test_literal_directories_and_guide_roots(self):
        folder = "## tools/red\nPackage manager: pnpm only."
        for guide in ("Run `yarn test` in `tools/red`.", "```sh\ncd tools/red\nyarn test\n```",
                      "Run `cd tools/red && yarn test`."):
            self.check(folder, guide)
            self.check(POLICY, guide, False)
        for path in ("tools/blue", "tools/red/sub", "../red", "$HERE", "/app"):
            self.check(folder, f"```sh\ncd {path}\nyarn test\n```", False)
        self.check(POLICY, RUN, False, ("AGENTS.md", "app/CLAUDE.md"))
        self.check(POLICY, RUN, True, ("app/AGENTS.md", "app/.cursor/rules/tests.mdc"))
        self.check("## Windows\nPackage manager: pnpm only.", "## Linux\n" + RUN, False)

    def test_monorepo_has_separate_buckets_per_package(self):
        guide = "\n".join(f"## tools/{i}\nRun `yarn run test:{i}`." for i in range(25))
        self.assertFalse(parse_document(guide).truncated)
        self.check("## tools/24\nPackage manager: pnpm only.", guide)

    def test_diff_selects_edited_checklist_item(self):
        guide = "Run `yarn lint`.\n- [ ] Run lint: `yarn lint`"
        left = parse_document(POLICY)
        right = parse_document(guide, preferred={2})
        item, = compare(("AGENTS.md", "CLAUDE.md"), left, right, selected=(set(), {2}))
        self.assertEqual(item["rule"], "script-manager")
        self.assertEqual([e["line"] for e in item["evidence"]], [1, 2])
