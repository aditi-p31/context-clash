"""Plain sentences about package managers, indentation, quotes and semicolons. All guides here are invented."""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import context_clash_review as cli
from clash_policies import PLAIN_RULES
from context_clash_review import VERSION, review_pair, scan_documents
from scripts.action_evidence import observations

ROOT = Path(__file__).resolve().parents[1]
PNPM = "Use pnpm."
SHELL = "```sh\n{}\n```"

# Each sentence names one manager. {} stands for its name.
SAYS = (
    "Use {}.", "Always use {}.", "- Use `{}`", "**Use {}.**", "We use {}.", "This project uses {}.", "Our repo uses {}",
    "This repository requires {}.", "Agents must use {}.", "Only use {}.", "Use {} only.", "Please use {}.", "Prefer {}.",
    "Use {} for dependencies.", "Use {} for all package management.", "Use {} for package management tasks.",
    "Use {} to install dependencies.", "Use {} to add, update or remove packages.", "Use {} in this repo.",
    "Use {} as the package manager.", "- **Package manager:** {}", "Package manager: {}", "The package manager is {}.",
    "{} is the package manager.", "{} is our package manager.", "{} is used for package management.",
    "Install dependencies with {}.", "Install all packages using {}.", "Dependencies are managed with {}.",
    "Use [{}](https://example.invalid) for dependencies.", "We use {}\nfor package management.", "{}-only workspace",
    "Use {}! Other lockfiles will be deleted.", "Use {}. Commit the lockfile.",
)
JS_SAYS = (
    "Use yarn, not npm.", "Use yarn (not npm or bun).", "Prefer yarn over npm.", "Use yarn instead of npm.", "Use yarn 4.",
    "Use yarn; never use npm or bun.", "Use yarn - not npm.", "- **Package manager**: `yarn@4.1.0`", "Use yarn v4.x",
    "Use yarn \u2014 not npm.", "Package manager \u2013 yarn", "- `yarn install` \u2013 Install dependencies",
    "Never use npm. Use yarn.", "JavaScript package manager: yarn", "Use yarn rather than npm for dependencies.",
)
JS_COMMANDS = ("npm install", "npm i", "npm ci", "yarn", "yarn install", "bun install", "yarn install --immutable",
               "npm ci --no-audit --no-fund")
PY_COMMANDS = ("poetry install", "poetry install --with dev", "pdm install", "pdm sync", "pipenv install --dev",
               "pip install -r requirements.txt", "pip3 install -r requirements-dev.txt", "pip install -e .",
               "python -m pip install -e '.[dev]'")
COMMAND_SENTENCES = (
    "Run `{}`.", "Run {}", "First, run `{}`.", "Run `{}` to install dependencies.", "Run `{}` from the repo root.",
    "Install dependencies: `{}`", "Install dependencies with `{}`.", "- **Install**: `{}`", "1. `{}`", "Setup: `{}`",
    "- `{}` - Install dependencies", "To install dependencies, run `{}`.", SHELL,
    "## Setup\n\nInstall the dependencies:\n\n```bash\n$ {}  # once\n```",
)

# Every sentence here must stay quiet next to "Use pnpm." and next to a shell block with "pnpm install".
QUIET_JS = """
Use npm to publish.
Use npm for publishing packages.
Use npm for the release job.
Use npm scripts for tasks.
Use npm for running scripts.
Use npm link to try the package in another project.
Use npm version to bump the package.
Use npm packages sparingly.
Use npm as a fallback.
Use npm as the registry.
Use npm as the task runner.
Use npm to install pnpm.
Use npm to install global tools.
Use npm in the website.
Use npm in `website/`.
Use npm (website only).
Use npm, but only in the website.
Use npm; except in CI.
Use npm unless the lockfile says otherwise.
Use npm if pnpm is not available.
Use npm or yarn.
Use either yarn or npm.
Use yarn or npm; both work.
Use npm? No.
You can use npm.
You may use yarn.
Consider using yarn.
Yarn also works.
Use yarn. pnpm is fine too.
Use npm. Only for publishing.
Use npm. This applies to the website.
We used yarn before.
We used npm until 2024.
We used to use yarn.
We no longer use npm.
We are moving from npm to pnpm.
We are migrating to pnpm. Use yarn.
During the migration, use npm.
We plan to use yarn.
This project does not use npm.
Do not use yarn.
Avoid yarn.
Stop using yarn.
npm is not supported.
The old README says to use npm.
Our docs site uses npm.
The mobile app uses yarn.
Legacy packages use npm.
The Docker image uses npm.
CI uses npm to publish.
Dependabot uses npm.
Netlify installs dependencies with npm.
Install pnpm with npm.
Install the CLI with npm.
Install global tools with npm.
Install frontend dependencies with npm in web/.
When you work on the website, use npm.
To publish, use npm.
For example, use npm.
E.g. use npm.
Bad: use npm.
"Use npm." is what the old guide said.
~~Use npm.~~
Always use npm for the website.
Use Bun instead of Node.js.
Use bun for tests.
Use Bun as the runtime.
Node and npm are required.
The package is on npm.
We publish to npm.
Run `npm install -g pnpm`.
Run `npm i -g pnpm`.
Run `npm install lodash`.
Run `npm install` in `docs/`.
Run `npm install --prefix website`.
Run `npm install` inside the container.
Run `npm install` if you use npm.
Run `npm install` or `yarn`.
Run `npm run build`.
Run `npm test`.
Run `npm publish`.
Run `npx prettier --write .`.
Run `yarn dlx create-app`.
Run `yarn dedupe`.
Run `bun test`.
Run `cd website && npm install`.
Run `npm ci && npm publish`.
""".strip().splitlines()

