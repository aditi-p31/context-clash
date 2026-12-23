"""Check the agent table, discovery, scope, notes and options against synthetic projects."""

import contextlib
import fnmatch
import io
import itertools
import json
import os
import random
import re
import shutil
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
import clash_sarif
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


EVERY = tuple(agent.id for agent in clash_agents.AGENTS if agent.reads)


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
                 "docs/agent-files-reference.md", "docs/sarif-reference.md",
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
        text = (ROOT / "docs/agent-files-reference.md").read_text(encoding="utf-8")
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


    def test_no_long_name_leads_to_two_rows(self):
        names = [name for names in clash_agents.LONG_NAMES.values() for name in names]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(set(names) & set(clash_agents.BY_ID), set())
        self.assertEqual(set(clash_agents.LONG_NAMES), set(clash_agents.BY_ID))
        for agent, long_names in clash_agents.LONG_NAMES.items():
            for name in long_names:
                self.assertEqual((name, clash_agents.ALIASES[name]), (name.strip().lower(), agent))
        for agent in clash_agents.AGENTS:
            product = agent.title.split(" (")[0].lower().replace(" ", "-")
            self.assertEqual(clash_agents.ALIASES.get(product, product), agent.id)
        for name, agent in (("openai-codex", "codex"), ("augment-code", "augment"), ("Claude-Code", "claude"),
                            ("github-copilot", "copilot"), ("xai-grok-build", "grok"), ("jetbrains-junie", "junie")):
            self.assertEqual(clash_agents.parse_agents(name), (agent,))

    def test_both_guides_start_with_the_checkout(self):
        for name, first in (("agent-files-reference.md", "python3 clash_options.py --list-agents"),
                            ("sarif-reference.md", "python3 clash_options.py /path/to/project --sarif context-clash.sarif")):
            text = (ROOT / "docs" / name).read_text(encoding="utf-8")
            blocks = re.findall(r"(?ms)^```sh\n(.*?)^```", text)
            self.assertEqual(blocks[0], "git clone https://github.com/aditi-p31/context-clash.git\ncd context-clash\n")
            self.assertTrue(blocks[1].startswith(first))
            self.assertIn("These two lines go away when the installed command has the options.", text)

    def test_the_short_guide_shows_what_the_command_prints(self):
        text = (ROOT / "docs/agent-files.md").read_text(encoding="utf-8")
        self.assertIn(f"# Check the guides of {sum(bool(a.reads) for a in clash_agents.AGENTS)} coding agents\n", text)
        self.assertIn(f"read on {clash_agents.VERIFIED}.", text)
        self.put("AGENTS.md", "# Setup\n\nAlways use pnpm for dependencies.\n")
        self.put(".clinerules/setup.md", "# Cline rules\n\nThis project requires yarn.\n")
        out = self.run_cli(self.root)[1]
        for line in re.search(r"(?ms)^```text\n(.*?)^```", text)[1].splitlines():
            if line != "...":
                self.assertIn(line + "\n", out)
        self.assertIn("Loads both guides: Cline.", self.run_cli(self.root, "--agents", "cline,codex")[1])
        self.assertLess(len(text.split()), 450)
        short = (ROOT / "docs/sarif.md").read_text(encoding="utf-8")
        self.assertLess(len(short.split()), 450)
        # The short workflow is the long one without the gate.
        full = (ROOT / "docs/sarif-reference.md").read_text(encoding="utf-8")
        flow = re.search(r"(?ms)^```yaml\n(name: .*?)^```", full)[1].replace("          fail-on: strong\n", "")
        self.assertIn(flow, short)

    def test_the_guide_does_not_promise_too_much(self):
        text = (ROOT / "docs/agent-files-reference.md").read_text(encoding="utf-8")
        self.assertNotIn("nothing changes for existing users", text)
        self.assertIn("The reading of headers in the files of the original five families does not change. More guides "
                      "are read, so a project with new guides can get new findings.", text)
        # The page of Google Antigravity speaks of two plain guides, not of rule files.
        self.assertIn("fails open, but only about `AGENTS.md` and `GEMINI.md`. For a rule file it says only that a "
                      "missing header or an unknown trigger discards the file.", text)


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
                    self.assertEqual(scan(name, always, "--agents", "all"), (1, ["strong"], 0))
        # Without --agents the old folder keeps the scope that the scanner gives it.
        name, always = self.ALWAYS[0][1:3]
        before = scan(name, always, run=old_main)
        self.assertEqual(before, (0, [], 1))
        self.assertEqual(scan(name, always), before)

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
                    # Every agent by name is as loud as the loudest of them. Grok Build ignores the first header.
                    own = (name, header) in ((cursor, globs), (copilot, apply_to))
                    self.assertEqual(scan(name, header, header, "--agents", "all"),
                                     strong if name == claude else excluded if own else review)

    def test_a_header_in_a_plain_guide_still_limits_scope(self):
        """Without --agents, as on main. No page of an agent names such a key for a plain guide."""
        self.put("AGENTS.md", "---\nglobs: '**/*.ts'\n---\nRun `npm ci`.\n")
        self.put("GEMINI.md", "---\nglobs: '**/*.py'\n---\nNever run `npm ci`.\n")
        self.put("w/AGENTS.md", "Be brief.\n")
        report = self.report()
        self.assertEqual((report["candidates"], report["excluded_by_scope"]), ([], 1))
        # The Antigravity page calls these files continuously active. The Qodo page says nothing about a header.
        for agents, found in (("antigravity", ["strong"]), ("qodo", ["review"]), ("qodo,antigravity", ["strong"]),
                              ("all", ["strong"])):
            report = self.report("--agents", agents)
            self.assertEqual(([c["confidence"] for c in report["candidates"]], report["excluded_by_scope"]), (found, 0))

    def test_one_always_active_rule_and_a_plain_guide_can_be_strong(self):
        self.put(".cursor/rules/a.mdc", "---\nglobs: '**/*.ts'\nalwaysApply: true\n---\nRun `npm ci`.\n")
        self.put("AGENTS.md", "Never run `npm ci`.\n")
        for agents, found in (("cursor", "strong"), ("windsurf", "strong"), ("cursor,windsurf", "strong"),
                              ("all", "strong")):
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
        # Someone who names an agent gets no "complete" for a guide of this agent that was not read.
        self.put("AGENTS.md", root=project)
        self.put("CLAUDE.md", root=project)
        for agents, paths in (("cline,claude", [".clinerules/a.md"]), ("kiro,claude", [".kiro/steering"]),
                              ("codex,claude", []), ("all", [".clinerules/a.md", ".kiro/steering", ".windsurf"])):
            code, out, _ = self.run_cli(project, "--agents", agents, "--format", "json")
            report = json.loads(out)
            self.assertEqual((code, report["status"]), (2, "incomplete") if paths else (0, "complete"))
            self.assertEqual([entry["path"] for entry in report["skipped"]], paths)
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

    def state(self, agents, *more):
        """Return the exit code of the gate, the status, and the places that the scan could not read."""
        code, out, _ = self.run_cli(self.root, *(("--agents", agents) if agents else ()), "--fail-on", "strong",
                                    "--format", "json", *more)
        report = json.loads(out)
        return code, report["status"], [entry["path"] for entry in report["skipped"]]

    def test_a_subfolder_that_the_scan_passes_over_is_never_complete(self):
        """Each rule folder whose page names subfolders. The strong conflict is in a subfolder that is not read."""
        rows = {(folder, name, agent.id) for agent in clash_agents.AGENTS for pattern in agent.reads
                for folder, name, nested, _ in [clash_agents._split(pattern)] if nested}
        self.assertEqual({agent for _, _, agent in rows},
                         {"augment", "claude", "copilot", "cursor", "kiro", "roo", "trae"})
        everything = self.root
        for number, (folder, name, agent) in enumerate(sorted(rows)):
            folder, end = folder.replace("*", "code"), name[1:]
            for part in ("linked", "build", "vendor", "node_modules", ".shared", ".x" + end):
                with self.subTest(folder=folder, part=part, agent=agent):
                    self.root = everything / f"{number}-{part}"
                    self.put("AGENTS.md", "Run `npm ci`.\n")
                    self.put(folder + "/own" + end, "Be brief.\n")
                    path = self.root / folder / part
                    if part == "linked":
                        self.put("shared/x" + end, "Never run `npm ci`.\n")
                        try:
                            os.symlink(os.path.relpath(str(self.root / "shared"), str(path.parent)), str(path),
                                       target_is_directory=True)
                        except (OSError, NotImplementedError):
                            self.skipTest("This account cannot create symbolic links")
                    else:
                        self.put(f"{folder}/{part}" + ("" if part.endswith(end) else "/x" + end), "Never run `npm ci`.\n")
                    for agents in (agent, agent + ",codex", "all"):
                        self.assertEqual(self.state(agents), (2, "incomplete", [f"{folder}/{part}"]))
                    # Nothing changes for an agent that does not read this folder, and without named agents.
                    self.assertEqual(self.state("codex"), (2, "no-comparable-pairs", []))
                    if folder != ".trae/rules" or part != "linked":
                        self.assertEqual(self.report()["coverage_notes"], [])
                    self.assertEqual(self.state(""), (0, "complete", []))
                    # The same file under a name that the scan reads is a strong conflict.
                    plain = path.with_name("plain" + (end if part.endswith(end) else ""))
                    if part == "linked":
                        path.unlink()
                        path = self.root / "shared"
                    path.rename(plain)
                    self.assertEqual(self.state(agent), (1, "complete", []))
                    # A folder without a guide is no gap.
                    plain.rename(self.root / "away")
                    self.put(folder + "/build/notes.rst")
                    self.put(folder + "/.git/x" + end)
                    self.put(folder + "/.DS_Store")
                    self.assertEqual(self.state(agent), (0, "complete", []))
        text = (ROOT / "docs/agent-files-reference.md").read_text(encoding="utf-8").partition("**Names that are passed over")[2]
        for name in clash_inputs._IGNORE:
            self.assertIn(f"`{name}`", text.partition("\n")[0])

    def test_a_flat_rule_folder_has_no_subfolder_to_miss(self):
        self.put("AGENTS.md", "Run `npm ci`.\n")
        for name in (".clinerules/build/x.md", ".clinerules/.y/x.md", ".claude/rules/build/x.md", ".trae/rules/a/b/c/build/x.md"):
            self.put(name, "Never run `npm ci`.\n")
        for name in (".clinerules/own.md", ".claude/rules/own.md", ".trae/rules/own.md"):
            self.put(name, "Be brief.\n")
        # Amp reads the files directly in .claude/rules, and Trae three levels of subfolders.
        for agents in ("cline", "amp", "trae", "cline,amp,trae"):
            self.assertEqual(self.state(agents), (0, "complete", []))
        self.put(".clinerules/.x.md", "Never run `npm ci`.\n")
        self.assertEqual(self.state("cline"), (2, "incomplete", [".clinerules/.x.md"]))
        self.assertEqual(self.state("amp,claude"), (2, "incomplete", [".claude/rules/build"]))

    def test_a_folder_named_like_the_guide_of_another_agent_is_entered(self):
        self.put("AGENTS.md", "Run `npm ci`.\n")
        self.put("CLAUDE.md/AGENTS.md", "Never run `npm ci`.\n")
        self.assertEqual(self.report("--agents", "codex")["files"], ["AGENTS.md", "CLAUDE.md/AGENTS.md"])
        for agents in ("claude", "claude,codex", "all", ""):
            self.assertEqual(self.state(agents), (2, "incomplete", ["CLAUDE.md"]))

    def test_a_link_is_no_gap_only_if_its_target_stands_in_for_it(self):
        ts, py = ('---\npaths: "**/*.%s"\n---\n' % end for end in ("ts", "py"))
        run, never, brief = "Run `npm ci`.\n", "Never run `npm ci`.\n", "Be brief.\n"
        everything, incomplete = self.root, []
        for number, (files, link, target, agents, gate) in enumerate((
            # Kiro does not know the key paths, so it loads both rules of Cline.
            ({".clinerules/a.md": ts + run, ".clinerules/b.md": py + never, "AGENTS.md": brief},
             ".kiro/steering", "../.clinerules", ("kiro", "cline,kiro", "all"), 1),
            ({".claude/rules/a.md": ts + run, "AGENTS.md": never},
             ".kiro/steering/a.md", "../../.claude/rules/a.md", ("kiro", "claude,kiro", "all"), 1),
            # The guide of another folder.
            ({"AGENTS.md": brief, "apps/AGENTS.md": run, "pkg/AGENTS.md": never},
             "pkg/.goosehints", "../apps/AGENTS.md", ("goose", "codex,goose", "all"), 1),
            # Zed uses the first file of its list, so .rules takes the place of .cursorrules.
            ({"AGENTS.md": never, ".cursorrules": brief, ".amazonq/rules/a.md": run},
             ".rules", "AGENTS.md", ("zed", "amazonq,zed", "all"), 1),
            # Grok Build loads the rule always, but Claude Code reads the target for some files only.
            ({".claude/rules/a.md": ts + run, ".claude/CLAUDE.md": never, "AGENTS.md": brief},
             ".grok/rules/a.md", "../../.claude/rules/a.md", ("claude,grok", "all"), 1),
            # Warp does not read the override, so nobody has compared it for Warp.
            ({"AGENTS.override.md": run, "AGENTS.md": brief}, "WARP.md", "AGENTS.override.md", ("warp", "codex,warp"), 0),
            ({"AGENTS.md": run, "CLAUDE.md": brief}, "QWEN.md", "AGENTS.md", ("qwen", "codex,qwen", "all"), 0),
            # In these the target stands in. Each agent that reads the link reads the target in the same way.
            ({"AGENTS.md": run, "CLAUDE.md": never}, "WARP.md", "AGENTS.md", ("all", "claude,codex,warp"), None),
            ({"AGENTS.md": run, "CLAUDE.md": brief}, "AGENT.md", "AGENTS.md", ("all", "amp", "roo,zed,amp"), None),
            ({"AGENTS.md": run, "CLAUDE.md": brief}, ".windsurfrules", "AGENTS.md", ("all", "windsurf", "zed,cline,qodo"), None),
            ({".clinerules/a.md": ts + run, "AGENTS.md": brief}, ".cline/rules", "../.clinerules", ("cline", "all"), None),
            ({".claude/rules/a.md": ts + run, "AGENTS.md": brief}, ".grok/rules", "../.claude/rules", ("grok",), None),
        )):
            self.root = everything / str(number)
            for name, text in files.items():
                self.put(name, text)
            path = self.root / link
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.symlink(target, str(path), target_is_directory=not target.endswith(".md"))
            except (OSError, NotImplementedError):
                self.skipTest("This account cannot create symbolic links")
            for agents in agents:
                with self.subTest(link=link, target=target, agents=agents):
                    code, status, skipped = self.state(agents)
                    self.assertEqual((status, skipped), ("complete", []) if gate is None else ("incomplete", [link]))
                    self.assertNotEqual(code, 0 if gate else None)
                    incomplete += [agents] if skipped else []
            if gate:
                # A copy in place of the link shows what was hidden.
                source = path.resolve()
                path.unlink()
                (shutil.copytree if source.is_dir() else shutil.copyfile)(str(source), str(path))
                self.assertEqual(self.state(agents), (1, "complete", []))
        self.assertGreater(len(incomplete), 10)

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

    def test_a_link_in_a_circle_hides_no_other_guide(self):
        names = [".clinerules/a.md", ".goosehints", ".kiro/steering/a.md", ".roorules", ".rules", "AGENT.md", "replit.md"]
        for name in ("AGENTS.md", "CLAUDE.md", *names):
            self.put(name, "Be brief.\n")
        try:
            for name in ("WARP.md", "QWEN.md", ".windsurf"):
                os.symlink(name, str(self.root / name))
        except (OSError, NotImplementedError):
            self.skipTest("This account cannot create symbolic links")
        for args in ((), ("--agents", "all")):
            report = self.report(*args)
            self.assertEqual((report["files"], report["status"]), (sorted(["AGENTS.md", "CLAUDE.md", *names]), "complete"))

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


