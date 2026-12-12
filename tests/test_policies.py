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