# The same, for text around the sentence and for shell blocks.
QUIET_JS_BLOCKS = (
    "Use npm\nto publish the package.", "Use npm\nonly for the website.", "If you prefer, you can\nuse yarn.",
    "- Use npm\n  - for the website", "- Use npm\n- or yarn if you prefer", "- Website\n  - Use npm", "> Use npm.",
    "For the website:\n- Use npm.", "In `website/`:\n- Use npm.", "Avoid:\n- Use npm", "Never do these:\n- Use npm.",
    "### Don't\n- Use npm", "## Things to avoid\n- Use npm", "<!-- Use npm. -->", "<!--\nUse npm.\n-->",
    "- `cd website`\n- `npm install`", "1. Run `cd website`.\n2. Run `npm install`.", "Use npm.\nUse yarn.",
    "## Website\nUse npm.", "## Docs\nRun `npm install`.", "## Browser extension\nUse npm.", "## `website/`\nUse npm.",
    "## Publishing\nRun `npm install`.", "## Docker\nRun `npm ci`.", "## Troubleshooting\nRun `npm install`.",
    "## Examples\nRun `npm install`.", "## Migration from npm\nUse npm.", "## If you use npm\nRun `npm install`.",
    "## Without pnpm\nUse npm.", "## Global tools\nUse npm.", "## Scraper\nUse npm.",
    "| Part | Command |\n| --- | --- |\n| Website | `npm install` |",
    SHELL.format("npm install -g pnpm\npnpm install"), SHELL.format("npm install -g vercel"),
    SHELL.format("npm install zod"), SHELL.format("npm install\n# or\nyarn"), SHELL.format("npm ci\nnpm publish"),
    SHELL.format("npm ci && npm publish"), SHELL.format("cd website\nnpm install"), SHELL.format("cd website && npm ci"),
    SHELL.format("cd \"$SITE\"\nnpm install"), SHELL.format("# website\nnpm install"), SHELL.format("npm install  # website"),
    SHELL.format("npx create-next-app"), SHELL.format("npm run build"), SHELL.format("docker run node npm ci"),
    "With npm:\n" + SHELL.format("npm install") + "\nWith yarn:\n" + SHELL.format("yarn"),
    "### npm\n" + SHELL.format("npm install") + "\n### yarn\n" + SHELL.format("yarn"),
    "From the `website` directory:\n" + SHELL.format("npm install"), "```dockerfile\nRUN npm ci\n```",
    "```yaml\n- run: npm ci\n```", "    npm install",
)
# The text before the rule names a folder, a part of the project or a purpose.
QUIET_JS_BEFORE = """
The docs site lives in `website/`. Run `npm install` to install dependencies.
- The docs site in `website/` has its own lockfile. Use npm.
- The mobile app is a separate Expo project. Use yarn.
Change to the `docs` folder. Run `npm install`.
Releases are cut by hand. Run `npm ci`.
The container has no pnpm. Use npm.
Any package manager works. Run `npm install`.
The website is built with Astro. Use npm.
The scraper is a small Node script. Use npm.
`packages/legacy-ui` has its own lockfile. Use yarn.
First, `cd website`. Then run `npm install`.
Working on the website? Use npm.
No pnpm on your machine? Use npm.
The build machine does not have pnpm. Use npm.
npm, pnpm and yarn all work. Run `npm install`.
CI runs on GitHub Actions. Run `npm ci`.
Corepack does not work on Windows. Use npm.
To publish a version, bump it first. Run `npm ci`.
In `website/`, use npm. Run `npm install`.
**Docs**: the site is in `docs/`. Use npm.
See `website/README.md`. Run `npm install`.
This is wrong. Use npm.
Run `npm install`. Commit the lockfile. pnpm works too.
Run `npm install`. Any package manager works.
""".strip().splitlines() + [
    "1. Go to `website/`.\n2. Run `npm install`.", "1. Open the `website` folder.\n2. Copy the settings.\n3. Run `npm install`.",
    "1) cd into `website`\n2) run `npm install`", "1. Open a shell in the container.\n2. Run `npm ci`.",
    "1. Go to `website/`.\n\n   Run `npm install`.", "- Go to `website/`.\n- Run `npm install`.",
    "- The docs site lives in `website/`.\n- It is built with Docusaurus.\n- Run `npm install`.",
    "The docs site lives in `website/`.\n\nRun `npm install`.", "The docs site lives in\n`website/`. Run\n`npm install`.",
    "The docs site lives in `website/`.\n\n- Node 20 is required.\n- Run `npm install`.", "- Website: `website/`\n- Use npm.",
    "## Notes\n\n**Docs site**\n\nUse npm.", "## Notes\n\nDocs site\n---------\n\nUse npm.",
    "The docs site lives in `website/`. It has its own\nlockfile:\n\n" + SHELL.format("npm install"),
    SHELL.format("cd website") + "\n\nRun `npm install`.", "1. Run `npm ci`.\n2. Bump the version.\n3. Run `npm publish`.",
    # One of two readings is not enough for a finding.
    "Use npm.\n\nThe container has no pnpm. Use yarn.",
]
# A second choice stands next to the command.
QUIET_JS_CHOICE = [SHELL.format("npm install\n" + comment) for comment in (
    "# or pnpm install", "# or yarn", "# or: pnpm install", "# alternatively\n# pnpm install", "# if you use pnpm: pnpm install",
    "# pnpm works too", "#or use pnpm/yarn", "# no npm? pnpm install", "// or pnpm install", "or pnpm install",
    "npm run dev\n# or pnpm install")] + [
    SHELL.format("# pnpm install\nnpm install"), SHELL.format("npm install  # pnpm install")] + [SHELL.format("npm install") + text for text in (
        "\nor `pnpm install`.", "\n\n(or `pnpm install`)", "\nYou can also use pnpm.",
        "\n\nIf you prefer pnpm, run `pnpm install`.",
        "\n\nYarn users can run `yarn`.", "\n\n> pnpm works too.", "\n\nor\n\n" + SHELL.format("pnpm install"),
        "\n\nUsing yarn:\n\n" + SHELL.format("yarn"), "\n\nThis is only for the website.")] + [
    "Run `npm install`.\n\nYou can also use pnpm.", "Run `npm install`.\n\nor\n\nRun `yarn install`."]
# A comment next to the command says more than "install".
CROSS = "\u274c"
NOTES = ("CI", "used by CI", "in GitHub Actions", "in website/", "inside docs/", "docs/ only", "website/", "run this in apps/mobile",
         CROSS + " creates package-lock.json", CROSS, "NO", "breaks the lockfile", "\u2717", "wrong!", "frontend", "old way", "optional",
         "the kiosk", "prod", "?")
