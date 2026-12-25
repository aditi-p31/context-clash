# Context Clash reference

Every option, rule and limit. New here? Start with the [front page](../README.md).

**[Try Context Clash in your browser](https://huggingface.co/spaces/aditiPatodiya/context-clash)** · [Walkthrough](https://huggingface.co/spaces/aditiPatodiya/context-clash/blob/main/GUIDE.md) · **[Install](install.md)** · [What changed](../CHANGELOG.md) · [Conflict evaluation](../benchmarks/evaluation-v0.3.0.md) · [LLM evaluation toolkit](https://aditi-p31.github.io/llm-evaluation-toolkit/)

`AGENTS.md` says to run `npm run test:ui`. `CLAUDE.md` says `npm run ui-test`. Did a guide go stale, or do both commands work? Context Clash compares coding-agent instructions offline, links to the source lines and checks local package scripts for aliases.

- **Check a package change.** Switch between **Missing**, **Alias** and **Hook** in the browser. Then [replay the three cases offline](action-details.md#replay-a-package-change-offline) to see which checks would block a pull request. The [original interactive example](https://aditi-p31.github.io/context-clash/demo.html) shows the two guides together.
- **Review a project** with [`context-clash .`](install.md) or [download an example report](../downloads/v0.6.0/context-clash-demo.html).
- **Check which guides load.** [See a Next.js example](https://aditi-p31.github.io/context-clash/guide-coverage.html) with zero conflict candidates and three useful notes.
- **Review an edit** with [`--review-since HEAD`](#review-your-changes). Check possible conflicts first, then see which other instructions might need updating.
- **Add it to a team workflow** with the [GitHub Action](action.md) or [pre-commit hook](install.md#optional-pre-commit-hook). Both are advisory by default. The hook reports counts and status. Action summaries can reveal relative paths. Run the full CLI privately because it can print guide text.
- **It finds everyday sentences** such as “Use pnpm.”, test settings and exclusive file destinations. It can catch instructions that send the same named report to two different files. Inspect the scope and intent manually. A clean result can miss other conflicts.
- **Focus on a pull request** with [two snapshots](compare-snapshots.md). The Action checks each disagreement within a rule, hides unchanged evidence and flags lost guide coverage. Try `python3 examples/compare_snapshots.py --grouped` locally.
- **Evaluate a detector** with the [interactive scorecard](https://aditi-p31.github.io/context-clash/). Compare your predictions against three published baselines on 149 held-out file pairs. The CSV stays in your browser.

In the [SAC 2027 study](https://arxiv.org/abs/2612.00485), two people independently reviewed 241 pairs of coding-agent instructions across 128 repositories. The study estimates that roughly one in five eligible repositories has a cross-tool conflict. These new rules were developed after the study.

[Browse the benchmark](https://huggingface.co/datasets/aditiPatodiya/context-clash-instruction-conflicts) · [Download the replication package](https://doi.org/10.5281/zenodo.24599998) · [Cite the paper or software](#citation)

## Review a repository

Download [context-clash-review.pyz](https://github.com/aditi-p31/context-clash/raw/refs/tags/v0.6.0/downloads/v0.6.0/context-clash-review.pyz) and run it with Python 3.8 or later. The default checker uses the standard library and works offline. It never runs commands from the guides or package scripts.

**Use a private terminal.** Even with `--html`, the CLI prints evidence lines to standard output. Skipped paths can appear on standard error.

```sh
python3 context-clash-review.pyz /path/to/project --html review.html
```

Open `review.html`. Select a finding, read both source lines, then check whether the same person or tool must follow both instructions under the same conditions. A repository may require separate test commands for mobile and server code. If both commands apply to the same task, check whether they are aliases or whether one guide is stale.

### Pre-commit hook details

The [hook](install.md#optional-pre-commit-hook) checks the original five guide families in its own environment. Run `context-clash .` separately to check all supported agents. A matching guide or `package.json` triggers one project scan. This lets the hook compare an edit with unchanged guides and notice when a package script changes. It reads the working tree visible to the hook, including recognized untracked and ignored guides. If no path matches, pre-commit skips the hook.

The hook shows only status and counts. Anyone with access to the logs can see those counts. Coverage notes count generated sections and possible guide-loading issues separately from conflict candidates and scan limitations. All three are advisory, as is a lack of comparable pairs. An installation or execution error can stop the commit. A quiet review can still miss conflicts.

### Save a private review

HTML can include complete compared guides and files linked from coverage notes. JSON can contain paths, headings and source lines including inline comments. Discovery can include Git-ignored guides. On POSIX, the checker creates HTML with owner-only permissions. The shell controls permissions for redirected JSON and diagnostic files.

For a single checkout on macOS or Linux, run this privately next to the downloaded checker. Replace `../proposed` with your checkout path. Use trusted temporary storage outside the project. The command prints the new folder path and keeps both output streams there.

~~~sh
(
  umask 077
  review=$(mktemp -d "${TMPDIR:-/tmp}/context-clash.XXXXXXXX") || exit 2
  printf 'Private review folder %s\n' "$review"
  python3 -IB context-clash-review.pyz "../proposed" --format json \
    --html "$review/review.html" >"$review/review.json" 2>"$review/diagnostics.txt"
)
~~~

Check the command's exit status and the JSON `status`. A failed or incomplete run can leave reports behind. Keep the entire folder out of shared logs and uploads. This scan describes one checkout. A complete report cannot resolve an unavailable two-checkout comparison. Review the original job separately.

### Check which guides load

Your project gains a new `AGENTS.md`. Will Claude Code read it alongside `CLAUDE.md`? Where can you put a shared rule so the next framework update leaves it alone?

Try the [two-file example](../examples/guide-coverage) from a checkout. The regular offline scan includes these checks.

```sh
python3 context_clash_review.py examples/guide-coverage --html guides.html
```

The [example report](https://aditi-p31.github.io/context-clash/guide-coverage.html) flags a Next.js block on lines 1–5 and two possible gaps in guide loading. To share a rule, put it outside the managed block in `AGENTS.md`. If Claude Code should see that guide too, add `@AGENTS.md` on its own line in the adjacent `CLAUDE.md` and verify with `/memory`. A Markdown link alone does not import the guide. Tool-specific rules can stay where they are.

**How to read the notes**

- For `AGENTS.md` alongside `CLAUDE.md` or `.claude/CLAUDE.md`, the checker looks for [Claude Code imports](https://code.claude.com/docs/en/memory) through up to four hops in scanned guides. An unresolved import leaves coverage uncertain. [Codex](https://developers.openai.com/codex/guides/agents-md) uses its own discovery rules. Overrides, settings and other sources can change what either tool sees.
- The checker identifies [Next.js markers](https://nextjs.org/docs/app/guides/ai-agents) for agent rules, feedback, upgrade reminders and the legacy docs index in `AGENTS.md`. It reports ranges and incomplete markers. Check the project configuration before assuming that a particular section will be refreshed.
- The scan reads files on disk. It never starts a client or follows an import outside the scanned guides. `--changed-since` and `--review-since` include relevant coverage notes. `--pair` checks markers but makes no assumptions about the files' original locations. Standalone line lookups focus on related text.

When a Claude guide imports the local `AGENTS.md`, a `claude-repeated-block` note points to the first
identical section between matching `<!-- name:start -->` and `<!-- name:end -->` lines in both guides.
This can catch a generator writing to both files after you add an import. Compare the guides again
after regeneration. Marker names can have up to 64 characters in total. Use ASCII letters,
digits, dots, underscores or hyphens. A colon can separate nonempty parts, as in `team:guide`.
Names with a colon also support `<!-- team:guide start -->` and `<!-- team:guide end -->`.
Use the same form at both ends. Plain comments such as `<!-- example start -->` are ignored.
The check ignores differences in line endings and skips sections with only blank lines or HTML comments.
Nested markers, incomplete pairs or a reused marker name disable this check for that whole file.
It cannot tell which text a running client received.

In JSON, `coverage_notes` contains the advice and `guide_imports` lists imports the checker could trace. An import-only wrapper can be useful even when it has no instructions of its own. These notes stay separate from `candidates` and never fail a conflict check.

### Find files that are gone

**New in 0.6.0.** Guides go stale when a file moves or gets a new name. This check needs only one guide:

```sh
context-clash . --missing-files
```

```
AGENTS.md:12  scripts/builds.sh  (also line 40)
  Did you mean scripts/build.sh?
```

It reads the guides of all supported agents and the Markdown files in the `skills`, `agents`, `commands` and `prompts` folders of `.claude`, `.github`, `.agents`, `.cursor`, `.codex` and `.gemini`. Add `--fail-on any` to end with exit code 1 if it finds something ([ready CI file](action.md#fail-the-build-when-a-guide-names-a-file-that-is-gone)), `--format json` to read the list as data, or `--agents claude` to check only the guides of one agent. A normal scan shows the list for the guides it compares. That never changes its exit code. The hook, the Action and the SARIF and GitLab files leave the list out.

A path is reported only if the project has the folder it points into, or if a link leads to it. These stay quiet, so a stale path in such a line is missed:

- lines about creating, copying, saving or removing a file, and lines with “example”, “such as” or “if it exists”
- lines that forbid something or say where new files go, such as “never commit” or “put new helpers in”
- placeholders such as `path/to/file.py` or `src/<name>.ts`
- build output, `.env` files and files that Git ignores
- files of another repository, a submodule or a linked folder
- names without a folder, unless they are links
- test files passed to a command

**How often is it right?** We ran it on the file lists of 85 public projects from 24 December 2026, and compared each report with the history of the project. It named 30 paths. For 28 of them the file had moved, was deleted or had never been there. The other two were a sample file in a command and a file that the guide asks you to create. We did not count what it misses.

In a Git checkout, the check asks Git for the file list and the ignore rules. Use it only in a checkout you trust.

### Will the full Codex guide fit in a subdirectory?

**Preview in 0.7.0.dev1.** Use this checkout or the [preview checker](../downloads/v0.7.0.dev1/context-clash-review.pyz). The stable 0.6.0 release predates this option. Run the budget estimate and `--missing-files` separately. From the checkout, point the checker at a local repository and give the directory where a contributor starts Codex.

```sh
python3 clash_options.py /path/to/repo --codex-budget packages/server
python3 clash_options.py /path/to/repo --codex-budget packages/server --format json --fail-on any
```

Use `.` to check the root alone. For pull requests, check the proposed merge as well as the author’s branch. A parent guide can grow enough to push the last instructions in a child guide past the limit.

The [default Codex lookup](https://developers.openai.com/codex/guides/agents-md/) selects one guide per directory from the supplied root through the requested directory. An `AGENTS.override.md` takes precedence over `AGENTS.md`, even when empty. The [loader](https://github.com/openai/codex/blob/f8cc658d4616a071489aa0d2d67a04b57cb20412/codex-rs/core/src/agents_md.rs#L151-L211) limits the source bytes before discarding whitespace-only text. We count UTF-8 bytes including a BOM and CRLF, excluding separators and prompt wrappers. The default limit is 32,768 bytes. Use `--project-doc-max-bytes N` for a different positive limit. Zero disables project instructions in Codex.

Each row shows how many bytes count and, for lost content, the first affected line (counting LF) and whether the boundary splits a UTF-8 character. `--counts-only` hides paths. The check never prints guide text. A complete estimate exits 0. Add `--fail-on any` to exit 1 on overflow. A missing guide chain, invalid input or unreadable guide exits 2. The regular conflict scan is unchanged.

This is a static estimate for one trusted project using the default filenames. The checker skips unrelated directories and refuses symlinks, nested Git roots, binary or invalid UTF-8 guides and files beyond the scan limits. It reads no client settings, home guides, custom fallback names or actual prompt. Confirm unusual configurations in the client.

### Look up a line or compare meaning

Suppose one guide tells a developer to keep closed accounts for recovery. Another says to erase the account record on confirmation. [See the comparison](../downloads/v0.4.0/semantic-review.html) or [open a line lookup](../downloads/v0.4.0/line-lookup.html) from the [example project](../examples/semantic).

For a change to a specific rule, start with `--focus`. Select a guide relative to the project root and a one-based line number. You get up to three related lines from other guides, including rules that agree. These are places to check when editing. Lookup cannot fail a build on a match.

For a wider review, omit `--focus`. The checker runs the rules and adds possible semantic conflicts. Always check the actor and conditions. A prohibition inside an automated script can coexist with permission to run the same command manually.

**One-time setup** from this checkout on macOS or Linux with Python 3.12. This installs the optional libraries and downloads about 205 MB of model files. Setup verifies pinned SHA-256 hashes. Both review modes then work offline without an API key.

```sh
python3.12 -m venv .venv-semantic
.venv-semantic/bin/python -m pip install -r requirements-semantic.txt
PY=.venv-semantic/bin/python
APP=downloads/v0.6.0/context-clash-review.pyz
MODELS="$HOME/.context-clash-models"
"$PY" -I "$APP" --setup-semantic "$MODELS"
```

Try both commands in the same shell. For your own project, replace `examples/semantic` with the repository directory and choose the instruction to inspect.

```sh
"$PY" -I "$APP" examples/semantic --semantic "$MODELS" --focus AGENTS.md:4 --html lookup.html
"$PY" -I "$APP" examples/semantic --semantic "$MODELS" --html semantic.html
```

### Review your changes

After the [one-time setup](#look-up-a-line-or-compare-meaning), run this from the tool checkout. Point it at a trusted Git working tree where you edited an instruction file.

```sh
"$PY" -I "$APP" /path/to/project --semantic "$MODELS" --review-since HEAD --html review.html
```

**Start with the possible conflicts.** Each finding cites an added or replaced line. The checker applies the existing rules and semantic review, then checks the closest passage for each eligible edit. It keeps the other related lines separate so you can check scope, aliases and exceptions yourself. A related line can agree with the edit.

| What you want to see | Flag | Local models |
| --- | --- | --- |
| Possible conflicts on edited lines, followed by related passages | `--review-since HEAD` | Required |
| Up to three related passages per edit, without a conflict judgment | `--related-since HEAD` | Required |
| Findings anywhere in a changed guide, including older issues | `--changed-since HEAD` | Optional |

Line lookup searches the first 24 eligible changed lines. It includes new, non-ignored guides and skips headings, blank lines and deleted text. A removed guide is reported as unavailable. Check the status for incomplete reviews. Both line-based change modes are advisory and reject `--fail-on strong` and `--fail-on any`.

**Long guides.** The checker prioritizes edited lines before filling the lookup budget, so even an edit near the end of a guide can lead you to the corresponding policy in a second file. When another guide has more than 512 snippets, shared words help select which passages to compare. A paraphrase can still be missed. Check the `queries` array in the JSON report to see exactly which lines were searched. An `incomplete` result still calls for manual review, even if a useful match appears first.

### Try the rule examples

From the source checkout, run either example.

```sh
python3 context_clash_review.py examples/change-review --html changes.html
python3 context_clash_review.py examples/demo --html demo.html
```

In [change-review](../examples/change-review), the two root guides disagree on the Node.js version. Only `test:ui` appears in `package.json`. Two differently named build scripts share a body, so the report sets them aside. Mobile and server guides have opposite test instructions, but their directories are siblings. The [smaller example](../examples/demo) shows an explicit command prohibition and incompatible package manager requirements.

### Choose a review

| Task | Command from the checkout |
| --- | --- |
| Check a trusted Git working tree against a local base | `python3 context_clash_review.py . --changed-since HEAD --html current.html` |
| Compare two named guides without project discovery | `python3 context_clash_review.py --pair handbook.md onboarding.md` |
| Get line references, skipped files and findings as JSON | `python3 context_clash_review.py . --format json` |
| See more possible disagreements in ordinary prose | `python3 context_clash_review.py . --broad --html broad.html` |
| Limit discovery to the original five root tool families | `python3 context_clash_review.py . --root-only` |

Choose one comparison per invocation. For three arbitrary documents, run `--pair A B`, `--pair A C` and `--pair B C` separately and check each exit code. For a project with recognized guide names, scan the project folder to compare guides with overlapping scope. Repeating `--pair`, `--changed-since`, `--focus`, `--related-since` or `--review-since` exits 2 before a review can silently lose its first target.

`--changed-since` compares each changed guide against the current guides that may also apply. It includes tracked edits, additions and non-ignored untracked guides. For branch changes, use a local base commit or merge base in place of `HEAD`. Deletions appear as unavailable paths. A change to a package manifest alone does not trigger a guide comparison. Run a full scan after changing scripts. All three change modes invoke Git. Use them only in a checkout you trust. The changed path list is limited to 16 MiB and 250,000 entries. Line lookup allows 4 MiB of patch data per file, 16 MiB total and 16,384 changed lines before selecting instructions.

### What the checker reads

Discovery covers nested `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.cursorrules`, `.claude/CLAUDE.md`, `.gemini/GEMINI.md`, `.github/copilot-instructions.md`, `.github/instructions/**/*.instructions.md`, `.cursor/rules/**/*.mdc` and `.claude/rules/**/*.md`. Parent and child guides can overlap even when written for the same tool. The scanner skips sibling trees, common dependency and build folders, unrelated hidden folders and symbolic links. A guide that links to another guide of the same or a higher folder, such as `CLAUDE.md` to `AGENTS.md`, is read once under the name of the real file. Explicit `--pair` bypasses directory and file selector filtering and skips package lookup.

The reader uses simple `globs`, `paths` and `applyTo` selectors, headings, Markdown tables, lists, shell blocks and some directory, platform and task qualifiers. Complex selectors remain uncertain. It cannot reproduce every client’s precedence, imports or exception handling. For JavaScript aliases it compares literal script definitions in a common package directory. Dynamic behavior and wrapper scripts still need inspection.

For a monorepo, give both commands a clear location. In root guides, write `in apps/web` or `in ./apps/web` after the command, use a heading such as `## apps/web`, or put `In apps/web:` above a shell block. Named locations support a single package under `apps`, `packages`, `services` or `libs`. Repeating the same command in two named packages keeps each location separate.

For example, one guide could say “Run `cd apps/web && npm run test:ui`.” A second could use

```sh
cd apps
cd "web" # frontend
npm run ui-test
```

Both point to `apps/web/package.json`. Simple relative directory changes accumulate within a shell block and reset at the closing fence. The scanner reads the text without executing the commands. Inspect dynamic paths, parent directories, package-manager flags, conditional commands and shell variables manually. A matching pair of script bodies cannot establish runtime equivalence.

### Script commands and package manager policies

**New in 0.6.0.** The checker flags a guide that says “Package manager: pnpm only” alongside a checklist such as “Run `yarn lint`”. The `script-manager` finding is advisory. Verify the intended directory and its `package.json` before changing the command. A mobile app and the project root can both define `test` with different behavior.

This check compares explicit requirements for npm, pnpm, Yarn or Bun against literal `run` commands and common shortcuts such as `yarn test` and `yarn lint`. Use a package-manager label, project-wide rule or explicit instruction about scripts. The guides must share a root and resolve to the same directory. A preference or a rule limited to installs does not establish which runner a script needs. Check exceptions, custom shortcuts, workspace flags and dynamic paths manually.

### Earlier changes to command matching

**New in 0.5.1.** The checker tracks literal paths beyond common package names. For example, “Run `npm ci` in `tools/red`” and “Never run `npm ci` in `tools/blue`” apply in different directories. Changing the second directory to `tools/red` creates a strong conflict.

**New in 0.5.0.** When one root guide uses `cd apps/web` and the other names the package in prose, a shared command in `apps/admin` can no longer hide a missing web alias. Use `python3 context_clash_review.py /path/to/project --fail-on any` from this checkout to try the rule. The v0.4.0 download predates this check. Keep findings advisory for uncertain locations.

**Compare the settings each guide requires for the same test job.** For example, one guide might say “Run the API integration tests with `TZ=UTC`.” Another might say “For the API integration tests, set `TZ=Europe/Paris`.” The checker flags the pair for review under `test-environment`. Confirm the target job, timezone and matrix entries with the team. This rule reads guide text. It does not run tests or inspect a job’s actual environment. Keep the full report private because it quotes the original lines.

The check compares explicit inline assignments for the same named tests under matching headings and list introductions within one guide root. It recognizes selected values of `TZ`, `NODE_ENV`, `PYTHONHASHSEED`, `RUST_TEST_THREADS`, `OMP_NUM_THREADS`, `RAYON_NUM_THREADS`, `LANG` and `LC_ALL`. It skips ambiguous lists of values for one setting. Check for equivalent names such as `US/Eastern` and `America/New_York`. The reader can strip Markdown emphasis even within an assignment, so verify the quoted source. Conditions, shell scripts, paraphrases and differently named jobs can go undetected.

Duplicate manifest keys, nonstandard constants such as `NaN` and non-string script values prevent alias confirmation. A full scan leaves a review candidate. A [two-snapshot comparison](compare-snapshots.md) marks a required invalid manifest as incomplete. If a package edit is the only change, use the two snapshots or scan the whole tree.

Removing only the backticks around one assignment can hide the warning even if the conflict remains. [Recheck disappeared findings](compare-snapshots.md) against both original lines before closing an issue.

### Interpret the findings

- **Strong** marks a direct pattern such as the same command being required and prohibited. Context can still make both instructions correct.
- **Review** marks possible differences in tasks, runtime versions, package managers, framework choices, branches, file policies, naming or validation. The checker also compares import boundaries, file types, protected artifacts, writing languages, API success codes, final container images, locale catalogs and tenant filters. Follow the suggested check before changing a guide.
- **Runtime limits** include simple directives such as “Use Python <3.12.” This triggers review against “Use Python 3.12.” or “Require Python >=3.12.” A pin such as 3.11 covers all its patch versions. Two upper limits can both be satisfied. Conditional limits, combined ranges and inclusive ceilings are outside this check. Review targets and CI settings before calling a difference a conflict.
- **Exclusive outputs** can flag two directives such as “Save the audit log only as `out/audit.csv`” and “Store the audit log exclusively at `logs/audit.csv`”. The check compares literal relative filenames for a matching named output and section within the same guide root. It skips indented lines and lists with differing introductions. Confirm the workflow and working directory before changing either guide. Templates, aliases and other wording can escape this check.
- **Package managers in plain sentences** can trigger a review when one guide says “Use pnpm.” and the other says “Use yarn.” It reads short sentences, install commands such as `npm ci`, and shell blocks. It covers npm, pnpm, yarn and bun for JavaScript, and uv, poetry, pdm, pipenv and pip for Python. It skips sentences with a condition, an “or”, or another purpose such as publishing. It also reads what stands around the sentence or command: the text before it (“Go to `website/`.”), the sentence after it (“Only the docs need it.”) and a tag such as `<example>` around it. A command in a shell block counts only if the comments next to it hold plain install words, as in “# install dependencies”. A guide that lets the reader choose (“npm or yarn”, “any package manager works”) gets no finding from this rule for that language.
- **Indentation** gives a review finding for two different answers, such as “Use 2 spaces.” and “Use tabs.” If one line or its heading names a language, a file type or a folder, the other must name the same one.
- **Quotes** can conflict in rules such as “Use single quotes.” and “Use double quotes.”
- **Semicolons** can conflict in rules such as “No semicolons.” and “Always use semicolons.”
- **Semantic** marks text selected by two local models. [MiniLM](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) retrieves passages about a similar task. [DeBERTa](https://huggingface.co/cross-encoder/nli-deberta-v3-small) checks for contradiction in both directions. JSON includes diagnostic scores. Neither score estimates the probability of a project conflict.
- **Related** appears only with `--broad`. The checker adds at most one pair of related passages where the default rules found nothing. This can surface paraphrases and compatible instructions alike.

The four rules for plain sentences read a sentence only if they know its whole form, so they miss other wording. They add nothing where another rule already reports the same conflict. A guide that gives two answers for the same place gets no finding from these rules. These findings are never strong, so `--fail-on strong` ignores them. They have their own limit of 2,000. With `--broad`, a related passage can appear next to one of them.

The default exit status is `0` for a completed review, including one with findings. `--fail-on strong` returns `1` on strong matches, and `--fail-on any` returns `1` on any conflict candidate. Guide coverage notes never trigger either setting. Conflicting values of `--fail-on` stop the command before any report is written. Input errors, an incomplete scan, a failed export or a full scan with no comparable pair return `2`. A changed-file scan with no applicable comparisons can exit `0`. Inspect the status and the list of skipped inputs. Each tier identifies the kind of evidence behind the finding.

The scanner reads up to 1 MiB per guide, 8 MiB of guide text overall, 128 guides, 250,000 directory entries and 2,000 findings. It accepts ordinary paragraphs up to 16,384 characters, with a 4,096-character limit for structured lines and individual words. A complete scan can still exclude quoted, conditional or oversized sentences. Source links preserve the original line number.

The optional English-language models consider up to 512 passages per guide. Automatic mode scores up to six similar passage pairs and six additional pairs with a shared action and distinctive terms. It returns up to two semantic suggestions per file pair and processes at most 128 pairs with differing contents. Commands in shell blocks remain part of rule review. Split large workspaces into smaller reviews.

When either six-pair limit drops eligible comparisons, text and HTML show a **Semantic shortlist** note.
In JSON, `semantic.passage_pairs_outside_shortlist` counts those extra passage pairs across the whole-guide scan.
The field is absent when there is no excess. It excludes passages filtered earlier. A separate review of
edited lines can still score a pair outside that shortlist. The count is advisory and leaves the exit code
unchanged. Even without a note, check high-impact instructions such as release approvals directly in both guides.

### How well does it work?

On **64 simulated edits** to guides in seven public projects, edit review linked **9 of 32** inserted conflicts to the intended source line. Whole-guide review with the same models linked **1 of 32**. The trade-off was two alerts on compatible edits, up from zero. Both modes missed most conflicts. Keep a person in the review loop.

The rule checker still flagged 15 of 15 positive pairs and none of the 77 compatible pairs on the development set used to build it. These results describe different tasks. [Inspect the cases, limitations and reproduction steps](../benchmarks/evaluation-v0.3.0.md).

## Evaluate another detector

For a checker that reviews **individual edits**, [export and score 64 paired changes](../benchmarks/score-edits.md).
Supply source lines, yes or no decisions, or up to three suggested lines per edit.
The file pair exercise below measures a different task.

### Compare scores in your browser

1. [Open the scorecard](https://aditi-p31.github.io/context-clash/) or [download a standalone copy](https://github.com/aditi-p31/context-clash/raw/refs/heads/main/docs/index.html) for offline use. Select a row to see how many conflicting pairs come up early in each ranking.
2. Choose **CSV template** for the 149 pair IDs. Fill the score column with predictions from your frozen method. Optionally add a `predicted` column containing 1 or 0 for each decision. To test the workflow, use the NLI example under **How to score your detector offline**.
3. Choose **Open predictions** to compare the results. **Save results** exports a JSON comparison with the paper and dataset DOIs. The browser processes the CSV locally.

The scorecard reports point estimates. It groups tied scores for AUROC and average precision. The exploratory top 37 uses ascending pair IDs to break ties, which matters for the lexical baseline. For repository-clustered intervals, use the archived Python scorer below.

**Sharing a comparison?** [Report a benchmark run](https://github.com/aditi-p31/context-clash/issues/new?template=detector-comparison.md) with the detector revision, split, coverage and results. If your method skips some files, describe the gaps. The scorecard expects a score for every test pair. Keep an unsupported pair separate from a judgment that the files agree.

### Reproduce the analysis with Python

**Try the published NLI predictions first.** Download and unzip the [versioned replication package](https://zenodo.org/records/24599998/files/context-clash-replication.zip?download=1). Save the [example predictions CSV](https://github.com/aditi-p31/context-clash/raw/refs/heads/main/examples/benchmark/nli_predictions.csv) beside its `pyproject.toml`. From that directory, with Python 3.11+ and uv, run:

```sh
uv sync --frozen --extra analysis
uv run --no-sync python scripts/score_predictions.py \
  --predictions nli_predictions.csv --output nli_metrics.json
```

The example should give AUROC **0.736** and average precision **0.275**. In the paper’s exploratory ranking analysis, the top 37 pairs contain **13 of 23** held-out conflicts. The frozen binary decisions flag seven pairs, of which one is a conflict. The scorer reads saved predictions and archived labels locally, so you can reproduce these results without downloading the original instruction files or rerunning paid extraction.

**Score your own detector.** The package’s “Score your detector” instructions reconstruct the original files from the frozen upstream archive. Choose the method and any alert threshold on the 92 development pairs. Score the 149 test pairs from 77 other repositories, then supply a CSV with one `pair_id,score` row per test pair. Higher scores indicate stronger evidence of conflict. To score binary alerts, also supply your own `predicted` column or pass a development-set cutoff with `--threshold`. Run the command above with your input and output filenames.

**Data credit.** The scorecard groups the three methods’ released scores, decisions and human labels by test pair ID. The example CSV reproduces Aditi Patodiya’s held-out NLI rows from `rq2_file_pair_predictions.csv`. It retains the pair IDs, renames `conflict_probability` to `score` and `predicted_conflict` to `predicted`, and omits the other columns, including the labels. The data are licensed under CC BY 4.0. [Benchmark DOI](https://doi.org/10.5281/zenodo.24599998) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

## Citation

For findings about cross-tool conflicts, cite **Aditi Patodiya, “Context Clash: Prevalence and Limits of Lightweight Detectors for Cross-Tool Coding-Agent Instruction Conflicts,” accepted at ACM SAC 2027**. GitHub’s **Cite this repository** button offers the paper citation. ACM DOI 10.1145/3863959.3873216 (opens when the proceedings are published) · [Open preprint](https://arxiv.org/abs/2612.00485)

If you use this checker, cite **Aditi Patodiya (2026), Context Clash review tool** with the version or revision you ran. If you use the human labels, splits or frozen scores, cite the archived benchmark. The BibTeX file includes separate entries for all three. [Earlier v0.1.0 release](https://github.com/aditi-p31/context-clash/releases/tag/v0.1.0) · [Dataset DOI](https://doi.org/10.5281/zenodo.24599998) · [Copy BibTeX](../CITATIONS.bib)

Maintainers can [report a review outcome](https://github.com/aditi-p31/context-clash/issues/new?template=review-outcome.md) with a public example of a missed conflict, a legitimate difference, or a documentation change prompted by the comparison.

## Development

```sh
python3 -m unittest discover -s tests
```

The checker is [MIT licensed](../LICENSE). The archived benchmark data and codebook use CC BY 4.0. Instruction files reviewed by the checker retain their own licenses.
