# Context Clash changes

## 0.5.1.dev1 · Development preview

- Compare commands across named directories such as `tools/red` and `tools/blue`. An unclear location calls for review.
- Show the scope of the hook and default Action. The starter workflow includes all supported agents in advisory mode.
- Recheck exports with a new file name so an old report cannot be mistaken for a new scan.

The [standalone preview](downloads/v0.5.1.dev1/context-clash-review.pyz) is separate from the published 0.5.0 package.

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