QUIET_JS_NOTES = [SHELL.format(form.format(note)) for note in NOTES for form in (
    "npm ci  # {}", "npm install    # {}", "# {}\nnpm install", "npm install\n# {}", "npm install\n# {}\n\nnpm run dev")] + [
    SHELL.format("# Docs\n# Install dependencies\nnpm install"), SHELL.format("npm install\n# only for the docs\nnpm run docs"),
    # The command with a comment is still a second answer.
    SHELL.format("yarn install  # if needed") + "\n\nCommit the lockfile.\n\n" + SHELL.format("npm install")]
# The guide lets the reader choose, without a second name next to the rule.
QUIET_JS_FREE = [SHELL.format(form.format(comment)) for form in ("npm install\n{}", "{}\nnpm install") for comment in (
    "# or use your favorite package manager", "# or use your preferred package manager", "# or your package manager of choice",
    "# or whichever package manager you use", "# or equivalent", "# Use your package manager",
    "# using your preferred package manager")] + [
    first + gap + later for first in (SHELL.format("npm install"), "Run `npm install`.", "Use npm.") for gap in ("\n", "\n\n")
    for later in ("Other package managers work too.", "Any other package manager works too.", "You can use another package manager.",
                  "Other package managers are fine.", "Use a different package manager if you like.")] + [
    text + "\n\n## Setup\n\n" + SHELL.format("npm install") for text in (
        "We support npm, yarn and pnpm.", "The project supports npm, pnpm and yarn.", "## Prerequisites\n\n- npm, pnpm or yarn",
        "## Prerequisites\n\n- A package manager (npm or yarn)", "## Prerequisites\n\n- Node 20\n- npm / pnpm / yarn",
        "Supported package managers: npm, yarn and pnpm.", "npm or yarn, no preference.", "It works with npm, yarn\nand pnpm.",
        "It does not matter which package manager you use.", "If you do not have pnpm, npm or yarn work too.")] + [
    "Run `npm install`. Any other package manager works too.", "Run `npm install`. Other package managers are fine.",
    "We support npm, yarn and pnpm. Run `npm install`.", "The project supports npm, pnpm and yarn. Run `npm install`."]
# The next sentence or paragraph limits the rule.
QUIET_JS_AFTER = """
Use yarn. The rest of the repo uses pnpm.
Use yarn. The web app uses pnpm.
Use yarn. All other packages use pnpm.
Use npm. Everything else uses pnpm.
Use npm here. The rest of the monorepo uses pnpm.
Run `npm install`. Do this in `docs/`.
Run `npm install`. Do it from the docs folder.
Run `npm install`. You only need this for the docs.
Run `npm install`. Only the docs need it.
Run `npm install`. It takes a minute. Only the kiosk needs it.
Use yarn. (Mobile app only.)
The rest of the repo uses pnpm. Use npm here.
""".strip().splitlines() + [first + gap + later for first in (SHELL.format("npm install"), "Use npm.") for gap in ("\n", "\n\n") for later in (
    "Run this in `docs/`.", "Run these commands in the `docs` folder.", "The commands above are for the docs site.",
    "These commands are for the docs.", "This installs the docs site.", "Only the docs site needs this.", "Only needed for the docs.",
    "You only need this for the docs.", "The main app uses pnpm.", "The rest of the repo uses pnpm.", "Docs site only.", "(docs only)",
    "This is needed for the kiosk.", "Applies to the docs site.", "In the root, run `pnpm install`.")] + [
    "- Use npm.\n- The rest of the repo uses pnpm.", "- The rest of the repo uses pnpm.\n- Use npm.", "- Use npm\n  - Docs only",
    "- Run `npm install`.\n  Do this in `docs/`.", "- [ ] Use npm", "- [x] Use npm", "1. [ ] Run `npm install`",
    SHELL.format("pushd docs\nnpm install"), SHELL.format("pushd docs && npm install"), "Run `pushd docs && npm install`.",
    "1. `pushd docs`\n2. `npm install`", SHELL.format("pushd docs") + "\n\nRun `npm install`.",
    SHELL.format("git clone https://example.invalid/acme/docs.git\ncd docs\nnpm install"),
    SHELL.format("git clone https://example.invalid/orbit.git\ncd orbit/website\nnpm install")]
TAGGED = "<{0}>\nRun `npm install`.\n</{0}>"
QUIET_JS_TAGS = [TAGGED.format(name) for name in (
    "example", "bad", "bad_example", "incorrect", "legacy", "docs_site", "Example", "anti-pattern", "docsSite", "kiosk",
    "if_no_pnpm")] + [
    "<example type=\"invalid\">\nUse npm.\n</example>", "<rule path=\"website/\">\nUse npm.\n</rule>",
    "<snippet kind=\"bad\">\nUse npm.\n</snippet>",
    "<example>\n\n## Setup\n\n" + SHELL.format("npm install") + "\n</example>",
    "<examples>\n<example>\nHi.\n</example>\nUse npm.\n</examples>",
    "<rules>\n<example>\nUse npm.\n</example>\n</rules>", "Avoid this:\n" + TAGGED.format("code"),
    "For the website:\n" + TAGGED.format("rules"),
    "- <example>\n  Use npm.\n  </example>", "<details>\n<summary>Docs site</summary>\n\nUse npm.\n\n</details>",
    "<example>\nUse npm."]
