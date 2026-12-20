"""Generic guide policies, compatible lookalikes and exact source evidence."""

import unittest

from context_clash_review import review_pair


class ProjectPolicies(unittest.TestCase):
    def pair(self, left, right, rule=None):
        for a, b in ((left, right), (right, left)):
            with self.subTest(a=a, b=b):
                alerts = review_pair("AGENTS.md", a, "CLAUDE.md", b)
                if rule is None:
                    self.assertFalse(alerts)
                    continue
                self.assertEqual([m["rule"] for m in alerts], [rule])
                self.assertEqual(alerts[0]["confidence"], "review")
                for span, src in zip(alerts[0]["evidence"], (a, b)):
                    self.assertEqual(src.splitlines()[span["line"] - 1], span["text"])

    def test_environment_needs_an_explicit_value_and_suite(self):
        for a, b in (("TZ=UTC", "TZ=America/Toronto"),
                     ("NODE_ENV=production", "NODE_ENV=test"),
                     ("RUST_TEST_THREADS=4", "RUST_TEST_THREADS=1"),
                     ("PYTHONHASHSEED=0", "PYTHONHASHSEED=random")):
            left = f"For unit tests, set `{a}`."
            right = f"Run the unit suite with `{b}`."
            self.pair(left, right, "test-environment")
            self.pair(left, f"The unit tests must run with `{b}`.", "test-environment")
            self.pair(left, right.replace("unit", "integration"))
            self.pair(left, right.replace(b, a))
            self.pair(left, "If debugging, " + right.lower())
            self.pair("## Optional\n" + left, "## Optional\n" + right)
            self.pair("## Docs\n" + left, "## CLI\n" + right)
            self.pair("CI only:\n- " + left, "Local only:\n- " + right)
            self.pair("CI only:\n- " + left, "CI only:\n- " + right, "test-environment")
            self.pair(left + "\n" + right, right)
            self.pair(left + "\n" + right, left + "\n" + right)
            self.assertFalse(review_pair("AGENTS.md", left, "app/CLAUDE.md", right))

    def test_environment_ignores_unreliable_or_equivalent_assignments(self):
        for a, b in (("TZ=UTC", "TZ=Etc/UTC"), ("TZ=GMT", "TZ=UTC"),
                     ("TZ=UTC", "TZ=$LOCAL"), ("TZ=UTC", "tz=Asia/Tokyo"),
                     ("PYTHONHASHSEED=0042", "PYTHONHASHSEED=42"),
                     ("PYTHONHASHSEED=2", "PYTHONHASHSEED=4294967296"),
                     ("RUST_TEST_THREADS=0", "RUST_TEST_THREADS=1"),
                     ("OTHER=alpha", "OTHER=beta")):
            self.pair(f"Run tests with `{a}`.", f"Set `{b}` for all tests.")

    def test_environment_matches_the_named_test_job(self):
        first = "For all backend contract tests, use `LC_ALL=C` and `TZ=UTC`."
        second = "The backend contract tests require `LC_ALL=fr_CA.UTF-8`."
        self.pair(first, second, "test-environment")
        self.pair(first, second.replace("backend", "frontend"))
        self.pair(first, second.replace("contract", "migration"))
        self.pair(first, second.replace("fr_CA.UTF-8", "POSIX"))
        self.pair(first, second.replace("LC_ALL", "LANG"))
        self.pair(first.replace("TZ=UTC", "LC_ALL=de_DE"), second)
        self.pair(first.replace("TZ=UTC", "OTHER=test"), second)
        self.pair("For local smoke tests, use `LANG=de_DE.utf8`.",
                  "Set `LANG=de_DE.UTF-8` before running local smoke tests.")
        self.pair("Use `OMP_NUM_THREADS=4` for numerical tests.",
                  "`OMP_NUM_THREADS=1` is required for numerical tests.", "test-environment")
        self.pair("Run tests with `TZ=UTC`.", "Optional tests require `TZ=Europe/Oslo`.")

    def test_environment_repetitions_retain_their_headings(self):
        one = "Set `TZ=UTC` for the integration tests."
        two = "Set `TZ=Asia/Seoul` for the integration tests."
        self.pair("## A\n" + one + "\n## B\n" + one, "## B\n" + two, "test-environment")

    def test_exclusive_outputs_are_advisory_and_scoped(self):
        first = "Save the audit log only as `artifacts/check.tsv`."
        other = "Store the same audit log exclusively at `logs/check.csv`."
        self.pair(first, other, "exclusive-output")
        self.pair("## CI\n- " + first, "## CI\n- " + other, "exclusive-output")
        self.pair("## Alpha\n" + first, "## Beta\n" + other)
        self.pair("## Examples\n" + first, "## Examples\n" + other)
        self.pair("## Prohibited\n" + first, "## Prohibited\n" + other)
        self.assertFalse(review_pair("AGENTS.md", first, "tools/CLAUDE.md", other))
        # Both lines also fit the older, more general location pattern.
        write = "Write the coverage report only to `out/current.json`."
        self.pair(write, write.replace("out/", "results/"), "exclusive-output")
        self.pair(write, write.replace("out/", "./out/./"))

    def test_exclusive_output_preserves_other_location_forms(self):
        first = "Write the test report only to `qa/results.xml`."
        for other in ("You must write the test report only to `ci/results.xml`.",
                      "Store the test report only in `ci/results.xml`.",
                      "Place the test report only under `ci/results.xml`."):
            self.pair(first, other, "destination")
            self.pair(first, other.replace("ci/", "qa/"))

    def test_exclusive_output_list_scope(self):
        first = "Save the test report only as `qa/test.xml`."
        second = "Store the test report exclusively at `ci/test.xml`."
        intro = "## Checks\nFor Windows builds only:\n"
        other = intro.replace("Windows", "Linux")
        self.pair(intro + "- " + first, other + "- " + second)
        self.pair(intro + "- " + first, "## Checks\n- " + second)
        self.pair(intro + "- Run tests.\n- " + first, other + "- Run tests.\n- " + second)
        self.pair("- On Windows:\n  - " + first, "- On Linux:\n  - " + second)
        self.pair("Examples:\n- " + first, "Examples:\n- " + second)
        self.pair("Results:\n- " + first, "Results:\n- " + second, "exclusive-output")
        self.pair(intro + "- " + first, intro + "- " + second, "exclusive-output")

    def test_exclusive_output_repetitions_keep_scope(self):
        first = "Save the audit report only as `a.pdf`."
        second = "Save the audit report only as `b.pdf`."
        self.pair("## One\n" + first + "\n## Two\n" + first,
                  "## Two\n" + second, "exclusive-output")
        self.pair("For A:\n- " + first + "\nFor B:\n- " + first,
                  "For B:\n- " + second, "exclusive-output")

    def test_exclusive_output_near_matches(self):
        first = "Save the build manifest only as `out/build.json`."
        for other in (
            "Save the package manifest only as `pkg/build.json`.",
            "Store the build manifest at `tmp/build.json`.",
            "Never save the build manifest only as `tmp/build.json`.",
            "Save the build manifest only as `tmp/build.json` when testing.",
            "Save the build manifest only as `out/../out/build.json`.",
            "Save the build manifest only as `/tmp/build.json`.",
            "Save the build manifest only as `${dir}/build.json`.",
            "Save the build manifest only as `OUT/build.json`.",
            "Save the build manifest only as `tmp/build.json` or `out/build.json`.",
        ):
            self.pair(first, other)

    def test_tracking(self):
        ban = "Do not commit `.zip`, `.tar` or `.gz` files."
        self.pair(ban, "Always commit a new `.tar` file when adding a fixture.", "file-type")
        self.pair("Do not commit `.pdf` files.", "Commit `.pdf` files.", "file-type")
        self.pair(ban, "Never track `.gz` files.")
        self.pair(ban, "Commit a new `.tgz` file.")
        self.pair(ban, "Commit `.tar` files with approval.")
        self.pair(ban, "Commit `.tar.gz` files.")
        self.pair("Never commit `.jpg` files under docs/.", "Commit `.jpg` files in ui/.")
        self.pair("Always commit `.jpg` files.", "Generate `.jpg` files without committing them.")

    def test_imports(self):
        ban = "The frontend never imports `infra/`. Check browser warnings."
        self.pair(ban, "The client must import a helper from `infra/`.", "import-policy")
        self.pair(ban, "The server must import a helper from `infra/`.")
        self.pair(ban, "The client must import a helper from `infra-api/`.")
        self.pair(ban, "The client should avoid imports from `infra/`.")
        self.pair(ban, "Browser applications may import from `infra/` with approval.")

    def test_api_success_semantics(self):
        route = "`POST /v2/orders`"
        a = f"On successful {route}, return `201 Created`."
        b = f"A successful {route} must respond with 202."
        self.pair(a, b, "http-response")
        self.pair(a, b.replace("POST", "PUT"))
        self.pair(a, b.replace("v2", "v3"))
        self.pair(a, b.replace("202", "201 or 202"))
        self.pair(a, b.replace("successful", "failed"))

    def test_container_stages(self):
        a = "Use `FROM busybox:1.36` in the runtime stage."
        b = "The final stage must use `FROM alpine:3.21`."
        self.pair(a, b, "final-image")
        self.pair(a, b.replace("final", "builder"))
        self.pair(a, b.replace("must", "may"))
        self.pair("### Linux\n" + a, "### Windows\n" + b)

    def test_language(self):
        base = "French for docstrings, documentation and comments."
        self.pair(base, "Write public docstrings in Italian.", "writing-language")
        self.pair(base, "Write all comments in French.")
        self.pair(base, "Write release notes in Spanish.")
        self.pair(base, "Write docstrings in both Spanish and French.")
        self.pair(base, "Keep translations of comments in English.")
        self.pair("## Backend\n" + base, "## Frontend\nWrite comments in Spanish.")

    def test_protected_state(self):
        frozen = "Published releases must remain immutable. Create a new release to fix a mistake."
        self.pair(frozen, "Always edit the published release.", "protected-object")
        self.pair(frozen, "Edit a draft release.")
        self.pair(frozen, "Edit the release.")
        self.pair(frozen, "Never edit a published release.")
        self.pair(frozen, "Create a release without editing the published release.")
        self.pair("Never change snapshots.", "Modify the existing snapshot.", "protected-object")
        self.pair("Never edit applied migrations.", "Only edit unapplied migrations.")

    def test_setup_requires_same_folder_and_missing_input(self):
        a = "```sh\ncd tools\nuv pip install -r requirements.txt\n```"
        b = "## `tools`\nInstall: `uv pip sync`."
        self.pair(a, b, "python-environment")
        self.pair(a, b.replace("tools", "plugins"))
        self.pair(a, b.replace("sync", "sync requirements.txt"))
        self.pair(a, "Run `uv pip sync`.")

    def test_heading_prohibition_and_examples(self):
        self.pair("### Never\n- Edit published artifacts.", "Edit published artifacts.", "protected-object")
        self.pair("> Never modify the existing fixture.", "Change the existing fixture.")
        self.pair("### Deprecated\nNever edit snapshots.", "Change the snapshot.")
        self.pair("### Optional\nEdit snapshots.", "Never edit snapshots.")