# The keys that limit a rule, restated from the pages in the simplest form. The property tests hold the
# tool against this table and against real file names, not against its own functions.
def limiting_keys(agent, path, fields):
    """Return the keys with patterns that limit this file for this agent, or nothing."""
    folder = path[path.rindex("/.") + 1 if "/." in path else 0:].rpartition("/")[0]
    keys = []
    if folder == ".claude/rules":
        keys = {"claude": ["paths"], "amp": ["paths", "globs"]}.get(agent, [])
    elif folder in (".clinerules", ".cline/rules") and agent == "cline":
        keys = ["paths"]
    elif folder == ".github/instructions":
        keys = ["applyTo"]
    elif folder == ".cursor/rules" and fields.get("alwaysApply") != "true":
        keys = ["globs"]
    elif folder == ".kiro/steering" and fields.get("inclusion") == "fileMatch":
        keys = ["fileMatchPattern"]
    elif folder in (".windsurf/rules", ".devin/rules") and fields.get("trigger") == "glob":
        keys = ["globs"]
    elif folder == ".agents/rules" and fields.get("trigger") == "glob":
        keys = ["globs", "glob"]
    elif folder in (".continue/rules", ".trae/rules") and fields.get("alwaysApply") != "true":
        picked = "description" in fields and fields.get("alwaysApply") == "false"
        keys = [] if picked or "scene" in fields or "regex" in fields else ["globs"]
    return [key for key in keys if key in fields]


