# Context Clash

**Your `AGENTS.md` says "use pnpm". Your `CLAUDE.md` says "use yarn". Context Clash finds the contradiction before your coding agent does.**

Run this in your project folder:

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

With uv you need no install: `uvx context-clash .` Or [try it in your browser](https://huggingface.co/spaces/aditiPatodiya/context-clash).

**Only one guide?** `context-clash . --missing-files` lists files that a guide or skill names but your project does not have, with the likely right name.

## Use it where you need it

| You want to | Do this |
|---|---|
| Check if the project guides fit in a subdirectory | [`context-clash . --codex-budget src`](https://github.com/aditi-p31/context-clash/blob/main/docs/reference.md#will-the-full-codex-guide-fit-in-a-subdirectory) |
| Get a report you can click through | add `--html review.html` |
| Check only the agents you use | add [`--agents cline,codex`](https://github.com/aditi-p31/context-clash/blob/main/docs/agent-files.md) |
| Check every pull request | use the [GitHub Action](https://github.com/aditi-p31/context-clash/blob/main/docs/action.md) |
| Check before each commit | use the [pre-commit hook](https://github.com/aditi-p31/context-clash/blob/main/docs/install.md#optional-pre-commit-hook) |
| Show conflicts as alerts in GitHub or GitLab | [write a code scanning file](https://github.com/aditi-p31/context-clash/blob/main/docs/sarif.md) |
| Fail a build on a finding marked `strong` | add `--fail-on strong` |

It reads `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, GitHub Copilot instructions, Cursor rules, and the rule files of [30 coding agents](https://github.com/aditi-p31/context-clash/blob/main/docs/agent-files.md) such as Cline, Kiro and Roo Code.

The command checks all supported guides by default. The hook and the default Action cover the original five families. Follow the [advisory workflow](https://github.com/aditi-p31/context-clash/blob/main/docs/action.md) to check all supported agents on pull requests.

## Good to know

- **It works offline.** Nothing is uploaded, and no command from your guides is ever run. It needs Python 3.8 or newer and no other package.
- **It finds clear rules best,** such as "use pnpm" or "never run npm test". A quiet result does not prove that your guides agree. ([How well does it work?](https://github.com/aditi-p31/context-clash/blob/main/docs/reference.md#how-well-does-it-work))
- **You decide.** Two different rules can both be right, for example for a web app and a mobile app.

**More:** [front page](https://github.com/aditi-p31/context-clash) · [all options and limits](https://github.com/aditi-p31/context-clash/blob/main/docs/reference.md) · [tell us about a missed conflict or a false alarm](https://github.com/aditi-p31/context-clash/issues/new?template=review-outcome.md)

From the study "Context Clash: Prevalence and Limits of Lightweight Detectors for Cross-Tool Coding-Agent Instruction Conflicts" by Aditi Patodiya, accepted at ACM SAC 2027: [read the paper](https://arxiv.org/abs/2612.00485) · [cite it](https://github.com/aditi-p31/context-clash/blob/main/CITATIONS.bib). MIT License.
