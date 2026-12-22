"""Check the agent table, discovery, scope, notes and options against synthetic projects."""

import contextlib
import fnmatch
import io
import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import clash_agents
import clash_facts
import clash_inputs
import clash_markdown
import clash_options
import context_clash_review as review

ROOT = Path(__file__).resolve().parents[1]
OLD = ("AGENTS.md", "docs/AGENTS.md", "CLAUDE.md", ".claude/CLAUDE.md", "GEMINI.md", ".gemini/GEMINI.md", ".cursorrules",
       ".github/copilot-instructions.md", ".github/instructions/a/b.instructions.md", ".claude/rules/a/b.md",
       ".cursor/rules/a/b.mdc")

# For each agent: files in a place that its page names, then names or places that it does not name.
CASES = {
    "amazonq": ([".amazonq/rules/a.md"],
                ["apps/web/.amazonq/rules/a.md", ".amazonq/a.md", ".amazonq/rules/a.txt", ".amazonq/rules/sub/a.md",
                 "amazonq/rules/a.md"]),
    "amp": (["AGENTS.md", "AGENT.md", "apps/web/AGENT.md", "apps/web/CLAUDE.md", ".claude/rules/a.md"],
            ["apps/web/.claude/rules/a.md", ".claude/rules/sub/a.md", ".claude/CLAUDE.md", "docs/agent.md", "AGENT.txt",
             "MY-AGENT.md", ".amp/AGENT.md"]),
    "antigravity": ([".agents/rules/a.md", ".agent/rules/a.md", ".agents/AGENTS.md", ".agents/GEMINI.md",
                     "apps/.agents/rules/a.md", "apps/GEMINI.md"],
                    [".agents/rules/sub/a.md", ".agents/skills/a.md", ".agents/a.md", ".agents/rules/a.txt"]),
    "augment": ([".augment/rules/a.md", ".augment/rules/sub/a.mdc", ".augment-guidelines", "apps/web/CLAUDE.md"],
                ["apps/web/.augment/rules/a.md", "apps/web/.augment-guidelines", ".augment/a.md",
                 ".augment/rules/a.txt", "augment-guidelines", ".augment/commands/a.md"]),
    "claude": ([".claude/AGENTS.md", "CLAUDE.md", "apps/web/CLAUDE.md", ".claude/rules/sub/a.md",
                "apps/web/.claude/rules/a.md", "apps/web/AGENTS.md"],
               ["CLAUDE.local.md", ".claude/skills/a.md", ".claude/notes.md"]),
    "cline": ([".clinerules/a.md", ".cline/rules/a.md", ".cursorrules", ".windsurfrules", "AGENTS.md"],
              ["apps/web/.clinerules/a.md", "apps/web/.cline/rules/a.md", "apps/web/.cursorrules",
               "apps/web/.windsurfrules", "apps/web/AGENTS.md", ".clinerules/workflows/a.md", ".clinerules/hooks/a.md",
               ".clinerules/skills/a.md", ".cline/a.md", ".cline/rules/a.json"]),
    "codex": (["AGENTS.override.md", "apps/web/AGENTS.override.md", "apps/web/AGENTS.md"],
              ["AGENTS.local.md", "AGENTS.override.txt", "docs/agents.override.md"]),
    "continue": ([".continue/rules/a.md"],
                 ["apps/web/.continue/rules/a.md", ".continue/a.md", ".continue/rules/a.yaml", ".continue/prompts/a.md"]),
    "copilot": ([".github/copilot-instructions.md", ".github/instructions/a/b.instructions.md", "apps/web/AGENTS.md",
                 "CLAUDE.md", "GEMINI.md"],
                ["apps/.github/copilot-instructions.md", "apps/.github/instructions/a.instructions.md",
                 "apps/web/CLAUDE.md", "apps/web/GEMINI.md", ".github/instructions/a.md", ".github/prompts/a.md",
                 "copilot-instructions.md"]),
    "cursor": ([".cursor/rules/a.mdc", ".cursor/rules/sub/a.mdc", ".cursorrules", "apps/web/AGENTS.md",
                "CLAUDE.md"],
               ["apps/web/.cursor/rules/a.mdc", "apps/web/.cursorrules", "apps/web/CLAUDE.md",
                ".cursor/rules/a.md", ".cursor/a.mdc"]),
    "devin": (["AGENTS.md", "apps/web/AGENTS.md"], ["AGENTS.txt", ".devin/AGENTS.md"]),
    "droid": ([".factory/AGENTS.md", ".factory/CLAUDE.md", ".agents/CLAUDE.md", ".agent/AGENTS.md",
               "apps/.factory/AGENTS.md"],
              [".factory/README.md", ".factory/droids/a.md", ".factory/droids/AGENTS.md"]),
    "firebase": ([".idx/airules.md", "GEMINI.md", "AGENTS.md"],
                 ["apps/.idx/airules.md", "apps/GEMINI.md", "apps/AGENTS.md", ".idx/rules.md", "airules.md",
                  ".idx/sub/airules.md"]),
    "gemini": (["GEMINI.md", "apps/web/GEMINI.md"], [".gemini/GEMINI.md", "GEMINI.txt", ".gemini/styleguide.md"]),
    "goose": ([".goosehints", "apps/web/.goosehints"], ["goosehints", ".goosehints.md", ".gooseignore"]),
    "grok": ([".grok/rules/a.md", "apps/web/.grok/rules/a.md", ".claude/rules/a.md", "apps/web/.claude/rules/a.md",
              ".cursor/rules/a.mdc"],
             [".claude/rules/sub/a.md", ".cursor/rules/sub/a.mdc", ".cursor/rules/a.md", ".grok/a.md",
              ".grok/rules/sub/a.md", ".grok/rules/a.mdc"]),
    "jules": (["AGENTS.md"], ["apps/web/AGENTS.md", "jules.md", ".jules/AGENTS.md"]),
    "junie": ([".junie/AGENTS.md", ".junie/playbook.md", ".junie/guidelines.md", ".junie/rules/a.md",
               ".junie/guidelines/a.md", "AGENTS.md"],
              ["apps/web/.junie/AGENTS.md", "apps/web/.junie/guidelines.md", "apps/web/.junie/rules/a.md",
               "apps/web/AGENTS.md", ".junie/a.md", ".junie/rules/sub/a.md", ".junie/rules/a.txt", "guidelines.md"]),
    "kilo": ([".kilocode/rules/a.md", ".kilocoderules", "AGENT.md", "CLAUDE.md", "apps/web/AGENTS.md"],
             ["apps/.kilocode/rules/a.md", "apps/.kilocoderules", "apps/AGENT.md", "apps/CLAUDE.md",
              ".kilo/rules/a.md", ".kilocode/a.md", ".kilocode/rules/sub/a.md"]),
    "kiro": ([".kiro/steering/a.md", ".kiro/steering/sub/a.md", "apps/web/AGENTS.md"],
             ["apps/web/.kiro/steering/a.md", ".kiro/specs/a.md", ".kiro/a.md", ".kiro/steering/a.txt"]),
    "opencode": (["AGENTS.md", "apps/AGENTS.md"], [".opencode/AGENTS.md", "opencode.md"]),
    "openhands": (["AGENTS.md", "CLAUDE.md", "GEMINI.md"],
                  ["docs/AGENTS.md", "docs/CLAUDE.md", "docs/GEMINI.md", ".openhands/AGENTS.md", ".agents/skills/a.md"]),
    "qodo": (["AGENTS.md", "apps/.cursorrules"], ["pr_compliance_checklist.yaml", ".qodo/AGENTS.md"]),
    "qwen": (["QWEN.md", "apps/web/QWEN.md"], ["docs/models/qwen.md", "QWEN.txt", ".qwen/QWEN.md"]),
    "replit": (["replit.md"], ["apps/replit.md", "docs/Replit.md", "replit.nix", "my-replit.md", ".replit"]),
    "roo": ([".roo/rules/a.md", ".roo/rules/sub/a.txt", ".roo/rules-code/a.md", ".roo/rules-docs-writer/sub/a.md",
             ".roorules", ".roorules-code", ".clinerules", "AGENTS.md", "AGENT.md"],
            ["apps/web/.roo/rules/a.md", "apps/web/.roo/rules-code/a.md", "apps/web/.roorules", "apps/.clinerules",
             "apps/web/AGENTS.md", "apps/web/AGENT.md", ".roo/a.md", ".roo/rules/a.json", ".roo/commands/a.md",
             ".roo/rules-/a.md", ".roorules.bak"]),
    "trae": ([".trae/rules/a.md", ".trae/rules/a/b/c/d.md", "apps/web/.trae/rules/a.md", "AGENTS.md",
              "apps/web/AGENTS.md", "CLAUDE.md"],
             ["apps/web/CLAUDE.md", ".trae/rules/a/b/c/d/e.md", ".trae/a.md", ".trae/rules/a.txt"]),
    "warp": (["WARP.md", "apps/web/WARP.md"], ["docs/warp.md", "WARP.txt", ".warp/WARP.md", "MY-WARP.md"]),
    "windsurf": ([".windsurf/rules/a.md", ".windsurf/global_rules.md", ".devin/rules/a.md", ".devin/global_rules.md",
                  ".windsurfrules", "apps/web/.windsurf/rules/a.md", "apps/.windsurfrules", ".cursor/rules/a.mdc"],
                 [".cursor/rules/sub/a.mdc", ".cursor/rules/a.md", ".claude/rules/a.md", ".windsurf/a.md",
                  ".windsurf/workflows/a.md", ".windsurf/rules/sub/a.md", ".devin/a.md", "global_rules.md"]),
    "zed": ([".rules", ".clinerules", ".cursorrules", ".github/copilot-instructions.md", "GEMINI.md"],
            ["apps/.rules", "apps/.cursorrules", "apps/AGENTS.md", "apps/web/.clinerules",
             "apps/.github/copilot-instructions.md", "rules", ".rules.md", ".zed/.rules"]),
}


