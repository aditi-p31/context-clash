# Let your coding agent check its own guides

Ask your agent "Do my agent guides contradict each other?" and it runs Context Clash, looks up which rule is right and offers a fix. The skill works in Claude Code, Codex, Cursor, Gemini CLI, GitHub Copilot, OpenCode and other agents that read the open [Agent Skills](https://agentskills.io) format.

## Install it

**Claude Code:**

```sh
claude plugin marketplace add aditi-p31/context-clash
claude plugin install context-clash@aditi-p31-context-clash
```

**Most other agents.** You need Node.js:

```sh
npx skills add aditi-p31/context-clash --skill find-conflicting-agent-rules -g
```

**By hand.** Copy the folder [`skills/find-conflicting-agent-rules`](../skills/find-conflicting-agent-rules) to:

| Agent | Folder |
|---|---|
| Codex, Cursor, Gemini CLI, GitHub Copilot, OpenCode, Zed | `~/.agents/skills/` |
| Claude Code | `~/.claude/skills/` |

## Then ask

- "Do AGENTS.md and CLAUDE.md agree?"
- "Why does Codex use yarn here when Claude Code uses pnpm?"
- "I changed the Cursor rules. Does anything else need the same change?"
- "Add a check for this to our pull requests."

## What it may do

It asks you before it installs Context Clash or edits a guide. It works offline. It has no code of its own: it is [one text file](../skills/find-conflicting-agent-rules/SKILL.md) that you can read first.

The Claude Code lines were run with version 2.1.223. The other lines come from the documentation of [`skills`](https://github.com/vercel-labs/skills) and of the agents, read on 2026-12-22.
