"""Check the code scanning and GitLab files, the Action input and the batch example."""

import csv
import hashlib
import json
import os
import re
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import unquote

import clash_agents
import clash_inputs
import clash_policies
import clash_sarif
import context_clash_review as review
from tests.test_agents import EVERY, ROOT, Project

MARKER = "planted-marker-8841"


class SarifTests(Project):
    def scan(self, *args, code=0):
        target = self.root / "out.sarif"
        if target.exists():
            target.unlink()
        self.assertEqual(self.run_cli(self.root, "--sarif", target, *args)[0], code)
        self.raw = target.read_bytes()
        return json.loads(self.raw.decode("utf-8"))["runs"][0]

    def conflict(self, folder=""):
        self.put(folder + "AGENTS.md", f"# Setup\nNever run `npm run {MARKER}`.\nUse Node.js 18.\n")
        self.put(folder + "CLAUDE.md", f"Run `npm run {MARKER}`.\nUse Node.js 20.\n")

    def test_shape_levels_and_places(self):
        self.conflict()
        run = self.scan()
        driver = run["tool"]["driver"]
        self.assertEqual((driver["name"], driver["version"]), ("Context Clash", review.VERSION))
        self.assertEqual(driver["informationUri"], clash_sarif.HOME)
        found = {r["ruleId"]: r for r in run["results"]}
        self.assertEqual({k: r["level"] for k, r in found.items()},
                         {"command-polarity": "warning", "runtime-version": "note"})
        result = found["command-polarity"]
        self.assertEqual(driver["rules"][result["ruleIndex"]]["id"], "command-polarity")
        first, second = result["locations"][0], result["relatedLocations"][0]
        self.assertEqual((first["physicalLocation"]["artifactLocation"]["uri"],
                          first["physicalLocation"]["region"]), ("AGENTS.md", {"startLine": 2}))
        self.assertEqual((second["physicalLocation"]["artifactLocation"]["uri"],
                          second["physicalLocation"]["region"]), ("CLAUDE.md", {"startLine": 1}))
        for part in ("command-polarity", "AGENTS.md:2", "[CLAUDE.md:1](1)", clash_sarif.RULES["command-polarity"][1]):
            self.assertIn(part, result["message"]["text"])
        self.assertNotIn(b"\r", self.raw)
        self.assertNotIn(str(self.root).encode(), self.raw)

    def test_text_appears_only_on_request(self):
        self.conflict()
        self.scan()
        self.assertNotIn(MARKER.encode(), self.raw)
        run = self.scan("--sarif-include-text")
        self.assertIn(MARKER, run["results"][0]["locations"][0]["physicalLocation"]["region"]["snippet"]["text"])
        self.assertNotIn(MARKER, json.dumps([r["message"] for r in run["results"]]))

    def test_no_rule_puts_guide_values_into_a_shared_file(self):
        """Reasons, checks, sections and note messages never reach a shared file."""
        report = {"candidates": [{"rule": rule, "confidence": "review", "reason": MARKER, "check": MARKER, "evidence": [
            {"path": "AGENTS.md", "line": 1, "text": MARKER, "section": MARKER},
            {"path": "CLAUDE.md", "line": 2, "text": MARKER, "section": MARKER}]}
            for rule in [*clash_sarif.RULES, "a-future-rule"]],
            "coverage_notes": [{"kind": "future", "path": "AGENTS.md", "line": None, "target": None,
                                "message": MARKER, "check": MARKER}],
            "skipped": [{"path": "AGENTS.md", "reason": MARKER}], "status": "incomplete",
            "files": ["AGENTS.md", "CLAUDE.md"], "pairs_reviewed": 1}
        for data in (clash_sarif.sarif_log(report), clash_sarif.gitlab_report(report)):
            self.assertNotIn(MARKER, json.dumps(data))

    def test_every_rule_name_of_the_scanner_has_a_text(self):
        source = "".join((ROOT / name).read_text(encoding="utf-8") for name in (
            "clash_compare.py", "clash_policies.py", "clash_artifacts.py", "clash_semantic.py"))
        names = set(re.findall(r'return \("([a-z]+-[a-z-]+)",', source))
        names |= set(re.findall(r'"rule": "([a-z-]+)"', source)) - {"line-lookup"} | clash_policies.PLAIN_RULES
        self.assertGreater(len(names), 15)
        self.assertEqual(names - set(clash_sarif.RULES), set())

    def test_uris_are_relative_and_encoded(self):
        self.conflict("apps/déjà vu [x] {0}/")
        run = self.scan("--path-prefix", "mono repo")
        location = run["results"][0]["locations"][0]["physicalLocation"]["artifactLocation"]
        self.assertRegex(location["uri"], r"^[A-Za-z0-9%/._~-]+$")
        self.assertEqual(unquote(location["uri"]), "mono repo/apps/déjà vu [x] {0}/AGENTS.md")
        self.assertEqual(location["uriBaseId"], "%SRCROOT%")
        self.assertIn(r"déjà vu \[x\] {{0}}/CLAUDE.md:1](1)", run["results"][0]["message"]["text"])
        self.assertEqual(run["automationDetails"]["id"], "context-clash/mono%20repo/guides=all/")

    def test_fingerprints_survive_unrelated_edits(self):
        def prints(run):
            return {r["ruleId"]: r["partialFingerprints"]["primaryLocationLineHash"] for r in run["results"]}

        self.conflict()
        before = prints(self.scan())
        self.assertEqual(prints(self.scan()), before)
        for name in ("AGENTS.md", "CLAUDE.md"):
            path = self.root / name
            self.put(name, "# New title\n\nWrite short commit messages.\n\n" + path.read_text(encoding="utf-8"))
        self.assertEqual(prints(self.scan()), before)
        self.assertEqual(len(set(before.values())), 2)

    def test_two_findings_of_one_rule_have_two_fingerprints(self):
        self.put("AGENTS.md", "Never run `npm ci`.\nNever run `npm test`.\n")
        self.put("CLAUDE.md", "Run `npm ci`.\nRun `npm test`.\n")
        prints = [r["partialFingerprints"]["primaryLocationLineHash"] for r in self.scan()["results"]]
        self.assertEqual((len(prints), len(set(prints))), (2, 2))

    def test_notes_and_limitations_are_not_results(self):
        self.put("WARP.md", "Be brief.\n")
        self.put("AGENTS.md", "Be brief.\n")
        self.put("CLAUDE.md", "Be kind.\n")
        self.put(".clinerules/bad.md", "\0")
        run = self.scan(code=2)
        self.assertEqual(run["results"], [])
        notes = run["invocations"][0]["toolExecutionNotifications"]
        kinds = {n["descriptor"]["id"] for n in notes}
        self.assertLessEqual({"coverage/agent-first-match", "coverage/claude-no-import", "scan/limitation"}, kinds)
        self.assertEqual(run["properties"]["status"], "incomplete")
        self.assertIs(run["invocations"][0]["executionSuccessful"], False)
        (self.root / ".clinerules/bad.md").unlink()
        self.assertIs(self.scan()["invocations"][0]["executionSuccessful"], True)

    def test_withheld_paths(self):
        self.conflict("secret;name/")
        self.conflict()
        report = json.loads(self.run_cli(self.root, "--format", "json")[1])
        text = json.dumps(clash_sarif.sarif_log(report, withhold=True))
        self.assertNotIn("secret;name", text)
        self.assertNotIn("secret%3Bname", text)
        self.assertIn("a guide whose path is withheld", text)
        self.assertIn("scan/withheld", text)

    def test_gitlab_file(self):
        self.conflict("web/")
        target = self.root / "quality.json"
        self.assertEqual(self.run_cli(self.root, "--gitlab", target, "--path-prefix", "apps")[0], 0)
        raw = target.read_bytes()
        rows = json.loads(raw.decode("utf-8"))
        self.assertTrue(raw.startswith(b"["))
        self.assertNotIn(MARKER.encode(), raw)
        self.assertEqual({row["severity"] for row in rows}, {"minor", "info"})
        self.assertEqual(set(rows[0]), {"description", "check_name", "fingerprint", "severity", "location"})
        self.assertEqual(rows[0]["location"], {"path": "apps/web/AGENTS.md", "lines": {"begin": 2}})
        self.assertEqual(len({row["fingerprint"] for row in rows}), 2)

    def test_wrong_use_is_refused_before_a_scan(self):
        taken = self.put("taken.sarif")
        new = self.root / "new.sarif"
        for args in (("--sarif", taken), ("--sarif", self.root / "x.json"), ("--gitlab", self.root / "x.sarif"),
                     # A later scan would read this file as the package file of the project.
                     ("--gitlab", self.root / "package.json"), ("--gitlab", self.root / "Package.JSON"),
                     ("--sarif-include-text",), ("--path-prefix", "a"), ("--sarif", new, "--path-prefix", "../a"),
                     ("--sarif", new, "--path-prefix", "C:/a"), ("--sarif", new, "--pair", "a", "b"),
                     ("--sarif", new, "--focus", "a:1"), ("--sarif", new, "--related-since=main")):
            with self.subTest(args=args), patch.object(review, "main", side_effect=AssertionError):
                self.assertEqual(self.run_cli(*args)[0], 2)
        self.assertEqual(taken.read_text(encoding="utf-8"), "Use Node.js 18.\n")
        self.conflict()
        code, _, err = self.run_cli(self.root, "--sarif", self.root / "missing/new.sarif")
        self.assertEqual(code, 2)
        self.assertNotIn(str(self.root), err)

    def test_a_file_with_part_of_the_findings_is_refused(self):
        self.conflict()
        new = {"--sarif": self.root / "new.sarif", "--gitlab": self.root / "new.json"}
        for option, path in new.items():
            for part in (("--changed-since", "HEAD"), ("--changed-since=HEAD",), ("--changed", "HEAD"), ("--c", "HEAD"),
                         ("--c=HEAD",), ("--review-since", "HEAD", "--semantic", "x"), ("--rev=HEAD",),
                         ("--related-since", "HEAD"), ("--rel", "HEAD")):
                for args in ((self.root, option, path, *part), (*part, option, path, self.root),
                             (*part, f"{option}={path}", self.root)):
                    with self.subTest(args=args[1:]), patch.object(review, "main", side_effect=AssertionError):
                        code, out, err = self.run_cli(*args)
                        self.assertEqual((code, out), (2, ""))
                        self.assertIn("makes the other alerts look closed when it is uploaded", err)
                        self.assertFalse(path.exists())
        text = (ROOT / "docs/sarif-reference.md").read_text(encoding="utf-8")
        self.assertIn("refused with `--changed-since`, `--review-since` and `--related-since`, because", text)

    def test_the_file_says_for_which_agents_it_was_made(self):
        self.conflict()
        self.put("apps/.clinerules/a.md", "Be brief.\n")
        text = (ROOT / "docs/sarif-reference.md").read_text(encoding="utf-8")
        every = ",".join(reversed(EVERY))
        expected = {(): ("none named", "guides=all/"), ("--root-only",): ("none named", "guides=root-only/"),
                    ("--agents", "all"): ("all", "agents=all/"), ("--agents", every): ("all", "agents=all/"),
                    ("--agents", "Cline, claude-code"): ("claude,cline", "agents=claude,cline/"),
                    ("--agents", "claude,cline,claude"): ("claude,cline", "agents=claude,cline/"),
                    ("--agents", "cline"): ("cline", "agents=cline/"),
                    ("--agents", "all", "--root-only"): ("all", "guides=root-only/agents=all/"),
                    ("--root", "--agents", "claude"): ("claude", "guides=root-only/agents=claude/")}
        for args, (agents, last) in expected.items():
            code = 2 if agents == "cline" else 0
            with self.subTest(args=args):
                self.assertIn("`context-clash/" + last.replace("agents=cline", "agents=claude,cline").replace(
                    "only/agents=claude/", "only/agents=claude,cline/") + "`", text)
            run = self.scan(*args, code=code)
            self.assertEqual((run["properties"]["agents"], run["automationDetails"]["id"]),
                             (agents, "context-clash/" + last))
            run = self.scan(*args, "--path-prefix", "apps/agents=x", code=code)
            self.assertEqual(run["automationDetails"]["id"], "context-clash/apps/agents%3Dx/" + last)
        for word in ("`none named`", "`context-clash/agents=claude,cline/`"):
            self.assertIn(word, text)
        self.assertNotIn("category: ", text)

    def test_a_part_of_a_checkout_needs_its_place(self):
        """The file of one folder must not replace the results of the whole checkout."""
        self.conflict("apps/web/")
        self.conflict()
        (self.root / ".git").mkdir()
        for option, name in (("--sarif", "part.sarif"), ("--gitlab", "part.json")):
            path = self.root / name
            for folder in ("apps/web", "apps"):
                for more in ((), ("--root-only",), ("--agents", "all"), ("--path-prefix", ".")):
                    code, out, err = self.run_cli(self.root / folder, option, path, *more)
                    self.assertEqual((code, out, len(err.splitlines())), (2, "", 1))
                    self.assertIn("--path-prefix", err)
                    self.assertNotIn(str(self.root), err)
                    self.assertFalse(path.exists())
            self.assertEqual(self.run_cli(self.root / "apps/web", option, path, "--path-prefix", "apps/web")[0], 0)
        run = json.loads((self.root / "part.sarif").read_text(encoding="utf-8"))["runs"][0]
        self.assertEqual(run["automationDetails"]["id"], "context-clash/apps/web/guides=all/")
        self.assertEqual(self.scan()["automationDetails"]["id"], "context-clash/guides=all/")
        # Without a file nothing has to be told apart. The top of an inner checkout is a top too.
        self.assertEqual(self.run_cli(self.root / "apps/web")[0], 0)
        self.put("apps/web/.git", "gitdir: ../../.git/modules/web\n")
        self.assertEqual(self.run_cli(self.root / "apps/web", "--sarif", self.root / "inner.sarif")[0], 0)

    def test_shared_files_say_for_which_agents_a_finding_holds(self):
        self.put("AGENTS.override.md", "Run `npm ci`.\n")
        self.put("AGENTS.md", "Never run `npm ci`.\n")
        table = self.root / "t.json"
        result, = self.scan("--agents", "codex,continue", "--gitlab", table)["results"]
        self.assertEqual((result["level"], result["properties"]["agents"]),
                         ("note", {"both": ["codex"], "first": [], "second": []}))
        for text in (result["message"]["text"], json.loads(table.read_text(encoding="utf-8"))[0]["description"]):
            self.assertTrue(text.endswith(" May load both guides: OpenAI Codex."), text)
        result, = self.scan()["results"]
        self.assertEqual(result["properties"], {"confidence": "strong"})

    def test_the_root_only_note_names_its_agent(self):
        self.put("AGENTS.md", "Be brief.\n")
        for path in ("apps/.kiro/steering/a.md", "apps/.clinerules/a.md"):
            self.put(path, "Be brief.\n")
        notices = self.scan()["invocations"][0]["toolExecutionNotifications"]
        self.assertEqual({(n["message"]["text"].partition(" reads this kind")[0],
                           n["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]) for n in notices},
                         {("Guide coverage. Kiro", "apps/.kiro/steering/a.md"),
                          ("Guide coverage. Cline", "apps/.clinerules/a.md")})

    @unittest.skipUnless(os.name == "posix", "The job line is for a POSIX shell")
    def test_the_gitlab_job_line(self):
        """Run the line of the guide. The report stays when the gate stops the job, and only then or on success."""
        text = (ROOT / "docs/sarif-reference.md").read_text(encoding="utf-8")
        job = text.split("## GitLab job")[1].split("```yaml\n")[1].split("```")[0]
        line = re.search(r"(?m)^    - (context-clash \. .*)$", job)[1]
        # A preview build is distributed as a zipapp. The copyable PyPI job
        # must stay pinned to the latest stable version until release.
        published = review.VERSION
        if ".dev" in published:
            stable = (p.parent.name[1:] for p in (ROOT / "downloads").glob("v*/context-clash-review.pyz")
                      if re.fullmatch(r"v\d+\.\d+\.\d+", p.parent.name))
            published = max(stable, key=lambda v: tuple(map(int, v.split("."))))
        self.assertIn(f"- python3 -m pip install context-clash=={published}\n", job)
        self.assertIn("--fail-on strong", line)
        for name, texts, code, kept in (("strong", ("Run `npm ci`.\n", "Never run `npm ci`.\n"), 1, True),
                                        ("none", ("Be brief.\n", "Be brief.\n"), 0, True),
                                        ("one", ("Be brief.\n",), 2, False),
                                        ("partial", ("Run `npm ci`.\n", "\0"), 2, False)):
            with self.subTest(name=name):
                for guide, content in zip(("AGENTS.md", "CLAUDE.md"), texts):
                    self.put(f"{name}/{guide}", content)
                env = dict(os.environ, CONTEXT_CLASH_DIR=str(ROOT), PYTHONDONTWRITEBYTECODE="1", PY=sys.executable)
                result = subprocess.run(["sh", "-e", "-c", line.replace("context-clash", '"$PY" "$CONTEXT_CLASH_DIR/clash_options.py"', 1)], env=env, text=True,
                                        cwd=str(self.root / name), capture_output=True, timeout=60, check=False)
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertIn(f"Guides read: {1 if name in ('one', 'partial') else 2}.", result.stdout)
                self.assertEqual((self.root / name / "context-clash.json").exists(), kept)

    def test_a_linked_guide_is_complete_only_if_its_text_was_read(self):
        text = (ROOT / "docs/sarif-reference.md").read_text(encoding="utf-8")
        self.assertIn("**Use a gate only in repositories with at least two guides.**", text)
        self.assertIn("**A `CLAUDE.md` that links to `AGENTS.md` is fine.**", text)
        self.put("AGENTS.md", "Use Node.js 20.\n")
        self.put(".clinerules/a.md", "Use Node.js 18.\n")
        self.put("CLAUDE.md", "@AGENTS.md\n")
        self.assertEqual(self.scan()["properties"]["status"], "complete")
        (self.root / "CLAUDE.md").unlink()
        try:
            os.symlink("AGENTS.md", str(self.root / "CLAUDE.md"))
        except (OSError, NotImplementedError):
            self.skipTest("This account cannot create symbolic links")
        self.assertEqual(self.scan()["properties"]["status"], "complete")
        (self.root / "CLAUDE.md").unlink()
        self.put("docs/rules.md", "Use Node.js 22.\n")
        os.symlink("docs/rules.md", str(self.root / "CLAUDE.md"))
        self.assertEqual(self.scan(code=2)["properties"]["status"], "incomplete")

    def test_gate_and_file_work_together(self):
        self.conflict()
        self.assertEqual(len(self.scan("--fail-on", "strong", code=1)["results"]), 2)


@unittest.skipUnless(os.name == "posix", "The action targets hosted Ubuntu runners")
class ActionSarifTests(Project):
    def setUp(self):
        super().setUp()
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()

    def review(self, sarif="", code=0, **extra):
        files = {name: self.root / name for name in ("GITHUB_STEP_SUMMARY", "GITHUB_OUTPUT")}
        for path in files.values():
            path.write_bytes(b"")
        env = dict(os.environ, GITHUB_WORKSPACE=str(self.workspace), CLASH_FAIL_ON="never", CLASH_SARIF_FILE=sarif,
                   CLASH_AGENTS="all",
                   **{name: str(path) for name, path in files.items()})
        env.update(extra)
        result = subprocess.run([sys.executable, "-I", "-S", "-B", str(ROOT / "scripts/action_review.py")],
                                cwd=str(self.workspace), env=env, capture_output=True, text=True, timeout=60, check=False)
        self.log = result.stdout + result.stderr
        self.assertEqual(result.returncode, code, self.log)
        self.shared = self.log + "".join(path.read_text(encoding="utf-8") for path in files.values())
        self.assertNotIn(str(self.root), self.shared)

    def guides(self, folder=""):
        self.put(folder + ".clinerules/a.md", f"Never run `npm run {MARKER}`.\n", root=self.workspace)
        self.put(folder + "AGENTS.md", f"Run `npm run {MARKER}`.\n", root=self.workspace)

    def test_input_reaches_the_script(self):
        manifest = (ROOT / "action.yml").read_text(encoding="utf-8")
        self.assertIn("  sarif-file:\n", manifest)
        self.assertIn("CLASH_SARIF_FILE: ${{ inputs.sarif-file }}\n", manifest)
        self.assertIn("  agents:\n", manifest)
        self.assertIn("CLASH_AGENTS: ${{ inputs.agents }}\n", manifest)

    def test_more_agents_are_read_on_request_only(self):
        self.guides()
        self.review(CLASH_FAIL_ON="strong", code=1)
        self.assertIn(".clinerules/a.md", self.shared)
        self.review(CLASH_FAIL_ON="strong", code=1, CLASH_AGENTS="cline")
        self.assertIn("| Second guide | Agents |\n| --- | --- | --- | --- | --- |\n", self.shared)
        self.assertIn("| `AGENTS.md:1` | Loads both guides: Cline. |\n", self.shared)
        for agents, files in (("", 1), ("kiro", 1)):
            self.review(CLASH_FAIL_ON="never", CLASH_AGENTS=agents)
            self.assertIn(f"files={files}\n", self.shared)
            self.assertNotIn(".clinerules", self.shared)
        self.review(CLASH_AGENTS="nobody\n", code=2)
        self.assertIn("Invalid agents value", self.log)
        self.assertNotIn("nobody", self.shared)

    def test_the_summary_and_the_file_name_the_agents(self):
        self.guides()
        self.put("apps/.kiro/steering/a.md", "Be brief.\n", root=self.workspace)
        line = "\nAgents in this review: `%s`.\n"
        for number, (agents, shown, gate, code) in enumerate((
                ("", None, "never", 0), ("all", "all", "strong", 1), ("Kiro,openai-codex", "codex,kiro", "never", 0),
                ("kiro", "kiro", "strong", 2))):
            with self.subTest(agents=agents):
                self.review(f"{number}.sarif", code, CLASH_AGENTS=agents, CLASH_FAIL_ON=gate)
                text = (self.root / "GITHUB_STEP_SUMMARY").read_text(encoding="utf-8")
                self.assertTrue(text.startswith("## Context Clash\n"))
                self.assertEqual(text.count("Agents in this review"), int(shown is not None))
                if shown:
                    self.assertTrue(text.endswith(line % shown))
                    self.assertIn("| `apps/.kiro/steering/a.md` | Kiro reads this kind of guide from the project root "
                                  "only. |", text)
                run = json.loads((self.workspace / f"{number}.sarif").read_text(encoding="utf-8"))["runs"][0]
                self.assertEqual(run["properties"]["agents"], shown or "none named")
                self.assertEqual(run["automationDetails"]["id"],
                                 "context-clash/" + (f"agents={shown}/" if shown else "guides=five-families/"))
                if shown:
                    # The same scope has the same category from the command.
                    local = self.root / f"{number}.sarif"
                    self.run_cli(self.workspace, "--agents", agents, "--sarif", local)
                    details = json.loads(local.read_text(encoding="utf-8"))["runs"][0]["automationDetails"]
                    self.assertEqual(details, run["automationDetails"])
        # A run that is refused has no summary, so it gets no line either.
        self.review("0.sarif", 2, CLASH_AGENTS="kiro")
        self.assertNotIn("Agents in this review", self.shared)

    def test_one_agent_does_not_stop_on_a_guide_that_it_leaves_out(self):
        run, never = f"Run `npm run {MARKER}`.\n", f"Never run `npm run {MARKER}`.\n"
        parent = self.workspace
        for folder in ("base/", "proposal/"):
            self.put(folder + "CLAUDE.md", run, root=parent)
            self.put(folder + "AGENTS.md", "Be brief.\n" if folder == "base/" else never, root=parent)
        snapshots = {"CLASH_BASE_PATH": "base", "CLASH_PROJECT_PATH": "proposal"}
        for more in (snapshots, {"GITHUB_WORKSPACE": str(parent / "proposal")}):
            with self.subTest(more=more):
                self.review(CLASH_FAIL_ON="strong", CLASH_AGENTS="claude", **more)
                self.assertIn("1 candidate (0 strong)", self.log)
                self.assertNotIn(MARKER, self.shared)
                self.assertNotIn("Codex", self.shared)
                for agents in ("claude,codex", "all", ""):
                    self.review(CLASH_FAIL_ON="strong", CLASH_AGENTS=agents, code=1, **more)
        for folder in ("base/", "proposal/"):
            self.put(folder + "CLAUDE.md", "@AGENTS.md\n" + run, root=parent)
        for more in (snapshots, {"GITHUB_WORKSPACE": str(parent / "proposal")}):
            self.review(CLASH_FAIL_ON="strong", CLASH_AGENTS="claude", code=1, **more)

    def test_notes_of_one_agent_agree_in_every_output(self):
        for name in ("AGENTS.md", "CLAUDE.md", "WARP.md", ".clinerules/a.md"):
            self.put(name, f"Use the {MARKER} notes for {name}.\n", root=self.workspace)
        for agents, kinds in (("claude", {"claude-no-import"}), ("codex,claude", {"claude-no-import", "codex-no-auto-load"}),
                              ("cline", set()), ("warp", {"agent-first-match"}), ("opencode", {"agent-first-match"})):
            with self.subTest(agents=agents):
                name = agents.replace(",", "-")
                log, table = self.workspace / f"{name}.sarif", self.root / f"{name}.json"
                self.review(log.name, CLASH_AGENTS=agents)
                self.assertIn(f"coverage_notes={len(kinds)}\n", self.shared)
                local = self.root / f"{name}.sarif"
                code, out, _ = self.run_cli(self.workspace, "--agents", agents, "--sarif", local, "--gitlab", table,
                                            "--counts-only")
                self.assertEqual(code, 0)
                self.assertIn(f"Coverage notes: {len(kinds)}.", out)
                for path in (log, local):
                    notices = json.loads(path.read_text(encoding="utf-8"))["runs"][0]["invocations"][0][
                        "toolExecutionNotifications"]
                    self.assertEqual({n["descriptor"]["id"] for n in notices}, {"coverage/" + kind for kind in kinds})
                for text in (out, self.shared, table.read_text(encoding="utf-8"), local.read_text(encoding="utf-8")):
                    self.assertNotIn(MARKER, text)

    def test_a_header_that_may_not_be_valid_yaml(self):
        """The note has a path only in the text, the JSON and the summary. The shared files have a count."""
        def rules(folder, form):
            for part, kind, text in (("a", "ts", "Run"), ("b", "py", "Never run")):
                header = f"paths: {form % kind}\ndescription: {MARKER}"
                self.put(f"{folder}.claude/rules/{part}.md", f"---\n{header}\n---\n{text} `npm run {MARKER}`.\n",
                         root=self.workspace)
            self.put(folder + "AGENTS.md", "Be brief.\n", root=self.workspace)

        rules("", "**/*.%s")
        for agents, kind, strong in (("claude", "agent-header-loads", 1), ("amp", "agent-header-unclear", 0)):
            with self.subTest(agents=agents):
                self.review(f"{agents}.sarif", CLASH_AGENTS=agents, CLASH_FAIL_ON="strong", code=strong)
                self.assertIn(f"| `.claude/rules/a.md` | {clash_sarif.NOTES[kind]} |", self.shared)
                table, local = self.root / f"{agents}.json", self.root / f"{agents}.sarif"
                _, counts, _ = self.run_cli(self.workspace, "--agents", agents, "--counts-only", "--gitlab", table,
                                            "--sarif", local)
                self.assertIn("Coverage notes: 2.", counts)
                self.assertNotIn("rules", counts)
                for path in (local, self.workspace / f"{agents}.sarif"):
                    notices = json.loads(path.read_text(encoding="utf-8"))["runs"][0]["invocations"][0][
                        "toolExecutionNotifications"]
                    self.assertEqual([n["descriptor"]["id"] for n in notices], ["coverage/" + kind])
                    self.assertIn(": 2.", notices[0]["message"]["text"])
                    self.assertNotIn("locations", notices[0])
                self.assertNotIn("YAML", table.read_text(encoding="utf-8"))
                for text in (counts, self.shared, table.read_text(encoding="utf-8"), local.read_text(encoding="utf-8")):
                    self.assertNotIn(MARKER, text)
        # A pull request that takes the quotes away brings a new finding.
        rules("base/", '"**/*.%s"')
        rules("proposal/", "**/*.%s")
        snapshots = {"CLASH_BASE_PATH": "base", "CLASH_PROJECT_PATH": "proposal", "CLASH_FAIL_ON": "strong"}
        self.review(CLASH_AGENTS="claude", code=1, **snapshots)
        self.assertIn("1 candidate (1 strong)", self.log)
        rules("base/", "**/*.%s")
        self.review(CLASH_AGENTS="claude", **snapshots)
        self.assertIn("unchanged_candidates=1\n", self.shared)
        rules("proposal/", '"**/*.%s"')
        self.review(CLASH_AGENTS="claude", **snapshots)
        self.assertIn("lost_pairs=1\n", self.shared)

    def test_a_new_guide_that_only_the_base_has(self):
        """Listed in the guide as an exception. The input agents is set and the base had one more guide."""
        for folder in ("base/", "proposal/"):
            for name in ("AGENTS.md", "CLAUDE.md"):
                self.put(folder + name, "Be brief.\n", root=self.workspace)
        self.put("base/.clinerules/a.md", "Be kind.\n", root=self.workspace)
        snapshots = {"CLASH_BASE_PATH": "base", "CLASH_PROJECT_PATH": "proposal", "CLASH_FAIL_ON": "any"}
        self.review(CLASH_AGENTS="", **snapshots)
        self.assertIn("edited_guides=0\n", self.shared)
        self.assertIn("lost_pairs=0\n", self.shared)
        self.review(CLASH_AGENTS="all", **snapshots)
        self.assertIn("edited_guides=1\n", self.shared)
        self.assertIn("lost_pairs=2\n", self.shared)
        # A guide that cannot be read makes the comparison unavailable, as with the old names.
        self.put("base/.clinerules/a.md", "\0", root=self.workspace)
        self.review(CLASH_AGENTS="", **snapshots)
        self.review(CLASH_AGENTS="all", code=2, **snapshots)
        self.assertIn("Comparison unavailable", self.log)
        (self.workspace / "base/.clinerules/a.md").unlink()
        os.symlink(str(self.root), str(self.workspace / "base/WARP.md"))
        self.review(CLASH_AGENTS="all", **snapshots)
        self.assertIn("absent_coverage_notes=0\n", self.shared)
        (self.workspace / "base/WARP.md").unlink()
        os.symlink(str(self.put("outside.md")), str(self.workspace / "base/WARP.md"))
        self.review(CLASH_AGENTS="", **snapshots)
        self.assertIn("absent_coverage_notes=0\n", self.shared)
        # The base is not fully read, so nothing can be said about what is new.
        self.review(CLASH_AGENTS="all", code=2, **snapshots)
        self.assertIn("Comparison unavailable", self.log)

    def test_local_command_gives_the_same_result(self):
        self.guides()
        self.review(CLASH_FAIL_ON="strong", code=1)
        code, out, _ = self.run_cli(self.workspace, "--agents", "all", "--fail-on", "strong", "--counts-only")
        self.assertEqual(code, 1)
        self.assertIn("Candidates: 1 (1 strong)", out)
        self.assertIn("1 candidate (1 strong)", self.log)

    def test_partial_scan_writes_no_file(self):
        self.guides()
        self.put("CLAUDE.md", "\0", root=self.workspace)
        self.review("clash.sarif", 2, CLASH_FAIL_ON="strong")
        self.review("clash.sarif", 2)
        self.assertIn("No SARIF file was created, because the scan is incomplete.", self.log)
        self.assertIn("status=incomplete", self.shared)
        self.assertFalse((self.workspace / "clash.sarif").exists())
        # Without the input nothing is missing.
        self.review()
        self.assertIn("status=incomplete", self.shared)
        # A file without the finding of a subfolder that was not read could close its alert.
        self.put("CLAUDE.md", "Be brief.\n", root=self.workspace)
        self.put(".kiro/steering/a.md", "Be brief.\n", root=self.workspace)
        self.put("shared/a.md", "Never run `npm ci`.\n", root=self.workspace)
        os.symlink("../../shared", str(self.workspace / ".kiro/steering/linked"))
        for agents in ("kiro", "all"):
            self.review("clash.sarif", 2, CLASH_FAIL_ON="strong", CLASH_AGENTS=agents)
            self.assertIn("No SARIF file was created, because the scan is incomplete.", self.log)
            self.assertFalse((self.workspace / "clash.sarif").exists())

    def test_snapshots_do_not_share_headers(self):
        header = "---\nglobs: '**/*.ts'\n---\n"
        self.put("base/.amazonq/rules/a.md", header + "Be brief.\n", root=self.workspace)
        self.put("base/AGENTS.md", "Be brief.\n", root=self.workspace)
        for folder in ("base", "proposal"):
            self.put(folder + "/.cursor/rules/a.mdc", header + "Always use Node.js 18.\n", root=self.workspace)
            self.put(folder + "/.cursor/rules/b.mdc", "---\nglobs: '**/*.py'\n---\nAlways use Node.js 20.\n",
                     root=self.workspace)
        self.put("proposal/AGENTS.md", "Be brief.\n", root=self.workspace)
        self.review(CLASH_BASE_PATH="base", CLASH_PROJECT_PATH="proposal")
        for line in ("candidates=0\n", "absent_candidates=0\n", "pairs=2\n"):
            self.assertIn(line, self.shared)

    def test_file_is_written_without_text_or_unusual_paths(self):
        self.guides()
        self.guides("secret;name/")
        (self.workspace / "out").mkdir()
        self.review("out/clash.sarif", 1, CLASH_FAIL_ON="strong")
        raw = (self.workspace / "out/clash.sarif").read_text(encoding="utf-8")
        run = json.loads(raw)["runs"][0]
        self.assertIn(".clinerules/a.md", self.shared)
        self.assertGreaterEqual(len(run["results"]), 1)
        for word in (MARKER, "secret;name", "secret%3Bname", str(self.root)):
            self.assertNotIn(word, raw)
            self.assertNotIn(word, self.shared)

    def test_agent_notes_have_a_fixed_summary_text(self):
        self.put("WARP.md", "Be brief.\n", root=self.workspace)
        self.put("AGENTS.md", "Be brief.\n", root=self.workspace)
        self.review()
        self.assertIn(clash_sarif.NOTES["agent-first-match"], self.shared)

    def test_unusual_targets_are_refused(self):
        self.guides()
        self.put("taken.sarif", root=self.workspace)
        os.symlink(str(self.root), str(self.workspace / "link"))
        for name in ("../x.sarif", "/tmp/x.sarif", "a b.sarif", "x.json", "missing/x.sarif", "link/x.sarif",
                     "taken.sarif", ".git/x.sarif", "x\n.sarif"):
            with self.subTest(name=name):
                self.review(name, 2)
                self.assertIn("Cannot create the SARIF file", self.log)
        self.assertFalse((self.root / "x.sarif").exists())

    def test_filtered_review_refuses_the_file(self):
        self.guides("base/")
        self.guides("proposal/")
        self.review("x.sarif", 2, CLASH_BASE_PATH="base", CLASH_PROJECT_PATH="proposal")
        self.assertFalse((self.workspace / "x.sarif").exists())


class BatchTests(Project):
    def test_table_has_counts_rules_and_digests_without_text(self):
        for name, text in (("one", f"Never run `npm run {MARKER}`.\n"), ("two", "Be brief.\n")):
            self.put(name + "/AGENTS.md", f"Run `npm run {MARKER}`.\n")
            self.put(name + "/.clinerules/a.md", text)
        (self.root / "empty").mkdir()
        main = runpy.run_path(str(ROOT / "examples/scan_checkouts.py"))["main"]
        folders = [self.root / name for name in ("one", "two", "empty", "missing")]

        def scan(name, *args):
            table, lines = self.root / (name + ".csv"), self.root / (name + ".jsonl")
            self.assertEqual(self.run_cli(*folders, "--csv", table, "--jsonl", lines, *args, run=main)[0], 0)
            return table.read_bytes(), lines.read_bytes()

        first = scan("a")
        self.assertEqual(first, scan("b"))
        for raw in first:
            self.assertNotIn(MARKER.encode(), raw)
            self.assertNotIn(str(self.root).encode(), raw)
            self.assertNotIn(b"\r", raw)
        rows = list(csv.DictReader(first[0].decode("utf-8").splitlines()))
        self.assertEqual([(r["checkout"], r["status"], r["rules"]) for r in rows],
                         [("one", "complete", "command-polarity=1"), ("two", "complete", ""),
                          ("empty", "no-comparable-pairs", ""), ("missing", "unreadable", "")])
        data = [json.loads(line) for line in first[1].decode("utf-8").splitlines()]
        self.assertEqual([f["path"] for f in data[0]["files"]], [".clinerules/a.md", "AGENTS.md"])
        self.assertNotEqual(data[0]["guides_sha256"], data[1]["guides_sha256"])
        self.assertIn("codex", data[0]["files"][1]["agents"])
        self.assertEqual({(r["agents"], len(d["selected_agents"])) for r, d in zip(rows, data)}, {("none named", 0)})
        rows = scan("c", "--agents", "codex")[1].decode("utf-8").splitlines()
        self.assertEqual(json.loads(rows[0])["guides"], 1)
        rows = scan("d", "--agents", "all")
        self.assertIn(b",all,", rows[0])
        self.assertEqual(json.loads(rows[1].decode("utf-8").splitlines()[0])["selected_agents"], list(EVERY))

    def table(self, *folders, code=0, name="t", out=None):
        """Run the example and return the output and the rows."""
        main = runpy.run_path(str(ROOT / "examples/scan_checkouts.py"))["main"]
        table, lines = (out or self.root) / (name + ".csv"), (out or self.root) / (name + ".jsonl")
        found = self.run_cli(*folders, "--csv", table, "--jsonl", lines, run=main)
        self.assertEqual(found[0], code, found)
        self.assertEqual((table.exists(), lines.exists()), (code == 0, code == 0))
        rows = list(csv.DictReader(table.read_text(encoding="utf-8").splitlines())) if code == 0 else []
        return found[1] + found[2], rows

    def test_output_folders_are_checked_before_the_scan(self):
        self.put("one/AGENTS.md")
        main = runpy.run_path(str(ROOT / "examples/scan_checkouts.py"))["main"]
        good, bad = self.root / "ok.csv", self.root / "nodir/t.jsonl"
        for args, option in ((("--csv", self.root / "nodir/t.csv", "--jsonl", self.root / "g.jsonl"), "--csv"),
                             (("--csv", good, "--jsonl", bad), "--jsonl"),
                             (("--csv", good, "--jsonl", self.root / "one/AGENTS.md/t.jsonl"), "--jsonl"),
                             (("--csv", good, "--jsonl", self.root / ("x" * 400)), "cannot be created")):
            with self.subTest(option=option), patch.object(clash_inputs, "load_project", side_effect=AssertionError):
                code, out, err = self.run_cli(self.root / "one", *args, run=main)
                self.assertEqual((code, out), (2, ""))
                self.assertIn(option, err)
                self.assertNotIn(str(self.root), err)
                self.assertFalse(good.exists())
        # A table with the name of a guide would be a guide of the next scan. A second value would be lost.
        lines = self.root / "ok.jsonl"
        for args, text in ((("--csv", self.root / "one/CLAUDE.md", "--jsonl", lines), "Choose a .csv file"),
                           (("--csv", good, "--jsonl", self.root / "one/package.json"), "a .jsonl file"),
                           (("--csv", good, "--jsonl", lines, "--agents", "cline", "--agents", "codex"), "only once"),
                           (("--csv", good, "--csv", self.root / "b.csv", "--jsonl", lines), "only once")):
            with self.subTest(text=text), patch.object(clash_inputs, "load_project", side_effect=AssertionError):
                code, out, err = self.run_cli(self.root / "one", *args, run=main)
                self.assertEqual((code, out), (2, ""))
                self.assertIn(text, err)
        self.assertEqual(sorted(path.name for path in (self.root / "one").iterdir()), ["AGENTS.md"])
        # A folder that goes away during the scan leaves no file behind, so the same command works later.
        (self.root / "out").mkdir()
        known = clash_agents._load

        def load(*args):
            (self.root / "out").rmdir()
            return known(*args)

        args = (self.root / "one", "--csv", good, "--jsonl", self.root / "out/t.jsonl")
        with patch.object(clash_agents, "_load", load):
            code, _, err = self.run_cli(*args, run=main)
        self.assertEqual((code, good.exists()), (2, False), err)
        self.assertIn("No file was left.", err)
        (self.root / "out").mkdir()
        self.assertEqual(self.run_cli(*args, run=main)[0], 0)

    def test_repeated_folder_names_get_the_folder_above(self):
        for name in ("a/one", "b/one", "x/c/one", "y/c/one", "a/two"):
            self.put(name + "/AGENTS.md")
        _, rows = self.table(*(self.root / n for n in ("a/one", "b/one", "a/two")))
        self.assertEqual([r["checkout"] for r in rows], ["a/one", "b/one", "two"])
        _, rows = self.table(*(self.root / n for n in ("x/c/one", "a/one", "y/c/one")), name="u")
        self.assertEqual([r["checkout"] for r in rows], ["x/c/one", "a/one", "y/c/one"])
        text, _ = self.table(self.root / "a/one", self.root / "b/one", self.root / "a/../a/one", name="v", code=2)
        self.assertIn("Checkout 3 is the same folder as checkout 1.", text)
        text, _ = self.table(self.root / "a/one", self.root / "bad\x1bname", name="v", code=2)
        self.assertIn("Checkout 2 needs a folder name of printable characters.", text)
        self.assertNotIn("\x1b", text)

    def test_the_last_line_counts_every_status(self):
        self.put("full/AGENTS.md")
        self.put("full/CLAUDE.md")
        self.put("single/AGENTS.md")
        self.put("partial/AGENTS.md", "\0")
        text, _ = self.table(self.root / "nosuch", self.root / "full")
        self.assertEqual(text, "Scanned 2 checkouts. Complete: 1. Unreadable: 1.\n")
        text, _ = self.table(*(self.root / n for n in ("nosuch", "full", "single", "partial")), name="u")
        self.assertEqual(text, "Scanned 4 checkouts. Complete: 1. Incomplete: 1. No comparable pairs: 1. "
                               "Unreadable: 1.\n")
        text, _ = self.table(self.root / "single", name="v")
        self.assertEqual(text, "Scanned 1 checkouts. Complete: 0. No comparable pairs: 1.\n")

    def test_the_commit_of_each_checkout(self):
        def git(folder, *args):
            return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c",
                                   "commit.gpgsign=false", *args], cwd=str(self.root / folder), check=True,
                                  capture_output=True, text=True).stdout.strip()

        def state(folder):
            base = self.root / folder / ".git"
            return {str(p): (p.stat().st_mtime_ns, p.stat().st_size) for p in [base, *base.rglob("*")]}

        for name in ("here", "detached", "fresh", "plain"):
            self.put(name + "/AGENTS.md")
        self.put("here/apps/web/AGENTS.md")
        for name in ("here", "detached", "fresh"):
            git(name, "init", "-q")
        for name in ("here", "detached"):
            for text in ("one", "two"):
                self.put(name + "/AGENTS.md", text + "\n")
                git(name, "add", "-A")
                git(name, "commit", "-qm", text)
        first = git("detached", "rev-parse", "HEAD~1")
        git("detached", "checkout", "-q", first)
        self.put("here/AGENTS.md", "not committed\n")
        names = ("here", "detached", "fresh", "plain", "here/apps/web", "nosuch")
        before = {name: state(name) for name in names[:3]}
        with patch.dict(os.environ, {"GIT_DIR": str(self.root / "here/.git")}):
            _, rows = self.table(*(self.root / name for name in names))
        self.assertEqual({name: state(name) for name in names[:3]}, before)
        self.assertEqual([row["commit"] for row in rows], [git("here", "rev-parse", "HEAD"), first, "", "", "", ""])
        self.assertEqual(list(rows[0])[:2], ["checkout", "commit"])

    def test_the_guide_defines_every_column(self):
        text = (ROOT / "docs/agent-files-reference.md").read_text(encoding="utf-8").split("## Many checkouts in one table")[1]
        columns = runpy.run_path(str(ROOT / "examples/scan_checkouts.py"))["COLUMNS"]
        self.assertIn("\n" + ",".join(columns) + "\n", text)
        bullets = "\n".join(line for line in text.splitlines() if line.startswith("- "))
        for name in columns:
            self.assertIn(f"`{name}`", bullets)
        for word in ("`complete`", "`incomplete`", "`no-comparable-pairs`", "`unreadable`", "for each pair of guides",
                     "A candidate is not a conflict yet.", "note the commit of the Context Clash checkout"):
            self.assertIn(word, bullets)

    def test_digest_of_the_package_files(self):
        main = runpy.run_path(str(ROOT / "examples/scan_checkouts.py"))["main"]
        manifest = '{"scripts": {"test-ui": "%s", "ui-test": "other"}}\n' % MARKER
        for name in ("c1", "c2", "c3", "c4", "c5"):
            self.put(name + "/AGENTS.md", "Run UI tests with `npm run test-ui`.\n")
            self.put(name + "/CLAUDE.md", "Run UI tests with `npm run ui-test`.\n" if name != "c5" else "Be brief.\n")
            self.put(name + "/package.json", manifest)
        self.put("c2/package.json", manifest.replace("other", MARKER))
        (self.root / "c3/package.json").unlink()
        self.put("c4/package.json", "\0")
        self.put("c1/unused/package.json", "{}")
        names = ["c1", "c2", "c3", "c4", "c5"]
        results = []
        for number, order in enumerate((names, names[::-1], names[2:] + names[:2])):
            table, lines = self.root / f"{number}.csv", self.root / f"{number}.jsonl"
            self.assertEqual(self.run_cli(*(self.root / n for n in order), "--csv", table, "--jsonl", lines,
                                          run=main)[0], 0)
            for path in (table, lines):
                self.assertNotIn(MARKER, path.read_text(encoding="utf-8"))
                self.assertNotIn("npm", path.read_text(encoding="utf-8"))
            results.append({row["checkout"]: row for row in map(json.loads, lines.read_text(
                encoding="utf-8").splitlines())})
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[0], results[2])
        rows = results[0]
        # The same guides, and four states of the file that the command check looks for.
        self.assertEqual(len({rows[n]["guides_sha256"] for n in names[:4]}), 1)
        self.assertEqual(len({rows[n]["other_files_sha256"] for n in names[:4]}), 4)
        self.assertEqual([(f["path"], len(f["sha256"])) for f in rows["c1"]["other_files_read"]], [("package.json", 64)])
        self.assertEqual([rows[n]["other_files_read"][0]["sha256"] for n in ("c3", "c4")], ["absent", "unreadable"])
        self.assertEqual((rows["c5"]["other_files"], rows["c5"]["other_files_sha256"], rows["c5"]["other_files_read"]),
                         (0, "", []))
        self.assertEqual({(r["mentions_read"], r["mentions_not_found"]) for r in rows.values()}, {(0, 0)})

    def test_table_explains_rows_that_differ(self):
        """The agents or one of the two digests differ whenever the findings do."""
        self.put("q/AGENTS.md", "Run `npm ci`.\n")
        self.put("q/CLAUDE.md", f"See @{MARKER}.md\nNever run `npm ci`.\n")
        main = runpy.run_path(str(ROOT / "examples/scan_checkouts.py"))["main"]
        rows = []
        for number, (agents, text) in enumerate((("all", "Hi.\n"), ("claude", "Hi.\n"), ("claude", "@AGENTS.md\n"),
                                                 ("claude,codex", "Hi.\n"))):
            self.put(f"q/{MARKER}.md", text)
            table, lines = self.root / f"{number}.csv", self.root / f"{number}.jsonl"
            self.assertEqual(self.run_cli(self.root / "q", "--csv", table, "--jsonl", lines, "--agents", agents,
                                          run=main)[0], 0)
            rows.extend(csv.DictReader(table.read_text(encoding="utf-8").splitlines()))
            self.assertEqual(json.loads(lines.read_text(encoding="utf-8"))["other_files_read"], [])
            self.assertNotIn(MARKER, table.read_text(encoding="utf-8") + lines.read_text(encoding="utf-8"))
        self.assertEqual([(r["agents"], r["strong"], r["mentions_read"]) for r in rows],
                         [("all", "1", "1"), ("claude", "0", "1"), ("claude", "1", "1"), ("claude codex", "1", "1")])
        self.assertEqual(len({r["guides_sha256"] for r in rows}), 1)
        self.assertNotEqual(rows[1]["other_files_sha256"], rows[2]["other_files_sha256"])

    def batch(self, folder, agents):
        """Return the row and the text of both files for one checkout."""
        main = runpy.run_path(str(ROOT / "examples/scan_checkouts.py"))["main"]
        with tempfile.TemporaryDirectory() as temp:
            table, lines = Path(temp) / "t.csv", Path(temp) / "t.jsonl"
            self.assertEqual(self.run_cli(folder, "--csv", table, "--jsonl", lines, "--agents", agents, run=main)[0], 0)
            shared = table.read_text(encoding="utf-8") + lines.read_text(encoding="utf-8")
            return json.loads(lines.read_text(encoding="utf-8")), shared

    # A guide that is left out, so that the mentions of the other one are followed.
    MENTIONS = {
        "claude": ("CLAUDE.md", "AGENTS.md", "@%s"), "amp": ("AGENTS.md", "CLAUDE.md", "@%s"),
        "antigravity": ("AGENTS.md", ".agents/rules/a.md", "@[file](%s)"), "all": ("CLAUDE.md", "AGENTS.md", "@%s"),
    }

    def mentions(self, agent, folder):
        """Build a checkout with words after an @, a short .env file and a text that only a mentioned file has."""
        first, second, form = self.MENTIONS[agent]
        words = (form % f"customer-{MARKER}", form % f"password-{MARKER}", form % "notes.txt", form % ".env")
        self.put(f"{folder}/{first}", "Ask %s about it. The password is %s.\nSee %s and %s\nRun `npm ci`.\n" % words)
        self.put(f"{folder}/{second}", "Never run `npm ci`.\n")
        self.put(f"{folder}/notes.txt", f"Contact {form % ('person-' + MARKER)} or inner-{MARKER}.\n")
        self.put(f"{folder}/.env", f"KEY={MARKER}\n")
        root = self.root / folder
        digests = [hashlib.sha256((root / name).read_bytes()).hexdigest() for name in (".env", "notes.txt")]
        return root, [MARKER, "notes.txt", ".env", *digests, *(digest[:16] for digest in digests)]

    def test_mentions_leave_two_counts_and_no_name_or_digest(self):
        for agent in self.MENTIONS:
            with self.subTest(agent=agent):
                root, private = self.mentions(agent, agent)
                row, shared = self.batch(root, agent)
                for word in private:
                    self.assertNotIn(word, shared)
                self.assertEqual((row["mentions_read"], row["mentions_not_found"], row["other_files"],
                                  row["other_files_read"]), (2, 3, 0, []))
                self.assertTrue(row["other_files_sha256"])

    def test_combined_digest_follows_the_mentioned_files(self):
        root, _ = self.mentions("claude", "c")
        rows = [self.batch(root, "claude")[0]]
        self.put("c/unrelated.txt")
        self.assertEqual(self.batch(root, "claude")[0], rows[0])
        self.put("c/.env", "KEY=other\n")
        rows.append(self.batch(root, "claude")[0])
        (root / ".env").unlink()
        rows.append(self.batch(root, "claude")[0])
        (root / ".env").mkdir()
        rows.append(self.batch(root, "claude")[0])
        self.assertEqual(len({row["other_files_sha256"] for row in rows}), 4)
        self.assertEqual([(row["mentions_read"], row["mentions_not_found"]) for row in rows],
                         [(2, 3), (2, 3), (1, 4), (1, 3)])
        # Words that lead to no file are only counted. There is no digest from which they could be guessed.
        self.put("c/CLAUDE.md", f"The password is @{MARKER}\nRun `npm ci`.\n")
        row, shared = self.batch(root, "claude")
        self.assertEqual((row["mentions_read"], row["mentions_not_found"], row["other_files_sha256"]), (0, 1, ""))
        self.assertNotIn(MARKER, shared)
        # Past the limit of files that are read, the counts stay empty.
        self.put("c/CLAUDE.md", "See @notes.txt @one.txt @two.txt\nRun `npm ci`.\n")
        self.put("c/one.txt", "one\n")
        self.put("c/two.txt", "two\n")
        self.assertEqual(self.batch(root, "claude")[0]["mentions_read"], 3)
        with patch.object(clash_inputs, "MAX_FILES", 2):
            row = self.batch(root, "claude")[0]
            self.assertEqual((row["mentions_read"], row["mentions_not_found"], row["other_files"]), ("", "", 0))

    def test_a_package_file_is_named_for_the_command_check_only(self):
        self.put("p/CLAUDE.md", "See @package.json\nRun UI tests with `npm run test-ui`.\n")
        self.put("p/package.json", '{"scripts": {"test-ui": "a", "ui-test": "b"}}\n')
        for text, names in (("Run UI tests with `npm run ui-test`.\n", ["package.json"]), ("Be brief.\n", [])):
            self.put("p/AGENTS.md", text)
            row, _ = self.batch(self.root / "p", "claude")
            self.assertEqual([f["path"] for f in row["other_files_read"]], names)
            self.assertEqual((row["other_files"], row["mentions_read"]), (len(names), 1))

    @unittest.skipUnless(os.name == "posix", "The action targets hosted Ubuntu runners")
    def test_no_other_output_holds_a_word_from_a_mention(self):
        """The words are in lines without a finding. The HTML report is private and holds whole guides, as before."""
        for agent in self.MENTIONS:
            with self.subTest(agent=agent):
                root, private = self.mentions(agent, "x-" + agent)
                files = [self.root / f"{agent}.{end}" for end in ("sarif", "json", "html")]
                outputs = [self.run_cli(root, "--agents", agent),
                           self.run_cli(root, "--agents", agent, "--format", "json"),
                           self.run_cli(root, "--agents", agent, "--counts-only", "--sarif", files[0], "--gitlab",
                                        files[1], "--html", files[2])]
                shared = "".join(out + err for _, out, err in outputs)
                shared += "".join(path.read_text(encoding="utf-8") for path in files[:2])
                result = {name: self.root / f"{agent}-{name}" for name in ("GITHUB_STEP_SUMMARY", "GITHUB_OUTPUT")}
                for path in result.values():
                    path.write_bytes(b"")
                env = dict(os.environ, GITHUB_WORKSPACE=str(root), CLASH_AGENTS=agent, CLASH_FAIL_ON="never",
                           CLASH_SARIF_FILE="new.sarif", **{name: str(path) for name, path in result.items()})
                run = subprocess.run([sys.executable, "-I", "-S", "-B", str(ROOT / "scripts/action_review.py")],
                                     cwd=str(root), env=env, capture_output=True, text=True, timeout=60, check=False)
                self.assertEqual(run.returncode, 0, run.stderr)
                shared += run.stdout + run.stderr + (root / "new.sarif").read_text(encoding="utf-8")
                shared += "".join(path.read_text(encoding="utf-8") for path in result.values())
                self.assertIn("npm ci", shared)
                for word in private:
                    self.assertNotIn(word, shared)
                page = files[2].read_text(encoding="utf-8")
                for word in ("person-" + MARKER, "inner-" + MARKER, "KEY=", *private[3:]):
                    self.assertNotIn(word, page)

    def test_row_does_not_depend_on_the_other_checkouts(self):
        header = "---\nglobs: '**/*.ts'\n---\n"
        self.put("c1/.amazonq/rules/a.md", header + "Be brief.\n")
        self.put("c2/.cursor/rules/a.mdc", header + "Always use Node.js 18.\n")
        self.put("c2/.cursor/rules/b.mdc", "---\nglobs: '**/*.py'\n---\nAlways use Node.js 20.\n")
        main = runpy.run_path(str(ROOT / "examples/scan_checkouts.py"))["main"]
        found = set()
        for number, names in enumerate((("c2",), ("c1", "c2"), ("c2", "c1"))):
            for name in ("c1", "c2"):
                self.put(name + "/AGENTS.md", "Be brief.\n")
            table = self.root / f"{number}.csv"
            self.assertEqual(self.run_cli(*(self.root / n for n in names), "--csv", table, "--jsonl",
                                          self.root / f"{number}.jsonl", run=main)[0], 0)
            found.update(row for row in table.read_text(encoding="utf-8").splitlines() if row.startswith("c2,"))
        self.assertEqual(len(found), 1)
        self.assertIn(",complete,3,2,0,0,", found.pop())


if __name__ == "__main__":
    unittest.main()
