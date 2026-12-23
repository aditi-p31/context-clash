# Code scanning files: all details

New here? Start with the [short guide](sarif.md).

Context Clash can write its findings as a SARIF 2.1.0 file or as a GitLab Code Quality file. Both files leave out guide text. They do name guide paths, line numbers and rule names, so check who can read them.

**The workflow on this page was not run on GitHub, and the GitLab job was not run on GitLab.** The commands were run on synthetic projects. The SARIF output was checked against the [published SARIF 2.1.0 schema](https://docs.oasis-open.org/sarif/sarif/v2.1.0/errata01/os/schemas/sarif-schema-2.1.0.json) on 2026-12-22 and had no errors.

## Create a file

First get a Context Clash checkout. These two lines go away when the installed command has the options.

```sh
git clone https://github.com/aditi-p31/context-clash.git
cd context-clash
```

Run the commands on this page from there. Each output file must be new.

```sh
python3 clash_options.py /path/to/project --sarif context-clash.sarif
python3 clash_options.py /path/to/project --gitlab context-clash.json
```

The normal report still goes to the terminal, and it quotes guide lines. In a shared log add `--counts-only`. It prints one line with the status and the counts.

```sh
python3 clash_options.py /path/to/project --sarif context-clash.sarif --counts-only --fail-on strong
```

This is real output of that command for a synthetic project with three guides and two findings.

```text
Context Clash complete. Guides read: 3. Pairs compared: 3. Candidates: 2 (0 strong). Coverage notes: 0. Scan limitations: 0.
```

Exit code 2 means that the scan was incomplete or had no pair to compare. The files of an incomplete scan can miss findings, and the SARIF file then says `executionSuccessful: false`. Do not upload it.

`--fail-on` works as before. The files are written before the command returns, also when the gate returns 1.

`--sarif-include-text` adds the two quoted lines to each result. Use it for a private file only.

If you scan a folder inside a repository, give its place with `--path-prefix`. The paths in the file then start at the repository root. Without the option the command refuses to write a file for a folder inside a Git checkout, because it would look like a file for the whole repository.

```sh
python3 clash_options.py apps/web --sarif web.sarif --path-prefix apps/web
```

Each of these options can be given once. The name `package.json` is refused for `--gitlab`, because a later scan would read that file. A call that scans nothing, such as `--list-agents`, `--help` or `--version`, is refused together with `--sarif`, `--gitlab` or `--html` with exit code 2.

`--sarif` and `--gitlab` cannot be used with `--pair` or `--focus`. They are also refused with `--changed-since`, `--review-since` and `--related-since`, because a file with only part of the findings makes the other alerts look closed when it is uploaded.

**Use a gate only in repositories with at least two guides.** With fewer guides there is no pair to compare. The command then returns 2, and the Action returns 2 if `fail-on` is `strong` or `any`.

**A `CLAUDE.md` that is a symbolic link makes the scan incomplete.** The command returns 2, the Action writes no SARIF file, and the GitLab job below removes its file. A `CLAUDE.md` that is a normal file with the line `@AGENTS.md` avoids this. The [Claude Code page](https://code.claude.com/docs/en/memory.md), read on 2026-12-22, says that Claude Code then includes `AGENTS.md` through this import.

## Which agents a file covers

`--agents` limits the review, so two files can cover different agents. The SARIF file says it in the run property `agents`. The value is a list of short names such as `claude,cline`, or `all`, or `none named`. Without names the local command reads the guides of all agents, and the Action reads the guides of the original five families.

The property `automationDetails.id` names what the scan read. GitHub takes the category of a file from this id, by its [page on SARIF support](https://docs.github.com/en/code-security/reference/code-scanning/sarif-files/sarif-support), read on 2026-12-22. The [GitHub upload page](https://docs.github.com/en/code-security/how-tos/find-and-fix-code-vulnerabilities/integrate-with-existing-tools/upload-sarif-file), read on 2026-12-22, says that a second file for the same commit, tool and category overwrites the earlier results. So two scans that read different guides must not share a category. The upload of the smaller one would close alerts that still hold.

| Call | `automationDetails.id` |
| --- | --- |
| The command without `--agents` | `context-clash/guides=all/` |
| The command with `--root-only` | `context-clash/guides=root-only/` |
| The Action without the input `agents` | `context-clash/guides=five-families/` |
| The command with `--agents claude,cline`, or the Action with `agents: claude,cline` | `context-clash/agents=claude,cline/` |
| The command with `--agents all`, or the Action with `agents: all` | `context-clash/agents=all/` |
| `--root-only` with `--agents claude,cline` | `context-clash/guides=root-only/agents=claude,cline/` |
| `--root-only` with `--agents all` | `context-clash/guides=root-only/agents=all/` |
| `--path-prefix apps/web` | The folder comes after the first part, as in `context-clash/apps/web/guides=all/` |

The order of the names, a name given twice and a long name such as `claude-code` do not change the id. A list of every agent is the same as `all`.

- **Two selections for one repository.** Upload both files. Each has its own category, so neither replaces the other. A finding that is in both files then belongs to both categories.
- **A changed selection.** It starts a new category. The results of the old one are not replaced, so remove the old analysis on GitHub if you no longer upload it.
- **`--broad` and `--semantic`.** They read the same guides and can add findings, and the id does not show them. Use the same of these options for each upload of one category.
- **The input `category` of the upload step has no effect here.** The [source of the upload action](https://github.com/github/codeql-action/blob/main/src/upload-lib.ts), read on 2026-12-22, uses it only for a file without an id. This was read in the source and not run.

The GitLab file has no place for the selection or for `--root-only`. By the [Code Quality page](https://docs.gitlab.com/ci/testing/code_quality/), read on 2026-12-22, GitLab processes only the fields in its list. Name the agents in the job name if you use more than one selection.

## GitHub workflow

The Action has an optional input named `sarif-file`. It creates that file in the workspace. A later step can upload it. Replace `REVISION` with a full commit SHA of Context Clash that has this input. The v0.4.0 tag does not have it.

```yaml
name: Review agent instructions
on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read

jobs:
  instructions:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    permissions:
      actions: read
      contents: read
      security-events: write
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
        with:
          persist-credentials: false
      - uses: aditi-p31/context-clash@REVISION
        with:
          fail-on: strong
          agents: all
          sarif-file: context-clash.sarif
      - if: ${{ !cancelled() && hashFiles('context-clash.sarif') != '' }}
        uses: github/codeql-action/upload-sarif@v4
        with:
          sarif_file: context-clash.sarif
```

Leave out the line `agents: all` to review only the guides of the original five families.

If the scan status is `incomplete`, the Action writes no file and returns 2, also with `fail-on: never`, because the file was asked for. The upload step then does not run, and older alerts stay open. A full scan writes the file also when `fail-on` stops the job. If `agents` is set, the last line of the job summary names the agents of the review.

The permissions and the upload step follow the [GitHub upload page](https://docs.github.com/en/code-security/how-tos/find-and-fix-code-vulnerabilities/integrate-with-existing-tools/upload-sarif-file), read on 2026-12-22. That page also says which repositories can use code scanning.

Rules of the input:

- The value is a path in the workspace such as `context-clash.sarif` or `out/context-clash.sarif`. The folder must exist and the file must be new.
- Letters, digits, dots, hyphens and underscores are allowed. A part cannot start with a dot. Links are refused.
- It works with the full scan only. With `base-path` and `project-path` the review shows only new findings, and a file with only those could make older alerts look closed.
- Paths that the job summary would show as `path withheld` are withheld here too. A finding whose first guide has such a path is left out. The file then says how many were left out.

A closed alert is not proof of a fix. A renamed guide or a changed scope can also close it.

**Expect one warning for each finding in the upload log.** The upload action computes its own fingerprint from the text of the line. The [source of that action](https://github.com/github/codeql-action/blob/main/src/fingerprints.ts), read on 2026-12-22, logs `found existing inconsistent fingerprint value` when the two differ, and it keeps the value from the file. The warning shows the guide path and the line number. It is not an error. This was read in the source and not run.

## GitLab job

This job was not run on GitLab. Its command line was run locally on synthetic projects. It needs a copy of the Context Clash source in the image or from an earlier step. Set `CONTEXT_CLASH_DIR` to its folder, **outside the project**. Inside the project, the example guides of Context Clash would be scanned and compared with yours.

```yaml
context-clash:
  variables:
    CONTEXT_CLASH_DIR: /opt/context-clash
  script:
    - python3 "$CONTEXT_CLASH_DIR/clash_options.py" . --gitlab context-clash.json --counts-only --fail-on strong || { code=$?; [ $code -eq 1 ] || rm -f context-clash.json; exit $code; }
  artifacts:
    when: always
    reports:
      codequality: context-clash.json
```

With exit code 1 the gate stopped the job, and the file stays, so that the merge request can show the finding. With any other failure, such as exit code 2 for an incomplete scan or for no pair to compare, the second part of the command removes the file. GitLab could otherwise show missing findings as resolved. Leave out `--fail-on strong` for a job that only reports.

The fields follow the [Code Quality page](https://docs.gitlab.com/ci/testing/code_quality/), read on 2026-12-22. A `strong` finding has the severity `minor`. All others have `info`.

## What a result holds

| Part | Content |
| --- | --- |
| `ruleId` | The rule name of the tool, such as `command-polarity` |
| `level` | `warning` for `strong`, `note` for all other findings |
| `message` | A fixed title, the rule name, the confidence, the two places and a fixed check. With `--agents` also the agents for which the finding holds |
| `locations` | The line in the first guide |
| `relatedLocations` | The line in the other guide |
| `partialFingerprints` | One value named `primaryLocationLineHash` |

**Level.** The SARIF specification uses `error` for a serious problem, `warning` for a problem and `note` for a minor problem or an opportunity to improve. A finding only asks a person to compare two lines, so this tool never uses `error`.

**Fingerprint.** The value is made of the rule name, the two guide paths and the position of the finding among findings of the same rule for the same two guides. It uses no line number and no guide text, not even as a hash, because a short line could be guessed from its hash. An edit of other lines keeps the value. A renamed guide changes it. A new or removed finding of the same rule, higher in the same two guides, changes the values below it.

**Coverage notes and limitations.** Notes about guide loading and skipped files are not results. They are in `invocations` under `toolExecutionNotifications`, with names that start with `coverage/` or `scan/`. The note `coverage/agent-root-only` names its agent. A rule file whose header may not be valid YAML is only counted there, without its path.

## Limits on GitHub

GitHub documents these [limits for SARIF files](https://docs.github.com/en/code-security/reference/code-scanning/sarif-files/sarif-support), read on 2026-12-22. A file can have 10 MB after gzip, 20 runs and 25,000 results for each run. GitHub shows the top 5,000 results. This tool writes one run, 32 rules and one location for each result. The scan stops adding findings at 2,000 and then reports an incomplete scan.

GitHub uses only the first location and only the `primaryLocationLineHash` fingerprint.
