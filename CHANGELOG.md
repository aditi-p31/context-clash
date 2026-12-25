# Context Clash changes

## 0.5.2.dev1 (preview)

- Flag a script that uses another package manager when a guide explicitly requires one JavaScript manager. Checklists, shell blocks and common script lists count. A preference or an install-only rule is insufficient.
- Keep these findings advisory and compare only matching working directories under the same guide root.

The preview is available from this checkout. The stable PyPI release is 0.5.1. Try the [standalone checker](downloads/v0.5.2.dev1/context-clash-review.pyz) or read [what this check covers](docs/reference.md#script-commands-and-package-manager-policies).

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
