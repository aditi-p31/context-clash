# Which agent reads which guide

Context Clash reads the project guides of the agents in this table. The table in `clash_agents.py` drives discovery, `--list-agents`, `--agents`, the loading notes and the `agents` input of the Action. The dates say when each page was read. They do not say that the agent itself was run. No agent was run for this table.

Run the commands on this page from a Context Clash checkout. `clash_options.py` accepts every option of `context_clash_review.py` as well.

```sh
python3 clash_options.py --list-agents
python3 clash_options.py /path/to/project
python3 clash_options.py /path/to/project --agents cline,codex
```

The installed `context-clash` command, `context_clash_review.py` and the commit hook do not use this table yet. They read the files that they read before. The Action uses it only if the workflow sets the input `agents`. See [the Action guide](action.md#read-more-agents-and-write-a-sarif-file).

`--list-agents` prints the table. Add `--format json` for a program. `--agents` limits a review to the guides that the named agents read. `--agents all` is the same as leaving it out. `--root-only` still reviews only the original root files. It can be combined with `--agents`.

## The table

An entry counts in any folder of the project. An entry that starts with `/` counts in the project root only, for a file and for a rule folder. `*` stands for file names, and `**` stands for subfolders. An entry without `**` covers only the files directly in the folder.

An agent is named for a guide only where its page says that it reads that file in that place. If a page names no place, only the project root counts here. A guide that no page covers in its place is listed without an agent. One example is `.gemini/GEMINI.md`, which the Gemini CLI page names for the home folder only. The tool read this file before, and it still reads it without `--agents`.

If an agent's own rule folder or dot file is in a subfolder and its page names the root only, the tool still reads it without `--agents`. An example is `apps/web/.clinerules/a.md`. The report names no agent for it and adds the note `agent-root-only`, because the subfolder may be opened as a project of its own. With `--agents cline` such a file is not read, and the same note names it. Scan the subfolder on its own to review it. This does not hold for plain names such as `apps/web/replit.md`, or for a single file named `.clinerules` in a subfolder. These are never read there.

Case is ignored, except for `AGENT.md`, `AGENTS.override.md`, `QWEN.md`, `WARP.md` and `replit.md`. These need the spelling in the table, because `docs/agent.md` or `docs/qwen.md` is usually an ordinary page. The Warp page allows any case. A lower-case `warp.md` is read in the project root and nowhere else.

| Agent | Name for `--agents` | Files read by this tool | What the page says about scope and order | Not read here | Page and date read |
| --- | --- | --- | --- | --- | --- |
| Aider | `aider` | None | The page describes a conventions file that the user loads. | No file is automatic, so nothing is read. Compare a named file with `--pair`. | [page](https://aider.chat/docs/usage/conventions.html), 2026-12-22 |
| Amazon Q Developer | `amazonq` | `/.amazonq/rules/*.md` | Markdown files in the project root folder `.amazonq/rules`. The page names no front matter. | Other file types. | [page](https://docs.aws.amazon.com/amazonq/latest/qdeveloper-ug/context-project-rules.html), 2026-12-22 |
| Amp | `amp` | `AGENTS.md`, `AGENT.md`, `CLAUDE.md`, `/.claude/rules/*.md` | Working folder, parent folders and subfolders. `AGENT.md` or `CLAUDE.md` is a fallback in a folder without `AGENTS.md`. `.claude/rules` counts in the workspace root and uses `paths`. A guide can include other files with `@`. | Subfolders of `.claude/rules`, which the page does not describe. Files outside the project. | [page](https://ampcode.com/docs/markdown/customize/agents-md), 2026-12-22 |
| Google Antigravity | `antigravity` | `AGENTS.md`, `GEMINI.md`, `.agents/AGENTS.md`, `.agents/GEMINI.md`, `.agents/rules/*.md`, `.agent/rules/*.md` | The workspace folder and each folder above it up to the repository root. Files in subfolders below the workspace folder do not load, even when the agent works there. So a guide in `apps/web` counts only when `apps/web` or a folder in it is opened as the workspace. `.agents/rules` is flat. `.agent/rules` is the older name. Keys are `trigger`, `description`, `globs` and `glob`. | Subfolders of the rule folder, `.agents/rules.json` and skills. | [page](https://antigravity.google/docs/rules/), 2026-12-22 |
| Augment Code | `augment` | `/.augment/rules/**/*.md`, `/.augment/rules/**/*.mdc`, `/.augment-guidelines`, `AGENTS.md`, `CLAUDE.md` | The rule folder is searched with subfolders at the workspace root. Keys are `type` and `description`. `AGENTS.md` comes before `CLAUDE.md` in a folder. | Home folder rules. | [page](https://docs.augmentcode.com/cli/rules.md), 2026-12-22 |
| Claude Code | `claude` | `CLAUDE.md`, `.claude/CLAUDE.md`, `.claude/rules/**/*.md`, `AGENTS.md`, `.claude/AGENTS.md` | Rule files use `paths` and can be in subfolders. Subfolder guides load when files there are read. By default `AGENTS.md` counts only when no `CLAUDE.md`, `.claude/CLAUDE.md` or `CLAUDE.local.md` is in the working folder or above it. `.claude/rules` loads beside `AGENTS.md`. | `CLAUDE.local.md` is personal. | [page](https://code.claude.com/docs/en/memory.md), 2026-12-22 |
| Cline | `cline` | `/.clinerules/*.md`, `/.cline/rules/*.md`, `/.cursorrules`, `/.windsurfrules`, `/AGENTS.md` | Both rule folders and `AGENTS.md` at the project root. The page calls `.cursorrules` and `.windsurfrules` automatically detected and names no place for them. The key is `paths`. An empty list turns a rule off. | `workflows`, `skills` and `hooks` inside `.clinerules`. A single file named `.clinerules`, which this page does not describe. | [page](https://docs.cline.bot/customization/cline-rules.md), 2026-12-22 |
| OpenAI Codex | `codex` | `AGENTS.override.md`, `AGENTS.md` | From the project root to the working folder, one file per folder. An override replaces `AGENTS.md` in its folder. Closer files come later. No front matter. | Fallback names from the Codex configuration. | [page](https://learn.chatgpt.com/docs/agent-configuration/agents-md), 2026-12-22 |
| Continue | `continue` | `/.continue/rules/*.md` | The folder at the workspace root. Keys are `name`, `globs`, `regex`, `description` and `alwaysApply`. | YAML rule files. The `regex` key does not limit scope here. | [page](https://docs.continue.dev/customize/deep-dives/rules), 2026-12-22 |
| GitHub Copilot | `copilot` | `/.github/copilot-instructions.md`, `/.github/instructions/**/*.instructions.md`, `AGENTS.md`, `/CLAUDE.md`, `/GEMINI.md` | Instruction files use `applyTo`. `AGENTS.md` can be anywhere, and the nearest one takes precedence. The page offers a single `CLAUDE.md` or `GEMINI.md` in the repository root as an alternative to `AGENTS.md`. It does not say what loads if several are there, so the tool compares them as if all load. | `REVIEW.md`, which only code review reads. The key `excludeAgent` does not limit scope here. | [page](https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/add-custom-instructions/add-repository-instructions), 2026-12-22 |
| Cursor | `cursor` | `/.cursor/rules/**/*.mdc`, `AGENTS.md`, `/CLAUDE.md`, `/.cursorrules` | Rule files need the `.mdc` ending and can be in subfolders of the rule folder. Keys are `description`, `globs` and `alwaysApply`. Subfolder `AGENTS.md` files are combined, and the more specific one wins. A [second page](https://docs.grok.com/build/agents-window/help/customization/rules.md) names `CLAUDE.md` in the project root and says that it is always applied. It also names `.cursorrules` in the project root and calls it legacy. | Plain `.md` files in the rule folder, which the page says are ignored. A `.cursor/rules` folder or a `CLAUDE.md` in a subfolder of the project, which the pages do not describe. | [page](https://docs.grok.com/build/agents-window/rules.md), 2026-12-22 |
| Devin | `devin` | `AGENTS.md` | `AGENTS.md` files in the repository. | For Devin CLI see Windsurf. | [page](https://docs.devin.ai/onboard-devin/agents-md.md), 2026-12-22 |
| Factory Droid | `droid` | `AGENTS.md`, `CLAUDE.md`, `.factory/AGENTS.md`, `.factory/CLAUDE.md`, `.agents/AGENTS.md`, `.agents/CLAUDE.md`, `.agent/AGENTS.md`, `.agent/CLAUDE.md` | Each folder from the working folder to the repository root, and subfolders when files there are used. Also the folders `.factory`, `.agents` and `.agent`. | `DESIGN.md`, which the page describes as design guidelines. | [page](https://docs.factory.com/harness/agents-md.md), 2026-12-22 |
| Firebase Studio | `firebase` | `/.idx/airules.md`, `/GEMINI.md`, `/AGENTS.md` | Order on the page is `.idx/airules.md`, `GEMINI.md`, `.gemini/styleguide.md`, `AGENTS.md`, then cursorrules. The page names no subfolders. | `.gemini/styleguide.md`. The last name has no leading dot on the page, so it is not tied to this agent. | [page](https://firebase.google.com/docs/studio/set-up-gemini), 2026-12-22 |
| Gemini CLI | `gemini` | `GEMINI.md` | Workspace folders, their parents, and subfolders when files there are used. No front matter. | Names set by `context.fileName`. `.gemini/GEMINI.md`, which the page names for the home folder only. | [page](https://github.com/google-gemini/gemini-cli/blob/main/docs/cli/gemini-md.md), 2026-12-22 |
| goose | `goose` | `.goosehints`, `AGENTS.md` | At each level `AGENTS.md`, then `.goosehints`. Both load. | Names set by `CONTEXT_FILE_NAMES`. | [page](https://github.com/block/goose/blob/main/documentation/docs/guides/context-engineering/using-goosehints.md), 2026-12-22 |
| Grok Build | `grok` | `AGENTS.md`, `AGENT.md`, `CLAUDE.md`, `.grok/rules/*.md`, `.claude/rules/*.md`, `.cursor/rules/*.mdc` | From the repository root to the working folder. Deeper files win. Only the files directly in a rule folder count. For `.md` rules in `.claude/rules` the front matter is removed and the whole file loads. An `.mdc` rule with `alwaysApply: true` loads in full. One with `globs` or `description` loads as a pointer to the file. A [second page](https://docs.grok.com/build/agents-window/rules.md) says that a manual one does not load. | `CLAUDE.local.md` is personal. Plain `.md` files in `.cursor/rules`. | [page](https://docs.grok.com/build/features/project-rules.md), 2026-12-22 |
| Google Jules | `jules` | `/AGENTS.md` | `AGENTS.md` in the repository root. | Nothing else is named. | [page](https://jules.google/docs/), 2026-12-22 |
| JetBrains Junie | `junie` | `/.junie/AGENTS.md`, `/.junie/playbook.md`, `/.junie/rules/*.md`, `/.junie/guidelines.md`, `/.junie/guidelines/*.md`, `/AGENTS.md` | All in the project root. First `.junie/AGENTS.md`. Else `AGENTS.md` together with the playbook and `.junie/rules`, if they are there. The page does not say what happens if only the playbook or the rules are there. This tool then takes them as this step. Else the older guidelines file or folder. | Subfolders of the rule folders. | [page](https://junie.jetbrains.com/docs/guidelines-and-memory.html), 2026-12-22 |
| Kilo Code | `kilo` | `AGENTS.md`, `/AGENT.md`, `/CLAUDE.md`, `/.kilocode/rules/*.md`, `/.kilocoderules` | `AGENTS.md` in the root and in subfolders. `AGENT.md` is a fallback in the project root. `CLAUDE.md` counts in the project root. `.kilocode/rules` is still included. | `CONTEXT.md`, a common name for other documents. `.kilo/rules`, which needs a line in `kilo.jsonc`. | [page](https://kilo.ai/docs/customize/custom-rules), 2026-12-22 |
| Kiro | `kiro` | `/.kiro/steering/**/*.md`, `AGENTS.md` | Steering files are in `.kiro/steering` in the project root. The page shows the pattern `.kiro/steering/**/*.md` in its example for custom agents, so files in subfolders are read here too. The page does not say whether the default agent loads them. Keys are `inclusion` with `always`, `fileMatch`, `manual` or `auto`, and `fileMatchPattern`. `AGENTS.md` works in the root and in subfolders. | Specs and home folder steering. | [page](https://kiro.dev/docs/steering/), 2026-12-22 |
| OpenCode | `opencode` | `AGENTS.md`, `CLAUDE.md` | One file per folder, `AGENTS.md` before `CLAUDE.md`. | Files named in `opencode.json`. | [page](https://opencode.ai/docs/instructions/), 2026-12-22 |
| OpenHands | `openhands` | `/AGENTS.md`, `/CLAUDE.md`, `/GEMINI.md` | Repository root. The page calls `CLAUDE.md` and `GEMINI.md` model-specific. | Skills in `.agents/skills`. | [page](https://docs.openhands.dev/overview/skills.md), 2026-12-22 |
| Qodo | `qodo` | `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.cursorrules`, `.github/copilot-instructions.md` | Default import list. The files can be in any folder. | `best_practices.md`, `RULE.md` and `pr_compliance_checklist.yaml`. The page lists them too. | [page](https://docs.qodo.ai/governance/rule-enforcement/configure-rule-import-sources-and-instructions.md), 2026-12-22 |
| Qwen Code | `qwen` | `QWEN.md` | Working folder and each folder above it, up to the project root or the home folder. A file can import others with `@path`, which the tool does not follow for this agent. | Other names from the settings. | [page](https://github.com/QwenLM/qwen-code/blob/main/docs/users/configuration/settings.md), 2026-12-22 |
| Replit Agent | `replit` | `/replit.md` | Project root only. | Nothing else is named. | [page](https://docs.replit.com/features/project-setup/replit-dot-md.md), 2026-12-22 |
| Roo Code | `roo` | `/.roo/rules/**/*.md`, `/.roo/rules/**/*.txt`, `/.roo/rules-*/**/*.md`, `/.roo/rules-*/**/*.txt`, `/.roorules`, `/.roorules-*`, `/.clinerules`, `/AGENTS.md`, `/AGENT.md` | All in the workspace root. Rule folders with subfolders, for all modes and per mode. `.roorules` and a single file named `.clinerules` count only if `.roo/rules` is missing or empty. `.roorules-code` counts only if `.roo/rules-code` is missing or empty, and so on for each mode. `AGENTS.md` comes before `AGENT.md`. | File types other than `.md` and `.txt`. | [page](https://roocodeinc.github.io/Roo-Code/features/custom-instructions/), 2026-12-22 |
| Trae | `trae` | `.trae/rules/**/*.md`, `AGENTS.md`, `/CLAUDE.md` | The rule folder can be in any folder. The text names `AGENTS.md` and `CLAUDE.md` in the project root. The example tree also shows an `AGENTS.md` in a module folder. Keys are `alwaysApply`, `description`, `globs` and `scene`. `AGENTS.md` and `CLAUDE.md` need a switch in the settings. | `CLAUDE.local.md` is personal. | [page](https://docs.trae.ai/ide/rules?_lang=en), 2026-12-22 |
| Warp | `warp` | `WARP.md`, `AGENTS.md` | Root and subfolders. `WARP.md` comes first in a folder. | Global rules. | [page](https://docs.warp.dev/agents/capabilities/rules/), 2026-12-22 |
| Windsurf (now Devin Desktop) | `windsurf` | `.devin/rules/*.md`, `.devin/global_rules.md`, `.windsurf/rules/*.md`, `.windsurf/global_rules.md`, `.windsurfrules`, `AGENTS.md`, `AGENT.md`, `CLAUDE.md`, `.cursor/rules/*.mdc` | Guides and rule folders at any level. Only the files directly in a rule folder count. Keys are `trigger`, `globs` and `description`. If both global files exist, only the one in `.devin` loads. | `AGENTS.local.md` is personal. The page says that this agent also reads `.cursor/rules/*.md` and the `.claude` folder. This tool does not read `.cursor/rules/*.md`, and it does not count `.claude` for this agent, because the page names no files in it. | [page](https://docs.devin.ai/cli/extensibility/rules.md), 2026-12-22 |
| Zed | `zed` | `/.rules`, `/.cursorrules`, `/.windsurfrules`, `/.clinerules`, `/.github/copilot-instructions.md`, `/AGENT.md`, `/AGENTS.md`, `/CLAUDE.md`, `/GEMINI.md` | One file only, the first match in the listed order. The page names no subfolders. | Nothing else is named. | [page](https://zed.dev/docs/ai/instructions), 2026-12-22 |

More pages support some rows. Kilo Code also describes its files on the [custom instructions](https://kilo.ai/docs/customize/custom-instructions) and [AGENTS.md](https://kilo.ai/docs/customize/agents-md) pages. Cline names the folders and the files of other tools on its [configuration](https://docs.cline.bot/getting-started/config.md) page. Augment Code also has a [guidelines](https://docs.augmentcode.com/setup-augment/guidelines.md) page. All were read on 2026-12-22.

**Not verified.** Crush has no row. Its file names were found only in source code, not on a documentation page. The tool does nothing for it.

**Changes to know about.** The entry "Jules Turndown" of 2026-10-29 in the [Jules changelog](https://jules.google/docs/changelog/2026-10-29) says that Google Jules is read-only after 2026-11-11 and ends on 2026-12-31. Firebase Studio announces its end on 2027-03-22. The public Roo Code repository is archived. The Windsurf pages now lead to the Devin documentation, and the Cursor rules page leads to the Grok Build documentation.

## Personal files

Some files are personal by the agent's own page, such as `CLAUDE.local.md` and `AGENTS.local.md`. The tool did not read such files before, and it does not read them now. `AGENTS.override.md` is different. The Codex page describes it as a project file, so it is read.

## Scope

For the folders in this table, the tool applies a front matter key only where the page of that agent defines it. A file with the same header in another folder keeps its own scope.

| Folder | Key that limits scope | When |
| --- | --- | --- |
| `.kiro/steering` | `fileMatchPattern` | With `inclusion: fileMatch` |
| `.windsurf/rules`, `.devin/rules` | `globs` | With `trigger: glob` |
| `.agents/rules`, `.agent/rules` | `globs` or `glob` | With `trigger: glob` |
| `.continue/rules` | `globs` | Without `alwaysApply: true`, and not with `alwaysApply: false` plus a `description` |
| `.trae/rules` | `globs` | The same, and without `scene` |
| `.clinerules`, `.cline/rules` | `paths` | Always |

In `.continue/rules` and `.trae/rules`, the rules that the table leaves out can also be used for files that do not match `globs`.

The tool read three rule folders before this table: `.claude/rules`, `.cursor/rules` and `.github/instructions`. Without `--agents`, or with `--agents all`, it keeps its older reading there. Each of the keys `paths`, `globs` and `applyTo` then limits scope in all three. If you name agents, only these keys do.

| Folder | Named agent | Key that limits scope |
| --- | --- | --- |
| `.claude/rules` | `claude`, alone or with others | `paths` |
| `.claude/rules` | `amp`, without `claude` | `paths` or `globs` |
| `.claude/rules` | `grok`, without `claude` and `amp` | None, because Grok Build removes the header and loads the whole file |
| `.cursor/rules` | `cursor`, `windsurf` or `grok` | `globs`, without `alwaysApply: true` |
| `.github/instructions` | `copilot` | `applyTo` |

Only a named agent that reads the file in its place counts for this table. The [Claude Code page](https://code.claude.com/docs/en/memory.md) says that `paths` is the only field that it reads from a rule. So with `--agents claude`, two rules with `globs` for different files are compared. Two rules with `paths` for different files are not compared, also when Grok is one of several named agents.

A `paths`, `globs` or `applyTo` header in a plain guide such as `AGENTS.md`, `CLAUDE.md` or `GEMINI.md` still limits scope here. This also holds where the agent's page says that the file always applies. The pages of Cursor (`CLAUDE.md`), Kiro (`AGENTS.md`) and Windsurf (all its plain guides) say so. The tool had this reading before.

A rule that its page calls always active has no limit, also if its header has globs. It is treated like a guide without front matter, so a direct match can be `strong`. These are the headers.

| Folder | Always active |
| --- | --- |
| `.kiro/steering` | `inclusion: always`, or no `inclusion`, because the page calls this the default |
| `.windsurf/rules`, `.devin/rules`, `.agents/rules`, `.agent/rules` | `trigger: always_on` |
| `.continue/rules` | `alwaysApply: true`, or none of `alwaysApply`, `globs` and `regex` |
| `.trae/rules` | `alwaysApply: true` |
| `.augment/rules` | `type: always_apply`, or no `type`, because the page calls this the default |
| `.clinerules`, `.cline/rules` | No `paths`, because the page says that every rule without conditionals loads for every request |
| `.claude/rules` | No `paths`, only if `--agents` names `claude` |
| `.claude/rules` | Any header, only if `--agents` names `grok` and neither `claude` nor `amp` |
| `.cursor/rules` | `alwaysApply: true`, only if `--agents` names one or more agents |

The last three rows need a named agent. The [Cursor page](https://docs.grok.com/build/agents-window/rules.md) says of `alwaysApply: true`: "Always included. Globs and description are ignored." The pages of Windsurf and Grok Build also say that such a rule always loads. So with `--agents cursor`, `--agents windsurf` or a list, two such rules are compared whatever their `globs` say. Without `--agents`, or with `--agents all`, the tool keeps its older reading. There `globs` still limit such a rule, and two rules for different files are excluded by scope. Name the agent to compare them. The rows for `.claude/rules` work in the same way.

Any other front matter leaves the scope uncertain. The guide is then compared with every guide that could overlap, and a direct match is shown as `review`, not `strong`. This is what the tool already does with a selector it cannot read.

A guide in an agent folder governs the folder that holds the agent folder. `apps/web/.kiro/steering/a.md` is compared with guides for `apps/web`, not with guides for `apps/api`.

Cline turns a rule off with `paths: []`. The tool still compares such a rule and can report it as `review`.

**Limits.** The size and count limits did not change. One scan reads up to 128 guides and 8 MiB. The files of the added agents count toward these limits once they are read. If they pass a limit, the scan is `incomplete` and keeps the guides that the tool read before. With `--agents LIST` it keeps none. Pages such as `docs/agent.md` are not read and do not count. With `--agents LIST` only the guides of those agents count.

**Files, folders and links.** A new name counts only if it is a regular file where the table names a file, or a folder where the table names a folder. A folder named `.rules`, a named pipe named `.goosehints` or a file named `.agents` is no guide. A folder with a new name that cannot be read is passed over without a message, as before. With `--agents`, such a folder of a named agent is a scan limitation.

The scan follows no links. A link with a new name, such as `.agents` or `WARP.md`, does not make the scan `incomplete`. If it leads to guides that were read under their own names, the report does not mention it. Otherwise the note `agent-link-skipped` names it. A link that leads nowhere, or to a folder where the table names a file, is passed over. A link named `.claude`, `.cursor`, `.gemini` or `.github` is a scan limitation, as before. With `--agents` this holds only if a named agent reads that folder.

Inside a new hidden folder the tool enters only the rule folders from the table.

## What the gate stops on

`--fail-on strong` stops on a direct match of two lines, also when no single agent reads both guides. Two cases are handled.

- Rules for two different Roo Code modes, such as `.roo/rules-code` and `.roo/rules-architect`, are never compared. They count as pairs excluded by scope.
- If `--agents` names one agent, and its page says that it leaves one of the two guides out, a direct match is shown as `review`. An example is `AGENTS.override.md` beside `AGENTS.md` with `--agents codex`. Without `--agents`, or with two or more names, such a match stays `strong`, because another agent can read the second guide.

The tool knows this for these agents: Amp (`amp`), Google Antigravity (`antigravity`), Augment Code (`augment`), Claude Code (`claude`), OpenAI Codex (`codex`), Firebase Studio (`firebase`), JetBrains Junie (`junie`), Kilo Code (`kilo`), OpenCode (`opencode`), OpenHands (`openhands`), Roo Code (`roo`), Warp (`warp`), Windsurf (`windsurf`), and Zed (`zed`). For every other agent, two guides of that agent are compared as if both load.

These are the orders that the tool uses. Each is on the page of the agent.

| Agent | What it leaves out |
| --- | --- |
| Amp | `AGENT.md` and `CLAUDE.md` in a folder with `AGENTS.md`, unless a guide includes them with `@` |
| Google Antigravity | A file in `.agents/rules` or `.agent/rules` without front matter or with an unknown `trigger`, unless a guide includes it with `@[label](path)` |
| Augment Code | `CLAUDE.md` in a folder with `AGENTS.md` |
| Claude Code | `AGENTS.md` and `.claude/AGENTS.md`, if `CLAUDE.md` or `.claude/CLAUDE.md` is in the same folder or in the project root and no guide imports them with `@` |
| OpenAI Codex | `AGENTS.md` in a folder with `AGENTS.override.md` |
| Firebase Studio | `GEMINI.md` if `.idx/airules.md` is there. `AGENTS.md` if one of these two is there |
| JetBrains Junie | Every other guide if `.junie/AGENTS.md` is there. `.junie/guidelines.md` and `.junie/guidelines` if `AGENTS.md`, `.junie/playbook.md` or a file in `.junie/rules` is there |
| Kilo Code | `AGENT.md` if `AGENTS.md` is there |
| OpenCode | `CLAUDE.md` in a folder with `AGENTS.md` |
| OpenHands | `CLAUDE.md` beside `GEMINI.md`, and the other way round, because the page calls each of them model-specific. That one session loads only one of them is this tool's reading. Each still loads with `AGENTS.md` |
| Roo Code | `.roorules` and `.clinerules` if `.roo/rules` has a guide. `.roorules-code` if `.roo/rules-code` has a guide, and so on for each mode. `AGENT.md` if `AGENTS.md` is there |
| Warp | `AGENTS.md` in a folder with `WARP.md` |
| Windsurf | `.windsurf/global_rules.md` in a folder with `.devin/global_rules.md` |
| Zed | Everything after the first match in its list |

An empty guide replaces nothing. The Claude Code order is the default of that agent. The setting `claude-md-and-agents-md` makes it load both files, and the tool does not read that setting. It also does not see `CLAUDE.local.md`.

For Claude Code, Amp and Antigravity a guide that is left out can still be loaded because another guide includes it. Claude Code and Amp include a file with `@path`, Antigravity with `@[label](path)`. The tool follows these mentions, also through project files that are no guides. So `See @README.md` in `CLAUDE.md` does not stop the gate, unless `README.md` mentions `AGENTS.md` in the same way. A mention of a folder or of a file that does not exist, such as `@Injectable()`, leads nowhere. The files are read on your computer and nothing from them is shown. The match stays `strong` if a mention leaves the project, if its file cannot be read or is a link, after four steps from file to file or 128 files, for a pattern such as `@docs/*.md` with Amp, and for a missing file whose name contains the name of a guide that is left out. `--root-only` limits the guides that are reviewed, not these mentions. A file that a guide in the root mentions is still followed anywhere in the project.

Guides that load together stay `strong`. Examples are `AGENTS.md` with `.junie/rules` for Junie, `AGENTS.md` with `.claude/rules` for Claude Code, and `AGENTS.md` with `.roo/rules` for Roo Code. A match between guides of two different folders is always `review`, for every agent.

Most rules with other front matter can only be `review`, so `--fail-on strong` does not stop on them. Use `--fail-on any` to include them.

## What the report adds

If a project holds at least one of the new files, or if you use `--agents`, the report names the agents of each guide. With `--agents` it names only the selected ones. The JSON report has the same list under `agents`.

A new guide is a regular file that the tool reads only because of this table. That includes a file with such a name that is not readable text, for example a binary file named `.rules`. The scan is then `incomplete`, as with the old names.

Without `--agents`, or with `--agents all`, a project without a new guide gets the same report and the same exit code as before. These are all the exceptions.

1. A link with a new name leads to a file or a readable folder outside the project, to a file in the project that the scan did not read, or to a folder that can hold a guide that was not read. The report gets one note for each link. The exit code stays the same.
2. A new guide, so a regular file, was deleted since the revision in `--changed-since` or `--review-since`. It is listed as a changed guide, as with the old names. With `--changed-since` the exit code stays the same. With `--review-since` the scan is `incomplete` and the exit code is 2.
3. The new hidden folders hold more than 250,000 entries and no guide. The scan is `incomplete` and the exit code is 2. The old guides are still compared.
4. The Action has the input `agents` and compares two snapshots, and only the base has a new guide. The summary counts it as a changed guide and its pairs as lost. The findings and the exit code stay the same. If that guide cannot be read, the base scan is `incomplete`. The comparison is then unavailable, and with `fail-on` set to `strong` or `any` the exit code is 2. Cases 1 and 3 can also be in the base only. The summary then counts the note as gone, or the comparison is unavailable in the same way.

Four notes can appear. They are not conflicts. With `--agents`, a note about an agent appears only if you named that agent. This also holds for the older notes about Claude Code and Codex, and for the list of imports, which describes Claude Code. Notes about blocks that Next.js writes are about no agent and always appear.

- `agent-first-match` says that one agent prefers one of two guides in a folder. Without `--agents` it appears only when a file that belongs to that agent alone is present.
- `agent-root-only` says that an agent reads this kind of guide from the project root only and that this one is in a subfolder.
- `agent-link-skipped` says that a link can lead to a guide that was not read.
- `agent-rule-discarded` says that Google Antigravity drops a rule file because its front matter has no known trigger.

This is real output from a synthetic project with three guides. The command was `python3 clash_options.py demo --agents kiro,codex`.

```text
Guides and the agents that read them.
  .kiro/steering/typescript.md (Kiro)
  AGENTS.md (OpenAI Codex, Kiro)
Instruction file pairs compared: 1. Instruction files read: 2.
Reader: Context Clash 0.4.1.dev6
Scan: complete
Files with conflict-check signals: 2 of 2
Pairs excluded by scope: 0
  .kiro/steering/typescript.md  <->  AGENTS.md
Review candidates: 1. A scan cannot establish that the files agree.

[review / runtime-version] Different Node.js version requirements (18 and 20).
  .kiro/steering/typescript.md:7  Use Node.js 18.
  AGENTS.md:4  Use Node.js 20.
  Check: Compare the runtime pin with the build configuration and CI matrix.
```

A match between two guides does not mean that one agent reads both. Check the list of agents above the findings.

## Many checkouts in one table

`examples/scan_checkouts.py` scans local folders. It clones nothing and runs nothing.

```sh
python3 examples/scan_checkouts.py checkouts/one checkouts/two --csv table.csv --jsonl guides.jsonl
```

The CSV file has one row for each checkout with the tool version, the date of the agent table, the selected agents, the Python version, status, counts, rule names and two SHA-256 digests. The JSONL file adds each guide path, its digest and its agents, and each `package.json` that the tool looked for with its path and its digest or state. A word after an `@` in a guide can be a file name, a person or a password. So for the mentions that were followed both files hold only the number of files read, the number of targets not found, and their part in one combined digest. They hold no name and no single digest of a mentioned file, unless that file is itself a guide or a `package.json` listed above. Neither file holds a line of a guide or of another file. Both hold the name of the checkout folder, and the JSONL file holds the paths of guides and `package.json` files. Look at them before you share them. The row of a checkout does not depend on the other checkouts in the same run or on their order.

- `guides_sha256` covers the path and the text of each guide that was read.
- `other_files` is the number of `package.json` files that the check of script names looked for. It looks for one only if two guides name different scripts for the same task. One that is missing has the state `absent`, and one that the tool cannot read has `unreadable`. After 128 of them the state is `not-read`.
- `mentions_read` and `mentions_not_found` count the files that `@` mentions led to and the targets that do not exist. The tool follows mentions only if `--agents` names just `claude`, `amp` or `antigravity`, and one guide would be left out. See [what the gate stops on](#what-the-gate-stops-on). Otherwise both are 0. If the tool stopped at its limit of 128 files or 8 MiB, both are empty.
- `other_files_sha256` is one digest for all of these files together. It covers the `package.json` files, and the mentioned files, folders and links that exist. Targets that do not exist are only counted. If there is nothing to cover, the field is empty. Someone who knows the project and can guess a short file could test the guess against this digest.

Both digests cover the text after decoding as UTF-8, without a byte order mark. Two rows with the same tool version, table date, Python version, `agents` and digests had the same input for the findings. The digests do not cover links, files that were skipped, or other files in the checkout.

A table from two synthetic checkouts looks like this.

```text
checkout,tool_version,agent_table,agents,python,status,guides,pairs,candidates,strong,coverage_notes,limitations,rules,guides_sha256,other_files,mentions_read,mentions_not_found,other_files_sha256
one,0.4.1.dev6,2026-12-22,all,3.9.6,complete,3,3,4,1,2,0,command-polarity=1 runtime-version=2 script-name=1,8f81165d299385ca0d9b3abffbe452de5d23623ae2c71d4754d1d192f2726fc0,1,0,0,a4d5dc8da0dbbe12dc35f3ec220b79ca29aa184a25d8fb8cb89e80491fc3bed4
two,0.4.1.dev6,2026-12-22,all,3.9.6,complete,2,1,0,0,2,0,,404f6fb127c40cfcc5c7f546d1b0744246818c27dc283e8302e5b0756dbe29f6,0,0,0,
```
