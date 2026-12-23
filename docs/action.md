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
        uses: aditi-p31/context-clash@v0.4.0
```

Open the workflow run on GitHub to see the result. The summary shows file names and line numbers, never the text of your guides.

Want to see it first? Open an [example run](https://github.com/aditi-p31/context-clash/actions/workflows/check-action.yml) or [try it in your browser](https://huggingface.co/spaces/aditiPatodiya/context-clash).

## Read the result

Each row names two lines. Read both and decide: is one of them out of date, or do they apply to different things?

| Status | What it means |
| --- | --- |
| `complete` | At least two guides were compared. |
| `no-comparable-pairs` | There were no two guides to compare. |
| `incomplete` | A guide could not be read, or the project is too large. [Run it on your computer](reference.md#review-a-repository) to see which one. |

Below the conflicts you may see notes, for example that Claude Code may not load your `AGENTS.md`. Notes never fail the build.

## Fail the build on a conflict

Add this under the Context Clash step, at the same indentation as `uses`:

```yaml
        with:
          fail-on: strong
```

`strong` stops on the clearest matches, such as "always use pnpm" against "requires yarn". `any` stops on every finding. Both also stop when the status is not `complete`.

<a name="compare-two-snapshots"></a>
## Coming in the next release

You can use these today from the source:

- Find everyday wording, such as "Use pnpm." against "Use yarn." The [single file](../README.md#try-it-on-your-project) already does.
- [Show only new conflicts](compare-snapshots.md), and hide what was there before.
- [Check the files of 30 coding agents](agent-files.md), such as Cline, Kiro and Roo Code.
- [Show findings in GitHub code scanning](sarif.md) as alerts beside the code.

## Keep it safe

- Keep `on: pull_request`. Do not use `pull_request_target`, and give this job no secrets.
- Do not use `uses: ./`. It would run code from the pull request.
- Want a fixed version? Replace `v0.4.0` with the full commit of the [release](https://github.com/aditi-p31/context-clash/releases/tag/v0.4.0).
- Everyone who can see the workflow run can see the file names. If they are private, use the [pre-commit hook](install.md#optional-pre-commit-hook), which prints only counts.

**More:** [all outputs, examples and what the job can reveal](action-details.md)
