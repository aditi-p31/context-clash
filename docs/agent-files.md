# Check the guides of 30 coding agents

Cline has its own rule files. So do Kiro, Roo Code, Windsurf and many others. Context Clash can read them all and show where they contradict each other.

This is newer than v0.4.0, so run it from the source. You need Git and Python 3.8 or newer:

```sh
git clone https://github.com/aditi-p31/context-clash.git
cd context-clash
python3 clash_options.py /path/to/project
```

You see which agent reads which file, and then both lines of each finding:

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
python3 clash_options.py /path/to/project --agents cline,codex
```

Each finding then says which of your agents load both files. A file that only other agents read is left out.

To see every agent, its name for `--agents` and the files it reads:

```sh
python3 clash_options.py --list-agents
```

## Good to know

- **The list comes from each agent's own documentation,** read on 2026-12-22. We did not run the agents. An agent can change, so [tell us](https://github.com/aditi-p31/context-clash/issues/new) if a row is out of date.
- **Files in your home folder and settings are not read.** Only the files in the project count.
- **`incomplete` means that something was not read,** for example a guide that is a link. The report names it.
- **More files can mean more findings.** If you use `--fail-on strong`, look at the report once before you turn it on.

**Next:** [use it in the GitHub Action](action-details.md#read-more-agents-and-write-a-sarif-file) · [show findings in code scanning](sarif.md) · [the full table and every rule](agent-files-reference.md) · [scan many projects into one table](agent-files-reference.md#many-checkouts-in-one-table)
