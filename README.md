# Context Clash

**Your `AGENTS.md` says pnpm. Your Copilot instructions say yarn. Context Clash finds the contradiction before your coding agent does.**

Each AI coding tool reads its own guide, and the guides drift apart. In our study of public repositories, about one in five with guides for several tools had instructions that contradict each other.

## Try it on your project

You need Python 3.8 or newer. There is one file to download and nothing to set up:

```sh
curl -LO https://github.com/aditi-p31/context-clash/raw/refs/tags/v0.4.0/downloads/v0.4.0/context-clash-review.pyz
python3 context-clash-review.pyz /path/to/project
```

You see both lines, side by side:

```
[strong / exclusive-package-manager] The guides specify different JavaScript managers (yarn and pnpm).
  .github/copilot-instructions.md:3  This project requires yarn.
  AGENTS.md:3  Always use pnpm for dependencies.
  Check: Check the packageManager field, lockfile and package boundaries.
```

Or [try it in your browser](https://huggingface.co/spaces/aditiPatodiya/context-clash) first.

## Use it where you need it

| You want to | Do this |
|---|---|
| Get a report you can click through | add `--html review.html` |
| Check every pull request | use the [GitHub Action](docs/action.md) |
| Check before each commit | use the [pre-commit hook](docs/install.md#optional-pre-commit-hook) |
| Install it as a command | [uv or pipx](docs/install.md) |
| See which guides each tool really loads | [check guide coverage](docs/reference.md#check-which-guides-load) |
| Fail a build on a clear conflict | add `--fail-on strong` |

It reads `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, GitHub Copilot instructions and Cursor rules, also in subfolders.

## Good to know

- **It works offline.** Nothing is uploaded, and no command from your guides is ever run.
- **It knows aliases.** If `test:ui` and `ui-test` run the same script in `package.json`, that is not a conflict.
- **It finds clear contradictions, not all of them.** A quiet result does not prove that your guides agree. ([How well does it work?](docs/reference.md#how-well-does-it-work))
- **You decide.** Two different rules can both be right, for example for a web app and a mobile app.

**More:** [all options and limits](docs/reference.md) · [what the findings mean](docs/reference.md#interpret-the-findings) · [releases](https://github.com/aditi-p31/context-clash/releases) · [tell us about a missed conflict or a false alarm](https://github.com/aditi-p31/context-clash/issues/new?template=review-outcome.md)

## For researchers

The study is accepted at ACM SAC 2027: [paper](https://doi.org/10.1145/3863959.3873216) ([free preprint](https://arxiv.org/abs/2612.00485)) · [benchmark on Hugging Face](https://huggingface.co/datasets/aditiPatodiya/context-clash-instruction-conflicts) · [replication package](https://doi.org/10.5281/zenodo.24599998) · [test your own detector](docs/reference.md#evaluate-another-detector)

Please cite: Aditi Patodiya, "Context Clash: Prevalence and Limits of Lightweight Detectors for Cross-Tool Coding-Agent Instruction Conflicts," accepted at ACM SAC 2027. [Copy BibTeX](CITATIONS.bib)

The checker is [MIT licensed](LICENSE). The benchmark data and codebook use CC BY 4.0.
