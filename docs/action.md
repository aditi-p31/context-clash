# Check every pull request

Add one file, and every pull request shows which lines of your guides contradict each other. It needs no secrets, and a conflict does not fail the build unless you ask for that.

Save this as `.github/workflows/context-clash.yml`:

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
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
      - id: clash
        uses: aditi-p31/context-clash@v0.7.0
        with:
          agents: all
          fail-on: never
```

This example checks the [supported agents](agent-files.md) and leaves the decision to reviewers.
If you omit `agents`, the Action reads only the original five families. The local `context-clash .`
command checks all supported guides by default. For the same agent selection as the example,
run `context-clash . --agents all`.

Open the workflow run on GitHub to see the result. The summary shows file names and line numbers, never the text of your guides.

Want to see it first? Open an [example run](https://github.com/aditi-p31/context-clash/actions/workflows/check-action.yml) or [try it in your browser](https://huggingface.co/spaces/aditiPatodiya/context-clash).

## Read the result

Each row names two lines. Read both and decide: is one of them out of date, or do they apply to different things?

| Status | What it means |
| --- | --- |
| `complete` | At least two guides were compared. |
| `no-comparable-pairs` | There were no two guides to compare. |
| `incomplete` | A guide was skipped, a file could not be read or a limit was reached. Inspect the partial results and review the gap manually. |

Below the conflicts you may see notes, for example that Claude Code may not load your `AGENTS.md`. Notes never fail the build.

**Check coverage even when this job is green.** The advisory workflow above can succeed with
`steps.clash.outputs.status` set to `incomplete`. For example, a root `CLAUDE.md` symlink to
`AGENTS.md` can be an intentional way to share one guide. The scanner skips the link.
[Review the skipped path and any other guides](action-details.md#review-a-shared-guide)
before drawing a conclusion. Requesting a SARIF file changes how partial scans exit.

## Fail the build on a conflict

After you have reviewed the first results, change the existing `fail-on` line in the same step:

```yaml
        with:
          agents: all
          fail-on: strong
```

`strong` stops on the clearest matches, such as "always use pnpm" against "requires yarn". `any` stops on every finding. Both also stop when the status is not `complete`.

## Fail the build when a guide names a file that is gone

This works with only one guide. Save it as `.github/workflows/check-guides.yml`:

```yaml
name: Check agent guides
on: pull_request

permissions:
  contents: read

jobs:
  files:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
      - run: pip install context-clash==0.7.0
      - run: context-clash . --missing-files --fail-on any
```

The two last lines work in any other CI system too. The log shows each path with its line, and often the new name. [What it reports and what it leaves out](reference.md#find-files-that-are-gone)

This project [runs the same check](https://github.com/aditi-p31/context-clash/actions/workflows/check-guides.yml) on itself.

<a name="compare-two-snapshots"></a>
## More it can do

- [Show only new conflicts](compare-snapshots.md), and hide what was there before.
- [Check the files of 30 coding agents](agent-files.md), such as Cline, Kiro and Roo Code.
- [Show findings in GitHub code scanning](sarif.md) as alerts beside the code.

## Keep it safe

- Keep `on: pull_request`. Do not use `pull_request_target`, and give this job no secrets.
- Do not use `uses: ./`. It would run code from the pull request.
- Want a fixed version? Replace `v0.7.0` with the full commit of the [tag](https://github.com/aditi-p31/context-clash/tree/v0.7.0).
- Everyone who can see the workflow run can see the file names. If they are private, use the [pre-commit hook](install.md#optional-pre-commit-hook), which prints only counts.

**More:** [all outputs, examples and what the job can reveal](action-details.md)
