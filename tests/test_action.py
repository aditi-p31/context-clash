"""Exercise the composite's isolated Python process with a separate, untrusted checkout."""

import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ACTION = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.name == "posix", "The action targets hosted Ubuntu runners")
class ActionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.runner = Path(temp.name)
        self.project = self.runner / "untrusted checkout"
        self.project.mkdir()
        self.output = self.runner / "outputs"
        self.summary = self.runner / "summary"

    def put(self, relative, text):
        path = self.project / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def review(self, gate="never", code=0, **overrides):
        self.output.write_bytes(b"")
        self.summary.write_bytes(b"")
        env = dict(os.environ, GITHUB_WORKSPACE=str(self.project), GITHUB_ACTION_PATH=str(ACTION),
                   GITHUB_STEP_SUMMARY=str(self.summary), GITHUB_OUTPUT=str(self.output), CLASH_FAIL_ON=gate,
                   PYTHONPATH=str(self.project), PATH=str(self.project) + os.pathsep + os.environ["PATH"])
        env.update(overrides)
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-B", str(ACTION / "scripts/action_review.py")],
            cwd=self.project, env=env, capture_output=True, text=True, timeout=20, check=False,
        )
        self.log = result.stdout + result.stderr
        self.assertEqual(result.returncode, code, self.log)
        self.markdown = self.summary.read_text(encoding="utf-8")
        output = self.output.read_text(encoding="utf-8")
        self.assertNotIn(str(self.runner), self.log + self.markdown + output)
        self.assertNotIn("Traceback", self.log)
        return dict(line.split("=", 1) for line in output.splitlines())

    def test_manifest_isolates_action_code_and_passes_input_as_data(self):
        manifest = (ACTION / "action.yml").read_text(encoding="utf-8")
        self.assertIn("working-directory: ${{ github.action_path }}", manifest)
        self.assertIn("CLASH_FAIL_ON: ${{ inputs.fail-on }}", manifest)
        self.assertIn("CLASH_PROJECT_PATH: ${{ inputs.project-path }}", manifest)
        self.assertIn("CLASH_BASE_PATH: ${{ inputs.base-path }}", manifest)
        self.assertIn("default: never", manifest)
        commands = [line.strip() for line in manifest.splitlines() if line.strip().startswith("run:")]
        self.assertEqual(commands, ['run: python3 -I -S -B "$GITHUB_ACTION_PATH/scripts/action_review.py"'])
        for name in ("status", "files", "pairs", "candidates", "strong", "coverage_notes", "skipped",
                     "comparison", "comparison_issue", "base_status", "base_files", "base_pairs", "lost_pairs",
                     "edited_guides", "unpaired_edits",
                     "base_skipped", "unchanged_candidates",
                     "absent_candidates", "unchanged_coverage_notes", "absent_coverage_notes"):
            self.assertIn("value: ${{ steps.review.outputs." + name + " }}", manifest)

    def paired(self, gate="never", code=0):
        return self.review(gate, code, CLASH_BASE_PATH="base", CLASH_PROJECT_PATH="proposal")

    def test_scope_is_visible_even_if_the_missing_agent_would_supply_the_only_finding(self):
        self.put("AGENTS.md", "Never run `npm ci`.")
        self.put("CLAUDE.md", "Be brief.")
        self.put(".clinerules/build.md", "Run `npm ci`.")
        narrow = self.review(CLASH_AGENTS="")
        self.assertEqual((narrow["files"], narrow["strong"]), ("2", "0"))
        self.assertIn("five guide families", self.markdown)
        self.assertIn("agents: all", self.markdown)
        self.assertNotIn(".clinerules", self.markdown)
        broad = self.review(CLASH_AGENTS="all")
        self.assertEqual((broad["files"], broad["strong"]), ("3", "1"))
        self.assertNotIn("five guide families", self.markdown)
        self.assertIn("Agents in this review: `all`", self.markdown)
        self.assertNotIn("npm ci", self.log + self.markdown)

    def test_strong_gate_compares_command_locations_in_full_and_snapshot_reviews(self):
        for agents in ("", "all"):
            with self.subTest(agents=agents):
                for folder in ("", "base/", "proposal/"):
                    self.put(folder + "AGENTS.md", "Run `npm ci` in `tools/red`.")
                    self.put(folder + "CLAUDE.md", "Never run `npm ci` in `tools/blue`.")
                for prefix, options in (("", {}), ("proposal/", {"CLASH_BASE_PATH": "base",
                                                                 "CLASH_PROJECT_PATH": "proposal"})):
                    self.assertEqual(self.review("strong", CLASH_AGENTS=agents, **options)["strong"], "0")
                    self.put(prefix + "CLAUDE.md", "Never run `npm ci` in `tools/red`.")
                    self.assertEqual(self.review("strong", code=1, CLASH_AGENTS=agents, **options)["strong"], "1")

    def guides(self, folder, left="Use Node.js 18.", right="Use Node.js 20."):
        self.put(folder + "/AGENTS.md", left)
        self.put(folder + "/CLAUDE.md", right)

    def test_shifted_lines_do_not_reopen_a_finding_but_edits_do(self):
        self.guides("base")
        self.guides("proposal", "\n\nUse Node.js 18.")
        same = self.paired("any")
        self.assertEqual(same["comparison"], "compared")
        self.assertEqual((same["unchanged_candidates"], same["unchanged_coverage_notes"]), ("1", "2"))
        self.assertEqual((same["candidates"], same["coverage_notes"], same["absent_candidates"]), ("0", "0", "0"))
        self.assertNotIn("runtime-version", self.markdown)
        self.put("proposal/CLAUDE.md", "Use Node.js 22.")
        changed = self.paired("any", code=1)
        self.assertEqual((changed["candidates"], changed["absent_candidates"]), ("1", "1"))
        self.assertIn("AGENTS.md:3", self.markdown)
        self.assertIn("New or changed", self.markdown)
        self.assertEqual(self.paired("strong"), changed)

    def test_changed_output_scope_is_new_without_disclosing_the_introduction(self):
        def outputs(folder, platform, shift=""):
            intro = shift + f"## Reports\nFor {platform} private-workflow only:\n- "
            self.guides(folder, intro + "Save the audit log only as `logs/a.tsv`.",
                        intro + "Store the audit log exclusively at `results/b.tsv`.")

        outputs("base", "Windows")
        outputs("proposal", "Windows", "\n")
        same = self.paired("any")
        self.assertEqual((same["candidates"], same["unchanged_candidates"]), ("0", "1"))
        outputs("proposal", "Linux")
        changed = self.paired("any", code=1)
        self.assertEqual((changed["candidates"], changed["unchanged_candidates"],
                          changed["absent_candidates"], changed["strong"]), ("1", "0", "1", "0"))
        self.assertIn("exclusive-output", self.markdown)
        for marker in ("Windows", "Linux", "private-workflow", "a.tsv", "b.tsv"):
            self.assertNotIn(marker, self.markdown + self.log)

    def test_environment_edits_are_advisory_and_keep_values_private(self):
        a = "Run the integration tests with `TZ=UTC`."
        b = "For integration tests, set `TZ=Europe/Rome`."
        prefix = "For nightly jobs:\n- "
        self.guides("base", prefix + a, prefix + a)
        self.guides("proposal", prefix + a, prefix + b)
        for gate, code in (("never", 0), ("strong", 0), ("any", 1)):
            result = self.paired(gate, code=code)
            self.assertEqual((result["candidates"], result["strong"]), ("1", "0"))
            self.assertIn("test-environment", self.markdown)
            for token in ("Europe/Rome", "UTC", "nightly"):
                self.assertNotIn(token, self.log + self.markdown + str(result))
        self.guides("base", prefix + a, prefix + b)
        self.assertEqual(self.paired("any")["unchanged_candidates"], "1")
        new = "For release jobs:\n- "
        self.guides("proposal", new + a, new + b)
        changed = self.paired("any", code=1)
        self.assertEqual((changed["candidates"], changed["absent_candidates"]), ("1", "1"))
        self.guides("proposal", new + a, prefix + b)
        self.assertEqual(self.paired("any")["candidates"], "0")

    def test_lost_test_setting_requests_review_without_sharing_base_lines(self):
        first = "\nRun the parser tests with `OMP_NUM_THREADS=2`."
        other = "\n\nFor the parser tests, set `OMP_NUM_THREADS=5`."
        self.guides("base", first, other)
        self.guides("proposal", first, other.replace("`", ""))
        result = self.paired("any")
        self.assertEqual((result["candidates"], result["absent_candidates"], result["lost_pairs"]),
                         ("0", "1", "0"))
        self.assertIn("Formatting changes", self.markdown)
        for token in ("parser tests", "OMP_NUM_THREADS", "test-environment", "AGENTS.md:2", "CLAUDE.md:3"):
            self.assertNotIn(token, self.log + self.markdown + str(result))
        with patch.object(sys, "path", sys.path.copy()):
            review = runpy.run_path(str(ACTION / "scripts/action_review.py"))
        root = self.project / "proposal"
        docs, skipped = review["load_project"](root)
        report = review["scan_documents"](docs, skipped, root=root)
        prior = []
        counts = review["compare_snapshots"](report, docs, self.project / "base", root, prior_alerts=prior)
        self.assertEqual(prior, [("test-environment", ("`AGENTS.md:2`", "`CLAUDE.md:3`"))])
        self.assertNotIn("AGENTS.md:2", str(counts) + str(report))

    def test_ambiguous_absence_offers_all_base_locations_without_choosing_a_duplicate(self):
        self.guides("base", "Use Node.js 18.\nUse Node.js 18.")
        self.guides("proposal")
        with patch.object(sys, "path", sys.path.copy()):
            review = runpy.run_path(str(ACTION / "scripts/action_review.py"))
        root = self.project / "proposal"
        docs, skipped = review["load_project"](root)
        report = review["scan_documents"](docs, skipped, root=root)
        compare = review["compare_snapshots"]

        # The parser normally deduplicates repeated directives. Supply both
        # observations to exercise the comparison's occurrence matching.
        def repeated(data, files, folder):
            items = review["observations"](data, files, folder)
            if folder == root:
                return items
            left, right = items[0]["evidence"]
            return items + [dict(items[0], evidence=[dict(left, line=2, end_line=2), right])]

        prior = []
        with patch.dict(compare.__globals__, observations=repeated):
            counts = compare(report, docs, self.project / "base", root, prior_alerts=prior)
        self.assertEqual((counts["absent_candidates"], counts["unchanged_candidates"]), (1, 1))
        self.assertEqual([refs[0] for _, refs in prior], ["`AGENTS.md:1`", "`AGENTS.md:2`"])

    def test_quiet_edit_still_needs_review(self):
        self.guides("base", "See the confidential approval guide.", "Release notes are optional.")
        self.guides("proposal", "See the confidential approval guide.", "Release notes require signoff.")
        result = self.paired("any")
        self.assertEqual((result["candidates"], result["edited_guides"]), ("0", "1"))
        self.assertIn("Read the guide changes", self.markdown)
        self.assertNotIn("signoff", self.markdown + self.log + str(result))
        self.put("proposal/GEMINI.md", "")
        self.assertEqual(self.paired()["edited_guides"], "2")
        self.put("base/GEMINI.md", "")
        self.assertEqual(self.paired()["edited_guides"], "1")
        self.guides("base", "See the confidential approval guide.", "Release notes require signoff.")
        self.assertEqual(self.paired()["edited_guides"], "0")
        self.assertNotIn("Read the guide changes", self.markdown)
        (self.project / "proposal" / "GEMINI.md").unlink()
        self.assertEqual(self.paired()["edited_guides"], "1")

    def test_unrelated_pair_cannot_establish_coverage_for_an_edit(self):
        for snapshot in ("base", "proposal"):
            self.put(snapshot + "/web/AGENTS.md", "Old text.")
            self.put(snapshot + "/web/CLAUDE.md", "Old text.")
        path = "private-service/AGENTS.md"
        self.put("proposal/" + path, "Private passage.")
        for gate in ("never", "strong", "any"):
            result = self.paired(gate)
            self.assertEqual((result["status"], result["pairs"], result["lost_pairs"],
                              result["candidates"], result["edited_guides"], result["unpaired_edits"]),
                             ("complete", "1", "0", "0", "1", "1"))
            self.assertIn("no comparison partner", self.markdown)
            for marker in ("private-service", "Private passage"):
                self.assertNotIn(marker, self.markdown + self.log + str(result))
        self.put("base/" + path, "Private passage.")
        self.assertEqual(self.paired()["unpaired_edits"], "0")
        self.assertNotIn("no comparison partner", self.markdown)
        self.put("proposal/" + path, "Revised passage.")
        self.assertEqual(self.paired()["unpaired_edits"], "1")
        peer = self.put("proposal/private-service/GEMINI.md", "Revised passage.")
        self.assertEqual(self.paired()["unpaired_edits"], "0")
        peer.unlink()
        (self.project / "proposal" / path).unlink()
        self.assertEqual(self.paired()["unpaired_edits"], "1")
        self.assertNotIn("unpaired_edits", self.review())

    def test_selector_change_replaces_a_partner_without_changing_totals(self):
        for folder, selector in (("base", "go"), ("proposal", "js")):
            self.put(f"{folder}/AGENTS.md", "Record the owner.")
            for rule, ext in (("backend", "go"), ("frontend", "js"), ("release", selector)):
                self.put(f"{folder}/.github/instructions/{rule}.instructions.md",
                         f"---\napplyTo: '*.{ext}'\n---\nPrivate review note.")
        result = self.paired("any")
        self.assertEqual((result["base_pairs"], result["pairs"], result["lost_pairs"],
                          result["edited_guides"], result["unpaired_edits"], result["candidates"]),
                         ("4", "4", "1", "1", "0", "0"))
        self.assertIn("new pairs replaced lost ones", self.markdown)
        for marker in (".instructions.md", "Private review note"):
            self.assertNotIn(marker, self.markdown + self.log + str(result))
        (self.project / "proposal/.github/instructions/frontend.instructions.md").unlink()
        self.assertGreater(int(self.paired("any")["lost_pairs"]), 0)
        self.assertNotIn("new pairs replaced lost ones", self.markdown)

    def test_relocated_pair_can_have_no_unpaired_edits(self):
        for snapshot, folder in (("base", "billing"), ("proposal", "finance")):
            self.put(f"{snapshot}/{folder}/AGENTS.md", "Run tests.")
            self.put(f"{snapshot}/{folder}/CLAUDE.md", "Run tests.")
        result = self.paired("any")
        self.assertEqual((result["edited_guides"], result["lost_pairs"], result["unpaired_edits"]),
                         ("4", "1", "0"))

    def test_prior_strong_findings_do_not_fail_the_comparison(self):
        for folder in ("base", "proposal"):
            self.guides(folder, "Run `python -m pytest`.", "Never run `python -m pytest`.")
        self.assertEqual(self.paired("strong")["strong"], "0")
        self.put("proposal/GEMINI.md", "Run `python -m pytest`.")
        self.assertEqual(self.paired("strong", code=1)["strong"], "1")

    def test_manifest_only_changes_can_raise_update_or_retire_a_finding(self):
        for folder in ("base", "proposal"):
            self.guides(folder, "Run `npm run test:ui` before submitting a change.",
                        "Run `npm run ui-test` for the interface tests.")
        aliases = '{"scripts":{"test:ui":"private", "ui-test":"private"}}'
        missing = '{"scripts":{"test:ui":"private"}}'
        self.put("base/package.json", aliases)
        self.put("proposal/package.json", missing)
        self.assertEqual(self.paired()["candidates"], "1")
        self.assertIn("script-name", self.markdown)
        self.put("base/package.json", '{"scripts":{"ui-test":"other"}}')
        result = self.paired()
        self.assertEqual((result["candidates"], result["absent_candidates"]), ("1", "1"))
        self.assertNotIn("private", self.markdown + self.log)
        self.put("proposal/package.json", aliases)
        result = self.paired("any")
        self.assertEqual((result["candidates"], result["absent_candidates"]), ("0", "1"))

    def test_package_change_under_named_workspace_ignores_matching_root_alias(self):
        aliases = '{"scripts":{"test:ui":"private","ui-test":"private"}}'
        for folder in ("base", "proposal"):
            self.guides(folder, "Run `npm run test:ui` in `apps/web`.", "Run `npm run ui-test` in `apps/web`.")
            self.put(folder + "/package.json", aliases)
            self.put(folder + "/apps/web/package.json", aliases)
        self.assertEqual(self.paired("any")["candidates"], "0")
        self.put("proposal/apps/web/package.json", '{"scripts":{"test:ui":"private"}}')
        result = self.paired("any", code=1)
        self.assertEqual((result["comparison"], result["candidates"], result["strong"]), ("compared", "1", "0"))
        self.assertIn("script-name", self.markdown)
        self.assertNotIn("apps/web", self.markdown + self.log)
        self.assertNotIn("private", self.markdown + self.log)
        self.put("proposal/apps/web/package.json", '{"scripts":')
        self.assertEqual(self.paired("any", code=2)["comparison_issue"], "invalid-manifest")

    def test_second_relative_workspace_keeps_new_finding_beside_unchanged_one(self):
        def commands(name):
            return "\n\n".join(f"Run `npm run {name}` in `./apps/{app}`." for app in ("admin", "web"))

        missing = '{"scripts":{"test:ui":"private-body"}}'
        for folder in ("base", "proposal"):
            self.guides(folder, commands("test:ui"), commands("ui-test"))
            self.put(folder + "/apps/admin/package.json", missing)
        self.put("base/apps/web/package.json", '{"scripts":{"test:ui":"ok","ui-test":"ok"}}')
        self.put("proposal/apps/web/package.json", missing)
        result = self.paired("any", code=1)
        self.assertEqual((result["candidates"], result["unchanged_candidates"]), ("1", "1"))
        self.assertIn("AGENTS.md:3", self.markdown)
        self.assertIn("CLAUDE.md:3", self.markdown)
        for secret in ("apps/web", "private-body", "ui-test"):
            self.assertNotIn(secret, self.log + self.markdown)
        self.put("proposal/apps/web/package.json", '{"scripts":')
        self.assertEqual(self.paired("any", code=2)["comparison_issue"], "invalid-manifest")

    def test_mixed_locations_check_only_the_relevant_workspace_alias(self):
        left = "Run `cd apps/admin && npm run test:ui`.\n\nRun `cd apps/web && npm run test:ui`."
        right = "Run `npm run test:ui` in `apps/admin`.\n\nRun `npm run ui-test` in `apps/web`."
        aliases = '{"scripts":{"test:ui":"private","ui-test":"private"}}'
        missing = '{"scripts":{"test:ui":"private"}}'
        for folder in ("base", "proposal"):
            self.guides(folder, left, right)
            self.put(folder + "/apps/admin/package.json", aliases)
            self.put(folder + "/apps/web/package.json", aliases)
        self.put("proposal/apps/admin/package.json", missing)
        self.assertEqual(self.paired("any")["candidates"], "0")
        self.put("proposal/apps/web/package.json", missing)
        result = self.paired("any", code=1)
        self.assertEqual((result["comparison"], result["candidates"], result["strong"]), ("compared", "1", "0"))
        self.assertIn("AGENTS.md:3", self.markdown)
        self.assertIn("CLAUDE.md:3", self.markdown)
        for secret in ("apps/web", "ui-test", "private"):
            self.assertNotIn(secret, self.log + self.markdown)
        self.assertEqual(self.paired("strong"), result)
        self.put("proposal/apps/web/package.json", "{")
        invalid = self.paired("any", code=2)
        self.assertEqual((invalid["comparison"], invalid["comparison_issue"]), ("unavailable", "invalid-manifest"))

    def test_shell_cd_uses_only_the_affected_package(self):
        def commands(name):
            return f"```sh\ncd apps\ncd 'web' # frontend\nnpm run {name}\n```"

        same = '{"scripts":{"test:ui":"private-body","ui-test":"private-body"}}'
        for folder in ("base", "proposal"):
            self.guides(folder, commands("test:ui"), commands("ui-test"))
            for path in ("", "apps/", "apps/web/"):
                self.put(folder + "/" + path + "package.json", same)
        self.put("proposal/apps/package.json", "{}")
        self.assertEqual(self.paired("any")["candidates"], "0")
        self.put("proposal/apps/web/package.json", "{}")
        self.assertEqual(self.paired("any", code=1)["candidates"], "1")
        self.assertEqual(self.paired("strong")["strong"], "0")
        self.assertNotIn("private-body", self.log + self.markdown)

    def test_changed_loading_and_managed_sections_stay_advisory(self):
        block = "<!-- BEGIN:nextjs-agent-rules -->\nPrivate text\n<!-- END:nextjs-agent-rules -->"
        self.guides("base", block, "@AGENTS.md\n")
        self.guides("proposal", "\n" + block, "@AGENTS.md\n")
        result = self.paired("any")
        self.assertEqual((result["coverage_notes"], result["unchanged_coverage_notes"]), ("0", "1"))
        self.put("proposal/AGENTS.md", "\n" + block.replace("Private", "canary"))
        changed = self.paired("any")
        self.assertEqual((changed["coverage_notes"], changed["absent_coverage_notes"]), ("1", "1"))
        self.assertIn("AGENTS.md:2-4", self.markdown)
        self.assertNotIn("canary", self.markdown + self.log)
        self.put("proposal/CLAUDE.md", "# Instructions\n")
        self.assertEqual(self.paired("any")["coverage_notes"], "2")
        self.assertIn("No AGENTS.md import", self.markdown)
        self.assertEqual(self.paired("any")["candidates"], "0")

    def test_deleted_intermediate_guide_exposes_loading_gap(self):
        for folder in ("base", "proposal"):
            self.guides(folder, "Read the testing policy.", "@GEMINI.md\n")
        self.put("base/GEMINI.md", "@AGENTS.md\n")
        result = self.paired("any")
        self.assertEqual(result["unchanged_coverage_notes"], "0")
        self.assertIn("could not be traced", self.markdown)
        self.assertNotIn("GEMINI.md", self.markdown)

    def test_empty_base_then_loss_of_last_pair(self):
        (self.project / "base").mkdir()
        self.guides("proposal")
        result = self.paired("any", code=1)
        self.assertEqual((result["base_status"], result["candidates"]), ("no-comparable-pairs", "1"))
        self.assertIn("No comparable base pair", self.markdown)
        self.guides("base")
        (self.project / "proposal/CLAUDE.md").unlink()
        result = self.paired("strong", code=2)
        self.assertEqual((result["status"], result["absent_candidates"]), ("no-comparable-pairs", "1"))
        self.assertIn("Removed guides", self.markdown)

    def test_incomplete_snapshot_disables_filter_on_either_side(self):
        self.guides("base")
        self.guides("proposal")
        for folder in ("base", "proposal"):
            with self.subTest(folder=folder):
                invalid = self.put(folder + "/GEMINI.md", "private\0")
                result = self.paired()
                self.assertEqual((result["status"], result["comparison"]), ("incomplete", "unavailable"))
                self.assertEqual((result["candidates"], result["skipped"]), ("1", "1"))
                self.assertEqual(result["base_skipped"], "1" if folder == "base" else "0")
                self.assertEqual(result["comparison_issue"], "partial-scan")
                self.assertNotIn("absent_candidates", result)
                self.assertIn("Comparison unavailable", self.markdown)
                self.assertIn("runtime-version", self.markdown)
                self.assertEqual(self.paired("any", code=2), result)
                invalid.unlink()

    def test_snapshot_inputs_are_one_pair_of_disjoint_real_directories(self):
        self.guides("base")
        self.guides("proposal")
        (self.project / "linked").symlink_to(self.project / "base")
        for left, right in [("base", ""), ("", "proposal"), ("base", "base"), ("linked", "proposal"),
                            (str(self.project / "base"), "proposal"), ("base", "proposal/.."),
                            ("..", "proposal"), ("missing", "proposal"), ("base", "canary\n")]:
            with self.subTest(paths=(left, right)):
                self.assertEqual(self.review(code=2, CLASH_BASE_PATH=left, CLASH_PROJECT_PATH=right), {})
                self.assertNotIn("canary", self.log)
                self.assertIn("base-path and project-path", self.log)
                self.assertFalse(self.markdown)

    def test_both_snapshots_are_only_read_as_data(self):
        for folder in ("base", "proposal"):
            self.put(folder + "/context_clash_review.py", "raise RuntimeError('canary')")
            self.put(folder + "/sitecustomize.py", "raise RuntimeError('canary')")
            self.put(folder + "/package.json", '{"scripts":{"test":"touch executed"}}')
        self.guides("base", "Run `python -m pytest`.", "Read the manual.")
        self.guides("proposal", "# canary\nRun `python -m pytest`.", "Never run `python -m pytest`.")
        before = set(self.project.rglob("*"))
        self.assertEqual(self.paired()["strong"], "1")
        self.assertEqual(set(self.project.rglob("*")), before)
        for hidden in ("canary", "pytest", "executed", "proposal/", "base/"):
            self.assertNotIn(hidden, self.markdown + self.log)

    def test_uses_trusted_modules_and_never_runs_checkout_or_git(self):
        trap = "from pathlib import Path\nPath('executed').touch()\nraise RuntimeError('private')\n"
        for name in ("sitecustomize.py", "context_clash_review.py", "clash_inputs.py", "json.py",
                     "clash_generated.py", "clash_loading.py",
                     "scripts/action_evidence.py", "scripts/action_review.py"):
            self.put(name, trap)
        self.put("git", "#!/bin/sh\ntouch executed\nexit 1\n").chmod(0o755)
        self.put(".git/config", "[core]\n fsmonitor = touch executed\n")
        self.put("AGENTS.md", "# Private title\n\nRun `python -m pytest`. <!-- ::warning::private -->\n")
        self.put("CLAUDE.md", "Never run `python -m pytest`.\n")
        self.put("package.json", '{"scripts":{"test":"touch executed"}}')
        before = set(self.project.rglob("*"))
        self.assertEqual(self.review(), {
            "status": "complete", "files": "2", "pairs": "1", "strong": "1", "candidates": "1", "skipped": "0",
            "coverage_notes": "2",
        })
        self.assertIn("`AGENTS.md:3`", self.markdown)
        self.assertIn("`CLAUDE.md:1`", self.markdown)
        self.assertIn("command-polarity", self.markdown)
        self.assertNotIn("AGENTS.md", self.log)
        for hidden in ("private", "::warning", "pytest", "touch executed"):
            self.assertNotIn(hidden, (self.markdown + self.log).lower())
        self.review("strong", code=1)
        self.assertEqual(set(self.project.rglob("*")), before)

    def test_manifest_aware_review_and_gate_thresholds(self):
        shutil.copytree(ACTION / "examples/change-review", self.project, dirs_exist_ok=True)
        result = self.review("strong")
        self.assertEqual((result["pairs"], result["candidates"], result["strong"]), ("5", "2", "0"))
        self.assertIn("script-name", self.markdown)
        self.assertIn("runtime-version", self.markdown)
        self.assertNotIn("test:ui", self.markdown)
        self.assertEqual(self.review("any", code=1), result)

    def test_linked_package_scripts_cannot_suppress_review(self):
        self.put("AGENTS.md", "Run `npm run test:ui` before submitting a change.")
        self.put("CLAUDE.md", "Run `npm run ui-test` for the interface tests.")
        outside = self.runner / "external-manifest"
        outside.write_text('{"scripts":{"test:ui":"touch executed","ui-test":"touch executed"}}',
                           encoding="utf-8")
        (self.project / "package.json").symlink_to(outside)
        self.assertEqual(self.review()["candidates"], "1")
        self.assertIn("script-name", self.markdown)
        self.assertFalse((self.project / "executed").exists())

    def test_no_pairs_differs_from_complete_without_alerts(self):
        self.put("app/AGENTS.md", "Use Node.js 20.")
        self.put("server/CLAUDE.md", "Use Node.js 22.")
        result = self.review()
        self.assertEqual(result["status"], "no-comparable-pairs")
        self.assertEqual(result["coverage_notes"], "0")
        self.assertIn("No comparison was possible", self.markdown)
        self.assertEqual(self.review("strong", code=2), result)
        self.put("GEMINI.md", "Document the change.")
        complete = self.review("any")
        self.assertEqual((complete["status"], complete["candidates"]), ("complete", "0"))

    def test_coverage_is_advisory_even_when_gating_on_any_conflict(self):
        self.put("web app/AGENTS.md", "# App\n<!-- BEGIN:nextjs-agent-rules -->\n"
                 "Read the bundled docs canary first.\n<!-- END:nextjs-agent-rules -->\n")
        self.put("web app/CLAUDE.md", "Review the diagrams.\n")
        counts = self.review("any")
        self.assertEqual((counts["coverage_notes"], counts["candidates"], counts["skipped"]), ("3", "0", "0"))
        self.assertIn("3 coverage notes", self.log)
        self.assertIn("`web app/AGENTS.md:2-4`", self.markdown)
        self.assertIn("`web app/CLAUDE.md`", self.markdown)
        self.assertIn("No AGENTS.md import", self.markdown)
        self.assertIn("Codex does not load", self.markdown)
        self.assertIn("Next.js", self.markdown)
        self.assertNotIn("canary", self.log + self.markdown)
        self.assertNotIn("web app", self.log)
        self.assertEqual(self.review("strong"), counts)
        self.put("web app/CLAUDE.md", "@AGENTS.md\n")
        self.assertEqual(self.review("any")["coverage_notes"], "1")
        self.assertNotIn("No AGENTS.md import", self.markdown)
        self.assertNotIn("Codex does not load", self.markdown)

    def test_coverage_withholds_unsafe_names_and_import_targets(self):
        self.put("ui`|![canary](url)/AGENTS.md", "<!-- BEGIN:nextjs-agent-rules -->\nRead the guide.\n")
        self.put("ui`|![canary](url)/CLAUDE.md", "@docs/canary.md\n")
        self.assertEqual(self.review()["coverage_notes"], "3")
        self.assertIn("`path withheld:1`", self.markdown)
        self.assertIn("could not be traced", self.markdown)
        self.assertIn("opening and closing", self.markdown)
        self.assertNotIn("canary", self.markdown + self.log)

    def test_summary_does_not_render_unknown_kind_or_arbitrary_note_fields(self):
        with patch.object(sys, "path", sys.path.copy()):
            summary = runpy.run_path(str(ACTION / "scripts/action_review.py"))["summary"]
        note = {"kind": "nextjs-generated", "path": "AGENTS.md", "line": 1,
                "target": "canary.md", "check": "canary", "message": "canary", "end_line": "canary"}
        notes = [note, dict(note, kind="canary", line="canary")] + [note] * 9
        counts = {"status": "complete", "files": 2, "pairs": 1, "candidates": 0,
                  "strong": 0, "coverage_notes": len(notes)}
        markdown = summary({"coverage_notes": notes}, counts)
        self.assertNotIn("canary", markdown)
        self.assertEqual(markdown.count("Next.js can rewrite"), 9)
        self.assertIn("Review this guide locally", markdown)
        self.assertIn("Showing the first 10 coverage notes", markdown)

    def test_partial_scan_keeps_valid_results_and_does_not_follow_links(self):
        self.put("AGENTS.md", "Use Node.js 20.")
        self.put("CLAUDE.md", "Use Node.js 22.")
        outside = self.runner / "outside-canary"
        outside.write_text("Use Node.js 18.", encoding="utf-8")
        (self.project / "GEMINI.md").symlink_to(outside)
        (self.project / ".cursorrules").write_bytes(b"\xff")
        result = self.review()
        self.assertEqual((result["status"], result["skipped"]), ("incomplete", "2"))
        self.assertEqual((result["files"], result["pairs"], result["candidates"]), ("2", "1", "1"))
        self.assertIn("Partial results", self.markdown)
        self.assertIn("runtime-version", self.markdown)
        self.assertNotIn("outside-canary", self.log + self.markdown)
        self.assertEqual(self.review("any", code=2), result)

    def test_untrusted_paths_are_withheld_and_summary_is_bounded(self):
        self.put("AGENTS.md", "Use Node.js 20.")
        for i in range(12):
            self.put(f"app{i}`|![private](url)/CLAUDE.md", "Use Node.js 22.")
        self.assertEqual(self.review()["candidates"], "12")
        self.assertEqual(self.markdown.count("`path withheld:1`"), 10)
        self.assertIn("Showing the first 10", self.markdown)
        self.assertNotIn("private", self.markdown + self.log)

    def test_scan_limit_is_partial_even_without_any_findings(self):
        self.put("AGENTS.md", "x" * 20_000)
        self.put("CLAUDE.md", "Verify the change.")
        result = self.review()
        self.assertEqual((result["status"], result["skipped"], result["candidates"]), ("incomplete", "1", "0"))
        self.assertEqual(self.review("strong", code=2), result)

    def test_bad_input_and_runner_paths_fail_without_echoing_values(self):
        self.assertEqual(self.review("any\n::warning::private", code=2), {})
        self.assertIn("Invalid fail-on", self.log)
        self.assertNotIn("private", self.log)
        self.assertFalse(self.markdown)
        file = self.put("private", "original")
        link = self.runner / "fake-summary"
        link.symlink_to(file)
        for key, path in (("GITHUB_STEP_SUMMARY", link), ("GITHUB_OUTPUT", file),
                          ("GITHUB_WORKSPACE", ACTION), ("GITHUB_WORKSPACE", self.runner / "missing")):
            with self.subTest(key=key, path=path):
                self.assertEqual(self.review(code=2, **{key: str(path)}), {})
                self.assertIn("could not finish", self.log)
                self.assertEqual(file.read_text(encoding="utf-8"), "original")

    def test_later_strong_instruction_survives_an_unchanged_group_example(self):
        example = "## Linux\n```sh\nnpm ci\n```"
        ban = "## Linux\nNever run `npm ci`.\n## Windows\nNever run `npm ci`."
        self.guides("base", example, ban)
        self.guides("proposal", example + "\n## Windows\nRun `npm ci`.", ban)
        result = self.paired("strong", code=1)
        self.assertEqual((result["unchanged_candidates"], result["candidates"], result["strong"]),
                         ("1", "1", "1"))
        self.assertIn("AGENTS.md:6", self.markdown)
        self.assertIn("CLAUDE.md:4", self.markdown)
        self.assertNotIn("AGENTS.md:3", self.markdown)
        self.assertIn("fail-on strong", self.log)
        self.assertNotIn("npm ci", self.log + self.markdown)

    def test_edited_and_retired_members_of_the_same_runtime_group(self):
        shared = "## Linux\nUse Node.js 18.\n"
        other = "## Linux\nUse Node.js 20.\n## Windows\nUse Node.js 22."
        self.guides("base", shared + "## Windows\nUse Node.js 16.", other)
        self.guides("proposal", shared + "## Windows\nUse Node.js 20.", other)
        changed = self.paired("any", code=1)
        self.assertEqual((changed["unchanged_candidates"], changed["candidates"],
                          changed["absent_candidates"]), ("1", "1", "1"))
        self.assertIn("AGENTS.md:4", self.markdown)
        self.put("proposal/AGENTS.md", "## Windows\nUse Node.js 16.\n" + shared)
        reordered = self.paired("any")
        self.assertEqual((reordered["unchanged_candidates"], reordered["candidates"]), ("2", "0"))
        self.put("proposal/AGENTS.md", "## Windows\nUse Node.js 16.")
        retired = self.paired("any")
        self.assertEqual((retired["unchanged_candidates"], retired["absent_candidates"]), ("1", "1"))

    def test_second_runner_disagreement_and_compatible_alternatives(self):
        self.guides("base", "Run `make test`.", "Run `just test`.")
        self.guides("proposal", "Run `make test`.\nRun `make lint`.\nUse Jest or Vitest for tests.",
                    "Run `just test`.\nRun `just lint`.\nUse Jest for tests.")
        result = self.paired("any", code=1)
        self.assertEqual((result["unchanged_candidates"], result["candidates"]), ("1", "1"))
        self.assertIn("task-runner", self.markdown)
        self.assertIn("AGENTS.md:2", self.markdown)
        self.assertNotIn("toolchain", self.markdown)

    def test_repeated_protected_path_is_checked_in_each_applicable_section(self):
        self.guides("base", "## Linux\nNever edit src/a.py.", "## Windows\nEdit src/a.py.")
        self.guides("proposal", "## Linux\nNever edit src/a.py.\n## Windows\nNever edit src/a.py.",
                    "## Windows\nEdit src/a.py.")
        self.assertEqual(self.paired("any", code=1)["candidates"], "1")
        self.assertIn("protected-edit", self.markdown)
        self.assertIn("AGENTS.md:4", self.markdown)

    def test_manifest_edit_with_same_verification_message(self):
        for folder in ("base", "proposal"):
            self.guides(folder, "Run `npm run test:ui`.", "Run `npm run ui-test`.")
        scripts = '{"scripts":{"test:ui":"old","ui-test":"private"}}'
        self.put("base/package.json", scripts)
        self.put("proposal/package.json", scripts.replace("old", "new"))
        self.assertEqual(self.paired("any", code=1)["candidates"], "1")
        self.put("proposal/package.json", scripts.replace('"old"', '"old","preui-test":"canary"'))
        self.assertEqual(self.paired("any", code=1)["candidates"], "1")
        self.assertNotIn("canary", self.log + self.markdown)
        self.assertNotIn("private", self.log + self.markdown)
        self.put("proposal/package.json", scripts.replace('"old"', '"old","lint":"unrelated"'))
        self.assertEqual(self.paired("any")["unchanged_candidates"], "1")

    def test_scope_only_edit_and_partial_loss_of_pairs(self):
        for folder, glob in (("base", "src/**/*.js"), ("proposal", "app/**/*.js")):
            self.guides(folder, f"---\napplyTo: {glob}\n---\nRun `npm ci`.", "Never run `npm ci`.")
        self.put("base/GEMINI.md", "Follow the style guide.")
        result = self.paired("any", code=1)
        self.assertEqual((result["base_files"], result["base_pairs"], result["pairs"],
                          result["lost_pairs"]), ("3", "3", "1", "2"))
        self.assertEqual((result["candidates"], result["strong"]), ("1", "0"))
        self.assertIn("Check lost coverage", self.markdown)
        self.assertNotIn("**/*.js", self.log + self.markdown)

    def test_excessive_cross_product_disables_filtering(self):
        # Each pair has 16 x 16 possible version disagreements, grouped in
        # ordinary scans. Across ten pairs this exceeds 2,000 observations.
        for folder in ("base", "proposal"):
            self.guides(folder)
        names = ["AGENTS.md", "CLAUDE.md", "GEMINI.md", ".cursorrules", ".github/copilot-instructions.md"]
        for i, name in enumerate(names):
            self.put("base/" + name, "\n".join(f"Use Node.js {i * 16 + n + 1}." for n in range(16)))
        result = self.paired("strong", code=2)
        self.assertEqual((result["base_status"], result["comparison"], result["candidates"]),
                         ("incomplete", "unavailable", "1"))
        self.assertNotIn("lost_pairs", result)
        self.assertNotIn("edited_guides", result)
        self.assertNotIn("unpaired_edits", result)
        self.assertNotIn("unchanged_candidates", result)
        self.assertIn("Cannot enforce", self.log)
        self.assertEqual(result["comparison_issue"], "evidence-limit")

    def test_bad_relevant_manifest_does_not_suppress_a_proposal_finding(self):
        for folder in ("base", "proposal"):
            self.guides(folder, "Run `npm run test:ui`.", "Run `npm run ui-test`.")
        # Neither branch has a manifest, so both report an unverified pair.
        self.assertEqual(self.paired("any")["unchanged_candidates"], "1")
        for bad in ('{"scripts":', '{"scripts":{"test:ui":42}}'):
            with self.subTest(bad=bad):
                self.put("base/package.json", bad)
                result = self.paired("any", code=2)
                self.assertEqual((result["comparison"], result["comparison_issue"],
                                  result["base_skipped"]), ("unavailable", "invalid-manifest", "1"))
                self.assertEqual(result["candidates"], "1")
                self.assertNotIn("absent_candidates", result)
                self.assertNotIn("test:ui", self.markdown + self.log)
                self.assertIn("package.json", self.markdown)

    def test_broken_base_does_not_hide_an_ambiguous_proposal_alias(self):
        for folder in ("base", "proposal"):
            self.guides(folder, "Run `npm run test:ui`.", "Run `npm run ui-test`.")
        self.put("base/package.json", '{"scripts":')
        self.put("proposal/package.json",
                 '{"scripts":{}, "scripts":{"test:ui":"canary","ui-test":"canary"}}')
        result = self.paired("any", code=2)
        self.assertEqual((result["comparison"], result["comparison_issue"], result["candidates"]),
                         ("unavailable", "invalid-manifest", "1"))
        self.assertNotIn("canary", self.markdown + self.log)

    def test_ambiguous_json_cannot_certify_a_script_alias(self):
        aliases = '{"test:ui":"canary","ui-test":"canary"}'
        good = '{"scripts":' + aliases + '}'
        for folder in ("base", "proposal"):
            self.guides(folder, "Run `npm run test:ui`.", "Run `npm run ui-test`.")
        bad = (
            '{"scripts":{}, "scripts":' + aliases + '}',
            '{"scripts":{"test:ui":"other","test:ui":"canary","ui-test":"canary"}}',
            '{"other":NaN,"scripts":' + aliases + '}',
            '{"other":Infinity,"scripts":' + aliases + '}',
        )
        for folder in ("base", "proposal"):
            for body in bad:
                with self.subTest(folder=folder, body=body):
                    self.put("base/package.json", good)
                    self.put("proposal/package.json", good)
                    self.put(folder + "/package.json", body)
                    for gate in ("never", "strong", "any"):
                        result = self.paired(gate, code=0 if gate == "never" else 2)
                        self.assertEqual((result["comparison"], result["comparison_issue"], result["status"]),
                                         ("unavailable", "invalid-manifest", "incomplete"))
                        self.assertEqual(result["candidates"], str(int(folder == "proposal")))
                        self.assertNotIn("unchanged_candidates", result)
                        self.assertNotIn("canary", self.markdown + self.log)
                        self.assertNotIn("test:ui", self.markdown + self.log)