# Each of these guides says yarn for the whole project.
YARN_GUIDES = """
Never use npm. Use yarn.
npm is not supported. Use yarn.
This is a web app. Use yarn.
Orbit helps bike shops plan repairs. We use yarn.
The lockfile is committed. Use yarn.
Never commit API keys. Use yarn.
Which package manager? Use yarn.
Set `NODE_ENV` to `development`. Run `yarn install`.
Use yarn. You can run `npm run docs` to see the docs.
""".strip().splitlines() + [
    "1. Enable Corepack: `corepack enable`\n2. Run `yarn install`.", "1. Copy `.env.example` to `.env`.\n2. Run `yarn install`.",
    "1. Install Docker.\n2. Copy the example environment file.\n3. Run `yarn install`.",
    "1. `cd website`\n2. `npm install`\n3. Go to the repo root.\n4. Run `yarn install`.",
    "- Update the docs when behavior changes.\n- Use yarn.", "- Use a separate branch for each change.\n- Use yarn.",
    "- Components live in `src/components/`.\n- Use yarn.",
    "- Never deploy from a laptop.\n- Use yarn.", "- Use npm in `website/`.\n- Use yarn.",
    "Orbit is a web app for teams.\n\nUse yarn.",
    "## Docs\n\nThe docs live in `website/`.\n\n## Setup\n\nUse yarn.",
    SHELL.format("git clone https://example.invalid/orbit.git\ncd orbit") + "\n\nRun `yarn install`.",
    SHELL.format("# Install npm packages\nyarn install\n# Start the dev server\nyarn dev"),
    SHELL.format("yarn install") + "\n\nDo not use npm.",
    *("<{0}>\n- Use yarn.\n</{0}>".format(name) for name in ("rules", "instructions", "important", "coding_guidelines")),
    "<rules id=\"4\">\nUse yarn.\n</rules>",
    "<setup>\n" + SHELL.format("yarn install") + "\n</setup>", "<example>\nHi.\n</example>\n\n- Use yarn.",
    "```tsx\n<Example>\n```\nUse yarn.",
    "Write `<example>` tags in prompts.\n\nUse yarn.", "<!-- <example> -->\nUse yarn.", "<br>\n\nUse yarn.",
    "Call it with <name>.\n\nUse yarn.",
    # The text next to the rule limits nothing.
    *(SHELL.format(block) for block in (
        "yarn install", "yarn install  # install dependencies", "# Install dependencies\nyarn install", "yarn install  # First time setup",
        "# 1. Install all project dependencies\nyarn install\n\n# 2. Copy the settings\ncp .env.example .env", "# we use yarn\nyarn install",
        "yarn install      # Install dependencies\nyarn dev          # Start the dev server", "yarn install  # clean install from the lockfile",
        "git clone https://example.invalid/acme/orbit.git\ncd orbit\nyarn install",
        "git clone git@example.invalid:acme/orbit && cd orbit && yarn install")),
    SHELL.format("yarn install") + "\n\nThis installs all dependencies.", "Use yarn. It is faster than npm.", "Use yarn. Avoid npm.",
    "We moved from npm. Use yarn.", "Use yarn. Only commit `yarn.lock`.", "Use yarn.\n\nThis project is a web app.",
    "- Use yarn.\n- The docs site uses npm.", "- Use npm for the docs site.\n- Use yarn.", "- Use yarn.\n- Only log errors in production.",
    "1. Run `yarn install`\n2. Run `yarn dev`. This starts the web server.", "- Use yarn.\n- npm lockfiles are rejected in review.",
    "Use yarn. No other package manager is allowed.", "Use yarn. Other package managers will break the lockfile.",
    "Do not use any other package manager. Use yarn.", "- Use yarn over npm or pnpm.\n- Keep changes small.",
    "<details>\n<summary>Setup</summary>\n\nUse yarn.\n\n</details>",
]
QUIET_PYTHON = """
Use pip to install uv.
Install uv with pip.
Use pip inside the container.
Use pip or uv.
Never use pip.
Use pip-tools.
Use pipx for command line tools.
Use pip if uv is missing.
Use `uv pip install` for one-off packages.
Users install the package with pip.
The Dockerfile uses pip.
Use poetry for the legacy service.
We moved from poetry to uv.
Run `pip install uv`.
Run `pip install requests`.
Run `pip install -r docs/requirements.txt`.
Run `pip install -e ./packages/core`.
Run `uv pip install -r requirements.txt`.
Run `poetry run pytest`.
Run `poetry publish`.
Run `pipx install poetry`.
Do not run `pip install -r requirements.txt`.
The docs are built with Sphinx. Run `pip install -r requirements.txt`.
The training job in `ml/` is a separate project. Use poetry.
The container has no uv. Use pip.
""".strip().splitlines() + [
    *(SHELL.format("pip install -r requirements.txt  # " + note) for note in ("in docs/", "Colab", "Docker image", "or uv sync")),
    SHELL.format("pip install -r requirements.txt") + "\n\nFaster: `uv sync`.", "Use pip. The rest of the repo uses uv.",
    "We support pip, poetry and uv.\n\n" + SHELL.format("pip install -r requirements.txt"),
    SHELL.format("pip install -r requirements.txt\n# or uv sync"), "1. Go to `docs/`.\n2. Run `pip install -r requirements.txt`.",
    "<example>\nRun `pip install -r requirements.txt`.\n</example>"]
QUIET_STYLE = {
    "Use 2 spaces.": """
Use tabs to switch views.
Use tabs in the settings page.
Use tab to autocomplete.
Use 4 spaces for Python.
Use 4 spaces in `.py` files.
Use 4 spaces in backend/.
Use 4 spaces for continuation lines.
Use 4 spaces if the file already does.
Use 4 spaces or tabs.
Use 2 spaces, not 4.
Use 2-space indentation.
Use spaces, not tabs.
Use spaces for indentation.
Python files use 4 spaces.
Go uses tabs.
Makefiles use tabs.
Use tabs in Makefiles.
Indent YAML with 4 spaces.
Leave 4 spaces between columns.
Match the indentation of the file.
Tabs are 4 spaces wide.
Tab size: 4
Convert tabs to 2 spaces.
Old files use 4 spaces.
For example, use 4 spaces.
Use tabs. This is only for Go.
Use 4 spaces. Python follows PEP 8.
""".strip().splitlines() + [
        "## Python\nUse 4 spaces.", "# Python style\nUse 4 spaces.", "## Navigation\n- Use tabs", "## Backend\nUse 4 spaces.",
        "- Python\n  - Use 4 spaces.", "For Python:\n- Use 4 spaces.", "Use 4 spaces\nfor Python files.",
        "Use 4 spaces.\nUse tabs.", "<python>\nUse 4 spaces.\n</python>", "<example>\nUse tabs.\n</example>",
        "Avoid this:\n<code>\nUse tabs.\n</code>",
        "The website is a separate project. Use tabs.", "- The docs site is in `website/`.\n- Use tabs."],
    "Use single quotes.": """
Use double quotes in JSX.
Use double quotes for JSX attributes.
JSX attributes use double quotes.
Use double quotes in JSON.
Use double quotes for docstrings.
Use double quotes when the string contains an apostrophe.
Use double quotes to avoid escaping.
Use double quotes around shell variables.
Python strings use double quotes.
Use single or double quotes.
Use template literals.
Avoid double quotes.
CSV cells may contain commas. Use double quotes.
Quote search terms on the command line. Use double quotes.
""".strip().splitlines() + ["## Python\nUse double quotes."],
    "No semicolons.": """
Omit semicolons.
Avoid unnecessary semicolons.
Use semicolons in SQL.
End SQL statements with semicolons.
Use semicolons to separate items.
Use semicolons if the line starts with a bracket.
Semicolons are optional.
Do not remove semicolons.
""".strip().splitlines() + ["## Rust\nUse semicolons."],
}