def old_main(args):
    """Run the scanner without the new options, also after its command hands over to them."""
    with patch.object(clash_options, "_active", [True]):
        return review.main(args)


class Project(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def put(self, relative, text="Use Node.js 18.\n", root=None):
        path = (root or self.root) / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        return path

    def run_cli(self, *args, run=clash_options.run):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = run([str(arg) for arg in args])
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue(), err.getvalue()

    def report(self, *args):
        _, out, err = self.run_cli(self.root, "--format", "json", *args)
        self.assertEqual(err, "")
        return json.loads(out)


class TableTests(Project):
    def test_every_row_has_a_page_and_every_agent_with_files_has_cases(self):
        self.assertEqual(sorted(clash_agents.BY_ID), [agent.id for agent in clash_agents.AGENTS])
        for agent in clash_agents.AGENTS:
            self.assertTrue(agent.page.startswith("https://"), agent)
        self.assertRegex(clash_agents.VERIFIED, r"^2026-12-\d\d$")
        self.assertEqual({a.id for a in clash_agents.AGENTS if a.reads}, set(CASES))
        self.assertTrue(set(clash_agents.ALIASES.values()) <= set(clash_agents.BY_ID))

    def test_each_agent_finds_its_files_and_skips_look_alikes(self):
        for agent, (found, unread) in CASES.items():
            with self.subTest(agent=agent), tempfile.TemporaryDirectory() as folder:
                root = Path(folder).resolve()
                for name in found + unread:
                    self.put(name, root=root)
                with clash_agents.reading((agent,)):
                    documents, skipped = clash_inputs.load_project(root)
                    self.assertEqual((sorted(documents), skipped), (sorted(found), []))
                    self.assertEqual([p for p in found + unread if clash_inputs.is_policy_path(p)], found)
                with clash_agents.reading():
                    self.assertLessEqual(set(found), set(clash_inputs.load_project(root)[0]))
                    self.assertTrue(all(map(clash_inputs.is_policy_path, found)))
                for name in found:
                    self.assertIn(agent, clash_agents.readers(name))
                for name in unread:
                    self.assertNotIn(agent, clash_agents.readers(name))

    def test_report_names_the_agent_of_each_guide(self):
        for agent, (found, _) in CASES.items():
            own = [name for name in found if clash_agents.is_new(name)]
            if not own:
                continue
            with self.subTest(agent=agent), tempfile.TemporaryDirectory() as folder:
                self.put(own[0], root=Path(folder))
                self.put("AGENTS.md", "Use Node.js 20.\n", root=Path(folder))
                _, out, _ = self.run_cli(folder, "--format", "json")
                self.assertIn(agent, json.loads(out)["agents"]["guides"][own[0]])
                _, text, _ = self.run_cli(folder, "--agents", agent)
                self.assertIn("Guides and the agents that read them.\n", text)
                self.assertIn("  " + own[0] + " (", text)

    def test_old_guides_keep_their_match(self):
        for name in OLD:
            self.assertTrue(clash_inputs.is_policy_path(name))
            self.assertFalse(clash_agents.is_new(name), name)
            # The Gemini CLI page names .gemini/GEMINI.md for the home folder only.
            self.assertEqual(bool(clash_agents.readers(name)), name != ".gemini/GEMINI.md", name)

    def test_a_place_that_no_page_names_is_reported_without_an_agent(self):
        self.put("QWEN.md")
        self.put(".gemini/GEMINI.md", "Use Node.js 20.\n")
        self.put("apps/web/.roo/rules/a.md")
        report = self.report()
        self.assertEqual(report["agents"]["guides"],
                         {".gemini/GEMINI.md": [], "QWEN.md": ["qwen"], "apps/web/.roo/rules/a.md": []})
        text = self.run_cli(self.root)[1]
        self.assertIn("  .gemini/GEMINI.md (no page in the table names this place)\n", text)
        self.assertIn("  apps/web/.roo/rules/a.md (in the project root only: Roo Code)\n", text)

    def test_names_ignore_case_like_the_scanner(self):
        self.put(".Kiro/Steering/A.MD")
        with clash_agents.reading():
            self.assertEqual(list(clash_inputs.load_project(self.root)[0]), [".Kiro/Steering/A.MD"])

    def test_no_added_file_has_the_name_of_a_guide(self):
        """This repository is scanned too, also on a file system that ignores case."""
        added = ("clash_agents.py", "clash_options.py", "clash_sarif.py", "docs/agent-files.md", "docs/sarif.md",
                 "examples/scan_checkouts.py", "tests/test_agents.py", "tests/test_sarif.py")
        patterns = {pattern for agent in clash_agents.AGENTS for pattern in agent.reads}
        plain = {pattern.lstrip("/").lower() for pattern in patterns if "/" not in pattern.lstrip("/")}
        plain |= set().union(*clash_inputs._GUIDES.values())
        self.assertIn("agents.md", plain)
        for name in added:
            with self.subTest(name=name):
                self.assertTrue((ROOT / name).is_file())
                last = name.rpartition("/")[2]
                self.assertFalse([pattern for pattern in plain if fnmatch.fnmatchcase(last.lower(), pattern)])
                for spelling in (name, name.upper(), name.title()):
                    self.assertFalse(clash_inputs.is_policy_path(spelling))
                    self.assertEqual(clash_agents.readers(spelling) + clash_agents.root_readers(spelling), [])

    def test_guide_documents_the_table(self):
        text = (ROOT / "docs/agent-files.md").read_text(encoding="utf-8")
        for agent in clash_agents.AGENTS:
            row = next(line for line in text.splitlines() if line.startswith(f"| {agent.title} | `{agent.id}` |"))
            self.assertIn(agent.page, row)
            self.assertIn(clash_agents.VERIFIED, row)
            for pattern in agent.reads:
                self.assertIn(f"`{pattern}`", row)

    def test_hook_lines_match_the_table(self):
        present = (ROOT / ".pre-commit-hooks.yaml").read_text(encoding="utf-8").split("files: |\n")[1]
        old = re.compile(re.sub(r"\s", "", present.replace("(?ix)", "")), re.I)
        lines = re.compile("(?:^|/)(?:" + "|".join(clash_agents.precommit_lines()) + ")$", re.I)
        for found, unread in CASES.values():
            for name in found:
                self.assertTrue(old.search(name) or lines.search(name), name)
            for name in unread:
                # A plain guide name starts the hook in any folder and any case. The scan then decides.
                plain = name.rpartition("/")[2]
                if not lines.match(plain) and not old.search(plain):
                    self.assertFalse(lines.search(name) and not clash_agents.is_new(name), name)


class ReadingTests(Project):
    def test_everything_is_restored_even_after_an_error(self):
        def state():
            return (clash_inputs._child, clash_inputs._matches, clash_inputs._read, clash_markdown.front_matter,
                    clash_facts.front_matter, clash_markdown.POLICY_DIRS, review.loading_notes, review.TOOL_PATHS,
                    review.scan_documents, review.context_for, review.print_text, review.review_edits)

        before = state()
        with self.assertRaises(RuntimeError), clash_agents.reading(("cline",)):
            self.assertNotEqual(state(), before)
            raise RuntimeError
        self.assertEqual(state(), before)
        self.run_cli(self.root / "missing")
        self.run_cli(self.root)
        self.assertEqual(state(), before)
        self.assertFalse(clash_options.running())

    def test_rule_folders_govern_the_folder_that_holds_them(self):
        self.put("apps/web/.kiro/steering/a.md")
        self.put("apps/web/src/AGENTS.md", "Use Node.js 20.\n")
        self.put("apps/api/AGENTS.md", "Use Node.js 22.\n")
        pairs = self.report()["pairs"]
        self.assertEqual(pairs, [["apps/web/.kiro/steering/a.md", "apps/web/src/AGENTS.md"]])

    def scope(self, path, header):
        """Say whether the rule is compared with a guide for Python files only."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.put(path, f"---\n{header}\n---\nAlways use Node.js 18.\n", root=root)
            self.put(".cursor/rules/py.mdc", "---\nglobs: '**/*.py'\n---\nAlways use Node.js 20.\n", root=root)
            return json.loads(self.run_cli(folder, "--format", "json")[1])["pairs_reviewed"]

    def test_defined_selectors_limit_scope(self):
        for path, header in (
            (".kiro/steering/a.md", "inclusion: fileMatch\nfileMatchPattern: '**/*.ts'"),
            (".kiro/steering/a.md", "inclusion: fileMatch\nfileMatchPattern: ['**/*.ts', '**/*.tsx']"),
            (".windsurf/rules/a.md", "trigger: glob\nglobs: '**/*.ts'"),
            (".devin/rules/a.md", "trigger: glob\nglobs: '**/*.ts'"),
            (".agents/rules/a.md", "trigger: glob\nglob: '**/*.ts'"),
            (".agent/rules/a.md", "trigger: glob\nglobs: '**/*.ts'"),
            (".continue/rules/a.md", "globs: '**/*.ts'"),
            (".continue/rules/a.md", "globs: '**/*.ts'\ndescription: Node rules"),
            (".kiro/steering/a.md", "inclusion: fileMatch # mode\nfileMatchPattern: '**/*.ts' # files"),
            (".agents/rules/a.md", "trigger: glob # Required\nglobs: '**/*.ts' # Required for glob"),
            (".trae/rules/a.md", "alwaysApply: false\nglobs: '**/*.ts'"),
            (".clinerules/a.md", "paths:\n  - '**/*.ts'"),
            (".cline/rules/a.md", "paths:\n  - '**/*.ts'"),
        ):
            with self.subTest(path=path, header=header):
                self.assertEqual(self.scope(path, header), 0)
                self.assertEqual(self.scope(path, header.replace(".ts'", ".py'").replace(".tsx'", ".pyi'")), 1)

    def test_undefined_or_inactive_selectors_stay_uncertain(self):
        for path, header in (
            (".kiro/steering/a.md", "inclusion: manual"),
            (".kiro/steering/a.md", "'inclusion' : manual"),
            (".kiro/steering/a.md", "inclusion: auto\ndescription: Node rules"),
            (".windsurf/rules/a.md", "trigger: model_decision\nglobs: '**/*.ts'"),
            (".agents/rules/a.md", "globs: '**/*.ts'"),
            (".continue/rules/a.md", "globs: '**/*.ts'\nalwaysApply: false\ndescription: Node rules"),
            (".trae/rules/a.md", "alwaysApply: false\ndescription: Node rules\nglobs: '**/*.ts'"),
            (".trae/rules/a.md", "alwaysApply: false\nscene: git_message\nglobs: '**/*.ts'"),
            (".clinerules/a.md", "paths: []"),
            (".amazonq/rules/a.md", "globs: '**/*.ts'"),
            (".junie/rules/a.md", "paths: '**/*.ts'"),
            (".grok/rules/a.md", "paths: '**/*.ts'"),
            (".kilocode/rules/a.md", "paths: '**/*.ts'"),
            (".augment/rules/a.md", "type: manual\nglobs: '**/*.ts'"),
            (".augment/rules/a.md", "type: agent_requested\ndescription: Node rules"),
            (".continue/rules/a.md", "name: Node\nregex: node"),
            (".trae/rules/a.md", "description: Node rules"),
            (".windsurf/rules/a.md", "description: Node rules"),
            (".roo/rules/a.md", "paths: '**/*.ts'"),
            (".continue/rules/a.md", "globs: '**/*.{ts,tsx}'"),
        ):
            with self.subTest(path=path, header=header):
                self.assertEqual(self.scope(path, header), 1)
                with tempfile.TemporaryDirectory() as folder:
                    root = Path(folder)
                    self.put(path, f"---\n{header}\n---\nNever run `npm ci`.\n", root=root)
                    self.put("AGENTS.md", "Run `npm ci`.\n", root=root)
                    found = json.loads(self.run_cli(folder, "--format", "json")[1])["candidates"]
                    self.assertEqual([c["confidence"] for c in found], ["review"])

    def test_rules_that_always_apply_can_be_strong(self):
        for path, header in (
            (".agents/rules/a.md", "trigger: always_on # Required: always_on | glob"),
            (".agent/rules/a.md", "trigger: always_on"), (".windsurf/rules/a.md", "trigger: always_on"),
            (".devin/rules/a.md", 'trigger: "always_on"'), (".kiro/steering/a.md", "inclusion: always"),
            (".continue/rules/a.md", "alwaysApply: true # always\nglobs: '**/*.ts'"),
            (".trae/rules/a.md", "alwaysApply: true"), (".augment/rules/a.md", "type: always_apply"),
            # These pages name the default for a header without the key.
            (".kiro/steering/a.md", "globs: '**/*.ts'"), (".augment/rules/a.md", "description: Node rules"),
            (".continue/rules/a.md", "name: Node rules"),
            # Without conditionals every rule of Cline loads, and paths is its only conditional.
            (".clinerules/a.md", "description: Node rules"), (".cline/rules/a.md", "globs: '**/*.ts'"),
        ):
            with self.subTest(path=path), tempfile.TemporaryDirectory() as folder:
                self.assertEqual(self.scope(path, header), 1)
                self.put(path, f"---\n{header}\n---\nRun `npm ci`.\n", root=Path(folder))
                self.put("AGENTS.md", "Never run `npm ci`.\n", root=Path(folder))
                code, out, _ = self.run_cli(folder, "--format", "json", "--fail-on", "strong")
                self.assertEqual((code, [c["confidence"] for c in json.loads(out)["candidates"]]), (1, ["strong"]))
                self.assertEqual(json.loads(out)["candidates"][0]["evidence"][0]["line"],
                                 header.count("\n") + 4)

    ALWAYS = (
        # Agent, file name, header that is always active, the same header with a limit.
        ("cursor", ".cursor/rules/%s.mdc", "alwaysApply: true\nglobs: '%s'", "alwaysApply: false\nglobs: '%s'"),
        ("windsurf", ".cursor/rules/%s.mdc", "alwaysApply: true\nglobs: '%s'", "alwaysApply: false\nglobs: '%s'"),
        ("grok", ".cursor/rules/%s.mdc", "alwaysApply: true\nglobs: '%s'", "alwaysApply: false\nglobs: '%s'"),
        ("windsurf", ".windsurf/rules/%s.md", "trigger: always_on\nglobs: '%s'", "trigger: glob\nglobs: '%s'"),
        ("windsurf", ".devin/rules/%s.md", "trigger: always_on\nglobs: '%s'", "trigger: glob\nglobs: '%s'"),
        ("antigravity", ".agents/rules/%s.md", "trigger: always_on\nglobs: '%s'", "trigger: glob\nglobs: '%s'"),
        ("antigravity", ".agent/rules/%s.md", "trigger: always_on\nglobs: '%s'", "trigger: glob\nglobs: '%s'"),
        ("kiro", ".kiro/steering/%s.md", "inclusion: always\nfileMatchPattern: '%s'",
         "inclusion: fileMatch\nfileMatchPattern: '%s'"),
        ("continue", ".continue/rules/%s.md", "alwaysApply: true\nglobs: '%s'", "alwaysApply: false\nglobs: '%s'"),
        ("trae", ".trae/rules/%s.md", "alwaysApply: true\nglobs: '%s'", "alwaysApply: false\nglobs: '%s'"),
    )

    def test_a_rule_that_is_always_active_ignores_its_globs(self):
        """Each page says so. A silent scan would hide a direct conflict between two such rules."""
        def scan(name, header, *args, run=clash_options.run):
            with tempfile.TemporaryDirectory() as folder:
                for part, glob, text in (("a", "**/*.ts", "Run"), ("b", "**/*.py", "Never run")):
                    self.put(name % part, f"---\n{header % glob}\n---\n{text} `npm ci`.\n", root=Path(folder))
                self.put("AGENTS.md", "Be brief.\n", root=Path(folder))
                code, out, _ = self.run_cli(folder, "--fail-on", "strong", "--format", "json", *args, run=run)
                report = json.loads(out)
                return code, [c["confidence"] for c in report["candidates"]], report["excluded_by_scope"]

        for agent, name, always, limited in self.ALWAYS:
            for agents in (agent, agent + ",codex"):
                with self.subTest(agents=agents, name=name):
                    found = scan(name, always, "--agents", agents)
                    self.assertEqual(found, (1, ["strong"], 0))
                    code, candidates, excluded = scan(name, limited, "--agents", agents)
                    self.assertEqual((candidates, excluded), ([], 1))
                    self.assertNotEqual(code, 1)
        # Without --agents the old folder keeps the scope that the scanner gives it.
        name, always = self.ALWAYS[0][1:3]
        before = scan(name, always, run=old_main)
        self.assertEqual(before, (0, [], 1))
        self.assertEqual(scan(name, always), before)
        self.assertEqual(scan(name, always, "--agents", "all"), before)

    def test_a_key_that_the_page_does_not_name_never_limits_scope(self):
        """Claude Code ignores every field but paths. The other pages name their keys too."""
        def scan(name, first, second, *args, run=clash_options.run):
            with tempfile.TemporaryDirectory() as folder:
                for part, header, text in (("a", first % "**/*.ts", "Run"), ("b", second % "**/*.py", "Never run")):
                    self.put(name % part, f"---\n{header}\n---\n{text} `npm ci`.\n", root=Path(folder))
                self.put("AGENTS.md", "Be brief.\n", root=Path(folder))
                report = json.loads(self.run_cli(folder, "--format", "json", *args, run=run)[1])
                return [c["confidence"] for c in report["candidates"]], report["excluded_by_scope"]

        paths, globs, apply_to = "paths: '%s'", "globs: '%s'", "applyTo: '%s'"
        claude, cursor = ".claude/rules/%s.md", ".cursor/rules/%s.mdc"
        copilot = ".github/instructions/%s.instructions.md"
        strong, review, excluded = (["strong"], 0), (["review"], 0), ([], 1)
        for agents, name, first, second, found in (
            ("claude", claude, globs, globs, strong), ("claude", claude, apply_to, apply_to, strong),
            ("claude", claude, globs + "\nalwaysApply: true", globs + "\nalwaysApply: true", strong),
            ("claude,codex", claude, globs, apply_to, strong), ("claude,amp", claude, globs, globs, strong),
            ("claude", claude, globs, paths, review), ("claude", claude, paths, paths, excluded),
            ("claude", claude, paths + "\nglobs: '**/*.md'", paths + "\nglobs: '**/*.md'", excluded),
            ("claude,codex", claude, paths, paths, excluded),
            ("claude", ".claude/rules/sub/%s.md", globs, globs, strong),
            ("amp", claude, globs, globs, excluded), ("amp", claude, globs, paths, excluded),
            ("amp", claude, apply_to, apply_to, review), ("grok,codex", claude, paths, paths, strong),
            ("cursor", cursor, globs, globs, excluded), ("cursor", cursor, paths, paths, review),
            ("cursor", cursor, apply_to, globs, review), ("windsurf", cursor, paths, paths, review),
            ("copilot", copilot, apply_to, apply_to, excluded), ("copilot", copilot, globs, globs, review),
            ("copilot", copilot, paths, apply_to, review), ("cline", ".clinerules/%s.md", globs, globs, strong),
            ("cline", ".clinerules/%s.md", paths, paths, excluded),
        ):
            with self.subTest(agents=agents, name=name, first=first, second=second):
                self.assertEqual(scan(name, first, second, "--agents", agents), found)
        # Without --agents the old folders keep the scope that the scanner gives them.
        for name in (claude, cursor, copilot):
            for header in (paths, globs, apply_to):
                with self.subTest(name=name, header=header):
                    self.assertEqual(scan(name, header, header, run=old_main), excluded)
                    self.assertEqual(scan(name, header, header), excluded)
                    self.assertEqual(scan(name, header, header, "--agents", "all"), excluded)

    def test_a_header_in_a_plain_guide_still_limits_scope(self):
        """The guide says so. The scanner has the same reading on main."""
        self.put("AGENTS.md", "---\nglobs: '**/*.ts'\n---\nRun `npm ci`.\n")
        self.put("GEMINI.md", "---\nglobs: '**/*.py'\n---\nNever run `npm ci`.\n")
        self.put("w/AGENTS.md", "Be brief.\n")
        for args in ((), ("--agents", "antigravity")):
            report = self.report(*args)
            self.assertEqual((report["candidates"], report["excluded_by_scope"]), ([], 1))

    def test_one_always_active_rule_and_a_plain_guide_can_be_strong(self):
        self.put(".cursor/rules/a.mdc", "---\nglobs: '**/*.ts'\nalwaysApply: true\n---\nRun `npm ci`.\n")
        self.put("AGENTS.md", "Never run `npm ci`.\n")
        for agents, found in (("cursor", "strong"), ("windsurf", "strong"), ("cursor,windsurf", "strong"),
                              ("all", "review")):
            with self.subTest(agents=agents):
                self.assertEqual([c["confidence"] for c in self.report("--agents", agents)["candidates"]], [found])
        # The second page of the Cursor row says that CLAUDE.md is always applied.
        self.put("AGENTS.md", "Be brief.\n")
        self.put("CLAUDE.md", "Never run `npm ci`.\n")
        report = self.report("--agents", "cursor")
        self.assertEqual([c["confidence"] for c in report["candidates"]], ["strong"])
        self.assertEqual(report["agents"]["guides"]["CLAUDE.md"], ["cursor"])

    def test_one_header_keeps_the_meaning_of_each_folder(self):
        """A file with the same header never changes the scope of another file."""
        headers = {".kiro/steering": "inclusion: fileMatch\nfileMatchPattern: '**/*.ts'",
                   ".windsurf/rules": "trigger: glob\nglobs: '**/*.ts'", ".amazonq/rules": "globs: '**/*.ts'",
                   ".agents/rules": "trigger: glob\nglob: '**/*.ts'", ".clinerules": "paths: '**/*.ts'",
                   ".continue/rules": "globs: '**/*.ts'\nalwaysApply: true", ".trae/rules": "globs: '**/*.ts'"}
        for folder, header in headers.items():
            for old in (".claude/rules/node.md", ".cursor/rules/node.mdc"):
                with self.subTest(folder=folder, old=old), tempfile.TemporaryDirectory() as temp:
                    root = Path(temp)
                    self.put(old, f"---\n{header}\n---\nAlways use Node.js 18.\n", root=root)
                    self.put(".cursor/rules/py.mdc", "---\nglobs: '**/*.py'\n---\nAlways use Node.js 20.\n", root=root)

                    def result():
                        report = json.loads(self.run_cli(temp, "--format", "json")[1])
                        pair = sorted([old, ".cursor/rules/py.mdc"])
                        return pair in [sorted(p) for p in report["pairs"]], [
                            c for c in report["candidates"] if sorted(e["path"] for e in c["evidence"]) == pair]

                    before = result()
                    self.put(folder + "/node.md", f"---\n{header}\n---\nBe brief.\n", root=root)
                    self.assertEqual(result(), before)

    def test_limits_hold_in_new_folders(self):
        for index in range(4):
            self.put(f".clinerules/{index}.md")
        for name, value, reason in (("MAX_FILES", 3, "more than 3"), ("MAX_ENTRIES", 2, "exceeds 2"),
                                    ("MAX_TOTAL_BYTES", 20, "in total")):
            with self.subTest(name=name), patch.object(clash_inputs, name, value), clash_agents.reading():
                documents, skipped = clash_inputs.load_project(self.root)
                self.assertEqual(documents, {})
                self.assertIn(reason, skipped[0]["reason"])
        self.put("AGENTS.md")
        with patch.object(clash_inputs, "MAX_FILES", 3), clash_agents.reading():
            documents, skipped = clash_inputs.load_project(self.root)
        self.assertEqual(list(documents), ["AGENTS.md"])
        self.assertIn("Guides of the added agents were left out", skipped[0]["reason"])
        self.put(".kiro/steering/big.md", "x" * (clash_inputs.MAX_BYTES + 1))
        with clash_agents.reading():
            skipped = clash_inputs.load_project(self.root)[1]
        self.assertEqual([(s["path"], s["reason"]) for s in skipped],
                         [(".kiro/steering/big.md", "file exceeds the 1 MiB limit")])

    def test_links_are_never_followed(self):
        outside = self.root / "outside"
        self.put("outside/a.md", "Outside text.\n")
        project = self.root / "project"
        (project / ".clinerules").mkdir(parents=True)
        (project / ".kiro").mkdir()
        try:
            os.symlink(str(outside), str(project / ".windsurf"), target_is_directory=True)
            os.symlink(str(outside), str(project / ".kiro/steering"), target_is_directory=True)
            os.symlink(str(outside / "a.md"), str(project / ".clinerules/a.md"))
        except (OSError, NotImplementedError):
            self.skipTest("This account cannot create symbolic links")
        with clash_agents.reading():
            documents, skipped = clash_inputs.load_project(project)
        self.assertEqual((documents, skipped), ({}, []))
        self.assertEqual(sorted(documents.links), [".clinerules/a.md", ".kiro/steering", ".windsurf"])
        with clash_agents.reading(("cline",)):
            self.assertEqual(clash_inputs.load_project(project)[0].links, [".clinerules/a.md"])
        self.put("AGENTS.md", root=project)
        self.put("CLAUDE.md", root=project)
        report = json.loads(self.run_cli(project, "--format", "json")[1])
        self.assertEqual((report["status"], report["skipped"]), ("complete", []))
        self.assertEqual(sorted(n["path"] for n in report["coverage_notes"] if n["kind"] == "agent-link-skipped"),
                         [".clinerules/a.md", ".kiro/steering", ".windsurf"])
        page = self.root / "links.html"
        self.assertEqual(self.run_cli(project, "--html", page)[0], 0)
        self.assertIn("Links that were not followed", page.read_text(encoding="utf-8"))
        self.assertNotIn("Outside text", page.read_text(encoding="utf-8"))
        os.symlink(str(outside), str(project / ".github"), target_is_directory=True)
        self.assertEqual(self.run_cli(project)[0], 2)

    def test_links_to_guides_that_were_read_change_nothing(self):
        self.put("AGENTS.md", "Use Node.js 20.\n")
        self.put("CLAUDE.md", "Read @AGENTS.md\n")
        self.put(".claude/skills/x/SKILL.md", "Skill.\n")
        self.put(".claude/rules/a.md", "Be brief.\n")
        try:
            for name, target in ((".agents", ".claude"), (".agent", ".claude"), (".factory", ".claude"),
                                 (".windsurf", ".claude"), (".clinerules", "CLAUDE.md"), ("WARP.md", "AGENTS.md"),
                                 ("AGENT.md", "AGENTS.md"), ("QWEN.md", "AGENTS.md")):
                os.symlink(target, str(self.root / name), target_is_directory=not target.endswith(".md"))
            (self.root / ".roo").mkdir()
            os.symlink("../.claude/rules", str(self.root / ".roo/rules"), target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("This account cannot create symbolic links")
        for args in ((), ("--format", "json"), ("--fail-on", "strong"), ("--fail-on", "any"), ("--broad",)):
            with self.subTest(args=args):
                new = self.run_cli(self.root, *args)
                self.assertEqual(new, self.run_cli(self.root, *args, run=old_main))
                self.assertEqual(new[0], 0)
        self.put(".claude/AGENTS.md", "Be kind.\n")  # Not read by the scanner under this name before.
        with clash_agents.reading():
            self.assertEqual(clash_inputs.load_project(self.root)[0].links, [])

    def test_ordinary_pages_with_an_agent_name_are_not_guides(self):
        self.put("AGENTS.md", "Never run `npm ci`.\n")
        for name in ("docs/models/qwen.md", "docs/agent.md", "docs/warp.md", "docs/replit.md", "qwen2/Qwen.md"):
            self.put(name, "Run `npm ci`.\n")
        self.put("other/agent.md", "\0")
        for args in ((), ("--format", "json"), ("--fail-on", "any")):
            self.assertEqual(self.run_cli(self.root, *args), self.run_cli(self.root, *args, run=old_main))
        self.put("warp.md", "Run `npm ci`.\n")
        self.assertEqual(self.report()["files"], ["AGENTS.md", "warp.md"])

    ARGUMENTS = ((), ("--format", "json"), ("--broad",), ("--fail-on", "strong"), ("--fail-on", "any"))

    def assert_as_before(self, *more, root=None):
        for args in (*self.ARGUMENTS, *more):
            with self.subTest(args=args):
                before = self.run_cli(root or self.root, *args, run=old_main)
                self.assertEqual(self.run_cli(root or self.root, *args), before)

    def old_guides(self):
        self.put("AGENTS.md", "Use Node.js 20.\n")
        self.put("CLAUDE.md", "Read @AGENTS.md\n")
        self.put(".claude/rules/a.md", "Never run `npm ci`.\n")

    def test_other_kinds_of_entry_with_a_new_name_change_nothing(self):
        """A new name counts for a regular file or a readable folder, whichever the table names."""
        self.old_guides()
        files = (".rules", ".windsurfrules", ".goosehints", ".roorules", ".roorules-code", ".kilocoderules",
                 ".augment-guidelines", "AGENT.md", "AGENTS.override.md", "QWEN.md", "WARP.md", "replit.md",
                 ".clinerules/a.md", ".junie/playbook.md", ".idx/airules.md", ".devin/global_rules.md",
                 "apps/.rules", "apps/web/.windsurfrules")
        for name in files:
            self.put(name + "/notes.txt", "Run `npm ci`.\n")
        # The scanner has always entered a folder with a plain name.
        self.put("replit.md/AGENTS.md", "Use Node.js 18.\n")
        for name in (".agents", ".agent", ".kiro", ".windsurf", ".continue", ".trae", ".grok", ".cline", ".amazonq",
                     ".kilocode", ".roo/rules", ".factory", "apps/.clinerules"):
            self.put(name, "Run `npm ci`.\n")
        self.assertEqual(self.run_cli(self.root)[0], 0)
        self.assert_as_before()
        for agent in CASES:
            self.assertEqual(self.report("--agents", agent)["skipped"], [], agent)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "This system has no named pipes")
    def test_named_pipes_with_a_new_name_change_nothing(self):
        self.old_guides()
        for name in (".goosehints", ".rules", "QWEN.md", "apps/.windsurfrules", ".clinerules"):
            (self.root / name).parent.mkdir(exist_ok=True)
            os.mkfifo(str(self.root / name))
        (self.root / ".agents/rules").mkdir(parents=True)
        os.mkfifo(str(self.root / ".agents/rules/a.md"))
        self.assertEqual(self.run_cli(self.root)[0], 0)
        self.assert_as_before()
        self.assertEqual(self.report("--agents", "goose")["skipped"], [])

    @unittest.skipIf(os.name == "nt" or getattr(os, "geteuid", lambda: 0)() == 0, "Needs folder permissions")
    def test_folders_with_a_new_name_that_cannot_be_read(self):
        self.old_guides()
        folders = [self.root / name for name in (".agents", ".kiro/steering", ".clinerules", "apps/.roo")]
        self.put("apps/.junie/rules/a.md")
        folders.append(self.root / "apps/.junie/rules")
        for folder in folders:
            folder.mkdir(parents=True, exist_ok=True)
            # The last one can be listed, but its files cannot be opened.
            folder.chmod(0o444 if folder == folders[-1] else 0)
            self.addCleanup(folder.chmod, 0o700)
        os.symlink(".agents", str(self.root / ".agent"), target_is_directory=True)
        self.assertEqual(self.run_cli(self.root)[0], 0)
        self.assert_as_before()
        # Someone who asks for this agent must hear that its folder was not read.
        code, out, _ = self.run_cli(self.root, "--agents", "cline", "--format", "json")
        self.assertEqual((code, [s["path"] for s in json.loads(out)["skipped"]]), (2, [".clinerules"]))
        self.assertEqual(self.report("--agents", "codex")["skipped"], [])

    def test_links_with_a_new_name_that_lead_to_no_guide_change_nothing(self):
        self.old_guides()
        self.put("shared/notes.txt")
        try:
            for name, target in ((".rules", "shared"), ("QWEN.md", "missing.md"), (".agents", "AGENTS.md"),
                                 (".kiro", "missing"), (".clinerules", "shared"), (".roorules", ".")):
                os.symlink(target, str(self.root / name), target_is_directory=target in {"shared", "."})
        except (OSError, NotImplementedError):
            self.skipTest("This account cannot create symbolic links")
        self.assertEqual(self.run_cli(self.root)[0], 0)
        self.assert_as_before()

    def test_look_alike_pages_never_count_toward_the_limit(self):
        self.old_guides()
        for index in range(clash_inputs.MAX_FILES + 2):
            self.put(f"docs/{index}/agent.md", "Run `npm ci`.\n")
            self.put(f"docs/{index}/qwen.md", "Run `npm ci`.\n")
        self.assertEqual(self.run_cli(self.root)[0], 0)
        self.assert_as_before()
        # The same holds for files that the selected agents do not read.
        for index in range(clash_inputs.MAX_FILES + 2):
            self.put(f"docs/{index}/AGENTS.md", "Be brief.\n")
        self.assert_as_before()
        self.assertEqual(self.run_cli(self.root)[0], 2)
        self.assertEqual(self.report("--agents", "cline")["status"], "no-comparable-pairs")
        self.assertEqual(self.report("--agents", "junie,claude")["status"], "incomplete")

    def test_too_many_entries_in_new_folders(self):
        """Listed in the guide. The entries of the folders that the scanner knows are counted once."""
        self.old_guides()
        for index in range(12):
            self.put(f".agents/{index}.txt")
        with patch.object(clash_inputs, "MAX_ENTRIES", 11):
            self.assertEqual(self.run_cli(self.root, run=old_main)[0], 0)
            code, out, _ = self.run_cli(self.root, "--format", "json")
            report = json.loads(out)
            self.assertEqual((code, len(report["files"]), report["pairs_reviewed"]), (2, 3, 3))
            self.assertEqual([s["path"] for s in report["skipped"]], ["."])
            self.assertIn("Guides of the added agents were left out", report["skipped"][0]["reason"])

    def test_ignored_folders_and_folders_named_like_a_guide(self):
        self.put("node_modules/.clinerules/a.md")
        self.put(".roo/rules/node_modules/a.md")
        self.put(".roo/rules/.hidden/a.md")
        with clash_agents.reading():
            self.assertEqual(clash_inputs.load_project(self.root), ({}, []))

    def test_a_single_clinerules_file_is_read(self):
        self.put(".clinerules", "Run `npm ci`.\n")
        self.put("AGENTS.md", "Never run `npm ci`.\n")
        report = self.report()
        self.assertEqual(report["agents"]["guides"][".clinerules"], ["roo", "zed"])
        self.assertEqual([c["confidence"] for c in report["candidates"]], ["strong"])
        self.assertEqual(self.report("--agents", "cline")["files"], ["AGENTS.md"])
        self.put(".clinerules", "\0")
        with clash_agents.reading():
            self.assertEqual([s["path"] for s in clash_inputs.load_project(self.root)[1]], [".clinerules"])
        with patch.object(clash_inputs, "MAX_TOTAL_BYTES", 21), clash_agents.reading():
            self.put(".clinerules", "Be brief.\n")
            self.assertIn("in total", clash_inputs.load_project(self.root)[1][0]["reason"])


class PairTests(Project):
    def gate(self, first, second, *args):
        with tempfile.TemporaryDirectory() as folder:
            self.put(first, "Run `npm test`.\n", root=Path(folder))
            self.put(second, "Never run `npm test`.\n", root=Path(folder))
            code, out, _ = self.run_cli(folder, "--fail-on", "strong", "--format", "json", *args)
            report = json.loads(out)
            return code, [c["confidence"] for c in report["candidates"]], report["excluded_by_scope"]

    def test_two_roo_modes_are_not_compared(self):
        for first, second in ((".roo/rules-code/a.md", ".roo/rules-architect/a.md"),
                              (".roorules-code", ".roo/rules-architect/a.md"), (".roorules-code", ".roorules-ask")):
            with self.subTest(first=first):
                self.assertEqual(self.gate(first, second, "--agents", "roo"), (2, [], 1))
                self.assertEqual(self.gate(first, second), (2, [], 1))
        for second in (".roo/rules-code/b.md", ".roo/rules/a.md", "AGENTS.md"):
            self.assertEqual(self.gate(".roo/rules-code/a.md", second), (1, ["strong"], 0))

    def test_one_agent_that_loads_one_of_two_guides(self):
        """Each pair is from the page of the agent. With several agents another one can read both."""
        for agent, first, second in (
            ("codex", "AGENTS.override.md", "AGENTS.md"), ("codex", "apps/AGENTS.override.md", "apps/AGENTS.md"),
            ("warp", "WARP.md", "AGENTS.md"), ("opencode", "AGENTS.md", "CLAUDE.md"),
            ("zed", ".rules", ".clinerules"), ("zed", "AGENTS.md", "GEMINI.md"),
            ("amp", "AGENTS.md", "CLAUDE.md"), ("amp", "apps/AGENTS.md", "apps/AGENT.md"),
            ("augment", "AGENTS.md", "CLAUDE.md"), ("firebase", ".idx/airules.md", "GEMINI.md"),
            ("firebase", "GEMINI.md", "AGENTS.md"), ("kilo", "AGENTS.md", "AGENT.md"),
            ("windsurf", ".devin/global_rules.md", ".windsurf/global_rules.md"),
            ("claude", "CLAUDE.md", "AGENTS.md"), ("claude", ".claude/CLAUDE.md", "AGENTS.md"),
            ("claude", "CLAUDE.md", ".claude/AGENTS.md"),
            ("claude", "apps/web/CLAUDE.md", "apps/web/AGENTS.md"),
            ("junie", ".junie/AGENTS.md", "AGENTS.md"), ("junie", ".junie/AGENTS.md", ".junie/rules/a.md"),
            ("junie", ".junie/AGENTS.md", ".junie/playbook.md"), ("junie", ".junie/AGENTS.md", ".junie/guidelines/a.md"),
            ("junie", "AGENTS.md", ".junie/guidelines.md"), ("junie", "AGENTS.md", ".junie/guidelines/a.md"),
            ("junie", ".junie/rules/a.md", ".junie/guidelines.md"),
            ("junie", ".junie/rules/a.md", ".junie/guidelines/a.md"),
            ("junie", ".junie/playbook.md", ".junie/guidelines.md"),
            ("junie", ".junie/playbook.md", ".junie/guidelines/a.md"),
            ("roo", ".roo/rules/a.md", ".roorules"), ("roo", ".roo/rules/sub/a.txt", ".clinerules"),
            ("roo", ".roo/rules-code/a.md", ".roorules-code"), ("roo", "AGENTS.md", "AGENT.md"),
        ):
            with self.subTest(agent=agent, first=first, second=second):
                self.assertEqual(self.gate(first, second, "--agents", agent), (0, ["review"], 0))
                self.assertEqual(self.gate(first, second), (1, ["strong"], 0))
                self.assertEqual(self.gate(first, second, "--agents", agent + ",qwen"), (1, ["strong"], 0))

    def test_two_guides_that_one_agent_loads_together_stay_strong(self):
        for agent, first, second in (
            ("claude", ".claude/rules/a.md", "AGENTS.md"), ("claude", ".claude/rules/a.md", "CLAUDE.md"),
            ("claude", "AGENTS.md", ".claude/AGENTS.md"), ("claude", "apps/AGENTS.md", "apps/.claude/rules/a.md"),
            ("junie", "AGENTS.md", ".junie/playbook.md"), ("junie", "AGENTS.md", ".junie/rules/a.md"),
            ("junie", ".junie/playbook.md", ".junie/rules/a.md"),
            ("roo", ".roo/rules/a.md", "AGENTS.md"), ("roo", ".roo/rules/a.md", ".roorules-code"),
            ("roo", ".roo/rules-code/a.md", ".roorules"), ("roo", ".roorules", ".clinerules"),
            ("amp", ".claude/rules/a.md", "AGENTS.md"), ("cursor", "CLAUDE.md", "AGENTS.md"),
            ("cursor", "CLAUDE.md", ".cursorrules"),
            ("goose", ".goosehints", "AGENTS.md"), ("windsurf", ".devin/rules/a.md", ".windsurf/rules/a.md"),
        ):
            with self.subTest(agent=agent, first=first, second=second):
                self.assertEqual(self.gate(first, second, "--agents", agent), (1, ["strong"], 0))

    def three(self, files, agent):
        with tempfile.TemporaryDirectory() as folder:
            for name, text in files.items():
                self.put(name, text, root=Path(folder))
            code, out, _ = self.run_cli(folder, "--fail-on", "strong", "--format", "json", "--agents", agent)
            return code, [c["confidence"] for c in json.loads(out)["candidates"]]

    def test_an_import_or_an_empty_guide_keeps_the_match_strong(self):
        run, never = "Run `npm test`.\n", "Never run `npm test`.\n"
        for agent, files in (
            ("claude", {"CLAUDE.md": "@AGENTS.md\n" + run, "AGENTS.md": never}),
            ("claude", {".claude/CLAUDE.md": "@../AGENTS.md\n" + run, "AGENTS.md": never}),
            ("claude", {"CLAUDE.md": "@docs/more.md\n" + run, "docs/more.md": "@../AGENTS.md\n", "AGENTS.md": never}),
            ("claude", {"CLAUDE.md": "@notes.txt\n" + run, "notes.txt": "@a.md\n", "a.md": "@AGENTS.md\n",
                        "AGENTS.md": never}),
            ("claude", {"CLAUDE.md": "@~/more.md\n" + run, "AGENTS.md": never}),
            ("claude", {"CLAUDE.md": "@/etc/more.md\n" + run, "AGENTS.md": never}),
            ("claude", {"CLAUDE.md": "@../more.md\n" + run, "AGENTS.md": never}),
            ("claude", {"CLAUDE.md": "@agents.md\n" + run, "AGENTS.md": never}),
            ("claude", {"CLAUDE.md": "@AGENTS.md#rules\n" + run, "AGENTS.md": never}),
            ("claude", {"CLAUDE.md": "@binary.md\n" + run, "binary.md": "\0", "AGENTS.md": never}),
            ("claude", {"CLAUDE.md": "@1.md\n" + run, **{f"{i}.md": f"@{i + 1}.md\n" for i in range(1, 6)},
                        "AGENTS.md": never}),
            ("amp", {"AGENTS.md": "See @docs/*.md\n" + run, "CLAUDE.md": never}),
            ("amp", {"AGENTS.md": "See @docs/x.md\n" + run, "docs/x.md": "@../CLAUDE.md\n", "CLAUDE.md": never}),
            ("antigravity", {"AGENTS.md": "@[Rule a](.agents/rules/a.md)\n" + run, ".agents/rules/a.md": never}),
            ("antigravity", {"AGENTS.md": "@[Doc](docs/x.md)\n" + run, "docs/x.md": "@[a](../.agents/rules/a.md)\n",
                             ".agents/rules/a.md": never}),
            ("claude", {"CLAUDE.md": "\n", ".claude/rules/a.md": run, "AGENTS.md": never}),
            ("amp", {"AGENTS.md": "See @CLAUDE.md\n" + run, "CLAUDE.md": never}),
            ("roo", {".roo/rules/a.md": "\n", ".roorules": run, "AGENTS.md": never}),
        ):
            with self.subTest(agent=agent, files=sorted(files)):
                self.assertEqual(self.three(files, agent), (1, ["strong"]))
        self.assertEqual(clash_agents.unused_guides("codex", {"AGENTS.override.md": "\n", "AGENTS.md": run}), {})
        # Claude Code looks above the folder too. A guide between the root and the folder settles nothing.
        self.assertEqual(clash_agents.unused_guides("claude", {"CLAUDE.md": run, "a/b/AGENTS.md": run}),
                         {"a/b/AGENTS.md": "CLAUDE.md"})
        self.assertEqual(clash_agents.unused_guides("claude", {"a/CLAUDE.md": run, "a/b/AGENTS.md": run}), {})
        # A guide that is left out because of a third guide stops nothing either.
        for agent, files in (
            ("junie", {".junie/AGENTS.md": "Be brief.\n", "AGENTS.md": run, ".junie/rules/a.md": never}),
            ("claude", {"CLAUDE.md": "Be brief.\n", "AGENTS.md": run, ".claude/rules/a.md": never}),
        ):
            self.assertEqual(self.three(files, agent), (0, ["review"]))

    def test_an_ordinary_mention_does_not_keep_the_match_strong(self):
        """The first text is the example on the Claude Code page. A named file is read, and nothing of it is shown."""
        run, never = "Run `npm test`.\n", "Never run `npm test`.\n"
        files = {"README.md": "MARKER_README and @docs/b.md\n", "docs/b.md": "@../README.md\n",
                 "package.json": '{"devDependencies": {"@types/node": "20.1"}}\n'}
        for text in ("See @README.md for project overview and @package.json for available npm commands.",
                     "Use @Injectable() on services.", "Pin @types/node@20.1 here.", "See @docs for more.",
                     "See @docs/missing.md."):
            for agent, first, second in (("claude", "CLAUDE.md", "AGENTS.md"), ("amp", "AGENTS.md", "CLAUDE.md"),
                                         ("antigravity", "AGENTS.md", ".agents/rules/a.md")):
                with self.subTest(text=text, agent=agent):
                    project = {**files, first: text + "\n" + run, second: never}
                    self.assertEqual(self.three(project, agent), (0, ["review"]))
                    self.assertEqual(self.three(project, agent + ",qwen"), (1, ["strong"]))
        for name, text in {**files, "CLAUDE.md": "See @README.md and @Injectable()\n" + run, "AGENTS.md": never}.items():
            self.put(name, text)
        code, out, _ = self.run_cli(self.root, "--agents", "claude", "--format", "json")
        self.assertEqual([n["kind"] for n in json.loads(out)["coverage_notes"]], ["claude-no-import"])
        self.assertNotIn("MARKER_README", out)
        # Without a root the function has no folder to look in, so a mention stays unknown.
        self.assertEqual(clash_agents.unused_guides("claude", {"CLAUDE.md": "@README.md\n", "AGENTS.md": run}), {})

    def test_root_only_still_traces_mentions(self):
        """The option limits which guides are reviewed. A file that a guide mentions is still read."""
        self.put("CLAUDE.md", "See @README.md\nRun `npm ci`.\n")
        self.put("AGENTS.md", "Never run `npm ci`.\n")
        for text, result in (("x\n", (0, ["review"])), ("@AGENTS.md\n", (1, ["strong"])),
                             ("@docs/more.md\n", (1, ["strong"]))):
            self.put("README.md", text)
            self.put("docs/more.md", "@../AGENTS.md\n")
            code, out, _ = self.run_cli(self.root, "--agents", "claude", "--root-only", "--fail-on", "strong",
                                        "--format", "json")
            report = json.loads(out)
            self.assertEqual((code, [c["confidence"] for c in report["candidates"]]), result, text)
            self.assertEqual(report["files"], ["AGENTS.md", "CLAUDE.md"])

    @unittest.skipIf(os.name == "nt", "Needs symbolic links")
    def test_a_mentioned_link_is_not_followed(self):
        self.put("AGENTS.md", "Never run `npm test`.\n")
        self.put("CLAUDE.md", "See @shared.md\nRun `npm test`.\n")
        os.symlink("AGENTS.md", str(self.root / "shared.md"))
        self.assertEqual(self.run_cli(self.root, "--agents", "claude", "--fail-on", "strong")[0], 1)

    def test_mentions_past_the_file_limit_stay_unknown(self):
        self.put("AGENTS.md")
        self.put("CLAUDE.md", "@a.md @b.md @c.md\nBe brief.\n")
        for name in ("a.md", "b.md", "c.md"):
            self.put(name)
        documents = {name: (self.root / name).read_text(encoding="utf-8") for name in ("AGENTS.md", "CLAUDE.md")}
        for limit, unused in ((3, {"AGENTS.md": "CLAUDE.md"}), (2, {})):
            with patch.object(clash_inputs, "MAX_FILES", limit):
                self.assertEqual(clash_agents.unused_guides("claude", documents, self.root), unused)

    def test_antigravity_drops_a_rule_without_a_known_trigger(self):
        run, never = "Run `npm test`.\n", "Never run `npm test`.\n"
        for path in (".agents/rules/a.md", ".agent/rules/a.md"):
            for header, result in (("", (0, ["review"])), ("---\ntrigger: alwaysOn\n---\n", (0, ["review"])),
                                   ("---\ntrigger: always_on\n---\n", (1, ["strong"]))):
                with self.subTest(path=path, header=header):
                    self.assertEqual(self.three({"AGENTS.md": run, path: header + never}, "antigravity"), result)
        # Without --agents another tool can read the file.
        self.assertEqual(self.gate("AGENTS.md", ".agents/rules/a.md"), (1, ["strong"], 0))

    def test_grok_ignores_the_header_of_claude_rules(self):
        def scan(first, second, agent):
            with tempfile.TemporaryDirectory() as folder:
                for (name, text), body in zip((first, second), ("Run `npm ci`.\n", "Never run `npm ci`.\n")):
                    self.put(name, text + body, root=Path(folder))
                code, out, _ = self.run_cli(folder, "--agents", agent, "--fail-on", "strong", "--format", "json")
                report = json.loads(out)
                return code, [c["confidence"] for c in report["candidates"]], report["excluded_by_scope"]

        a = (".claude/rules/a.md", '---\npaths: "**/*.ts"\n---\n')
        b = (".claude/rules/b.md", '---\npaths: "**/*.py"\n---\n')
        self.assertEqual(scan(a, b, "grok"), (1, ["strong"], 0))
        self.assertEqual(scan(a, ("AGENTS.md", ""), "grok"), (1, ["strong"], 0))
        for agent in ("claude", "claude,grok", "all"):
            self.assertEqual(scan(a, b, agent), (2, [], 1))
        on, off = "alwaysApply: true\n---\n", "alwaysApply: false\n---\n"
        c, d = "---\nglobs: '**/*.ts'\n", "---\nglobs: '**/*.py'\n"
        self.assertEqual(scan((".cursor/rules/a.mdc", c + on), (".cursor/rules/b.mdc", d + on), "grok"),
                         (1, ["strong"], 0))
        self.assertEqual(scan((".cursor/rules/a.mdc", c + off), (".cursor/rules/b.mdc", d + on), "grok"),
                         (0, ["review"], 0))
        self.assertEqual(scan((".cursor/rules/a.mdc", c + off), (".cursor/rules/b.mdc", d + off), "grok"), (2, [], 1))

    def test_openhands_never_loads_the_files_of_two_model_families(self):
        self.assertEqual(self.gate("CLAUDE.md", "GEMINI.md", "--agents", "openhands"), (0, ["review"], 0))
        for name in ("CLAUDE.md", "GEMINI.md"):
            self.assertEqual(self.gate(name, "AGENTS.md", "--agents", "openhands"), (1, ["strong"], 0))
        for agents in ("openhands,codex", "copilot", "all"):
            self.assertEqual(self.gate("CLAUDE.md", "GEMINI.md", "--agents", agents), (1, ["strong"], 0))

    def test_guide_lists_the_agents_whose_order_is_known(self):
        text = (ROOT / "docs/agent-files.md").read_text(encoding="utf-8")
        listed = re.search(r"knows this for these agents: ([^.]*)\.", text)[1]
        known = {name for name, *_ in clash_agents._ORDER} | {"claude", "antigravity", "openhands"}
        self.assertEqual(sorted(re.findall(r"`([a-z]+)`", listed)), sorted(known))
        self.assertIn("For every other agent, two guides of that agent are compared as if both load.", text)


class NoteTests(Project):
    def notes(self, *args):
        return [(n["kind"], n["path"], n["target"]) for n in self.report(*args)["coverage_notes"]
                if n["kind"].startswith("agent-")]

    def test_order_notes_need_the_file_of_that_agent(self):
        self.put("AGENTS.md")
        self.put("CLAUDE.md")
        self.assertEqual(self.notes(), [])
        self.assertEqual(self.notes("--agents", "opencode"), [("agent-first-match", "AGENTS.md", "CLAUDE.md")])
        self.assertEqual(self.notes("--agents", "claude"), [])

    def test_stated_order_of_each_agent(self):
        for first, second in (("AGENTS.override.md", "AGENTS.md"), ("WARP.md", "AGENTS.md"), (".rules", "AGENTS.md"),
                              (".junie/AGENTS.md", "AGENTS.md"), ("AGENTS.md", ".junie/guidelines.md"),
                              (".idx/airules.md", "GEMINI.md"), (".roo/rules/a.md", ".roorules"),
                              (".devin/global_rules.md", ".windsurf/global_rules.md")):
            with self.subTest(first=first), tempfile.TemporaryDirectory() as folder:
                self.put(first, root=Path(folder))
                self.put(second, root=Path(folder))
                notes = json.loads(self.run_cli(folder, "--format", "json")[1])["coverage_notes"]
                self.assertEqual([(n["kind"], n["path"], n["target"]) for n in notes],
                                 [("agent-first-match", first, second)])

    def test_order_applies_inside_one_folder(self):
        self.put("WARP.md")
        self.put("apps/AGENTS.md")
        self.assertEqual(self.notes(), [])

    def test_root_only_guides_in_a_subfolder(self):
        self.put("AGENTS.md")
        self.put("replit.md")
        for path, agent in (("apps/web/.kiro/steering/a.md", "kiro"), ("apps/web/.roorules", "roo"),
                            ("apps/web/.clinerules/a.md", "cline")):
            with self.subTest(path=path):
                target = self.put(path, "Use Node.js 20.\n")
                note = [("agent-root-only", path, None)]
                self.assertEqual(self.notes(), note)
                self.assertIn(path, self.report()["files"])
                # With --agents the guide is left out, and the note says so.
                report = self.report("--agents", agent)
                self.assertEqual(report["files"], ["AGENTS.md"])
                self.assertEqual(self.notes("--agents", agent), note)
                self.assertIn("was not read", report["coverage_notes"][0]["message"])
                self.assertEqual(self.notes("--agents", "codex"), [])
                page = self.root / (agent + ".html")
                self.run_cli(self.root, "--agents", agent, "--html", page)
                self.assertIn("Guides in a subfolder that were not read", page.read_text(encoding="utf-8"))
                target.unlink()

    def test_agents_that_read_the_root_only_are_not_named_for_a_subfolder(self):
        self.put("AGENTS.md")
        self.put("apps/web/AGENTS.md", "Use Node.js 20.\n")
        for agent in ("jules", "cline", "junie", "roo", "openhands", "firebase", "zed"):
            with self.subTest(agent=agent):
                self.assertIn(agent, clash_agents.readers("AGENTS.md"))
                self.assertNotIn(agent, clash_agents.readers("apps/web/AGENTS.md"))
                self.assertEqual(self.report("--agents", agent)["files"], ["AGENTS.md"])
        for agent in ("codex", "trae", "copilot"):
            self.assertIn(agent, clash_agents.readers("apps/web/AGENTS.md"))

    def test_a_selection_shows_no_note_about_another_agent(self):
        """The two scanner notes describe Claude Code and Codex. The others name their own agent."""
        self.put("AGENTS.md", "Use Node.js 18.\n")
        self.put("CLAUDE.md", "Use Node.js 20.\n")
        for name in (".rules", "WARP.md", "AGENTS.override.md", ".agents/rules/a.md", "apps/.kiro/steering/a.md"):
            self.put(name)
        owner = {"claude-no-import": "claude", "claude-import-unresolved": "claude", "codex-no-auto-load": "codex"}
        titles = {agent.title: agent.id for agent in clash_agents.AGENTS}

        def about(note):
            return owner.get(note["kind"]) or next(i for title, i in titles.items() if title in note["message"])

        everything = {about(note) for note in self.report()["coverage_notes"]}
        self.assertEqual(everything, {"claude", "codex", "zed", "warp", "antigravity", "kiro"})
        for agent in CASES:
            with self.subTest(agent=agent):
                report = self.report("--agents", agent)
                notes = report["coverage_notes"]
                self.assertLessEqual({about(note) for note in notes}, {agent})
                self.assertEqual(agent in {about(note) for note in notes},
                                 agent in everything | {"opencode", "augment", "amp"})
                self.assertLessEqual({name for names in report["agents"]["guides"].values() for name in names}, {agent})
                counts = self.run_cli(self.root, "--agents", agent, "--counts-only")[1]
                self.assertIn(f"Coverage notes: {len(notes)}.", counts)
        self.put("CLAUDE.md", "@AGENTS.md\nUse Node.js 20.\n")
        self.assertEqual(len(self.report("--agents", "claude")["guide_imports"]), 1)
        self.assertEqual(self.report("--agents", "opencode")["guide_imports"], [])

    def test_antigravity_needs_a_trigger(self):
        self.put(".agents/rules/plain.md")
        self.put(".agents/rules/good.md", "---\ntrigger: always_on\n---\nUse Node.js 18.\n")
        self.put(".agents/rules/page.md", "---\ntrigger: model_decision # Required: always_on | model_decision | glob"
                 ' | manual\ndescription: "..." # Required for model_decision\n---\nUse Node.js 18.\n')
        self.put(".agents/rules/unclear.md", "---\ntrigger: [glob]\n---\nUse Node.js 18.\n")
        self.put(".agents/rules/wrong.md", "---\ntrigger: alwaysOn\n---\nUse Node.js 18.\n")
        self.assertEqual(self.notes(), [("agent-rule-discarded", ".agents/rules/plain.md", None),
                                        ("agent-rule-discarded", ".agents/rules/wrong.md", None)])

    def test_scanner_notes_do_not_describe_copies_in_agent_folders(self):
        self.put(".factory/AGENTS.md", "Rule one.\n")
        self.put(".factory/CLAUDE.md", "Rule two.\n")
        self.assertEqual(self.report()["coverage_notes"], [])

    def test_html_accepts_notes_and_names_the_agents(self):
        self.put("AGENTS.override.md")
        self.put("AGENTS.md", "Use Node.js 20.\n")
        target = self.root / "report.html"
        self.assertEqual(self.run_cli(self.root, "--html", target)[0], 0)
        page = target.read_text(encoding="utf-8")
        self.assertIn("Guides by agent", page)
        self.assertIn("AGENTS.override.md (OpenAI Codex)", page)


class OptionTests(Project):
    def test_list_agents(self):
        code, out, err = self.run_cli("--list-agents")
        self.assertEqual((code, err), (0, ""))
        for agent in clash_agents.AGENTS:
            self.assertIn(agent.page, out)
        code, out, _ = self.run_cli("--list-agents", "--format", "json")
        self.assertEqual([row["agent"] for row in json.loads(out)], sorted(clash_agents.BY_ID))
        self.assertEqual(self.run_cli("--list-agents", str(self.root))[0], 2)

    def test_agents_limits_the_review(self):
        for name in ("AGENTS.md", "CLAUDE.md", ".clinerules/a.md", ".kiro/steering/a.md"):
            self.put(name)
        self.assertEqual(self.report("--agents", "cline")["files"], [".clinerules/a.md", "AGENTS.md"])
        self.assertEqual(self.report("--agents", "Claude-Code, kiro")["files"],
                         [".kiro/steering/a.md", "AGENTS.md", "CLAUDE.md"])
        self.assertEqual(self.report("--agents", "all"), self.report())
        self.assertEqual(self.report("--agents", "kiro", "--root-only")["files"], ["AGENTS.md"])

    def test_changed_since_notices_new_files(self):
        def git(*args):
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c",
                            "commit.gpgsign=false", *args], cwd=str(self.root), check=True, capture_output=True)

        self.put("AGENTS.md", "Never run `npm ci`.\n")
        self.put(".clinerules/a.md", "Be brief.\n")
        self.put(".clinerules/workflows/w.md", "Be brief.\n")
        git("init", "-q")
        git("add", "-A")
        git("commit", "-qm", "one")
        self.put(".clinerules/a.md", "Run `npm ci`.\n")
        self.put(".clinerules/workflows/w.md", "Be kind.\n")
        report = self.report("--changed-since", "HEAD")
        self.assertEqual(report["changed_policies"], [".clinerules/a.md"])
        self.assertEqual([c["confidence"] for c in report["candidates"]], ["strong"])
        self.assertEqual(self.report("--changed-since", "HEAD", "--agents", "kiro")["changed_policies"], [])

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
                        *args], cwd=str(self.root), check=True, capture_output=True)

    def test_changed_since_without_a_new_guide(self):
        """Listed in the guide: a new guide that was deleted is a change. A link or a folder is none."""
        self.put("AGENTS.md", "Use Node.js 20.\n")
        self.put("CLAUDE.md", "Use Node.js 20.\n")
        self.put("shared/a.md")
        self.put("docs/agent.md")
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-qm", "one")
        self.put(".rules/a.txt")
        self.put("docs/agent.md", "An ordinary page.\n")
        try:
            os.symlink("AGENTS.md", str(self.root / "QWEN.md"))
            os.symlink("shared", str(self.root / ".agents"), target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("This account cannot create symbolic links")
        for args in ((), ("--format", "json"), ("--fail-on", "any")):
            args = ("--changed-since", "HEAD", *args)
            self.assertEqual(self.run_cli(self.root, *args), self.run_cli(self.root, *args, run=old_main))
        self.put(".clinerules/a.md")
        self.git("add", "-A")
        self.git("commit", "-qm", "two")
        (self.root / ".clinerules/a.md").unlink()
        old = self.run_cli(self.root, "--changed-since", "HEAD", run=old_main)
        code, out, _ = self.run_cli(self.root, "--changed-since", "HEAD", "--format", "json")
        report = json.loads(out)
        self.assertEqual((old[0], code), (0, 0))
        self.assertEqual((report["changed_policies"], report["absent_or_unreadable"]),
                         ([".clinerules/a.md"], [".clinerules/a.md"]))
        _, _, skipped = self.lines("HEAD")
        self.assertEqual([s["path"] for s in skipped], [".clinerules/a.md"])

    def test_changed_since_after_a_link_with_a_new_name_was_deleted(self):
        """Git knows that the entry was a link. Main lists nothing, and so does this."""
        self.put("AGENTS.md", "Use Node.js 20.\n")
        self.put("CLAUDE.md", "Use Node.js 20.\n")
        (self.root / "apps").mkdir()
        try:
            for name in ("WARP.md", "AGENT.md", "apps/WARP.md"):
                os.symlink("AGENTS.md", str(self.root / name))
        except (OSError, NotImplementedError):
            self.skipTest("This account cannot create symbolic links")
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-qm", "one")
        for name in ("WARP.md", "AGENT.md", "apps/WARP.md"):
            (self.root / name).unlink()
        for args in ((), ("--format", "json"), ("--fail-on", "any")):
            args = ("--changed-since", "HEAD", *args)
            self.assertEqual(self.run_cli(self.root, *args), self.run_cli(self.root, *args, run=old_main))
        self.assertEqual(self.lines("HEAD")[2], [])
        self.put("apps/QWEN.md")
        self.git("add", "-A")
        self.git("commit", "-qm", "two")
        (self.root / "apps/QWEN.md").unlink()
        self.assertEqual(self.report("--changed-since", "HEAD")["changed_policies"], ["apps/QWEN.md"])
        self.assertEqual([s["path"] for s in self.lines("HEAD")[2]], ["apps/QWEN.md"])
        # The same holds for a project inside a larger repository.
        self.put("apps/AGENTS.md")
        _, out, _ = self.run_cli(self.root / "apps", "--changed-since", "HEAD", "--format", "json")
        self.assertEqual(json.loads(out)["changed_policies"], ["AGENTS.md", "QWEN.md"])

    @unittest.skipIf(os.name == "nt" or getattr(os, "geteuid", lambda: 0)() == 0, "Needs folder permissions")
    def test_changed_since_with_a_tracked_folder_that_cannot_be_read(self):
        self.put("AGENTS.md", "Use Node.js 20.\n")
        self.put("CLAUDE.md", "Use Node.js 20.\n")
        self.put(".agents/rules/a.md")
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-qm", "one")
        (self.root / ".agents").chmod(0)
        self.addCleanup((self.root / ".agents").chmod, 0o700)
        for args in ((), ("--format", "json"), ("--fail-on", "any")):
            args = ("--changed-since", "HEAD", *args)
            self.assertEqual(self.run_cli(self.root, *args), self.run_cli(self.root, *args, run=old_main))
        self.assertEqual(self.lines("HEAD")[2], [])
        self.assertEqual(self.run_cli(self.root, "--changed-since", "HEAD", "--agents", "antigravity")[0], 2)

    def lines(self, base):
        with clash_agents.reading():
            return clash_inputs.changed_lines(self.root, base, clash_inputs.load_project(self.root)[0])

    def test_root_only_keeps_its_meaning(self):
        for name in ("AGENTS.md", "CLAUDE.md", ".clinerules/a.md"):
            self.put(name)
        self.assertEqual(self.run_cli(self.root, "--root-only"),
                         self.run_cli(self.root, "--root-only", run=old_main))

    def test_wrong_use_is_refused_before_a_scan(self):
        for args in (("--agents", "nobody"), ("--agents", ""), ("--agents", "aider"),
                     ("--agents", "cline", "--pair", "a", "b"), ("--agents", "cline", "--pai", "a", "b")):
            with self.subTest(args=args), patch.object(review, "main", side_effect=AssertionError):
                code, out, err = self.run_cli(*args)
                self.assertEqual((code, out), (2, ""))
                self.assertIn("error:", err)

    def test_help_keeps_the_present_text_and_adds_the_options(self):
        code, old, _ = self.run_cli("--help", run=old_main)
        new_code, new, _ = self.run_cli("--help")
        self.assertEqual((code, new_code), (0, 0))
        self.assertTrue(new.startswith(old))
        for option in ("--list-agents", "--agents", "--sarif", "--gitlab", "--path-prefix", "--counts-only"):
            self.assertIn(option, new[len(old):])

    def test_counts_only_has_no_path_and_no_text(self):
        self.put("private-name/AGENTS.md", "Never run `npm ci`.\n")
        self.put("private-name/CLAUDE.md", "Run `npm ci`.\n")
        code, out, err = self.run_cli(self.root, "--counts-only", "--fail-on", "strong")
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(out.splitlines()[0][:23], "Context Clash complete.")
        self.assertEqual(len(out.splitlines()), 1)
        for word in ("private-name", "npm", "AGENTS"):
            self.assertNotIn(word, out)
        self.assertEqual(self.run_cli(self.root, "--counts-only", "--format", "json")[0], 2)

    def test_project_without_new_files_is_unchanged(self):
        for name in OLD:
            self.put(name, "Never run `npm ci`.\n" if "AGENTS" in name else "Run `npm ci`.\n")
        self.put("CLAUDE.local.md", "Personal.\n")
        for args in ((), ("--format", "json"), ("--root-only",), ("--broad",), ("--fail-on", "any"), ("--fail-on",)):
            with self.subTest(args=args):
                self.assertEqual(self.run_cli(self.root, *args), self.run_cli(self.root, *args, run=old_main))
        old, new = self.root / "old.html", self.root / "new.html"
        self.run_cli(self.root, "--html", old, run=old_main)
        self.run_cli(self.root, "--html", new)
        self.assertEqual(old.read_bytes(), new.read_bytes())


if __name__ == "__main__":
    unittest.main()
