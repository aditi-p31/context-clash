# Context Clash

**Your `AGENTS.md` says "use pnpm". Your `CLAUDE.md` says "use yarn". Context Clash finds the contradiction before your coding agent does.**

AI coding tools look for different guide files, and the guides drift apart. We studied public repositories with guides for two or more tools. In about one in five, the guides contradict each other.

## Try it on your project

You need Python 3.8 or newer. Run this in your project folder:

```sh
pip install context-clash
context-clash .
```

You see both lines together:

```
[review / package-manager] The guides name different JavaScript package managers (pnpm and yarn).
  AGENTS.md:3  Use pnpm.
  CLAUDE.md:3  Use yarn.
  Check: Check the packageManager field, lockfile and package boundaries.
```

With uv you need no install: `uvx context-clash .` Or [try it in your browser](https://huggingface.co/spaces/aditiPatodiya/context-clash) first.

## Only one guide? Find files that are gone

Files move, and guides keep the old name. This lists every file that a guide or skill names but your project does not have:

```sh
context-clash . --missing-files
```

```
AGENTS.md:12  scripts/builds.sh
  Did you mean scripts/build.sh?
```

## Use it where you need it

| You want to | Do this |
|---|---|
| Check if the project guides fit in a subdirectory | [`context-clash . --codex-budget src`](docs/reference.md#will-the-full-codex-guide-fit-in-a-subdirectory) |
| Get a report you can click through | add `--html review.html` |
| Ask your coding agent to find and fix it | [install the skill](docs/agent-skill.md) |
| Check every pull request | use the [GitHub Action](docs/action.md) |
| Stop a pull request that leaves an old file name in a guide | [add two lines to your CI](docs/action.md#fail-the-build-when-a-guide-names-a-file-that-is-gone) |
| Check before each commit | use the [pre-commit hook](docs/install.md#optional-pre-commit-hook) |
| Use uv, pipx or a single file | [see all ways to install](docs/install.md) |
| See if Claude Code or Codex may skip a guide | [check guide coverage](docs/reference.md#check-which-guides-load) |
| Fail a build on a finding marked `strong` | add `--fail-on strong` |
| Check only the agents you use | add [`--agents cline,codex`](docs/agent-files.md) |
| Show conflicts as alerts in GitHub or GitLab | [write a code scanning file](docs/sarif.md) |

It reads `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, GitHub Copilot instructions, Cursor rules, and the rule files of [30 coding agents](docs/agent-files.md) such as Cline, Kiro and Roo Code, also in subfolders.

The command checks all supported guides by default. The pre-commit hook and the default Action
cover the original five families. Start with [the advisory workflow](docs/action.md) to include
all supported agents on pull requests.

## Good to know

- **It works offline.** Nothing is uploaded, and no command from your guides is ever run.
- **It knows simple aliases.** If `test:ui` and `ui-test` have the same script text in `package.json`, that is not reported.
- **It finds clear rules best,** such as "use pnpm" or "never run npm test". A quiet result does not prove that your guides agree. ([How well does it work?](docs/reference.md#how-well-does-it-work))
- **You decide.** Two different rules can both be right, for example for a web app and a mobile app.

**More:** [all options and limits](docs/reference.md) · [what the findings mean](docs/reference.md#interpret-the-findings) · [what changed](CHANGELOG.md) · [tell us about a missed conflict or a false alarm](https://github.com/aditi-p31/context-clash/issues/new?template=review-outcome.md)

## For researchers

The study is accepted at ACM SAC 2027: [read the paper](https://arxiv.org/abs/2612.00485) · [benchmark on Hugging Face](https://huggingface.co/datasets/aditiPatodiya/context-clash-instruction-conflicts) · [replication package](https://doi.org/10.5281/zenodo.24599998) · [test your own detector](docs/reference.md#evaluate-another-detector)

Please cite: Aditi Patodiya, "Context Clash: Prevalence and Limits of Lightweight Detectors for Cross-Tool Coding-Agent Instruction Conflicts," accepted at ACM SAC 2027. [Copy BibTeX](CITATIONS.bib)

The checker is [MIT licensed](LICENSE). The benchmark data and codebook use CC BY 4.0.
