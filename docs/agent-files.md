# Do your agent files contradict each other?

`AGENTS.md` says pnpm, `.clinerules` says yarn. Context Clash finds lines like these in the project files of 30 coding agents, such as Cline, Kiro and Roo Code. It runs offline and needs no key.

You need Python 3.8 or newer. Run this in your project folder:

```sh
pip install context-clash
context-clash .
```

If your project has rule files such as `.clinerules`, you first see which agent reads which file. Then you see both lines of each finding:

```text
Guides and the agents that read them.
  .clinerules/setup.md (Cline)
  AGENTS.md (25 agents, see --list-agents)
...
[strong / exclusive-package-manager] The guides specify different JavaScript managers (yarn and pnpm).
  .clinerules/setup.md:3  This project requires yarn.
  AGENTS.md:3  Always use pnpm for dependencies.
  Check: Check the packageManager field, lockfile and package boundaries.
```

## Check only the agents you use

```sh
context-clash . --agents cline,codex
```

Each finding then says which of your agents load the two files. A file that only other agents read is left out.

To see every agent, its name for `--agents` and the files it reads:

```sh
context-clash --list-agents
```

## Good to know

- **The list comes from each agent's own documentation,** read on 2026-12-22. We did not run the agents. An agent can change, so [tell us](https://github.com/aditi-p31/context-clash/issues/new) if a row is out of date.
- **Only files in the project count.** Your home folder and the settings of an agent are not read. A few file types are left out too. The [table](agent-files-reference.md#the-table) names them.
- **Links are not followed.** A root `CLAUDE.md` symlink to `AGENTS.md` leaves the scan incomplete. [Review the shared guide](action-details.md#review-a-shared-guide) and check [which other links count as limitations](agent-files-reference.md#folders-limits-and-links).
- **It needs version 0.5.0 or newer.** `context-clash --version` prints yours.

**Next:** [use it in the GitHub Action](action-details.md#read-more-agents-and-write-a-sarif-file) · [show findings in code scanning](sarif.md) · [the full table and every rule](agent-files-reference.md) · [scan many projects into one table](agent-files-reference.md#many-checkouts-in-one-table)
