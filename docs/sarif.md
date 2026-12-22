# Show findings in code scanning

Context Clash can write its findings as a SARIF 2.1.0 file or as a GitLab Code Quality file. Both files leave out guide text. They do name guide paths, line numbers and rule names, so check who can read them.

**The workflow on this page was not run on GitHub, and the GitLab job was not run on GitLab.** The commands were run on synthetic projects. The SARIF output was checked against the [published SARIF 2.1.0 schema](https://docs.oasis-open.org/sarif/sarif/v2.1.0/errata01/os/schemas/sarif-schema-2.1.0.json) on 2026-12-22 and had no errors.

## Create a file

Run these commands from a Context Clash checkout. Each output file must be new.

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

If you scan a folder inside a repository, give its place with `--path-prefix`. The paths in the file then start at the repository root.

```sh
python3 clash_options.py apps/web --sarif web.sarif --path-prefix apps/web
```

`--sarif` and `--gitlab` cannot be used with `--pair`, `--focus` or `--related-since`.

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
          category: context-clash
```

Leave out the line `agents: all` to review only the guides of the original five families.

If the scan status is `incomplete`, the Action writes no file. The upload step then does not run, and older alerts stay open. A full scan writes the file also when `fail-on` stops the job.

The permissions and the upload step follow the [GitHub upload page](https://docs.github.com/en/code-security/how-tos/find-and-fix-code-vulnerabilities/integrate-with-existing-tools/upload-sarif-file), read on 2026-12-22. That page also says which repositories can use code scanning.

Rules of the input:

- The value is a path in the workspace such as `context-clash.sarif` or `out/context-clash.sarif`. The folder must exist and the file must be new.
- Letters, digits, dots, hyphens and underscores are allowed. A part cannot start with a dot. Links are refused.
- It works with the full scan only. With `base-path` and `project-path` the review shows only new findings, and a file with only those could make older alerts look closed.
- Paths that the job summary would show as `path withheld` are withheld here too. A finding whose first guide has such a path is left out. The file then says how many were left out.

A closed alert is not proof of a fix. A renamed guide or a changed scope can also close it.

**Expect one warning for each finding in the upload log.** The upload action computes its own fingerprint from the text of the line. The [source of that action](https://github.com/github/codeql-action/blob/main/src/fingerprints.ts), read on 2026-12-22, logs `found existing inconsistent fingerprint value` when the two differ, and it keeps the value from the file. The warning shows the guide path and the line number. It is not an error. This was read in the source and not run.

## GitLab job

This job was not run on GitLab. It needs a copy of the Context Clash source in the image or in an earlier step.

```yaml
context-clash:
  script:
    - python3 context-clash/clash_options.py . --gitlab context-clash.json --counts-only || { rm -f context-clash.json; exit 1; }
  artifacts:
    when: always
    reports:
      codequality: context-clash.json
```

The second part of the command removes the file and fails the job if the scan was incomplete or had no pair to compare. GitLab could otherwise show missing findings as resolved.

The fields follow the [Code Quality page](https://docs.gitlab.com/ci/testing/code_quality/), read on 2026-12-22. A `strong` finding has the severity `minor`. All others have `info`.

## What a result holds

| Part | Content |
| --- | --- |
| `ruleId` | The rule name of the tool, such as `command-polarity` |
| `level` | `warning` for `strong`, `note` for all other findings |
| `message` | A fixed title, the rule name, the confidence, the two places and a fixed check |
| `locations` | The line in the first guide |
| `relatedLocations` | The line in the other guide |
| `partialFingerprints` | One value named `primaryLocationLineHash` |

**Level.** The SARIF specification uses `error` for a serious problem, `warning` for a problem and `note` for a minor problem or an opportunity to improve. A finding only asks a person to compare two lines, so this tool never uses `error`.

**Fingerprint.** The value is made of the rule name, the two guide paths and the position of the finding among findings of the same rule for the same two guides. It uses no line number and no guide text, not even as a hash, because a short line could be guessed from its hash. An edit of other lines keeps the value. A renamed guide changes it. A new or removed finding of the same rule, higher in the same two guides, changes the values below it.

**Coverage notes and limitations.** Notes about guide loading and skipped files are not results. They are in `invocations` under `toolExecutionNotifications`, with names that start with `coverage/` or `scan/`. A rule file whose header may not be valid YAML is only counted there, without its path.

## Limits on GitHub

GitHub documents these [limits for SARIF files](https://docs.github.com/en/code-security/reference/code-scanning/sarif-files/sarif-support), read on 2026-12-22. A file can have 10 MB after gzip, 20 runs and 25,000 results for each run. GitHub shows the top 5,000 results. This tool writes one run, 32 rules and one location for each result. The scan stops adding findings at 2,000 and then reports an incomplete scan.

GitHub uses only the first location and only the `primaryLocationLineHash` fingerprint.
