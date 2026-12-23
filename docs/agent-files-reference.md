# Which agent reads which guide: all details

New here? Start with the [short guide](agent-files.md).

Context Clash reads the project guides of the agents in this table. The table in `clash_agents.py` drives discovery, `--list-agents`, `--agents`, the loading notes and the `agents` input of the Action. The dates say when each page was read. They do not say that the agent itself was run. No agent was run for this table.

First get a Context Clash checkout. These two lines go away when the installed command has the options.

```sh
git clone https://github.com/aditi-p31/context-clash.git
cd context-clash
```

Run the commands on this page from there. `clash_options.py` accepts every option of `context_clash_review.py` as well.

```sh
python3 clash_options.py --list-agents
python3 clash_options.py /path/to/project
python3 clash_options.py /path/to/project --agents cline,codex
```

The installed `context-clash` command, `context_clash_review.py` and the commit hook do not use this table yet. They read the files that they read before. The Action uses it only if the workflow sets the input `agents`. See [the Action guide](action-details.md#read-more-agents-and-write-a-sarif-file).

`--list-agents` prints the table. Add `--format json` for a program. There the key `pages_read` holds the date. `--agents` limits a review to the guides that the named agents read. It also takes common long names, such as `openai-codex`, `augment-code` and `github-copilot`. A word that it does not know is refused and named in the message. If the named agents read no guide, the report says so. `--agents all` names every agent. It reads the same guides as a scan without `--agents`, and it judges each pair by the pages of the agents, as [Scope](#scope) says. `--root-only` still reviews only the original root files. It can be combined with `--agents`. It then does not see that an agent leaves a guide out because of a file that is not among them, such as `AGENTS.override.md`.

## The table

An entry counts in any folder of the project. An entry that starts with `/` counts in the project root only, for a file and for a rule folder. `*` stands for file names, and `**` stands for subfolders. An entry without `**` covers only the files directly in the folder.

An agent is named for a guide only where its page says that it reads that file in that place. If a page names no place, only the project root counts here. A guide that no page covers in its place is listed without an agent. One example is `.gemini/GEMINI.md`, which the Gemini CLI page names for the home folder only. The tool read this file before, and it still reads it without `--agents` and with `--agents all`.

If an agent's own rule folder or dot file is in a subfolder and its page names the root only, the tool still reads it without `--agents` and with `--agents all`. An example is `apps/web/.clinerules/a.md`. The report names no agent for it and adds the note `agent-root-only`, because the subfolder may be opened as a project of its own. With `--agents cline` such a file is not read, and the same note names it. Scan the subfolder on its own to review it. This does not hold for plain names such as `apps/web/replit.md`, or for a single file named `.clinerules` in a subfolder. These are never read there.

Case is ignored, except for `AGENT.md`, `AGENTS.override.md`, `QWEN.md`, `WARP.md` and `replit.md`. These need the spelling in the table, because `docs/agent.md` or `docs/qwen.md` is usually an ordinary page. The Warp page allows any case. A lower-case `warp.md` is read in the project root and nowhere else.

| Agent | Name for `--agents` | Files read by this tool | What the page says about scope and order | Not read here | Page and date read |
| --- | --- | --- | --- | --- | --- |
| Aider | `aider` | None | The page describes a conventions file that the user loads. | No file is automatic, so nothing is read. Compare a named file with `--pair`. | [page](https://aider.chat/docs/usage/conventions.html), 2026-12-22 |
| Amazon Q Developer | `amazonq` | `/.amazonq/rules/*.md` | Markdown files in the project root folder `.amazonq/rules`. The page names no front matter. | Other file types. | [page](https://docs.aws.amazon.com/amazonq/latest/qdeveloper-ug/context-project-rules.html), 2026-12-22 |
| Amp | `amp` | `AGENTS.md`, `AGENT.md`, `CLAUDE.md`, `/.claude/rules/*.md` | Working folder, parent folders and subfolders. `AGENT.md` or `CLAUDE.md` is a fallback in a folder without `AGENTS.md`. `.claude/rules` counts in the workspace root and uses `paths` or `globs`. Patterns get `**/` in front, unless they start with `./` or `../`. A guide can include other files with `@`. | Subfolders of `.claude/rules`, which the page does not describe. Files outside the project. | [page](https://ampcode.com/docs/markdown/customize/agents-md), 2026-12-22 |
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

**No page found.** Crush has no row. Its file names were found only in source code, not on a documentation page. The tool does nothing for it.

**Changes to know about.** The entry "Jules Turndown" of 2026-10-29 in the [Jules changelog](https://jules.google/docs/changelog/2026-10-29) says that Google Jules is read-only after 2026-11-11 and ends on 2026-12-31. Firebase Studio announces its end on 2027-03-22. The public Roo Code repository is archived. The Windsurf pages now lead to the Devin documentation, and the Cursor rules page leads to the Grok Build documentation.

## Personal files

Some files are personal by the agent's own page, such as `CLAUDE.local.md` and `AGENTS.local.md`. The tool did not read such files before, and it does not read them now. `AGENTS.override.md` is different. The Codex page describes it as a project file, so it is read.

## Scope

If you name agents with `--agents`, also with `all`, two guides are left out by their headers only if the header keys, valid YAML and separate patterns make it certain that no named agent loads both for one file. Every other pair is compared, as `strong` if the page of a named agent says that both load in every session, and else as `review`. A doubtful case is shown, never hidden.

Certain means that all of this holds for each named agent that reads both files.

1. Both files have a header key that the page of that agent names as a limit.
2. Both headers are certainly valid YAML. See [headers that may not be valid YAML](#headers-that-may-not-be-valid-yaml).
3. The patterns of the two files cannot match a common file by the matching rule of that agent. See [how patterns match](#how-patterns-match).

If you name several agents, each of them decides on its own and the highest answer counts. So a list is never quieter than one of its agents, and `all` shows every finding that one of the agents shows alone, at least as strong. With `--agents claude,grok`, two rules in `.claude/rules` with separate `paths` are compared, because the [Grok Build page](https://docs.grok.com/build/features/project-rules.md) says that Grok Build removes the header and loads both files. With `--agents claude` they are not compared. A named agent that reads only one of the two files is held against each named agent that reads only the other, by the same three points. So one more name in the list never lowers a match from `strong` to `review`, and an agent that reads neither file changes nothing. `all` also shows, as `review`, a pair that a scan without `--agents` compares and that no agent loads together. A list reads more files than one agent, so it can reach the size limits below sooner.

A scan without `--agents` is outside this rule. The reading of headers in the files of the original five families does not change. More guides are read, so a project with new guides can get new findings.

Two more cases are left out by the place of the files and not by a header: guides in two folders of which neither holds the other, such as `apps/web` and `apps/api`, and rules for two different Roo Code modes.

### Keys that limit scope

This table is for named agents. The key must be spelled as in the table. All pages were read on 2026-12-22.

| Folder | Named agent | Key that limits scope | Always active |
| --- | --- | --- | --- |
| `.claude/rules` | `claude` | `paths` | No `paths` |
| `.claude/rules` | `amp` | `paths` or `globs` | No header |
| `.claude/rules`, `.grok/rules` | `grok` | None | Any header |
| `.cursor/rules` | `cursor`, `windsurf`, `grok` | `globs`, without `alwaysApply: true` | `alwaysApply: true` |
| `.github/instructions` | `copilot` | `applyTo` | No header |
| `.clinerules`, `.cline/rules` | `cline` | `paths` | No `paths` |
| `.kiro/steering` | `kiro` | `fileMatchPattern`, with `inclusion: fileMatch` | `inclusion: always`, or no `inclusion` |
| `.windsurf/rules`, `.devin/rules` | `windsurf` | `globs`, with `trigger: glob` | `trigger: always_on` |
| `.agents/rules`, `.agent/rules` | `antigravity` | `globs` or `glob`, with `trigger: glob` | `trigger: always_on` |
| `.continue/rules` | `continue` | `globs`, without `alwaysApply: true`, without `regex`, and not with `alwaysApply: false` plus a `description` | `alwaysApply: true`, or none of `alwaysApply`, `globs` and `regex` |
| `.trae/rules` | `trae` | `globs`, without `alwaysApply: true`, without `scene`, and not with `alwaysApply: false` plus a `description` | `alwaysApply: true` |
| `.augment/rules` | `augment` | None | `type: always_apply`, or no `type` |

A guide without a header counts as always active in every folder. Any other header leaves the scope uncertain, so the pair is compared and a match is `review`. That includes each header in a rule folder that is not in the table, such as `.roo/rules`.

These are sentences from the pages behind the table.

- The [Claude Code page](https://code.claude.com/docs/en/memory.md) says that `paths` is the only field that it reads from a rule. So with `--agents claude`, two rules with `globs` for different files are compared.
- The [Cursor page](https://docs.grok.com/build/agents-window/rules.md) says of `alwaysApply: true`: "Always included. Globs and description are ignored." The [Devin CLI page](https://docs.devin.ai/cli/extensibility/rules.md) (for `windsurf`) and the [Grok Build page](https://docs.grok.com/build/features/project-rules.md) also say that such a rule always loads.
- The Grok Build page says that an `.mdc` rule with `globs` loads as a pointer to the file. This tool takes that as a limit, because the text of the rule does not load.
- The [Cline page](https://docs.cline.bot/customization/cline-rules.md) names `paths` as the supported conditional and says that rules without front matter are always active. It also says that `paths: []` turns a rule off. The tool still compares such a rule and can report it as `review`.
- The pages of [Kiro](https://kiro.dev/docs/steering/), [Augment Code](https://docs.augmentcode.com/cli/rules.md) and [Continue](https://docs.continue.dev/customize/deep-dives/rules) name the default for a header without the key.

**Plain guides.** No page names a header key that limits a plain guide such as `AGENTS.md`, `CLAUDE.md` or `GEMINI.md`. So with named agents, a `paths`, `globs` or `applyTo` header there never leaves a pair out. A match can be `strong` where the page of the agent says that the file always applies. These are the pages of Cursor (`CLAUDE.md`, on its [second page](https://docs.grok.com/build/agents-window/help/customization/rules.md)), Kiro (`AGENTS.md`), Google Antigravity (`AGENTS.md` and `GEMINI.md`), Windsurf (all its plain guides) and Grok Build (all its plain guides, which load in full). The [Antigravity page](https://antigravity.google/docs/rules/) says: "Antigravity keeps standalone AGENTS.md and GEMINI.md files continuously active (always_on)." For every other agent such a match is `review`. Without `--agents` such a header still limits scope, as before.

### Headers that may not be valid YAML

A YAML value that starts with `*` needs quotes. So `paths: **/*.ts` is not valid YAML, and `paths: "**/*.ts"` is. A plain `paths: src/**/*.ts` is valid too.

The tool has no YAML reader. It is certain only about simple headers: lines of the form `key: value` or `- value`, and a list such as `["a", "b"]` on one line. A value is empty, in quotes without a backslash, or plain text without a character that means something else in YAML. Blank lines, Windows line ends, a byte order mark, and a comment on its own line or after a value in quotes are fine. Everything else makes a header uncertain here, even where it is valid YAML. Examples are a comment after a plain value or a list, a tab, a value over several lines such as `description: >`, a key with keys of its own, and a key that occurs twice. This check never leaves a pair out. It only makes the tool compare more.

The tool separates two cases.

- **The header certainly does not parse.** The end marker is missing, a quote is never closed, text follows a closed quote (as in `"a", "b"` without brackets), a plain value holds a second `: `, or a value or list item without quotes starts with `*`, `@`, `%` or a backtick. The tool then does what the page of each named agent says in the table below.
- **The tool cannot tell.** This is every other uncertain header. The pair is compared, and a match is `review`. Only Grok Build in `.claude/rules` can still make it `strong`, because the header does not count there.

This is what the pages say about a header that does not parse. All were read on 2026-12-22.

| Agent | What the page says | What the tool does if the header certainly does not parse |
| --- | --- | --- |
| Claude Code | "Claude Code ignores the frontmatter and loads the rule as if it had no `paths`." | Always active |
| Cline | It "fails open", and the rule activates. | Always active |
| Grok Build, for `.claude/rules` | The header is removed in any case. | Always active |
| Amp, Google Antigravity, Augment Code, Continue, GitHub Copilot, Cursor, Kiro, Trae, Windsurf, and Grok Build for `.cursor/rules` | Nothing about rule files. | Uncertain, so `review` |

The [Antigravity page](https://antigravity.google/docs/rules/), read on 2026-12-22, says that missing or malformed front matter fails open, but only about `AGENTS.md` and `GEMINI.md`. For a rule file it says only that a missing header or an unknown trigger discards the file.

The report has one note for each such file, `agent-header-loads` or `agent-header-unclear`. It names the file and what the page says, and it quotes nothing from the header. The fix is to put the pattern in quotes and to use simple lines. The notes need `--agents`.

### How patterns match

| Agent | What the page says | What the tool does with named agents |
| --- | --- | --- |
| Claude Code | Patterns start at the folder that holds `.claude`. `*.md` matches in any folder below it, and `/*.md` only directly in it. | The same |
| Amp | A pattern gets `**/` in front, unless it starts with `./` or `../`. | The same. With `./` or `../` the scope is uncertain |
| Cline | `*.md` matches in the root only. A pattern that ends with `/` stands for a folder. | The same |
| Cursor | `*.ts` matches in the root only. Commas separate patterns. | The same |
| GitHub Copilot | `*.py` matches in the current folder only. Commas separate patterns. | The same, from the project root |
| Kiro | `*.tsx` is its example for all React components, so a pattern without a slash matches in any folder. | The same |
| Google Antigravity | `*.py, *_test.py` and `*.proto, **/*.pb.go` are its examples. No base folder is named. | A pattern without a slash matches in any folder, as for Kiro. Other patterns start at the folder that holds the rule folder |
| Continue, Trae, Windsurf, Grok Build | No base folder is named. | Patterns start at the folder that holds the rule folder |

No page says whether case counts. The tool ignores case, so it compares more. A pattern with `!`, `?`, `[`, `{` or any other special character than `*` leaves the scope uncertain. A list and a comma-separated text are read in the same way for every agent, also where the page shows only one of them. The tool compares the fixed folders at the start of two patterns and their file endings. If these do not differ, the two can meet. The Claude Code page does not say whether the bare name of a folder covers the files in it. A last part without `*` whose ending is not letters only, such as `v1.2`, counts as a possible folder. A name such as `conf.d` counts as a file. Write `conf.d/` for a folder.

### Without named agents

A scan without `--agents` reads headers as follows.

- In `.claude/rules`, `.cursor/rules`, `.github/instructions` and in plain guides, each of the keys `paths`, `globs` and `applyTo` limits scope. The tool read these before this table, and nothing changed. So two rules with `alwaysApply: true` and `globs` for different files are left out by scope. Name the agent, or use `--agents all`, to compare them.
- In the other rule folders, the keys in the table above limit scope, and the same headers are always active. The check for valid YAML, the exact spelling of keys and the matching rule of the agent do not apply, and a `regex` beside `globs` changes nothing.

### Folders, limits and links

A guide in an agent folder governs the folder that holds the agent folder. `apps/web/.kiro/steering/a.md` is compared with guides for `apps/web`, not with guides for `apps/api`. With named agents, a guide without a header in `apps/web` is still compared with a rule in the project root whose pattern names only `apps/api`. Only one of the two has a header that limits it, so a match is `review`.

**Limits.** The size and count limits did not change. One scan reads up to 128 guides and 8 MiB. The files of the added agents count toward these limits once they are read. If they pass a limit, the scan is `incomplete` and keeps the guides that the tool read before. With `--agents LIST` it keeps none, and with `--agents all` it keeps them. Pages such as `docs/agent.md` are not read and do not count. With `--agents LIST` only the guides of those agents count.

**Files, folders and links.** A new name counts only if it is a regular file where the table names a file, or a folder where the table names a folder. A folder named `.rules`, a named pipe named `.goosehints` or a file named `.agents` is no guide. A folder with a new name that cannot be read is passed over without a message, as before. With `--agents`, such a folder of a named agent is a scan limitation.

The scan follows no links. A link that leads nowhere, or to a folder where the table names a file, is passed over. A link named `.claude`, `.cursor`, `.gemini` or `.github` is a scan limitation, as before. With `--agents` this holds only if a named agent reads that folder. A limitation makes the scan `incomplete`, and the exit code is 2. A link with a name that the tool read before this table, such as `CLAUDE.md` or `GEMINI.md`, is always a limitation, also if it leads to `AGENTS.md` or nowhere.

- Without `--agents`, another link with a new name, such as `.agents` or `WARP.md`, does not make the scan `incomplete`. If it leads to guides that were read under their own names, the report does not mention it. Otherwise the note `agent-link-skipped` names it.
- With `--agents`, such a link is a scan limitation and gets the note if a named agent reads a guide of this name. This also holds for a linked subfolder of a rule folder, such as `.kiro/steering/web`, if the page of the agent names subfolders.
- With `--agents`, a link with a new name is no limitation if it leads to a guide that was read and that stands in for it. An example is a `WARP.md` that leads to the `AGENTS.md` beside it. All of this must hold. Both names govern the same folder. Each named agent that reads the link also reads the target and leaves out the same other guides. No named agent gives the header of the target a narrower scope. So a `QWEN.md` that leads to `AGENTS.md` is a limitation, and so is a link from `.kiro/steering` to `.clinerules`. Qwen Code and Kiro do not read these targets under their own names.

**Names that are passed over in a rule folder.** The scan does not read a file or a subfolder whose name starts with a dot. It also does not read a subfolder named `bin`, `bower_components`, `build`, `coverage`, `dist`, `node_modules`, `obj`, `out`, `site-packages`, `target`, `vendor`, `venv` or `__pycache__`. With `--agents` this is a scan limitation if a named agent would read a guide there, and the report names the place. Rename it to have it read. A folder named `.git` never counts. Outside rule folders the same folders, other hidden folders and links to ordinary folders are passed over without a message, also with `--agents`.

Inside a new hidden folder the tool enters only the rule folders from the table.

## What the gate stops on

`--fail-on strong` stops on a direct match of two lines, also when no single agent reads both guides. Two cases are handled.

- Rules for two different Roo Code modes, such as `.roo/rules-code` and `.roo/rules-architect`, are never compared. They count as pairs excluded by scope.
- If a named agent reads both guides, and its page says that it leaves one of them out, a direct match is `review` for this agent. An example is `AGENTS.override.md` beside `AGENTS.md` with `--agents codex`. Each named agent decides this for itself, so `--agents codex,continue` gives `review` too. Continue reads neither of the two files.

The match is `strong` if one named agent loads both guides, or if one named agent loads the first guide and another one loads the second. With `--agents codex,cursor` the same two files are `strong`, because Codex loads the override and Cursor loads `AGENTS.md`. The two agents then get different orders. Name only one agent to leave such matches out of the gate. Without `--agents` such a match stays `strong`, as before.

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

With `--agents` each finding also says for which agents it holds with its strength. The text, the HTML report, the job summary of the Action and the two shared files say it in one sentence after the check, with a number if there are more than three agents. The JSON report has the full lists under `agents` in each finding. `both` lists the agents that give this finding alone. `first` and `second` list the agents for which only one of the two guides counts, the first or the second.

A new guide is a regular file that the tool reads only because of this table. That includes a file with such a name that is not readable text, for example a binary file named `.rules`. The scan is then `incomplete`, as with the old names.

Without `--agents` a project without a new guide gets the same report and the same exit code as before. These are all the exceptions.

1. A link with a new name leads to a file or a readable folder outside the project, to a file in the project that the scan did not read, or to a folder that can hold a guide that was not read. The report gets one note for each link. The exit code stays the same.
2. A new guide, so a regular file, was deleted since the revision in `--changed-since` or `--review-since`. It is listed as a changed guide, as with the old names. With `--changed-since` the exit code stays the same. With `--review-since` the scan is `incomplete` and the exit code is 2.
3. The new hidden folders hold more than 250,000 entries and no guide. The scan is `incomplete` and the exit code is 2. The old guides are still compared.
4. The Action has the input `agents` and compares two snapshots, and only the base has a new guide. The summary counts it as a changed guide and its pairs as lost. The findings and the exit code stay the same. If that guide cannot be read, the base scan is `incomplete`. The comparison is then unavailable, and with `fail-on` set to `strong` or `any` the exit code is 2. Cases 1 and 3 can also be in the base only. The summary then counts the note as gone, or the comparison is unavailable in the same way. A link as in case 1 also makes it unavailable, because `agents` is set.

**An `AGENTS.md` that Claude Code may not load.** If you name `claude` in a list, the note `claude-no-import` can name an `AGENTS.md` in a subfolder. It appears if a `CLAUDE.md` in the project root makes Claude Code leave that file out by default and no `@` mention leads to it. This follows the [Claude Code page](https://code.claude.com/docs/en/memory.md), read on 2026-12-22. The pair is still compared and shown. For two guides in one folder the tool had this note before.

These six notes are new. They are not conflicts. With `--agents`, a note about an agent appears only if you named that agent. This also holds for the older notes about Claude Code and Codex, and for the list of imports, which describes Claude Code. Notes about blocks that Next.js writes are about no agent and always appear.

- `agent-first-match` says that one agent prefers one of two guides in a folder. Without `--agents`, and with `--agents all`, it appears only when a file that belongs to that agent alone is present.
- `agent-root-only` names an agent that reads this kind of guide from the project root only. This one is in a subfolder.
- `agent-link-skipped` says that a link can lead to a guide that was not read.
- `agent-rule-discarded` says that Google Antigravity drops a rule file because its front matter has no known trigger.
- `agent-header-loads` says that the header of a rule file does not look like valid YAML, and that the page of a named agent says that the rule then loads without a limit.
- `agent-header-unclear` says that the header may not be valid YAML and that its scope stays unclear, because the page is silent or because the tool cannot tell whether the header parses. Both need `--agents`.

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
  Check: Compare the runtime pin with the build configuration and CI matrix. May load both guides: Kiro.
```

Without `--agents`, a match between two guides does not mean that one agent reads both. Check the list of agents above the findings.

## Many checkouts in one table

`examples/scan_checkouts.py` scans local folders. It clones nothing and runs nothing.

```sh
python3 examples/scan_checkouts.py checkouts/one checkouts/two --csv table.csv --jsonl guides.jsonl
```

The CSV file has one row for each checkout with its commit, the tool version, the date of the agent table, the selected agents, the Python version, status, counts, rule names and two SHA-256 digests. The JSONL file adds each guide path, its digest and its agents, and each `package.json` that the tool looked for with its path and its digest or state. A word after an `@` in a guide can be a file name, a person or a password. So for the mentions that were followed both files hold only the number of files read, the number of targets not found, and their part in one combined digest. They hold no name and no single digest of a mentioned file, unless that file is itself a guide or a `package.json` listed above. Neither file holds a line of a guide or of another file. Both hold the name of the checkout folder, for a repeated name also folders above it, and the JSONL file holds the paths of guides and `package.json` files. Look at them before you share them. Apart from the label of a repeated name, the row of a checkout does not depend on the other checkouts in the same run or on their order.

The folders of both output files must exist, and the files must be new. The first name must end with `.csv` and the second with `.jsonl`, so that no table gets the name of a guide. This is checked before the first scan. The last line of the output counts each status that occurs.

- `checkout` is the name of the folder. If two checkouts have the same name, both get the folder above in front, such as `owner/name`, and more folders if that repeats too.
- `commit` is the commit that is checked out, if the folder is the top folder of a Git checkout and Git can read it. Otherwise it is empty. Changes that are not committed do not show here, only in the digests.
- `tool_version` is the version of Context Clash. Also note the commit of the Context Clash checkout beside the table, because preview code can change under one version number.
- `agent_table` is the date when the pages of the agent table were read. `agents` holds the selected agents, or `all`, or `none named` without `--agents`. `python` is the Python version.
- `status` has four values. `complete` means that all guides that were found were read and at least one pair was compared. `incomplete` means that a file was skipped or a limit was reached, so findings can be missing. `no-comparable-pairs` means that nothing was skipped but there was no pair, for example with one guide. `unreadable` means that the folder is missing or could not be scanned, and the counts are empty.
- `guides` is the number of guides that were read. `pairs` is the number of pairs of guides that were compared.
- `candidates` counts findings for each pair of guides, so one line of a guide can be in many of them. A candidate is not a conflict yet. A person has to read both lines first.
- `strong` is the part of `candidates` that are a direct match of two lines.
- `coverage_notes` counts advisory notes, for example about a guide that an agent may not load. `limitations` counts files, folders or limits that made the scan `incomplete`.
- `rules` gives the number of candidates for each rule name. The numbers add up to `candidates`.
- `guides_sha256` covers the path and the text of each guide that was read.
- `other_files` is the number of `package.json` files that the check of script names looked for. It looks for one only if two guides name different scripts for the same task. One that is missing has the state `absent`, and one that the tool cannot read has `unreadable`. After 128 of them the state is `not-read`.
- `mentions_read` and `mentions_not_found` count the files that `@` mentions led to and the targets that do not exist. The tool follows mentions only if `--agents` names `claude`, `amp` or `antigravity`, also with others or as part of `all`, and one guide would be left out. See [what the gate stops on](#what-the-gate-stops-on). Otherwise both are 0. If the tool stopped at its limit of 128 files or 8 MiB, both are empty.
- `other_files_sha256` is one digest for all of these files together. It covers the `package.json` files, and the mentioned files, folders and links that exist. Targets that do not exist are only counted. If there is nothing to cover, the field is empty. Someone who knows the project and can guess a short file could test the guess against this digest.

Both digests cover the text after decoding as UTF-8, without a byte order mark. Two rows with the same tool version, table date, Python version, `agents` and digests had the same input for the findings. The digests do not cover links, files that were skipped, or other files in the checkout.

A table from two synthetic checkouts looks like this. Only the first one is a Git checkout.

```text
checkout,commit,tool_version,agent_table,agents,python,status,guides,pairs,candidates,strong,coverage_notes,limitations,rules,guides_sha256,other_files,mentions_read,mentions_not_found,other_files_sha256
one,8d6c49fd75f3cd589e69cb83a893d914aa9ecc6d,0.4.1.dev6,2026-12-22,none named,3.9.6,complete,3,3,3,1,2,0,command-polarity=1 runtime-version=1 script-name=1,0194e9b633af386af5ea2cd21dfe7ad105908f503c19f22d6e115b522d80d0d9,1,0,0,f0ce13bab9bdcd466aa9ef579f9346741fbd67283f63593186f2efabf8a32bdb
two,,0.4.1.dev6,2026-12-22,none named,3.9.6,complete,2,1,0,0,2,0,,3f3f18b10ebce781ec4f7019e8b9c24952d952657b0a481bd5ba1041140f362e,0,0,0,
```
