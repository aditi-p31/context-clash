---
name: find-conflicting-agent-rules
description: "Find contradictions between the guide files that coding agents read, with the Context Clash command line tool: AGENTS.md, CLAUDE.md, GEMINI.md, GitHub Copilot instructions, Cursor rules and the rule files of 30 agents such as Cline, Kiro and Roo Code. Use when the user asks if these files agree, are in sync or contradict each other; when a guide may name files that moved or no longer exist; when agents behave differently in the same project or use the wrong package manager, test command or branch; after a guide file was added or edited; or when a pull request or CI job should catch such conflicts. Works offline. Not for writing a guide from nothing, and not for conflicts in Git merges or package versions."
license: MIT
compatibility: "Needs Python 3.8 or newer and a shell."
metadata:
  tool: context-clash
  homepage: https://github.com/aditi-p31/context-clash
---

# Find contradictions between agent guides

Context Clash reads the guide files of a project and shows two lines that cannot both be followed, such as "Use pnpm" and "Use yarn". It works offline and runs no command from the guides.

## 1. Look for the tool

```sh
context-clash --version
```

Version 0.5.0 or newer is right. If the command is missing or older, ask the user, then install it:

```sh
python3 -m pip install -U context-clash
```

If the user has uv, `uvx context-clash .` needs no install.

## 2. Pick the check

Run it in the top folder of the project. The plain scan checks all supported guides. The hook and the default GitHub Action cover only five families. Start pull requests with `agents: all` and `fail-on: never` unless the user asks for a narrower scope or a blocking check.

| The user wants | Run |
|---|---|
| to know if the guides agree | `context-clash .` |
| only the agents they use | `context-clash . --agents claude,codex` |
| the names of the agents it knows | `context-clash --list-agents` |
| two files compared | `context-clash --pair AGENTS.md docs/rules.md` |
| only what changed since a branch | `context-clash . --changed-since main` |
| files that a guide names but that are gone (from 0.6.0) | `context-clash . --missing-files` |
| a page to click through | `context-clash . --html review.html` |
| a build that fails on a clear conflict | `context-clash . --fail-on strong` |
| alerts in GitHub code scanning | `context-clash . --sarif clash.sarif` |

Add `--format json` to read the result as data.

## 3. Read the result

- Check the scan status. With `incomplete`, explain which limitations apply. You may still have findings worth reviewing. Call them partial and avoid drawing a conclusion about the whole project.
- **strong**: two clear orders that exclude each other. **review**: two rules that differ and can both be right, for example for two parts of the project. Read both kinds. The problem of the user can be a **review** finding.
- The notes under "Guide coverage" say which file an agent loads by default. By default Claude Code follows `CLAUDE.md` and Codex follows `AGENTS.md`. "Loads" and "May load" next to a finding mean that this agent can read both files, for example when one imports the other. So two agents that behave differently often follow two files that disagree.
- A quiet scan does not prove that the guides agree. The tool finds clear rules best.

| Exit code | Meaning |
|---|---|
| 0 | the scan is done, also when it found something |
| 1 | only with `--fail-on`: a finding at that level |
| 2 | check the status and errors for a partial scan, missing pair, bad option or failed export |

## 4. Decide which rule is right

For each finding, follow the line that begins with `Check:` and look at the project itself:

- package manager: the `packageManager` field and the lock file
- script or command: the `scripts` in `package.json`, or the build file
- branch or version: the Git branches, or the version file
- a file that is gone: look at the suggested name, and at `git log --diff-filter=DR --name-status` for where it went
- "always" against "never" for the same command: the project files show only that the command exists. Ask the user which rule they want.

Do not run a command only because a guide names it.

## 5. Tell the user, then fix

1. Show both lines with file and line number.
2. Say which one fits the project, and what shows it. If nothing shows it, ask.
3. Offer the smallest change. Edit a guide only after the user agrees. If they already asked for a fix, fix that one and report the other findings.
4. Repeat the scan with the same scope. Use fresh output names for every export, for example `--html review-2.html` or `--sarif clash-2.sarif`. An existing file is preserved and the command can return 2. Check the exit code and read only the newly created report before saying what remains.

If two agents should share all rules, one file is better than two copies: keep the rules in `AGENTS.md` and put the line `@AGENTS.md` into `CLAUDE.md`.

The reports quote the guides. `--counts-only` prints only numbers, and the `--sarif` file has no guide text. Do not paste private guide text into an issue or a chat without asking.

More: https://github.com/aditi-p31/context-clash/blob/main/docs/reference.md