def matched_files(agent, path, patterns):
    """List the files of a small world that one of the patterns matches by the rule of this agent."""
    base = path[:path.index("/.") + 1] if "/." in path else ""
    found = set()
    for pattern in patterns:
        if agent == "amp" or (agent in ("antigravity", "claude", "kiro") and "/" not in pattern):
            pattern = "**/" + pattern
        text = re.escape(pattern).replace(r"\*", "*").replace("**/", "\0").replace("**", "\1").replace("*", "[^/]*")
        text = text.replace("\0", "(?:.*/)?").replace("\1", ".*")
        found |= {name for name in WORLD if re.fullmatch(re.escape(base) + text, name)}
    return found


WORLD = [folder + name for folder in ("", "src/", "lib/", "src/a/", "lib/a/", "docs/", "apps/web/", "apps/web/src/",
                                      "apps/web/lib/", "apps/web/src/a/", "src/lib/", "lib/src/", "src/lib/a/",
                                      "apps/api/", "apps/api/src/")
         for name in ("a.ts", "a.py", "a.test.ts", "a.md", "Makefile", "x")]
PATTERNS = ("**/*.ts", "**/*.py", "*.ts", "*.md", "src/**", "lib/**", "src/**/*.ts", "lib/**/*.py", "src/a.ts",
            "lib/a.py", "a.ts", "Makefile", "docs/*.md", "apps/web/**", "apps/api/**", "src/a", "**/*.test.ts")
LIKELY_APART = (("**/*.ts", "src/**", "src/**/*.ts", "src/a.ts", "a.ts", "src/a/**"),
                ("**/*.py", "lib/**", "lib/**/*.py", "lib/a.py", "docs/*.md", "Makefile"))
RULE_FILES = {
    ".claude/rules/%s.md": ("claude", "amp", "grok"), "apps/web/.claude/rules/%s.md": ("claude", "grok"),
    ".cursor/rules/%s.mdc": ("cursor", "windsurf", "grok"), ".github/instructions/%s.instructions.md": ("copilot",),
    ".clinerules/%s.md": ("cline",), ".cline/rules/%s.md": ("cline",), ".kiro/steering/%s.md": ("kiro",),
    ".windsurf/rules/%s.md": ("windsurf",), ".devin/rules/%s.md": ("windsurf",),
    ".agents/rules/%s.md": ("antigravity",), ".continue/rules/%s.md": ("continue",), ".trae/rules/%s.md": ("trae",),
    ".augment/rules/%s.md": ("augment",), ".amazonq/rules/%s.md": ("amazonq",), ".grok/rules/%s.md": ("grok",),
    ".kilocode/rules/%s.md": ("kilo",), ".roo/rules/%s.md": ("roo",), ".junie/rules/%s.md": ("junie",),
}
NO_LIMIT = (".augment", ".amazonq", ".grok", ".kilocode", ".roo", ".junie")
SWITCHES = {".kiro": ("inclusion", ("fileMatch", "fileMatch", "always", "manual")),
            ".windsurf": ("trigger", ("glob", "glob", "always_on", "manual")),
            ".devin": ("trigger", ("glob", "glob", "always_on", "manual")),
            ".agents": ("trigger", ("glob", "glob", "always_on", "manual")),
            ".cursor": ("alwaysApply", ("false", "true")), ".continue": ("alwaysApply", ("false", "true")),
            ".trae": ("alwaysApply", ("false", "true")), ".augment": ("type", ("always_apply", "manual"))}
OWN_KEY = {".claude": "paths", ".clinerules": "paths", ".cline": "paths", ".github": "applyTo",
           ".kiro": "fileMatchPattern"}


def top_folder(path):
    return next(part for part in path.split("/") if part.startswith("."))


class Made(object):
    """One generated rule file: its text as bytes, its fields, and whether the header is plainly valid YAML."""

    FORMS = ("none", "quoted", "quoted", "quoted", "quoted", "single", "single", "plain", "list", "plain list",
             "flow", "unknown", "two colons", "tab", "unclosed", "mark", "crlf", "twice", "comment", "note",
             "blank", "folded", "case", "described")

    def __init__(self, rng, name, body, form=None, patterns=None, limited=False):
        key = OWN_KEY.get(top_folder(name), "globs")
        if not limited and rng.random() < .15:
            key = rng.choice(("paths", "globs", "applyTo"))
        form = form or rng.choice(self.FORMS)
        self.form, self.fields, self.certain = form, {}, True
        patterns = patterns or rng.sample(PATTERNS, rng.choice((1, 1, 2)))
        lines = []
        switch, values = SWITCHES.get(top_folder(name), ("", ()))
        if switch and (limited or rng.random() < .75):
            self.fields[switch] = values[0] if limited else rng.choice(values)
            lines.append(f"{switch}: {self.fields[switch]}")
        joined = ", ".join(patterns)
        self.fields[key] = patterns
        if form == "single":
            lines.append(f"{key}: '{joined}'")
        elif form == "plain":
            lines.append(f"{key}: {joined}")
            self.certain = not joined.startswith("*")
        elif form in ("list", "plain list"):
            mark = '"' if form == "list" else ""
            lines += [key + ":", *(f"  - {mark}{pattern}{mark}" for pattern in patterns)]
            self.certain = bool(mark) or not any(pattern.startswith("*") for pattern in patterns)
        elif form == "flow":
            lines.append(f"{key}: [" + ", ".join(f'"{pattern}"' for pattern in patterns) + "]")
        elif form in ("unknown", "case"):
            del self.fields[key]
            lines.append(f'{key.upper() if form == "case" else "note"}: "{joined}"')
        elif form == "tab":
            lines.append(f'{key}:\t"{joined}"')
        else:
            lines.append(f'{key}: "{joined}"')
        if form == "two colons":
            lines.append("description: Use this: always")
        elif form == "twice":
            lines.append(lines[-1])
        elif form == "comment":
            lines[-1] += " # files"
        elif form == "note":
            lines.append("  # Some files: 'a'")
        elif form == "blank":
            lines.insert(rng.randint(0, len(lines)), "")
        elif form == "folded":
            lines += ["description: >", "  Some rules"]
        elif form == "described":
            lines.append("description: Some rules")
            self.fields["description"] = "Some rules"
        if form in ("two colons", "tab", "unclosed", "twice", "folded"):
            self.certain = False
        text = "---\n" + "\n".join(lines) + ("\n" if form == "unclosed" else "\n---\n") + body
        if form == "none":
            text, self.fields = body, {}
        if form == "crlf":
            text = text.replace("\n", "\r\n")
        self.data = (b"\xef\xbb\xbf" if form == "mark" else b"") + text.encode("utf-8")