class PlainSentenceTests(unittest.TestCase):
    def found(self, left, right, rule, paths=("AGENTS.md", "CLAUDE.md"), reason=None):
        """One finding, in both directions, with the exact source lines."""
        for a, b, first, second in ((left, right, *paths), (right, left, *reversed(paths))):
            with self.subTest(a=a, b=b):
                item, = review_pair(first, a, second, b)
                self.assertEqual((item["rule"], item["confidence"]), (rule, "review"))
                self.assertTrue(item["check"])
                for source, document in zip(item["evidence"], (a, b)):
                    self.assertEqual(source["text"], document.splitlines()[source["line"] - 1])
                if reason and a == left:
                    self.assertEqual(item["reason"], reason)

    def quiet(self, left, right, paths=("AGENTS.md", "CLAUDE.md")):
        for a, b, first, second in ((left, right, *paths), (right, left, *reversed(paths))):
            with self.subTest(a=a, b=b):
                self.assertEqual([item for item in review_pair(first, a, second, b) if item["rule"] in PLAIN_RULES], [])


class PackageManagers(PlainSentenceTests):
    def test_sentences_that_name_a_manager(self):
        for form in SAYS:
            self.found(PNPM, form.format("yarn"), "package-manager",
                       reason="The guides name different JavaScript package managers (pnpm and yarn).")
            self.found("Use uv.", form.format("poetry"), "package-manager",
                       reason="The guides name different Python package managers (uv and poetry).")
            self.quiet(PNPM, form.format("pnpm"))
            self.quiet(PNPM, form.format("poetry"))
        for guide in JS_SAYS:
            self.found(PNPM, guide, "package-manager")

    def test_install_commands(self):
        for sentence in COMMAND_SENTENCES:
            for command in JS_COMMANDS:
                self.found(PNPM, sentence.format(command), "package-manager")
            for command in PY_COMMANDS:
                self.found("Use uv.", sentence.format(command), "package-manager")
            self.found("Use poetry.", sentence.format("uv sync"), "package-manager")
            self.quiet(PNPM, sentence.format("pnpm install"))
        self.found(SHELL.format("pnpm install"), SHELL.format("yarn"), "package-manager")
        self.found(SHELL.format("corepack enable && pnpm install"), "Run `npm ci && npm run build`.", "package-manager")

    def test_a_ban_on_one_manager_still_leaves_one_finding(self):
        self.found("Use pnpm.\nNever use npm.", "We use npm.", "package-manager")
        item, = review_pair("AGENTS.md", "Never run `npm install`.\nUse pnpm.", "CLAUDE.md", "Run `npm install`.")
        self.assertEqual((item["rule"], item["confidence"]), ("command-polarity", "strong"))
        item, = review_pair("AGENTS.md", "Never use npm.\nUse pnpm.", "CLAUDE.md", "Run `npm ci`.")
        self.assertEqual(item["rule"], "package-ban")

    def test_quiet_sentences(self):
        for guide in [*QUIET_JS, *QUIET_JS_BLOCKS, *QUIET_JS_BEFORE, *QUIET_JS_CHOICE, *QUIET_JS_TAGS, *QUIET_JS_NOTES,
                      *QUIET_JS_FREE, *QUIET_JS_AFTER]:
            self.quiet(PNPM, guide)
            self.quiet("## Setup\n" + SHELL.format("pnpm install"), guide)
        for guide in QUIET_PYTHON:
            self.quiet("Use uv.", guide)
        for guide in (SHELL.format("pip install uv\nuv sync"), SHELL.format("uv venv\npip install -e ."),
                      "## Docs\n" + SHELL.format("pip install -r requirements.txt")):
            self.quiet("Use uv.", guide)

    def test_text_around_a_rule_for_the_whole_project(self):
        for guide in YARN_GUIDES:
            self.found(PNPM, guide, "package-manager")

    def test_plain_blocks_are_found(self):
        for block in ("npm install", "npm install  # install dependencies", "# Install dependencies\nnpm install"):
            self.found(PNPM, SHELL.format(block), "package-manager",
                       reason="The guides name different JavaScript package managers (pnpm and npm).")
        self.found("Use uv.", SHELL.format("pip install -r requirements.txt  # Python dependencies"), "package-manager")

    def test_a_free_choice_covers_one_language(self):
        self.found("Use npm or yarn.\nUse uv.", "Use poetry.", "package-manager")
        self.quiet("Use npm or yarn.\nUse uv.", "Use pnpm.\nUse uv.")
        # A guide with a free choice still gets the older findings.
        item, = review_pair("AGENTS.md", "Any package manager works.\nNever use npm.", "CLAUDE.md", "Use npm.")
        self.assertEqual((item["rule"], item["confidence"]), ("command-polarity", "strong"))

    def test_the_same_place_named_around_the_rule(self):
        for text in ("The docs site lives in `website/`. Use {}.", "1. Go to `website/`.\n2. Install dependencies with {}.",
                     "<docs_site>\nUse {}.\n</docs_site>", "- The mobile app is a separate Expo project. Use {}."):
            self.found(text.format("npm"), text.format("yarn"), "package-manager")
            self.quiet(text.format("npm"), text.format("npm"))
        self.found("1. Go to `website/`.\n2. Run `npm install`.", "Use yarn in `website/`.", "package-manager")

    def test_long_guides_stay_fast(self):
        text = ("The docs site is nice. Use npm. " * 500 + "\n") * 4 + "<a1>\nUse npm.\n" * 2000
        start = time.perf_counter()
        self.quiet(PNPM, text)
        self.assertLess(time.perf_counter() - start, 30)
        block = "# install node.js node_modules node.js x\nnpm install  # node.js node.js node.js docs\n" * 4000
        start = time.perf_counter()
        self.quiet(PNPM, SHELL.format(block) + "\n" * 100_000 + "npm, not matter " * 10_000)
        self.assertLess(time.perf_counter() - start, 30)

    def test_a_guide_with_two_answers_stays_quiet(self):
        self.quiet("Use pnpm.\nUse yarn.", "Use npm.")
        self.quiet(SHELL.format("npm install") + "\nThen\n" + SHELL.format("yarn"), PNPM)
        # A clear sentence outranks a stray command.
        self.found("Use pnpm.\n" + SHELL.format("npm install"), "Use npm.", "package-manager")
        self.quiet("Use pnpm.\n" + SHELL.format("npm install"), PNPM)

    def test_two_languages_side_by_side(self):
        self.quiet("Use pnpm.\nUse uv.", "Use uv.\nUse pnpm.")
        self.quiet(PNPM, "Use uv.")
        self.quiet("## Frontend\nUse npm.\n## Backend\nUse pip.", "Use npm.\nUse pip.")
        items = review_pair("AGENTS.md", "Use pnpm.\nUse uv.", "CLAUDE.md", "Use yarn.\nUse poetry.")
        self.assertEqual([(item["rule"], [e["line"] for e in item["evidence"]]) for item in items],
                         [("package-manager", [1, 1]), ("package-manager", [2, 2])])


