# Can a checker catch a conflict when someone edits a guide?

On 32 simulated conflicting edits, the checker linked the new instruction to the right source line **nine times** when given the changed lines and **once** when reviewing whole guides. The extra coverage came with a cost. Edit review also flagged two compatible edits. Use it to find lines to inspect, and keep reading a change even if the checker is quiet.

[Inspect the 64 edits](paired-guide-edits.json) · [View every result](paired-guide-results.json) · [Try edit review](../docs/reference.md#review-your-changes)

## What changed

A short edit can be easy to miss when two long guides cover similar ground. Both modes use the same rules and local models. Whole-guide review runs on the current pair. Edit review concentrates the rule matches on changed lines and also checks the nearest eligible passage for each edited instruction. It separates possible conflicts from suggestions to read related lines. Only possible conflicts count here.

| Context | Target lines | Whole-guide hits | Edit review hits | Compatible edits flagged by edit review | Targets with both variants correct in edit review |
| --- | ---: | ---: | ---: | ---: | ---: |
| New lines in four previously used projects | 18 | 1 | 6 | 0 | 6 |
| Three projects new to the exercise | 14 | 0 | 3 | 2 | 2 |
| Total | 32 | 1 | 9 | 2 | 8 |

Whole-guide review flagged zero compatible edits and got both variants right for one target. Edit review also linked changed lines to three other source lines across the conflicting trials. Those extra links earn no credit. The counts include all trials. Neither mode reported an incomplete review.

**One instructive miss.** In one pair of edits, a developer is told either to use `std::map` or to replace it with `gtl::btree_map`. The checker flagged both. A reviewer has to check which direction the change goes.

## How to read the numbers

The [manifest](paired-guide-edits.json) pins two real public guides per project and gives one-based reference lines. For each target, a separate generation step produced one conflicting addition and one compatible addition about the same work. The cases were generated with AI, without access to detector outputs. The intended labels have no independent human adjudication. Each addition was inserted alone at the same position inside the other guide. The examples are synthetic and say nothing about defects in the upstream projects.

An exact hit links the inserted line to the specified target line. For the compatible variant, **any** alert touching the inserted line counts against the checker. A paired success requires an exact hit on the conflict and silence on its compatible counterpart. In the [results](paired-guide-results.json), `index` starts at zero within the project's edits. `others` counts distinct additional line pairs involving the insertion.

The projects were selected for useful, distinct guides. Two of the new projects share a guide and some boilerplate. Treat the trials as related examples. The first detector build was frozen before these examples were scored. A later code review corrected duplicate-line handling and incomplete report coverage. Replaying the final build produced identical per-case results. No thresholds were selected on this exercise.

## Earlier exercises

The 40 [previously published edits](evaluation-v0.2.2.md) are useful regression cases. Whole-guide review found 3 of their 20 conflicts and edit review found 10. Both left the 20 compatible edits unflagged. These examples informed development.

Both the default and semantic checks on the [development split](development-v0.2.md) flagged all 15 positive file pairs and none of the 77 compatible pairs, with 21 findings. That task asks whether a file pair contains a possible conflict anywhere. It does not require finding a specific inserted line. The paper's 149 held-out pairs were kept out of this release evaluation.

## Reproduce the paired exercise

Use the v0.3.0 checkout and the [Python 3.12 model setup](../docs/reference.md#look-up-a-line-or-compare-meaning). From the same shell, run the following commands. The first downloads only the 14 pinned public files from GitHub. It verifies SHA-256 digests, checks existing files and refuses to overwrite them. Keep the destination outside your own project.

```sh
"$PY" -I benchmarks/fetch_edit_guides.py guides
"$PY" -m benchmarks.evaluate_edits --guides guides --semantic "$MODELS" --suite mid-file > results.json
diff -u benchmarks/paired-guide-results.json results.json
```

The [evaluator](evaluate_edits.py) verifies the original guides, makes each edit in memory and checks the reported source lines. Model scores near a threshold can vary with the platform. The release checks used the CPU dependencies in [requirements-semantic.txt](../requirements-semantic.txt). The earlier suites use `new-lines`, `new-projects` and `original` with the [earlier guide files](evaluation-v0.2.2.md).

SHA-256 of the [standalone checker](../downloads/v0.3.0/context-clash-review.pyz) is `ebf82dd018212d96428cf1726c623b216db50da4919cbc9f1190db15cecdd646`.