class ScopePropertyTests(Project):
    """The one rule of the scope with named agents, on generated projects. The seeds are fixed."""

    PROJECTS = 320

    def project(self, folder, rng):
        """Write two to four rule files that contradict each other, and a plain guide."""
        limited = rng.random() < .6
        near = rng.choice([name for name in RULE_FILES if not limited or top_folder(name) not in NO_LIMIT])
        names = {near % "a": "", near % "b": ""}
        for part in "cd"[:rng.randint(0, 2)]:
            names[rng.choice(list(RULE_FILES)) % part] = ""
        made = {}
        for index, name in enumerate(names):
            body = ("Run `npm ci`.\n", "Never run `npm ci`.\n")[index % 2]
            # Many of the projects have patterns that are likely to be apart, so that enough pairs are left out.
            patterns = [rng.choice(LIKELY_APART[index % 2])] if limited and rng.random() < .9 else None
            made[name] = Made(rng, name, body, patterns=patterns, limited=limited and rng.random() < .75)
            path = Path(folder) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(made[name].data)
        self.put("AGENTS.md", rng.choice(("Be brief.\n", "Never run `npm ci`.\n")), root=Path(folder))
        agents = sorted({agent for name in names for start, all_agents in RULE_FILES.items()
                         if name[:-len(start.split("%s")[1])][:-1] == start.split("%s")[0] for agent in all_agents})
        return made, agents

    def scan(self, folder, *args):
        code, out, err = self.run_cli(folder, "--format", "json", *args)
        self.assertEqual(err, "")
        return json.loads(out)

    def test_a_list_is_never_quieter_than_one_of_its_agents(self):
        rng, checked = random.Random(41), 0
        level = {"related": 0, "review": 1, "strong": 2}
        for number in range(self.PROJECTS):
            with tempfile.TemporaryDirectory() as folder:
                agents = self.project(folder, rng)[1]
                first = rng.choice(agents)
                second = rng.choice([a for a in (agents * 3 + sorted(CASES)) if a != first])

                def found(names):
                    return {(c["rule"], *((e["path"], e["line"]) for e in c["evidence"])): level[c["confidence"]]
                            for c in self.scan(folder, "--agents", names)["candidates"]}

                together = found(first + "," + second)
                for name in (first, second):
                    for key, value in found(name).items():
                        checked += 1
                        self.assertGreaterEqual(together.get(key, -1), value, (number, first, second, key))
        self.assertGreater(checked, 300)

    def test_one_more_agent_never_lowers_a_match(self):
        rng, checked = random.Random(45), 0
        level = {"related": 0, "review": 1, "strong": 2}
        names = ("AGENTS.md", "CLAUDE.md", "GEMINI.md", "AGENT.md", ".cursorrules", ".kiro/steering/a.md",
                 ".agents/rules/a.md", ".claude/rules/a.md", ".cursor/rules/a.mdc", ".clinerules/a.md")
        for number in range(self.PROJECTS):
            with tempfile.TemporaryDirectory() as folder:
                chosen = rng.sample(names, 3)
                for name, text in zip(chosen, ("Run `npm ci`.\n", "Never run `npm ci`.\n", "Be brief.\n")):
                    header = rng.choice(("", "---\nx: 1\n---\n", "---\nalwaysApply: true\ntrigger: always_on\n---\n"))
                    self.put(name, header + text, root=Path(folder))
                # A reader of each of the two guides, and then one more agent. It reads both, if there is one.
                left, right = (sorted(clash_agents.readers(name)) for name in chosen[:2])
                first = [rng.choice(names) for names in (left, right)]
                more = [a for a in left if a in right and a not in first]
                agents = [*first, rng.choice(more or [a for a in sorted(CASES) if a not in first])]
                found = [{c["rule"]: level[c["confidence"]]
                          for c in self.scan(folder, "--agents", ",".join(chosen))["candidates"]}
                         for chosen in (first, agents)]
                for rule, value in found[0].items():
                    checked += 1
                    self.assertGreaterEqual(found[1].get(rule, -1), value, (number, agents))
        self.assertGreater(checked, 100)

    def test_no_pair_is_left_out_without_certainty(self):
        rng, checked = random.Random(42), 0
        for number in range(self.PROJECTS * 3):
            with tempfile.TemporaryDirectory() as folder:
                made, agents = self.project(folder, rng)
                chosen = rng.sample(agents, rng.randint(1, min(3, len(agents))))
                report = self.scan(folder, "--agents", ",".join(chosen))
                compared = {frozenset(pair) for pair in report["pairs"]}
                for a, b in itertools.combinations(report["files"], 2):
                    if frozenset((a, b)) in compared:
                        continue
                    readers = [set(report["agents"]["guides"][name]) for name in (a, b)]
                    both = readers[0] & readers[1]
                    for x, y in itertools.chain(zip(both, both),
                                                itertools.product(readers[0] - both, readers[1] - both)):
                        checked += 1
                        matched = []
                        for agent, name in ((x, a), (y, b)):
                            case = (number, chosen, agent, name, made[name].data)
                            self.assertTrue(made[name].certain, case)
                            keys = limiting_keys(agent, name, made[name].fields)
                            self.assertTrue(keys, case)
                            matched.append(matched_files(agent, name, [p for k in keys for p in made[name].fields[k]]))
                        self.assertFalse(matched[0] & matched[1], (number, chosen, a, b))
        self.assertGreater(checked, 100)

    def test_quoted_patterns_that_cannot_meet_stay_out_for_one_agent(self):
        rng, seen = random.Random(43), set()
        rows = [(name, agent) for name, agents in RULE_FILES.items() for agent in agents
                if top_folder(name) not in NO_LIMIT and not (agent == "grok" and ".claude" in name)]
        apart = [("**/*.ts", "**/*.py"), ("src/**/*.ts", "lib/**/*.py"), ("*.ts", "*.md"), ("src/**", "lib/**"),
                 ("src/a/**", "src/b/**"), ("docs/*.md", "src/**/*.ts")]
        for number in range(self.PROJECTS):
            name, agent = rows[number % len(rows)]
            # Amp matches a pattern in any folder, so only the file type can keep two patterns apart.
            pair = list(rng.choice(apart[:3] if agent == "amp" else apart))
            rng.shuffle(pair)
            forms = [rng.choice(("quoted", "single", "list", "flow", "mark", "crlf", "comment", "note", "blank")) for _ in pair]
            with self.subTest(number=number, agent=agent, name=name, pair=pair, forms=forms), \
                    tempfile.TemporaryDirectory() as folder:
                for part, pattern, form, text in zip("ab", pair, forms, ("Run", "Never run")):
                    path = Path(folder) / (name % part)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(Made(rng, name, f"{text} `npm ci`.\n", form, [pattern], limited=True).data)
                report = self.scan(folder, "--agents", agent)
                self.assertEqual((report["excluded_by_scope"], report["candidates"], report["coverage_notes"]),
                                 (1, [], []))
                seen.add((name, agent))
        self.assertEqual(seen, set(rows))

    def test_a_scan_without_named_agents_equals_the_scanner(self):
        rng = random.Random(44)
        old = [name for name in RULE_FILES if top_folder(name) in (".claude", ".cursor", ".github")]
        for number in range(self.PROJECTS):
            with tempfile.TemporaryDirectory() as folder:
                for index, start in enumerate(rng.choices(old, k=3)):
                    name = start % "abc"[index]
                    path = Path(folder) / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(Made(rng, name, ("Run `npm ci`.\n", "Never run `npm ci`.\n")[index % 2]).data)
                self.put("AGENTS.md", "Be brief.\n", root=Path(folder))
                for args in ((), ("--format", "json")):
                    args = (folder, "--fail-on", "strong", *args)
                    before = self.run_cli(*args, run=old_main)
                    self.assertEqual(self.run_cli(*args), before, number)