class CodeStyle(PlainSentenceTests):
    def test_indentation(self):
        tabs = ("Use tabs.", "Use tabs for indentation", "Indent with tabs.", "Indentation: tabs", "Use tabs, not spaces.",
                "Always use tabs for indentation.", "We use tabs.", "Prefer tabs over spaces.")
        two = ("Use 2 spaces.", "Indent with 2 spaces.", "2-space indentation", "- Use 2-space indentation",
               "Use two spaces for indentation.", "Use 2 spaces per indentation level.", "Indentation: 2 spaces",
               "Indent code using 2 spaces.", "2 spaces for indentation", "Use 2 spaces (not tabs).")
        for a in tabs:
            self.found("Use 2 spaces.", a, "indentation",
                       reason="The guides ask for different indentation (2 spaces and tabs).")
            self.found("Use spaces for indentation.", a, "indentation")
        for b in two:
            self.found(b, "Use tabs.", "indentation")
            self.found(b, "Indent with 4 spaces.", "indentation")
            self.quiet(b, "Use 2 spaces.")

    def test_quotes_and_semicolons(self):
        for guide in ("Use double quotes.", "Prefer double quotes.", "Always use double quotes for strings.",
                      "Double quotes for strings", "Use double quotes, not single quotes.", "Strings use double quotes.",
                      "Quotes: double", "Use double-quoted strings."):
            self.found("Use single quotes.", guide, "quotes",
                       reason="The guides ask for different quotes (single and double).")
        for no in ("No semicolons.", "Don't use semicolons.", "Never use semicolons", "Omit semicolons.",
                   "We do not use semicolons.", "Semicolons: never"):
            for yes in ("Always use semicolons.", "Use semicolons.", "Semicolons are required.",
                        "End statements with semicolons.", "Use semicolons at the end of statements."):
                self.found(no, yes, "semicolons")

    def test_quiet_style(self):
        for first, guides in QUIET_STYLE.items():
            for guide in guides:
                self.quiet(first, guide)

    def test_both_lines_name_the_same_language(self):
        self.found("Use 4 spaces in Python.", "Python files use 2 spaces.", "indentation")
        self.found("## Python\nUse 4 spaces.", "Use 2 spaces for `.py` files.", "indentation")
        self.found("## TypeScript\nUse single quotes.", "## TypeScript\nUse double quotes.", "quotes")
        self.quiet("## TypeScript\nUse 2 spaces.", "## Python\nUse 4 spaces.")
        self.quiet("Use 2 spaces in apps/web.", "Use 4 spaces.")
        self.found("Use 2 spaces in apps/web.", "Use 4 spaces in apps/web.", "indentation")


