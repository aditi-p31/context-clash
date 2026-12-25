# Context Clash changes

## 0.6.0

- **Find files that are gone.** `context-clash . --missing-files` lists files that a guide names but the project does not have, with the likely right name. One guide is enough. It reads the skills, agents and commands of the project too. A normal scan shows the same list for its guides. [What it checks](docs/reference.md#find-files-that-are-gone)
- **`CLAUDE.md` as a link to `AGENTS.md` works.** The scan reads the text once and is complete. Before, it ended with exit code 2.
- Flag a script that uses another package manager when a guide explicitly requires one JavaScript manager. Checklists, shell blocks and common script lists count. A preference or an install-only rule is insufficient. [What this check covers](docs/reference.md#script-commands-and-package-manager-policies)

Upgrade with `pip install -U context-clash` or download the [standalone checker](downloads/v0.6.0/context-clash-review.pyz).

## 0.5.1

- Compare commands across named directories such as `tools/red` and `tools/blue`. An unclear location calls for review.
- Show the scope of the hook and default Action. The starter workflow includes all supported agents in advisory mode.
- Recheck exports with a new file name so an old report cannot be mistaken for a new scan.

Upgrade with `pip install -U context-clash` or download the [standalone checker](downloads/v0.5.1/context-clash-review.pyz).

## 0.5.0

- Install it with `pip install context-clash`.
- Reads the guides of [30 coding agents](docs/agent-files.md), such as Cline, Kiro and Roo Code. Use `--agents` to check only yours.
- Finds everyday sentences, such as "Use pnpm." against "Use yarn."
- Writes files for [GitHub code scanning and GitLab](docs/sarif.md).
- Prints only counts with `--counts-only`, for shared logs.
- The GitHub Action can [show only new conflicts](docs/compare-snapshots.md) of a pull request.

More guides are read than in 0.4.0, so a project can get new findings.

## 0.4.0 and earlier

See the [releases](https://github.com/aditi-p31/context-clash/releases).