class SetPropertyTests(Project):
    """Sets of agents against each of their members, on generated projects where some guides have an order."""

    PROJECTS = 120
    LEVEL = {"related": 0, "review": 1, "strong": 2}
    NAMES = ("AGENTS.md", "AGENTS.override.md", "CLAUDE.md", ".claude/CLAUDE.md", "GEMINI.md", ".gemini/GEMINI.md",
             "AGENT.md", "WARP.md", ".rules", ".clinerules", ".cursorrules", ".roorules", ".roo/rules/a.md",
             ".idx/airules.md", ".junie/AGENTS.md", ".junie/playbook.md", ".junie/guidelines.md",
             "apps/AGENTS.md", "apps/AGENTS.override.md", "apps/CLAUDE.md", "apps/AGENT.md", "apps/.kiro/steering/a.md")

    def projects(self, seed):
        """Write guides that contradict each other. Give the folder, the agents that read one of them, and the others."""
        rng = random.Random(seed)
        for _ in range(self.PROJECTS):
            with tempfile.TemporaryDirectory() as folder:
                names = rng.sample(self.NAMES, rng.randint(3, 5))
                names += [name % part for part, name in zip("bc", rng.sample(sorted(RULE_FILES), rng.randint(0, 2)))
                          if not (name.startswith(".clinerules") and ".clinerules" in names)]
                for index, name in enumerate(names):
                    body = ("Run `npm ci`.\n", "Never run `npm ci`.\n")[index % 2]
                    path = Path(folder) / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    if name in self.NAMES:
                        path.write_text(rng.choice(("", "", "See @AGENTS.md\n")) + body, encoding="utf-8")
                    else:
                        path.write_bytes(Made(rng, name, body).data)
                agents = sorted({agent for name in names for agent in clash_agents.readers(name)})
                yield rng, folder, agents, [agent for agent in EVERY if agent not in agents]

    def scan(self, folder, agents):
        _, out, err = self.run_cli(folder, "--format", "json", *(("--agents", agents) if agents else ()))
        self.assertEqual(err, "")
        return json.loads(out)

    def found(self, report):
        return {(c["rule"], *((e["path"], e["line"]) for e in c["evidence"])): self.LEVEL[c["confidence"]]
                for c in report["candidates"]}

    def test_a_set_finds_what_each_of_its_agents_finds(self):
        checked = 0
        for rng, folder, agents, _ in self.projects(46):
            alone = {agent: self.found(self.scan(folder, agent)) for agent in agents}
            sets = [rng.sample(agents, min(size, len(agents))) for size in (2, 3, 5)]
            for chosen, value in [*((names, ",".join(names)) for names in sets), (agents, "all")]:
                together = self.found(self.scan(folder, value))
                for agent in chosen:
                    for key, level in alone[agent].items():
                        checked += 1
                        self.assertGreaterEqual(together.get(key, -1), level, (value, agent, key))
            # Every agent by name also shows each finding of a scan that names no agent.
            self.assertLessEqual(set(self.found(self.scan(folder, ""))), set(together))
        self.assertGreater(checked, 500)

    def test_an_agent_that_reads_no_guide_changes_nothing(self):
        checked = 0
        for rng, folder, agents, others in self.projects(47):
            for size in (1, 2, 3):
                names = rng.sample(agents, min(size, len(agents)))
                report = self.scan(folder, ",".join(names))
                mixed = [*names, rng.choice(names)]
                rng.shuffle(mixed)
                self.assertEqual(self.scan(folder, ", ".join(mixed)), report)
                wider = self.scan(folder, ",".join([rng.choice(others), *names]))
                for key in ("candidates", "pairs", "excluded_by_scope", "files", "skipped", "status"):
                    self.assertEqual(wider[key], report[key], (names, key))
                self.assertEqual(wider["agents"]["guides"], report["agents"]["guides"])
                checked += len(report["candidates"])
        self.assertGreater(checked, 100)

    def test_a_finding_names_the_agents_for_which_it_holds(self):
        """An agent is named for both guides if and only if it gives the same finding alone, at least as strong."""
        kinds = {"both": 0, "one": 0, "none": 0}
        for rng, folder, agents, _ in self.projects(48):
            alone = {agent: self.found(self.scan(folder, agent)) for agent in agents}
            left = {agent: clash_agents.unused_guides(agent, clash_agents._load(folder, (agent,))[0], Path(folder))
                    for agent in agents}
            for value in (",".join(rng.sample(agents, min(3, len(agents)))), "all"):
                for item in self.scan(folder, value)["candidates"]:
                    chosen = agents if value == "all" else value.split(",")
                    paths, level = [e["path"] for e in item["evidence"]], self.LEVEL[item["confidence"]]
                    key = (item["rule"], *((e["path"], e["line"]) for e in item["evidence"]))
                    self.assertEqual(sorted(item["agents"]["both"]),
                                     sorted(a for a in chosen if alone[a].get(key, -1) >= level), (value, key))
                    first, second = item["agents"]["first"], item["agents"]["second"]
                    self.assertEqual(bool(first), bool(second))
                    for names, path in ((first, paths[0]), (second, paths[1])):
                        for agent in names:
                            self.assertIn(agent, clash_agents.readers(path))
                            # A strong finding never rests on a guide that its reader leaves out.
                            self.assertFalse(level == 2 and path in left[agent], (value, agent, path))
                    kinds["both" if item["agents"]["both"] else "one" if first else "none"] += 1
                    self.assertFalse(level == 2 and not item["agents"]["both"] and not first)
        self.assertGreater(min(kinds["both"], kinds["one"]), 20, kinds)

    # Links, and names that the scan passes over. A scan says complete only if it read enough.
    LINKED = 70
    PLACES = ("AGENTS.md", "CLAUDE.md", "AGENT.md", "WARP.md", ".rules", ".goosehints", ".windsurfrules", ".roorules",
              ".agents/AGENTS.md", ".factory/AGENTS.md", ".junie/AGENTS.md", "apps/AGENTS.md", "apps/.goosehints",
              "apps/WARP.md")

    def linked_projects(self, seed):
        """Give a project, the same one with a copy in place of each link, and the first name of each moved guide."""
        rng = random.Random(seed)
        for _ in range(self.LINKED):
            with tempfile.TemporaryDirectory() as folder:
                root, other, moved = Path(folder).resolve() / "one", Path(folder).resolve() / "two", {}
                rules = rng.sample(sorted(RULE_FILES), 3)
                for index, name in enumerate([*rng.sample(self.PLACES, 3), *(name % "a" for name in rules)]):
                    body = ("Run `npm ci`.\n", "Never run `npm ci`.\n", "Be brief.\n")[index % 3]
                    self.put(name, body, root=root)
                    if name not in self.PLACES:
                        (root / name).write_bytes(Made(rng, name, body).data)
                files = sorted(path for path in root.rglob("*") if path.is_file())
                start, end = rng.choice(sorted(RULE_FILES)).split("%s")
                part = rng.choice(("build/", ".x/", ".", ""))
                if part:
                    self.put(start + part + "z" + end, "Never run `npm ci`.\n", root=root)
                    moved[start + part.replace(".", "q").replace("build", "q") + "z" + end] = start + part + "z" + end
                start, end = rng.choice(sorted(RULE_FILES)).split("%s")
                link, target = rng.choice((
                    (root / rng.choice(self.PLACES), rng.choice(files)), (root / (start + "l" + end), rng.choice(files)),
                    (root / (start + "linked"), rng.choice(files[-3:]).parent), (root / start, rng.choice(files[-3:]).parent)))
                if not os.path.lexists(str(link)) and link not in target.parents and target not in link.parents:
                    link.parent.mkdir(parents=True, exist_ok=True)
                    os.symlink(os.path.relpath(str(target), str(link.parent)), str(link), target_is_directory=target.is_dir())
                shutil.copytree(str(root), str(other))
                for new, old in moved.items():
                    (other / new).parent.mkdir(exist_ok=True)
                    (other / old).rename(other / new)
                yield rng, root, other, moved

    @unittest.skipIf(os.name == "nt", "Needs symbolic links")
    def test_a_link_or_a_name_that_is_passed_over_hides_nothing(self):
        seen = {"complete": 0, "incomplete": 0, "found": 0}
        for rng, root, other, moved in self.linked_projects(49):

            def own(path):
                """The guide that this one is a copy of, with its first name."""
                return os.path.relpath(os.path.realpath(str(root / moved.get(path, path))), str(root))

            agents = sorted({agent for path in other.rglob("*") if path.is_file()
                             for agent in clash_agents.readers(path.relative_to(other).as_posix())})
            alone = {agent: self.scan(root, agent)["status"] for agent in agents}
            nobody = rng.choice([agent for agent in EVERY if agent not in agents])
            for chosen in ([agent] for agent in agents), (rng.sample(agents, min(3, len(agents))) for _ in "ab"), [agents]:
                for names in chosen:
                    value = "all" if names is agents else ",".join(names)
                    report = self.scan(root, value)
                    if value != "all":
                        wider = self.scan(root, value + "," + nobody)
                        self.assertEqual([wider[key] for key in ("status", "skipped", "candidates")],
                                         [report[key] for key in ("status", "skipped", "candidates")])
                    if "incomplete" in [alone[agent] for agent in names]:
                        self.assertEqual(report["status"], "incomplete", (value, alone))
                    if report["status"] == "incomplete":
                        seen["incomplete"] += 1
                        continue
                    seen["complete"] += report["status"] == "complete"
                    found = {(c["rule"], *sorted((e["path"], e["line"]) for e in c["evidence"])): self.LEVEL[c["confidence"]]
                             for c in report["candidates"]}
                    for c in self.scan(other, value)["candidates"]:
                        key = (c["rule"], *sorted((own(e["path"]), e["line"]) for e in c["evidence"]))
                        seen["found"] += 1
                        self.assertGreaterEqual(found.get(key, -1), self.LEVEL[c["confidence"]], (value, key))
        self.assertGreater(min(seen.values()), 60, seen)