class Scope(PlainSentenceTests):
    def test_folders(self):
        self.quiet("Use pnpm in apps/web.", "Use yarn in apps/mobile.")
        self.quiet("Use pnpm in apps/web.", "Use yarn.")
        for a in ("Use pnpm in apps/web.", "In `apps/web`, use pnpm.", "## apps/web\nUse pnpm.",
                  "Run `cd apps/web && pnpm install`.", SHELL.format("cd apps/web\npnpm install")):
            self.found(a, "Use yarn in `apps/web`.", "package-manager")
            self.quiet(a, "Use yarn in apps/admin.")
        self.found("The new shop lives in `shop/`:\n\n" + SHELL.format("cd shop\nnpm install"), "Use yarn in shop/.",
        "package-manager")

    def test_headings(self):
        for a, b in (("Linux", "Windows"), ("Frontend", "Backend"), ("apps/web", "apps/api"), ("Local", "CI"),
                     ("Dashboard", "Website")):
            self.quiet(f"## {a}\nUse pnpm.", f"## {b}\nUse yarn.")
            self.found(f"## {a}\nUse pnpm.", f"## {a}\nUse yarn.", "package-manager")
            self.quiet(f"## {a}\nUse 2 spaces.", f"## {b}\nUse tabs.")
        # The only level-1 heading names the project, so it does not limit the guide.
        self.found("# Acme website\n\n## Setup\nUse pnpm.", "# CLAUDE.md\n\n## Commands\nUse yarn.", "package-manager")
        self.quiet("# Frontend\nUse pnpm.", "# Backend\nUse yarn.")

    def test_everyday_headings_and_introductions_limit_nothing(self):
        for heading in ("Setup", "Getting Started", "Commands", "Build, Test, and Lint Commands", "Tech Stack", "Conventions",
                        "Development Workflow", "Dev environment tips", "Repository Guidelines", "Running the app",
                        "Package manager & dependencies", "Instructions for AI agents", "Quick reference", "1. Setup"):
            self.found(PNPM, f"## {heading}\n\nUse yarn.", "package-manager")
        for line in ("Install dependencies:", "From the repository root, run:", "Open a terminal and run:", "After cloning:"):
            self.found(PNPM, f"## Setup\n\n{line}\n\n" + SHELL.format("yarn install"), "package-manager")
        for heading in ("Code Style", "Formatting", "Lint and format", "Coding Standards", "General", "Indentation"):
            self.found("Use tabs.", f"## {heading}\n\n- Use 2 spaces.", "indentation")

    def test_other_headings_and_introductions_name_a_place(self):
        for heading in ("Kiosk", "Setup for the kiosk", "Setup (kiosk)", "kiosk package", "Test app", "Test fixtures",
                        "Running benchmarks", "Building the docs", "MCP servers", "Cloud setup", "Terraform", "Windows", "CI"):
            self.quiet(PNPM, f"## {heading}\nRun `npm install`.")
        for line in ("The kiosk needs its own packages:", "In another terminal, start the kiosk:", "**Kiosk**", "Kiosk:"):
            self.quiet(PNPM, f"## Setup\n\n{line}\n\n" + SHELL.format("npm install"))
            self.quiet(PNPM, f"## Setup\n\n{line}\n- Use npm.")
        for heading in ("Commit messages", "Writing style", "Tables", "Shell scripts", "Tests", "C code", "Zig", "Go"):
            self.quiet("Use 2 spaces.", f"## {heading}\n- Use tabs.")
        for line in ("- Follow PEP 8.", "- Run `gofmt`.", "- Use Black.", "Run `ruff format`."):
            self.quiet("Use 2 spaces.", f"## Formatting\n{line}\n- Use 4 spaces.")
        self.found("- Run `ruff format`.\n- Use tabs in Makefiles.", "Use 4 spaces in Makefiles.", "indentation")

    def test_front_matter(self):
        rule = ("AGENTS.md", ".github/instructions/a.instructions.md")
        for field in ("applyTo: \"app/**/*.ts\"", "globs: app/**/*.ts", "paths:\n  - app/**/*.ts"):
            first = f"---\n{field}\n---\n"
            self.found(first + PNPM, first + "Use yarn.", "package-manager", (".cursor/rules/a.mdc", rule[1]))
            self.quiet(first + PNPM, first.replace("app/", "lib/") + "Use yarn.", (".cursor/rules/a.mdc", rule[1]))
            self.found(first + "Use 2 spaces.", first + "Use tabs.", "indentation", (".cursor/rules/a.mdc", rule[1]))
            # A style rule for some files says nothing about the rest.
            self.quiet("Use 2 spaces.", first + "Use tabs.", rule)
        self.found(PNPM, "---\napplyTo: \"**\"\n---\nUse yarn.", "package-manager", rule)
        self.found("Use 2 spaces.", "---\napplyTo: \"**\"\n---\nUse tabs.", "indentation", rule)
        self.quiet("Use 2 spaces.", "---\napplyTo: \"**/*.{ts,tsx}\"\n---\nUse tabs.", rule)
        self.quiet("Use 2 spaces.", "---\ndescription: Python rules\n---\nUse 4 spaces.", ("AGENTS.md", ".cursor/rules/a.mdc"))

    def test_names_of_rule_files_and_nested_guides(self):
        self.quiet("Use 2 spaces.", "Use 4 spaces.", ("AGENTS.md", ".cursor/rules/python.mdc"))
        self.found("Use 2 spaces.", "Use 4 spaces.", "indentation", ("AGENTS.md", ".cursor/rules/style.mdc"))
        self.quiet(PNPM, "Use npm.", ("AGENTS.md", ".claude/rules/publishing.md"))
        self.quiet(PNPM, "# Docs site\nUse npm.", ("AGENTS.md", ".claude/rules/other.md"))
        self.found(PNPM, "Use npm.", "package-manager", ("AGENTS.md", "app/CLAUDE.md"))
        self.quiet("Use 2 spaces.", "Use tabs.", ("AGENTS.md", "app/CLAUDE.md"))
        self.quiet("Use pnpm.\nUse npm in `app/`.", "Use npm.", ("AGENTS.md", "app/CLAUDE.md"))
        self.assertEqual(review_pair("web/AGENTS.md", PNPM, "api/CLAUDE.md", "Use npm."), [])


