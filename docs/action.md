# Review coding-agent instructions on pull requests

Context Clash compares the guides in the checked-out tree, including unchanged guides. The job summary shows which lines to read together. A separate section points out generated blocks and potential gaps in which guides a tool loads. A candidate can predate the pull request, and a quiet review can miss a conflict.

## See the action on four examples

Open the [example runs](https://github.com/aditi-p31/context-clash/actions/workflows/check-action.yml) and select a run to see the summaries. The [workflow](../.github/workflows/check-action.yml) runs a pinned release on synthetic files in an empty workspace. It requests no repository permissions and never executes an npm script. The table describes conflict candidates only.

| Instructions | What changes | Expected result |
| --- | --- | --- |
| Two guides name different UI test commands | Only one script exists | Review the missing script |
| The same guides | Both names now run the same script | No candidate |
| Require `npm run lint` and prohibit `npm run release` | The scripts have different names and bodies | No candidate |
| Keep the first rule and prohibit `npm run lint` | The rules now address the same command | One strong finding |

The [interactive example](https://aditi-p31.github.io/context-clash/demo.html) lets you switch between the first two cases. The workflow verifies the reported counts and coverage for all four.

## Add the check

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
        uses: aditi-p31/context-clash@v0.4.0
```

For an immutable pin, replace `v0.4.0` with the full commit SHA you verified in the [Context Clash release](https://github.com/aditi-p31/context-clash/releases/tag/v0.4.0). GitHub explains [how to pin third-party actions](https://docs.github.com/en/actions/reference/security/secure-use#using-third-party-actions).

Keep the action and the project checkout separate. Avoid `uses: ./`, which would load action code from the pull request. Keep this job on `pull_request`, avoid `pull_request_target`, and leave out secrets, installs and project build steps.

## Read the result

Open the [workflow run summary](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-commands#adding-a-job-summary). Each candidate row gives the confidence, rule and two one-based line references. For example, a `command-polarity` match means one guide may require a command the other prohibits. Read both lines and check whether the same task, directory and conditions apply.

**Coverage notes** can appear even with zero candidates. For example, if Next.js manages lines 1–5 of `AGENTS.md`, the summary points to `AGENTS.md:1-5`. Put project-specific guidance outside that range. If the scan finds no import from `CLAUDE.md`, check which guides Claude Code actually loads with `/memory`. These notes describe the files in the checkout. Local tool settings can change what an agent reads.

| Output `steps.clash.outputs.status` | What to check |
| --- | --- |
| `complete` | At least one pair was compared. Check the candidate count and the cited lines. |
| `incomplete` | An unreadable guide or a scanner limit affected coverage. Inspect skipped inputs in a private [local review](../README.md#review-a-repository). |
| `no-comparable-pairs` | No pair could be checked. Look for two readable guides with overlapping scope. |

The other [step outputs](../action.yml) are decimal counts, returned as strings. `files` counts guides read, `pairs` counts comparisons, `candidates` counts possible conflicts, `strong` counts the strongest matches, `coverage_notes` counts advisory notes and `skipped` counts reported limitations. Use `fromJSON(steps.clash.outputs.coverage_notes)` for a numeric comparison.

By default, `fail-on: never` keeps findings and coverage gaps advisory. To fail the job on direct matches, add the following under the Context Clash step at the same indentation as `uses`.

```yaml
with:
  fail-on: strong
```

Use `any` to fail on any conflict candidate. Coverage notes never fail a step. Both opt-in settings also fail an incomplete review or a run with no comparable pairs. Invalid settings and runner errors fail the step in every mode.

## What the job can reveal

The action uses isolated Python to run code from the [action directory](https://docs.github.com/en/actions/reference/workflows-and-actions/contexts#github-context). It reads [recognized guides and literal package scripts](../README.md#what-the-checker-reads) as data and skips symbolic links. It never invokes Git, installs dependencies, runs project commands, downloads models or uploads a report. It writes only the runner's summary and output files.

The log records aggregate counts and status. The summary can reveal relative filenames, line numbers and rule names for up to ten candidates and ten coverage notes. Notes use fixed guidance. The summary withholds unusual or long paths and omits import targets, source text, command values and package script bodies. If filenames are sensitive, run the checker locally.

## Test without GitHub

From a trusted Context Clash checkout, run `python3 -B -m unittest discover -s tests -p 'test_action.py' -v`. The tests create separate temporary checkouts and runner files. The [change-review example](../examples/change-review) produces five comparisons, two candidates and zero strong matches. The same test passes with `strong` and exercises the expected failure with `any`.