class HeaderTests(Project):
    def two(self, name, first, second, agents, *more):
        """Scan two contradicting rules with these headers. Return the exit code, the report and the text."""
        with tempfile.TemporaryDirectory() as folder:
            for part, header, text in (("a", first, "Run"), ("b", second, "Never run")):
                self.put(name % part, f"---\n{header}\n---\n{text} `npm ci`.\n", root=Path(folder))
            self.put("AGENTS.md", "Be brief.\n", root=Path(folder))
            args = (folder, "--fail-on", "any", "--agents", agents, *more)
            code, out, _ = self.run_cli(*args, "--format", "json")
            return code, json.loads(out), self.run_cli(*args)[1]

    def test_a_header_that_may_not_be_valid_yaml_never_hides_a_pair(self):
        """The pages of Claude Code and Cline say that such a rule loads. The other pages are silent."""
        claude, cline, amp = ".claude/rules/%s.md", ".clinerules/%s.md", ".claude/rules/%s.md"
        cursor, copilot = ".cursor/rules/%s.mdc", ".github/instructions/%s.instructions.md"
        for name, agents, key, best in (
            (claude, "claude", "paths", "strong"), (cline, "cline", "paths", "strong"),
            (amp, "amp", "paths", "review"), (claude, "amp,claude", "paths", "strong"),
            (cursor, "cursor", "globs", "review"), (copilot, "copilot", "applyTo", "review"),
            (".continue/rules/%s.md", "continue", "globs", "review"), (".trae/rules/%s.md", "trae", "globs", "review"),
        ):
            certain = ("%s: **/*.%s", "%s:\n  - **/*.%s", '%s: "**/*.%s"\ndescription: Use this: always',
                       '%s: "**/*.%s', "# Files\n\n%s: [**/*.%s]", '%s: "**/*.%s", "x"')
            doubt = ('%s:\t"**/*.%s"', '%s: "**/*.%s"\ndescription: >\n  Use this', '%s: "**/*.%s"\nx:\n  y: z',
                     '%s: "**/*.%s"\nx: "\\"y\\""', '%s: ["**/*.%s"] # files')
            for form in certain + doubt:
                level = "review" if form in doubt else best
                with self.subTest(agents=agents, name=name, form=form):
                    code, report, _ = self.two(name, form % (key, "ts"), form % (key, "py"), agents)
                    self.assertEqual([c["confidence"] for c in report["candidates"]], [level])
                    self.assertEqual((code, report["excluded_by_scope"]), (1, 0))
                    self.assertEqual([(n["kind"], n["path"]) for n in report["coverage_notes"]],
                                     [("agent-header-" + ("loads" if level == "strong" else "unclear"), name % part)
                                      for part in "ab"])
            for form in ('%s: "**/*.%s"', "%s:\n  - '**/*.%s'  # Some files", '# x: y\n\n%s: "**/*.%s" # z\n', "%s: src/**/*.%s", "%s:\n- src/**/*.%s"):
                with self.subTest(agents=agents, name=name, form=form):
                    _, report, _ = self.two(name, form % (key, "ts"), form % (key, "py"), agents)
                    self.assertEqual((report["candidates"], report["excluded_by_scope"], report["coverage_notes"]),
                                     ([], 1, []))

    def test_the_strict_check_accepts_only_plain_forms(self):
        def read(header):
            return clash_agents._header("---\n" + header + "\n---\nText.\n")

        for header in ('a: "*x"', "a: 'it''s'", "a: src/*", "a:", "a: -x", 'a: ["*x", y]', "a: []", "a:\n- x\n- 'y'",
                       "a:\n   - x\nb: http://x", "a-b: don't", 'a: "x" # y', "a:\n\n# x: y\n  - 'x'  # it's\n  # z\n  - y", "# x",
                       "", "  "):
            self.assertEqual((read(header)[0] is None, read(header)[1]), (False, False), header)
        broken = ("a: *x", "a: %x", "a: @x", "a: `x", "a: x: y", "a: x:", 'a: "x" y', 'a: "x", "y"', "a: 'x' 'y'", 'a: "x',
                  "a: 'x\nb: y", "a:\n  - *x", "a:\n  - x\n  - 'y", "a: [*x]", "a: ['x', y, *z]", "\n# x\na: *x # y")
        for header in broken:
            self.assertEqual(read(header), (None, True), header)
        # YAML can read some of these, or not every reader refuses them. All of them are in doubt.
        for header in ("a: &x", "a: !x", "a: |", "a: >", "a: {b: c}", "a: ? x",
                       "a: - x", "a: x # y", 'a: "x"# y', 'a: "\\d"', 'a: "x\n  y"', "a: >\n  *x\nb: *x", "a: {b: *c}",
                       "a:\n  - b: *c", 'a: "x"\t# y',
                       "a: [x", "a: [x,]", "a: [x, , y]", "a: [[x]]", "a:\tx", "a: x\n\tb: y", "a: x\na: y",
                       "a: x\n  b", "  a: x", "a: x\n- y", "- x", "a:\n  - x\n - y", "a:\n  - b: c", "a:x", "x",
                       "a: x\u2028b: y", "a: x\x85b: y", "a: x\x07\nb: *x"):
            self.assertEqual(read(header), (None, False), header)
        self.assertEqual(clash_agents._header("---\na: b\n"), (None, True))
        self.assertEqual(clash_agents._header("---\r\na: b\r\n\r\n---\r\n"), ({"a": (False, [(False, "b")])}, False))
        self.assertEqual(clash_agents._header("---\n---\n"), ({}, False))

    def test_a_valid_header_is_never_strong_by_mistake(self):
        """The list is the example on the Cline page. The other forms are valid YAML that the tool cannot read."""
        example = """paths:
  - "src/**"           # All files under src/
  - "*.config.js"      # Config files in root
  - "packages/*/src/"  # Monorepo package sources"""
        for name, agent in ((".clinerules/%s.md", "cline"), (".claude/rules/%s.md", "claude")):
            _, report, _ = self.two(name, example, 'paths:\n\n  # Docs\n  - "docs/**/*.md"', agent)
            self.assertEqual((report["candidates"], report["excluded_by_scope"], report["coverage_notes"]), ([], 1, []))
            for more in ("description: >\n  Some rules", "metadata:\n  owner: web", 'description: "a \\"b\\""'):
                with self.subTest(agent=agent, more=more):
                    code, report, text = self.two(name, 'paths: "src/**"\n' + more, 'paths: "lib/**"\n' + more,
                                                  agent)
                    self.assertEqual((code, [c["confidence"] for c in report["candidates"]]), (1, ["review"]))
                    self.assertEqual([n["kind"] for n in report["coverage_notes"]], ["agent-header-unclear"] * 2)
                    self.assertIn("This tool cannot tell whether the header parses", text)

    def test_the_note_names_the_page_and_quotes_nothing(self):
        header = "paths: *MARKER_9Q\nMARKER_KEY: MARKER_8Q: x"
        for agents, words in (("claude", ["By the page of Claude Code"]), ("amp", ["The page of Amp does not say"]),
                              ("claude,amp,grok", ["By the page of Claude Code", "The page of Amp does not say",
                                                   "By the page of Grok Build"])):
            with self.subTest(agents=agents):
                _, report, text = self.two(".claude/rules/%s.md", header, "paths: 'x'", agents)
                note = next(n for n in report["coverage_notes"] if n["kind"].startswith("agent-header-"))
                self.assertEqual(note["path"], ".claude/rules/a.md")
                for word in [*words, "may not be valid YAML as written"]:
                    self.assertIn(word, note["message"])
                    self.assertIn(word, text)
                self.assertIn("in quotes", note["check"])
                self.assertNotIn("MARKER", json.dumps(report) + text)
                self.assertNotIn("paths", note["message"] + note["check"])
                for title in {agent.title for agent in clash_agents.AGENTS if agent.id not in agents.split(",")}:
                    self.assertNotIn("page of " + title, note["message"])
        for agents, count in (("all", 1), ("codex", 0)):
            _, report, _ = self.two(".claude/rules/%s.md", header, "paths: 'x'", agents)
            notes = [n for n in report["coverage_notes"] if n["kind"].startswith("agent-header-")]
            self.assertEqual(len(notes), count)
            for word in ("By the page of Claude Code", "The page of Amp does not say", "By the page of Grok Build"):
                self.assertEqual(word in "".join(n["message"] for n in notes), count == 1)

    def test_the_guide_has_each_folder_and_each_page_sentence(self):
        text = (ROOT / "docs/agent-files-reference.md").read_text(encoding="utf-8")
        table = text.split("### Keys that limit scope")[1].split("### Headers")[0]
        for folder, header in clash_agents._HEADERS.items():
            row = next(line for line in table.splitlines() if line.startswith("|") and f"`{folder}`" in line)
            for key in header.keys + header.other + ((header.switch,) if header.switch else ()):
                self.assertIn(f"`{key}", row)
        table = text.split("### Headers")[1].split("### How patterns match")[0]
        for agent in clash_agents.AGENTS:
            reads = {clash_agents._split(pattern)[0] for pattern in agent.reads if "*" in pattern}
            if reads & set(clash_agents._HEADERS):
                row = next(line for line in table.splitlines() if line.startswith("|")
                           and agent.title.split(" (")[0] in line)
                self.assertEqual("Always active" in row, agent.id in ("claude", "cline", "grok"), agent.id)
        for kind in clash_sarif.COUNTED:
            self.assertIn(f"- `{kind}` says", text)
        self.assertIn("continuously active (always_on)", text)
        self.assertNotIn("verified", text.lower())

    def test_a_guide_in_a_subfolder_has_no_limit_of_its_own(self):
        self.put(".claude/rules/api.md", "---\npaths: 'apps/api/**'\n---\nRun `npm ci`.\n")
        self.put("apps/web/CLAUDE.md", "Never run `npm ci`.\n")
        self.put("apps/api/CLAUDE.md", "Be brief.\n")
        report = self.report("--agents", "claude")
        self.assertEqual([c["confidence"] for c in report["candidates"]], ["review"])
        self.assertEqual(report["excluded_by_scope"], 1)  # apps/web and apps/api

    def test_patterns_follow_the_rule_of_each_agent(self):
        """Amp puts **/ before a pattern. For Claude Code and Kiro a pattern without a slash matches anywhere."""
        claude, kiro = ".claude/rules/%s.md", ".kiro/steering/%s.md"
        match = "inclusion: fileMatch\nfileMatchPattern: '%s'"
        for name, agents, header, first, second, excluded in (
            (claude, "amp", "paths: '%s'", "src/**", "packages/web/src/**", 0),
            (claude, "claude", "paths: '%s'", "src/**", "packages/web/src/**", 1),
            (claude, "claude,amp", "paths: '%s'", "src/**", "packages/web/src/**", 0),
            (claude, "amp", "globs: '%s'", "src/**/*.ts", "lib/**/*.py", 1),
            (claude, "amp", "globs: '%s'", "./src/**/*.ts", "lib/**/*.py", 0),
            (claude, "claude", "paths: '%s'", "package.json", "web/**", 0),
            (claude, "claude", "paths: '%s'", "web/package.json", "src/**", 1),
            (kiro, "kiro", match, "package.json", "web/**", 0), (kiro, "kiro", match, "src/**", "web/**", 1),
            (".cursor/rules/%s.mdc", "cursor", "globs: '%s'", "package.json", "web/**", 1),
            (".agents/rules/%s.md", "antigravity", "trigger: glob\nglobs: '%s'", "package.json", "web/**", 0),
            (".agents/rules/%s.md", "antigravity", "trigger: glob\nglobs: '%s'", "src/**", "web/**", 1),
            (claude, "claude", "paths: '%s'", "v1.2", "src/v1.2/a.ts", 0),
            (claude, "claude", "paths: '%s'", "src/v1.2", "lib/v1.2/a.ts", 1),
            (claude, "claude", "paths: '%s'", "package.json", "**/*.ts", 1),
            (".clinerules/%s.md", "cline", "paths: '%s'", "packages/web/", "packages/web/a.ts", 0),
            (".clinerules/%s.md", "cline", "paths: '%s'", "src/v1.2", "src/v1.2/a.ts", 0),
        ):
            with self.subTest(agents=agents, first=first, second=second):
                report = self.two(name, header % first, header % second, agents)[1]
                self.assertEqual(report["excluded_by_scope"], excluded)
                self.assertEqual([c["confidence"] for c in report["candidates"]], [] if excluded else ["review"])

    def test_a_doubt_about_a_key_or_a_value_shows_the_pair(self):
        for name, agents, header, level in (
            (".claude/rules/%s.md", "claude", "Paths: '%s'", "review"),
            (".claude/rules/%s.md", "claude", "paths: ['%s', null]", "review"),
            (".claude/rules/%s.md", "claude", "paths: '!%s'", "review"),
            (".cursor/rules/%s.mdc", "cursor", "globs: '%s'\nalwaysApply: 'true'", "review"),
            (".cursor/rules/%s.mdc", "cursor", "globs: '%s'\nalwaysApply:", "review"),
            (".continue/rules/%s.md", "continue", "globs: '%s'\nregex: x", "review"),
            (".kiro/steering/%s.md", "kiro", "inclusion: filematch\nfileMatchPattern: '%s'", "review"),
            (".kiro/steering/%s.md", "kiro", "inclusion: [always]\nfileMatchPattern: '%s'", "review"),
            (".grok/rules/%s.md", "grok", "paths: '%s'", "strong"),
        ):
            with self.subTest(header=header, agents=agents):
                report = self.two(name, header % "**/*.ts", header % "**/*.py", agents)[1]
                self.assertEqual([c["confidence"] for c in report["candidates"]], [level])


    def test_a_reader_of_one_guide_still_counts_beside_a_reader_of_both(self):
        self.put("CLAUDE.md", "Run `npm ci`.\n")
        self.put("GEMINI.md", "---\nx: 1\n---\nNever run `npm ci`.\n")
        for agents, level in (("kilo,antigravity", "strong"), ("kilo,antigravity,copilot", "strong"),
                              ("kilo,antigravity,qodo", "strong"), ("copilot", "review")):
            self.assertEqual([c["confidence"] for c in self.report("--agents", agents)["candidates"]], [level], agents)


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
        """Each pair is from the page of the agent. An agent that reads neither guide changes nothing."""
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
                self.assertEqual(self.gate(first, second, "--agents", agent + ",qwen"), (0, ["review"], 0))

    def test_a_third_agent_never_makes_a_left_out_guide_count(self):
        """Codex reads the override instead of AGENTS.md. Continue reads neither, Cursor reads only AGENTS.md."""
        first, second = "AGENTS.override.md", "AGENTS.md"
        for agents, found in (("codex", "review"), ("codex,continue", "review"), ("continue,codex", "review"),
                              ("codex,codex,continue", "review"), ("codex,cursor", "strong"), ("all", "strong")):
            with self.subTest(agents=agents):
                self.assertEqual(self.gate(first, second, "--agents", agents)[1:], ([found], 0))
        # Two agents that both read both guides and both leave the same one out.
        self.assertEqual(self.gate("AGENTS.md", "CLAUDE.md", "--agents", "opencode,augment"), (0, ["review"], 0))
        # Claude Code leaves AGENTS.md out, but Codex loads it. The two agents get two different orders.
        self.assertEqual(self.gate("CLAUDE.md", "AGENTS.md", "--agents", "claude,codex"), (1, ["strong"], 0))

    def test_every_output_says_for_which_agents_a_finding_holds(self):
        self.put("AGENTS.override.md", "Run `npm ci`.\n")
        self.put("AGENTS.md", "Never run `npm ci`.\n")
        for agents, sentence in (
            ("codex,continue", "May load both guides: OpenAI Codex."),
            ("codex,cursor", "Loads the first guide: Cursor. Loads the second guide: OpenAI Codex."),
            ("all", "agents. Loads the second guide: OpenAI Codex."),
        ):
            with self.subTest(agents=agents):
                page = self.root / (agents + ".html")
                _, out, _ = self.run_cli(self.root, "--agents", agents, "--html", page)
                self.assertEqual(out.count(sentence), 1)
                self.assertIn(sentence, page.read_text(encoding="utf-8"))
                item, = self.report("--agents", agents)["candidates"]
                self.assertNotIn(sentence, item["check"])
                self.assertEqual(set(item["agents"]), {"both", "first", "second"})
        self.assertEqual(self.report("--agents", "codex,cursor")["candidates"][0]["agents"],
                         {"both": [], "first": ["cursor"], "second": ["codex"]})
        # Without --agents no page of an agent was used, so nothing is said.
        self.assertNotIn("agents", self.report()["candidates"][0])
        self.assertNotIn("both guides:", self.run_cli(self.root)[1])
        # A guide that no agent reads in its place still counts with every agent.
        (self.root / "AGENTS.override.md").unlink()
        self.put(".gemini/GEMINI.md", "Run `npm ci`.\n")
        self.assertIn("No agent in the table is known to load both guides.", self.run_cli(self.root, "--agents", "all")[1])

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
                    self.assertEqual(self.three(project, agent + ",qwen"), (0, ["review"]))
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
        self.assertEqual(scan(a, b, "claude"), (2, [], 1))
        # A list is never quieter than one of its agents.
        for agents in ("claude,grok", "all"):
            self.assertEqual(scan(a, b, agents), (1, ["strong"], 0))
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
        self.assertEqual(self.gate("CLAUDE.md", "GEMINI.md", "--agents", "openhands,codex"), (0, ["review"], 0))
        for agents in ("copilot", "openhands,copilot", "all"):
            self.assertEqual(self.gate("CLAUDE.md", "GEMINI.md", "--agents", agents), (1, ["strong"], 0))

    def test_guide_lists_the_agents_whose_order_is_known(self):
        text = (ROOT / "docs/agent-files-reference.md").read_text(encoding="utf-8")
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

    def test_a_subfolder_guide_that_claude_code_leaves_out(self):
        """The pair is still shown, and the note says that this agent may not load the file."""
        self.put("CLAUDE.md", "Always run `npm run lint`.\nUse Node.js 20.\n")
        self.put("apps/web/AGENTS.md", "Never run `npm run lint`.\nUse Node.js 18.\n")

        def notes(*args):
            report = self.report(*args)
            self.assertEqual((len(report["pairs"]), len(report["candidates"])), (1, 2))
            return [n for n in report["coverage_notes"] if n["kind"].startswith("claude-")]

        for agents in ("claude", "claude,codex"):
            note, = notes("--agents", agents)
            self.assertEqual((note["kind"], note["path"], note["target"]),
                             ("claude-no-import", "CLAUDE.md", "apps/web/AGENTS.md"))
            self.assertIn("Claude Code may not load the second guide.", note["message"])
            self.assertIn(clash_agents.BY_ID["claude"].page, note["check"])
            self.assertNotIn("lint", note["message"] + note["check"])
            text = self.run_cli(self.root, "--agents", agents)[1]
            self.assertIn("CLAUDE.md \u2192 apps/web/AGENTS.md  Claude Code may not load", text)
        for args in ((), ("--agents", "all"), ("--agents", "codex,opencode")):
            self.assertEqual([n for n in self.report(*args)["coverage_notes"] if n["kind"].startswith("claude-")], [])
        self.put("CLAUDE.md", "@apps/web/AGENTS.md\nAlways run `npm run lint`.\nUse Node.js 20.\n")
        self.assertEqual(notes("--agents", "claude"), [])
        # One note for each guide, also where the scanner has a note of its own.
        self.put("CLAUDE.md", "Always run `npm run lint`.\n")
        for name in ("AGENTS.md", ".claude/AGENTS.md", "apps/web/CLAUDE.md", "apps/api/AGENTS.md"):
            self.put(name, f"Rules of {name}.\n")
        found = [(n["path"], n["target"]) for n in self.report("--agents", "claude")["coverage_notes"]]
        self.assertEqual(sorted(found), [
            ("CLAUDE.md", ".claude/AGENTS.md"), ("CLAUDE.md", "AGENTS.md"), ("CLAUDE.md", "apps/api/AGENTS.md"),
            ("apps/web/CLAUDE.md", "apps/web/AGENTS.md")])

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
        self.assertEqual({row["pages_read"] for row in json.loads(out)}, {clash_agents.VERIFIED})
        self.assertNotIn("verified", out.lower())
        self.assertEqual(self.run_cli("--list-agents", str(self.root))[0], 2)

    def test_agents_limits_the_review(self):
        for name in ("AGENTS.md", "CLAUDE.md", ".clinerules/a.md", ".kiro/steering/a.md"):
            self.put(name)
        self.assertEqual(self.report("--agents", "cline")["files"], [".clinerules/a.md", "AGENTS.md"])
        self.assertEqual(self.report("--agents", "Claude-Code, kiro")["files"],
                         [".kiro/steering/a.md", "AGENTS.md", "CLAUDE.md"])
        named, unnamed = self.report("--agents", "all"), self.report()
        for key in ("files", "pairs", "status", "skipped"):
            self.assertEqual(named[key], unnamed[key])
        self.assertEqual((named["agents"]["selected"], unnamed["agents"]["selected"]), (list(EVERY), None))
        self.assertEqual(named["agents"]["guides"], unnamed["agents"]["guides"])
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

    def test_an_option_given_twice_is_refused(self):
        for option, first, second in (("--agents", "cline", "codex"), ("--sarif", "a.sarif", "b.sarif"),
                                      ("--gitlab", "a.json", "b.json"), ("--path-prefix", "a", "b")):
            for args in ((option, first, option, second), (f"{option}={first}", option, second),
                         (option, first, f"{option}={first}")):
                with self.subTest(args=args), patch.object(review, "main", side_effect=AssertionError):
                    code, out, err = self.run_cli(self.root, *args)
                    self.assertEqual((code, out, len(err.splitlines())), (2, "", 1))
                    self.assertIn(f"Give {option} only once.", err)

    def test_a_call_that_scans_nothing_refuses_a_file(self):
        self.put("AGENTS.md")
        self.put("CLAUDE.md")
        files = {"--sarif": self.root / "new.sarif", "--gitlab": self.root / "new.json", "--html": self.root / "new.html"}
        for option, path in files.items():
            for other in (("--list-agents",), ("--list-agents", "--format", "json"), ("--help",), ("-h",), ("-hh",),
                          ("-hx",), ("--he",), ("--version",), ("--ver",)):
                for args in ((*other, option, path), (option, path, *other), (f"{option}={path}", *other, self.root)):
                    with self.subTest(option=option, other=other):
                        code, out, err = self.run_cli(*args)
                        self.assertEqual((code, out, len(err.splitlines())), (2, "", 1))
                        self.assertNotIn(str(self.root), err)
                        self.assertFalse(path.exists())
            # What follows two dashes is no option, as for the main command.
            for args in ((self.root, "--", "--help", option, path), (self.root, option, path, "--", "--help"),
                         (self.root, "--", "--help")):
                self.assertEqual(self.run_cli(*args)[:2], (2, ""))
                self.assertFalse(path.exists())
        for more in (("--agents", "cline"), ("--counts-only",), ("--path-prefix", "a"), ("--sarif-include-text",)):
            self.assertEqual(self.run_cli("--list-agents", *more)[:2], (2, ""))

    def test_an_unknown_agent_is_named(self):
        for value, word in (("claude,copilot,gemini-cli,windsurf,foo", "'foo'"), ("claude_code", "'claude_code'"),
                            ("cod", "'cod'"), ("a\x1b[31m\u202e%s", "'a?[31m?%s'"), ("x" * 90, "'" + "x" * 40 + "'")):
            with self.subTest(value=value), patch.object(review, "main", side_effect=AssertionError):
                code, out, err = self.run_cli(self.root, "--agents", value)
                self.assertEqual((code, out, len(err.splitlines())), (2, "", 1))
                self.assertIn("Unknown agent in --agents: " + word + ".", err)
                self.assertIn(", ".join(agent.id for agent in clash_agents.AGENTS if agent.reads), err)
                self.assertIn("--list-agents", err)

    def test_a_scan_without_a_guide_for_the_named_agents_says_so(self):
        self.put("CLAUDE.md")
        code, out, _ = self.run_cli(self.root, "--agents", "codex")
        self.assertEqual((code, out.splitlines()[0]), (2, clash_agents.NO_GUIDE))
        self.assertIn("--list-agents", clash_agents.NO_GUIDE)
        self.assertNotIn("Guides and the agents that read them.", out)
        self.assertNotIn("read no guide", self.run_cli(self.root, "--agents", "claude")[1])
        self.assertEqual(self.report("--agents", "codex")["agents"], {"selected": ["codex"], "guides": {}})

    def test_h_alone_stays_ambiguous_as_on_main(self):
        old, new = self.run_cli("--h", run=old_main), self.run_cli("--h")
        self.assertEqual(old, new)
        self.assertEqual(new[0], 2)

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