class OneFinding(PlainSentenceTests):
    def test_older_rules_keep_their_findings(self):
        for a, b, rule, tier in (
                ("Always use pnpm.", "Package manager: yarn", "exclusive-package-manager", "strong"),
                ("Always use pnpm.", "Run `npm install`.", "exclusive-package-manager", "review"),
                ("Never use npm.", "Use npm.", "command-polarity", "strong"),
                ("Use pnpm for dependencies.", "Use yarn for dependencies.", "script-name", "review")):
            for left, right in ((a, b), (b, a)):
                item, = review_pair("AGENTS.md", left, "CLAUDE.md", right)
                self.assertEqual((item["rule"], item["confidence"]), (rule, tier))
        # The same conflict on more lines of both guides.
        item, = review_pair("AGENTS.md", "Always use pnpm.\nRun `pnpm install`.\nWe use pnpm.",
                            "CLAUDE.md", "We use yarn.\nRun `yarn install`.\nPackage manager: yarn")
        self.assertEqual((item["rule"], item["confidence"]), ("exclusive-package-manager", "review"))
        item, = review_pair("AGENTS.md", "We use pnpm.\nUse pnpm for dependencies.",
                            "CLAUDE.md", "We use yarn.\nUse yarn for dependencies.")
        self.assertEqual(item["rule"], "script-name")

    def test_related_prose_stays_with_broad(self):
        pair = "Use tabs for indentation in code.", "Use 2 spaces for indentation in code."
        a, b = "Use tabs for indentation.", "Use 2 spaces for indentation."
        for left, right in (pair, (a, b)):
            item, = review_pair("AGENTS.md", left, "CLAUDE.md", right, broad=True)
            self.assertEqual(item["confidence"], "related")
        self.found(a, b, "indentation")

    def test_semantic_findings_stay(self):
        class Reviewer:
            def review(self, paths, texts, existing):
                self.existing = existing
                return [{"rule": "semantic-contrast", "confidence": "semantic", "reason": "", "check": "",
                         "evidence": [{"path": p, "line": 1, "text": t, "section": ""} for p, t in zip(paths, texts)]}]

        reviewer = Reviewer()
        item, = review_pair("AGENTS.md", PNPM, "CLAUDE.md", "Use yarn.", semantic=reviewer)
        self.assertEqual(item["confidence"], "semantic")
        self.assertEqual(reviewer.existing, [])

    def test_action_comparison_has_no_repeats(self):
        docs = {"AGENTS.md": "Always use pnpm.\nUse 2 spaces.", "CLAUDE.md": "Package manager: yarn\nUse tabs."}
        with tempfile.TemporaryDirectory() as tmp:
            items = observations(scan_documents(docs, []), docs, Path(tmp))
        self.assertEqual([item["rule"] for item in items], ["exclusive-package-manager", "indentation"])

    def test_edited_lines(self):
        docs = {"AGENTS.md": "Use pnpm.\nWe use pnpm.", "CLAUDE.md": "Use yarn."}
        for line in (1, 2):
            item, = scan_documents(docs, [], edits={"AGENTS.md": {line}})["candidates"]
            self.assertEqual([e["line"] for e in item["evidence"]], [line, 1])
        self.assertEqual(scan_documents(dict(docs, **{"AGENTS.md": "Use pnpm.\n\nHello."}), [],
                                        edits={"AGENTS.md": {3}})["candidates"], [])

    def test_new_findings_cannot_make_a_scan_incomplete(self):
        docs = {"AGENTS.md": "Use pnpm.\nRun `pytest`.", "CLAUDE.md": "Use yarn.", "GEMINI.md": "Use npm.\nNever run `pytest`."}
        with patch.object(cli, "MAX_ALERTS", 1):
            report = scan_documents(docs, [])
        self.assertEqual(report["status"], "complete")
        self.assertEqual([item["rule"] for item in report["candidates"]], ["command-polarity", "package-manager"])
        many = "".join(f"## Part {n}\nUse pnpm.\n" for n in range(60))
        report = scan_documents({"AGENTS.md": many, "CLAUDE.md": many.replace("pnpm", "yarn")}, [])
        self.assertEqual((report["status"], len(report["candidates"])), ("complete", 1))


class CommandLine(unittest.TestCase):
    def run_cli(self, files, *args, tool=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, text in files.items():
                (root / name).write_text(text, encoding="utf-8")
            command = [sys.executable, "-B", str(tool or ROOT / "context_clash_review.py"), ".", *args]
            env = {k: v for k, v in os.environ.items() if not k.endswith("_API_KEY")}
            return subprocess.run(command, cwd=tmp, env=env, encoding="utf-8", capture_output=True, timeout=60, check=False)

    def test_fail_on_strong_does_not_fail(self):
        files = {"AGENTS.md": "Use pnpm.\nUse uv.\nUse 2 spaces.\nUse single quotes.\nNo semicolons.\n",
                 "CLAUDE.md": "Use yarn.\nUse poetry.\nUse tabs.\nUse double quotes.\nUse semicolons.\n"}
        self.assertEqual(self.run_cli(files).returncode, 0)
        result = self.run_cli(files, "--fail-on", "strong", "--format", "json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([(item["rule"], item["confidence"]) for item in json.loads(result.stdout)["candidates"]],
                         [(rule, "review") for rule in ("package-manager", "package-manager", "indentation", "quotes",
                                                        "semicolons")])
        self.assertEqual(self.run_cli(files, "--fail-on", "any").returncode, 1)

    def test_download_finds_the_first_example(self):
        tool = ROOT / "downloads" / ("v" + VERSION) / "context-clash-review.pyz"
        result = self.run_cli({"AGENTS.md": "Use pnpm.\n", "CLAUDE.md": "Use yarn.\n"}, tool=tool)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("[review / package-manager] The guides name different JavaScript package managers (pnpm and yarn).",
                      result.stdout)


AGENTS = """# Orbit

A TypeScript monorepo with a Python ingestion service.

## Setup

1. Enable Corepack: `corepack enable`
2. Install dependencies: `pnpm install`

### Ingestion service

```bash
cd services/ingest
uv sync
uv run pytest
```

## Code style

- TypeScript uses 2 spaces, single quotes and no semicolons.
- Python uses 4 spaces and double quotes.
- Use tabs in Makefiles.

## Docs site

The docs live in `website/` and still use npm:

```bash
cd website
npm install
```

## Releasing

The release job runs `npm ci` and `npm publish` in a clean container.
"""
CLAUDE = """# CLAUDE.md

Guidance for working with code in this repository.

## Commands

- `pnpm install` - Install dependencies
- `pnpm build` - Build all packages
- `npx tsc --noEmit` - Type check

## Conventions

- Use pnpm, never npm or yarn.
- Use 2-space indentation in TypeScript.
- Use 4 spaces in Python.
- If `pnpm install` fails, delete `node_modules` and try again.

## Python

- Use uv for everything.
- If it is missing, run `pip install uv`.
- Use double quotes.

## Docker

```sh
docker compose up -d
npm ci
```
"""


class WholeGuides(PlainSentenceTests):
    def test_compatible_guides(self):
        self.quiet(AGENTS, CLAUDE)
        self.quiet(AGENTS, "Orbit uses pnpm workspaces. Run `npm install` inside `website/`.\nWe used yarn until 2024.\n")
        self.quiet(CLAUDE, AGENTS, ("CLAUDE.md", ".github/copilot-instructions.md"))

    def test_one_changed_line_gives_one_finding(self):
        for old, new, rule, other in (
                ("2. Install dependencies: `pnpm install`", "2. Install dependencies: `yarn install`", "package-manager",
                 "- Use pnpm, never npm or yarn."),
                ("- Use tabs in Makefiles.", "- Use 2 spaces in Python.", "indentation", "- Use 4 spaces in Python.")):
            item, = [m for m in review_pair("AGENTS.md", AGENTS.replace(old, new), "CLAUDE.md", CLAUDE)
                     if m["rule"] in PLAIN_RULES]
            self.assertEqual((item["rule"], [e["text"] for e in item["evidence"]]), (rule, [new, other]))
