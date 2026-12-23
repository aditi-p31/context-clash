# GitHub Action details

Examples, outputs and what the job can show to others. New here? Start with the [simple check](action.md).

Context Clash compares the guides in the checked-out tree, including unchanged guides. The job summary shows which lines to read together. A separate section points out generated blocks and potential gaps in which guides a tool loads. A candidate can predate the pull request, and a quiet review can miss a conflict.

**Check who can read the job summary before enabling this workflow.** The checker logs counts and status. Its summary can name packages and guides alongside line numbers and rule names. A simple path like `apps/payments/AGENTS.md` can be visible even when unusual paths say `path withheld`. If paths are sensitive, use the [counts-only hook](install.md#optional-pre-commit-hook) or run a [private review](reference.md#save-a-private-review). Keep CLI output, JSON, HTML and diagnostics out of shared logs and artifacts.

## See the action on four examples

Open the [example runs](https://github.com/aditi-p31/context-clash/actions/workflows/check-action.yml) and select a run to see the summaries. The [workflow](../.github/workflows/check-action.yml) runs v0.3.0 on synthetic files in an empty workspace. That release predates the `coverage_notes` output and two-checkout mode. It requests no repository permissions and never executes an npm script. The table describes conflict candidates only.

| Instructions | What changes | Expected result |
| --- | --- | --- |
| Two guides name different UI test commands | Only one script exists | Review the missing script |
| The same guides | Both names now run the same script | No candidate |
| Require `npm run lint` and prohibit `npm run release` | The scripts have different names and bodies | No candidate |
| Keep the first rule and prohibit `npm run lint` | The rules now address the same command | One strong finding |

The [interactive example](https://aditi-p31.github.io/context-clash/demo.html) lets you switch between the first two cases. The workflow verifies the reported counts and coverage for all four.

## Replay a package change offline

Would a pull request adding only a test setup hook trigger your check? Try **Missing**, **Alias** and **Hook** in the [browser checker](https://huggingface.co/spaces/aditiPatodiya/context-clash). From a source checkout, replay the three cases with Python 3.8+ to compare the two failure thresholds.

```sh
python3 -ISB examples/replay_package.py downloads/v0.4.0/context-clash-review.pyz
```

Alternatively, save [replay_package.py](../examples/replay_package.py) and the [v0.4.0 checker](../downloads/v0.4.0/context-clash-review.pyz) together and run `python3 -ISB replay_package.py context-clash-review.pyz` in that folder. The example uses a temporary project. It reads no guides from your checkout and runs no npm scripts.

| Change to the synthetic package | Candidates | Matching scripts | Exit with `strong` | Exit with `any` |
| --- | ---: | ---: | ---: | ---: |
| Missing · only `test:ui` exists | 1 | 0 | 0 | 1 |
| Alias · add `ui-test` with the same body | 0 | 1 | 0 | 0 |
| Hook · add `preui-test` to run setup | 1 | 0 | 0 | 1 |

Both guides stay unchanged. The hook can make `npm run ui-test` behave differently even though the script bodies still match. If your workflow filters pull requests by path, include the relevant `package.json` files.

The two `script-name` findings require review. Only `--fail-on any` returns 1 for them. The example prints the individual checker exit codes and exits successfully after a complete replay. Separate coverage notes have no effect on these counts.

## Set it up

Save this as `.github/workflows/context-clash.yml` in the project you want to review. Use a fresh GitHub-hosted Ubuntu runner with Python 3. The [checkout step](https://github.com/actions/checkout/tree/3d3c42e5aac5ba805825da76410c181273ba90b1) fetches the pull request snapshot with read-only contents access. The scanner runs offline after checkout.

```yaml
name: Review agent instructions
on: pull_request

permissions:
  contents: read

jobs:
  instructions:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
        with:
          persist-credentials: false
      - id: clash
        uses: aditi-p31/context-clash@v0.5.0
```

This example shows the default scope of five guide families. The [starter workflow](action.md)
includes all supported agents with `agents: all`.

For an immutable pin, replace `v0.5.0` with the full commit SHA you verified for the [Context Clash tag](https://github.com/aditi-p31/context-clash/tree/v0.5.0). GitHub explains [how to pin third-party actions](https://docs.github.com/en/actions/reference/security/secure-use#using-third-party-actions).

Keep the action and the project checkout separate. Avoid `uses: ./`, which would load action code from the pull request. Keep this job on `pull_request`, avoid `pull_request_target`, and leave out secrets, installs and project build steps.

## Read the result

Open the [workflow run summary](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-commands#adding-a-job-summary). Each candidate row gives the confidence, rule and two one-based line references. For example, a `command-polarity` match means one guide may require a command the other prohibits. Read both lines and check whether the same task, directory and conditions apply.

**Coverage notes** can appear even with zero candidates. For example, if Next.js manages lines 1–5 of `AGENTS.md`, the summary points to `AGENTS.md:1-5`. Put project-specific guidance outside that range. If the scan finds no import from `CLAUDE.md`, check which guides Claude Code actually loads with `/memory`. These notes describe the files in the checkout. Local tool settings can change what an agent reads.

| Output `steps.clash.outputs.status` | What to check |
| --- | --- |
| `complete` | At least one pair was compared. Check the candidate count and the cited lines. |
| `incomplete` | A skipped path, unreadable guide or scanner limit affected coverage. Inspect skipped inputs in a private [local review](reference.md#review-a-repository). |
| `no-comparable-pairs` | No pair could be checked. Look for two readable guides with overlapping scope. |

The default scan's other [step outputs](../action.yml) are decimal counts, returned as strings. `files` counts guides read, `pairs` counts comparisons, `candidates` counts possible conflicts, `strong` counts the strongest matches, `coverage_notes` counts advisory notes and `skipped` counts reported limitations. Use `fromJSON(steps.clash.outputs.coverage_notes)` for a numeric comparison.

By default, `fail-on: never` keeps findings and coverage gaps advisory when no SARIF file is requested. To fail the job on direct matches, add the following under the Context Clash step at the same indentation as `uses`.

```yaml
with:
  fail-on: strong
```

Use `any` to fail on any conflict candidate. Coverage notes never fail a step. Both opt-in settings also fail an incomplete review or a run with no comparable pairs. Invalid settings and runner errors fail the step in every mode.

## Review a shared guide

Some projects keep one root `AGENTS.md` and link `CLAUDE.md` to it. Two paths can represent
one set of instructions. Context Clash reads the regular file and skips the symlink, even
when the target appears to be inside the checkout. For this pair alone, expect one file read,
zero pairs, one skipped path and an `incomplete` status. A skipped link alone establishes no conflict.

1. Check `status`, `files`, `pairs` and `skipped` in the Action outputs. If coverage is incomplete,
   send the result for manual review. Inspect any findings from readable files as partial evidence.
2. In a private terminal, run `context-clash . --agents all --format json` for the starter workflow.
   Check `files` and `skipped` against the intended guide paths. The report can quote private text.
3. Review the link entry in the pull request and confirm the intended shared source with its owner.
   Review each additional guide and its scope separately. Keep the link safeguards in place and
   investigate any other skipped paths. Do not copy a target into a checkout to force a clean scan.

For an incomplete scan the CLI returns 2. The Action returns 0 with `fail-on: never` and no
SARIF request. It returns 2 with `strong` or `any`, even if a visible finding would otherwise
return 1. When `sarif-file` is requested it returns 2 and writes no file, including in advisory mode.
Keep older alerts open. For exit 2 inspect the actual status or error before routing the result.
Configuration and output errors also use 2.

## What the job can reveal

The action uses isolated Python to run code from the [action directory](https://docs.github.com/en/actions/reference/workflows-and-actions/contexts#github-context). It reads [recognized guides and literal package scripts](reference.md#what-the-checker-reads) as data and skips symbolic links. It never invokes Git, installs dependencies, runs project commands, downloads models or uploads a report. It writes only the runner's summary and output files.

The log records aggregate counts and status. The summary can reveal relative filenames, line numbers and rule names for up to ten candidates and ten coverage notes. Notes use fixed guidance. The summary withholds unusual or long paths and omits import targets, source text, command values and package script bodies. If filenames are sensitive, run the checker locally.

## Read more agents and write a SARIF file

Two more inputs need v0.5.0 or newer. Both are empty by default. They were tested as local runs of the Action's script and not on GitHub.

- `agents` reads the guides of more coding agents. Use `all`, or a list such as `cline,codex`. If it is empty, the Action reads the same files as before. See [which agent reads which guide](agent-files-reference.md). More guides can bring new findings, so a `fail-on` setting can stop a job that passed before.
- `sarif-file` creates a file for code scanning. If the scan is incomplete, no file is written and the step fails with exit code 2, also with `fail-on: never`. See [the code scanning guide](sarif.md).

To get the same findings locally, run the command with the same list.

```sh
context-clash . --agents all --fail-on strong
```

## Test without GitHub

The [pull request tests](../.github/workflows/test-action.yml) exercise the proposed source separately from the released Action demo. From a trusted checkout, use Python 3.11 or newer and Git for the full checks.

```sh
python3 -I -S -B -m unittest discover -s tests -t . -v
```

The suite checks scanner rules, the hook and the package manifest. It rebuilds the current zipapp, compares its contents with the copy under `downloads/v<VERSION>/` and checks the example HTML. Earlier Python versions skip the TOML check. Test the built wheel separately before release.

For the Action tests alone, run `python3 -I -S -B -m unittest discover -s tests -p 'test_action.py' -v`. The tests create separate temporary checkouts and runner files. The [change-review example](../examples/change-review) produces five comparisons, two candidates and zero strong matches. The same test passes with `strong` and exercises the expected failure with `any`.
