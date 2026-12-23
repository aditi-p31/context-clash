# Context Clash v0.2.2 evaluation

For edits to long guides, start with [change lookup](../docs/reference.md#review-your-changes). On 20 new simulated conflicts it returned the intended line first 17 times and within the first three 19 times. Automatic review flagged three. The distinction matters when deciding whether to trust a quiet scan.

## Fresh edits on longer documents

The checker compared eight pairs of pinned public project guides. Each trial inserted one synthetic line at the start of one guide and left the other intact. There were two separate trials for each selected source line. One edit conflicted with the source instruction and the other was compatible. The cases were generated separately and locked before the detector ran on them. They have intended answers, without independent human adjudication.

Four projects supplied additional lines distinct from earlier development examples. Four additional projects were new to this evaluation. The [first manifest](novel-guide-edits.json) and [second manifest](unseen-project-edits.json) include revision URLs, file digests, target line numbers and invented edits. The original files stay with their respective projects.

| Trial | Conflicts | v0.2.1 automatic hits | v0.2.2 automatic hits | v0.2.2 lookup rank 1 | v0.2.2 lookup top 3 |
| --- | ---: | ---: | ---: | ---: | ---: |
| New lines in four familiar projects | 12 | 0 | 0 | 10 | 11 |
| Four additional projects | 8 | 1 | 3 | 7 | 8 |
| Total | 20 | 1 | 3 | 17 | 19 |

Automatic review here combines the default rules with the optional semantic models. The default rules alone detected one of the 20. Both versions left all 20 compatible edits unflagged. One unchanged project produced a pre-existing suggestion in both versions. There is no exhaustive ground truth for the original guides.

A hit must cite **both** the inserted line and the intended source line. A pre-existing finding elsewhere does not count. Neither version paired an insertion with an unintended line in an automatic alert. The earlier reader marked six of the 40 edited scans incomplete because of unrelated long paragraphs. The new reader completed all 40 under its eligibility and size limits.

The single-line ranker is unchanged. In separate temporary Git checkouts, `--related-since HEAD` automatically selected the edited instruction and reproduced the single-line lookup ranks in all 40 trials. Lookup also returned the intended counterpart in the top three for 17 of the 20 compatible edits. In all, it returned 108 suggestions for 40 edits. A reader still needs to determine whether the two passages apply in the same circumstances and can both be followed.

These small, balanced exercises test artificial changes in real documents. They do not measure how often natural conflicts arise, the precision a maintainer can expect, or adoption by the source projects.

## Development and regression checks

The following examples informed development. The detector's logic was fixed before running the fresh edits above. The separate study test split of 149 pairs was excluded throughout.

| Exercise | Setting | Conflict pairs found | Compatible pairs flagged |
| --- | --- | ---: | ---: |
| 92 research development pairs from 51 repositories | Default or semantic | 15/15 | 0/77 |
| [48 synthetic pairs](contrast-48.json) | Default | 3/24 | 0/24 |
| Same 48 | Semantic | 14/24 | 1/24 |
| [60 synthetic pairs](semantic-60.json) | Default | 4/30 | 0/30 |
| Same 60 | Semantic | 22/30 | 1/30 |
| [Original eight edits](guide-edits.json) | Default or semantic | 4/4 | 0/4 |

The [v0.2.1 build](semantic-v0.2.1.md) already flagged all 15 positive research pairs, with evidence for 16 of 21 individual conflict occurrences. A check of the new source lines against the development adjudication adds five occurrences. Differences in translation catalog formats and tenant filter columns each recur in two file pairs from one repository. A Python setup discrepancy accounts for the fifth. Counting repeated occurrences across pairs gives 21/21 on these development examples. No additional semantic suggestion was needed.

On the 60 synthetic pairs, semantic review improved from 19 hits and four false alarms to 22 hits and one false alarm. The remaining false alarm treats including a request identifier as incompatible with excluding customer names and email addresses. On the 48-pair exercise, the remaining false alarm concerns different conditions for a changelog edit. These examples illustrate the importance of checking both the object of the rule and the circumstances in which it applies.

## Reproduce

Use the [model setup](../docs/reference.md#look-up-a-line-or-compare-meaning) and Python 3.12 from the repository root in a fresh shell. Scores were obtained with the pinned CPU dependencies on Apple silicon. Scores near a cutoff can vary by platform. The [checker](../downloads/v0.2.2/context-clash-review.pyz) has SHA-256 `b42714b0ad17bf0e95238ae511fbc69604ee03ea1f52245d83570a7b66e8f0f8`.

For each suite, save the two original files for every project from its linked manifest under `guides/owner/project/`, keeping the original filenames. Use raw file bytes from the pinned commits. The evaluator verifies digests before making any edits in memory. It emits each trial's match status and lookup rank. Remove the optional model argument from the short synthetic commands to run rules alone.

```sh
PY=.venv-semantic/bin/python
MODELS="$HOME/.context-clash-models"
"$PY" -m benchmarks.evaluate_guide_edits --guides guides --semantic "$MODELS" --suite new-lines
"$PY" -m benchmarks.evaluate_guide_edits --guides guides --semantic "$MODELS" --suite new-projects
"$PY" -m benchmarks.evaluate_guide_edits --guides guides --semantic "$MODELS" --suite original
"$PY" -m benchmarks.evaluate_semantic --semantic "$MODELS" --details
"$PY" -m benchmarks.evaluate_contrast --semantic "$MODELS" --details
```

For comparison, use the same manifests with the previous build. For the 92 development pairs, set `MANIFEST` and `LABELS` using the [reconstruction steps](development-v0.2.md#reproduce-the-checks). The public evaluator computes pair-level results and validates quoted lines. Occurrence-level review used the original adjudication records and is separate from this script.

```sh
PYTHONPATH="$PWD/downloads/v0.2.1/context-clash-review.pyz:$PWD" "$PY" -P -m benchmarks.evaluate_guide_edits --guides guides --semantic "$MODELS" --suite new-projects
"$PY" -m benchmarks.evaluate_dev --manifest "$MANIFEST" --labels "$LABELS" --details
"$PY" -m benchmarks.evaluate_dev --manifest "$MANIFEST" --labels "$LABELS" --semantic "$MODELS" --details
```
