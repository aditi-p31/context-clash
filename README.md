# Context Clash

Review the instructions different coding tools will find in the same repository. Context Clash puts each pair of files side by side, numbers the source lines, and highlights two explicit patterns: a command one file requires and another forbids, or competing package-manager requirements. The report includes pairs with zero matches so a maintainer can read the instructions in context.

[Read the SAC 2027 paper](https://arxiv.org/abs/2612.00485) · [Browse the benchmark](https://huggingface.co/datasets/aditiPatodiya/context-clash-instruction-conflicts) · [Score a detector](#evaluate-another-detector) · [Download the replication package](https://doi.org/10.5281/zenodo.24599998) · [Cite the paper or software](#citation)

## Review a repository

Download [context-clash-review.pyz](https://github.com/aditi-p31/context-clash/raw/refs/heads/main/downloads/v0.1.0/context-clash-review.pyz) and run it with Python 3.8 or later. It runs offline and uses the Python standard library.

```sh
python3 context-clash-review.pyz /path/to/your/repo --html review.html
```

Open `review.html` in your browser. Pick a pair, follow either line link to the underlying text, and decide whether the instructions apply to the same task. Two different commands can both be correct when they target different platforms, directories or stages of a build. The HTML file contains the complete selected documents, so keep a report generated from private files local.

To try the supplied example from a source checkout:

```sh
git clone https://github.com/aditi-p31/context-clash.git
cd context-clash
python3 context_clash_review.py examples/demo --html demo.html
```

The example’s `AGENTS.md` directs the agent to run `python -m pytest`. Line 4 of its Copilot file forbids precisely that command. A second suggestion highlights pnpm versus Yarn on line 3 of both files. [Example inputs](examples/demo) · [Download the example report](https://github.com/aditi-p31/context-clash/raw/refs/heads/main/downloads/v0.1.0/context-clash-demo.html)

### Files and output

The reader uses one file per supported tool family: `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.github/copilot-instructions.md`, and `.cursorrules`. It also recognizes `.claude/CLAUDE.md` and `.gemini/GEMINI.md` when the corresponding root file is absent. Nested directory policies and modern Cursor `.mdc` files are outside this version’s scope.

The terminal output lists the pairs examined. Pass `--format json` for relative paths, exact line numbers, matched text and skipped files. An HTML export requires a new output filename. Review candidates leave the exit status at zero. An input or output error returns a nonzero status.

## What the checker catches

The paper evaluated three research screeners. This companion adds two hand-written rules after the study. **On the public development set, these rules flagged 0 of 92 pairs, missing all 15 adjudicated conflicts.** There were zero false positives and 77 true negatives. Precision is undefined because there were no alerts. The synthetic example illustrates the rules’ behavior. The side-by-side view is available for every supported pair, including every miss. A clean scan provides no assurance that the files agree.

To reproduce the development check, reconstruct the inputs using the instructions in the [archived replication package](https://doi.org/10.5281/zenodo.24599998). From this repository, supply the reconstructed manifest and archived gold file:

```sh
python3 -m benchmarks.evaluate_dev \
  --manifest /path/to/replication/reproduced/inputs/development.csv \
  --labels /path/to/replication/data/release/generated/labels/gold_pair_conflicts.csv
```

## Evaluate another detector

**Try the published NLI predictions first.** Download and unzip the [versioned replication package](https://zenodo.org/records/24599998/files/context-clash-replication.zip?download=1). Save the [example predictions CSV](https://github.com/aditi-p31/context-clash/raw/refs/heads/main/examples/benchmark/nli_predictions.csv) beside its `pyproject.toml`. From that directory, with Python 3.11+ and uv, run:

```sh
uv sync --frozen --extra analysis
uv run --no-sync python scripts/score_predictions.py \
  --predictions nli_predictions.csv --output nli_metrics.json
```

The example should give AUROC **0.736** and average precision **0.275**. In the paper’s exploratory ranking analysis, the top 37 pairs contain **13 of 23** held-out conflicts. The frozen binary decisions flag seven pairs, of which one is a conflict. The scorer reads saved predictions and archived labels locally, so you can reproduce these results without downloading the original instruction files or rerunning paid extraction.

**Score your own detector.** The package’s “Score your detector” instructions reconstruct the original files from the frozen upstream archive. Choose the method and any alert threshold on the 92 development pairs. Score the 149 test pairs from 77 other repositories, then supply a CSV with one `pair_id,score` row per test pair. Higher scores indicate stronger evidence of conflict. To score binary alerts, also supply your own `predicted` column or pass a development-set cutoff with `--threshold`. Run the command above with your input and output filenames.

**Example data credit.** The CSV reproduces Aditi Patodiya’s held-out NLI rows from `rq2_file_pair_predictions.csv`. It retains the pair IDs, renames `conflict_probability` to `score` and `predicted_conflict` to `predicted`, and omits the other columns, including the labels. The example data are licensed under CC BY 4.0. [Benchmark DOI](https://doi.org/10.5281/zenodo.24599998) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

## Citation

For findings about cross-tool conflicts, cite **Aditi Patodiya, “Context Clash: Prevalence and Limits of Lightweight Detectors for Cross-Tool Coding-Agent Instruction Conflicts,” accepted at ACM SAC 2027**. GitHub’s **Cite this repository** button offers the paper citation. [ACM DOI](https://doi.org/10.1145/3863959.3873216) · [Open preprint](https://arxiv.org/abs/2612.00485)

If you use this checker, cite **Aditi Patodiya (2026), Context Clash review tool, v0.1.0** and link to the release. If you use the human labels, splits or frozen scores, cite the archived benchmark. The BibTeX file includes separate entries for all three. [Software release](https://github.com/aditi-p31/context-clash/releases/tag/v0.1.0) · [Dataset DOI](https://doi.org/10.5281/zenodo.24599998) · [Copy BibTeX](CITATIONS.bib)

Maintainers can [report a review outcome](https://github.com/aditi-p31/context-clash/issues/new?template=review-outcome.md) with a public example of a missed conflict, a legitimate difference, or a documentation change prompted by the comparison.

## Development

```sh
python3 -m unittest discover -s tests
```

The checker is [MIT licensed](LICENSE). The archived benchmark data and codebook use CC BY 4.0. Instruction files reviewed by the checker retain their own licenses.
