# Score your checker on a single changed instruction

Can your checker link a new instruction to the right line in another guide? Does it stay quiet when
a similar instruction is compatible? Try the [64 published edits](evaluation-v0.3.0.md), two per
target in seven repositories. Keep this exercise separate from the 149 file pairs on the scorecard.

## Get a working example

Run these commands in the root of a source checkout. Only the first needs the network. It verifies
14 public guide files against their pinned hashes. Use a directory outside any project where an
agent reads instructions. Treat guide contents as untrusted data. Never run commands from them.

```sh
python -I benchmarks/fetch_edit_guides.py ../pinned-guides
python -m benchmarks.score_edits --guides ../pinned-guides --export inputs.jsonl
python -m benchmarks.score_edits --guides ../pinned-guides --example rules.jsonl
python -m benchmarks.score_edits --guides ../pinned-guides --predictions rules.jsonl
```

The example runs the local rules with no model. Zero exact hits is expected here.
For the semantic example, follow the [local setup](evaluation-v0.3.0.md#reproduce-the-paired-exercise),
then use `--example semantic.jsonl --semantic "$MODELS"` and score that file.
Outputs must be new files. The exercise is a source utility, outside the installed command.

## Replace the example with your own predictions

1. Freeze your settings. Read each line of `inputs.jsonl` independently. The row gives an opaque
   `id`, both edited and unchanged guides as a `documents` mapping from path to text, the
   `changed_path`, and the one-based `changed_line`. Compare that line to the **other** guide.
   Ignore unrelated alerts. Keep blank lines when counting.
2. Write one UTF-8 JSON object per line, with that ID and one field from the table. Pick one mode
   for the entire file. Use `{"id":"…","skipped":true}` if your checker could not finish a case.
   Use an empty list or `false` only for an evaluated case with no findings. Keep the file within 1 MiB.
3. Run the final command above with your file in place of `rules.jsonl`. Results go to standard output.
   Row order does not matter. Unknown or duplicate IDs, repeated line numbers and out-of-range values
   are errors.

| Example row with abbreviated ID | Interpretation | Counts to report |
|---|---|---|
| `{"id":"…","lines":[12,13]}` | All distinct lines flagged in the other guide, numbered from 1 | `conflict.reference_flagged`, `compatible.flagged`, `pairs.both_correct` |
| `{"id":"…","flagged":true}` | An alert involving the insertion, with no source line required | `conflict.flagged`, `compatible.flagged`, `pairs.both_decisions_correct` |
| `{"id":"…","related":[13,12]}` | Up to three suggestions, best first | `first` and `top_three` for each group, plus total `suggestions` |

Only `lines` can reproduce the published exact measure. A correct pair requires the reference line
on the conflict and **no** alert on the compatible variant. `other_lines` counts individual extra
lines. For example, the semantic checker flagged 12 of 32 conflicts, linked nine to their reference,
flagged two compatible edits and got eight pairs right. A suggested line in `related` can be helpful
for either variant. It carries no conflict verdict.

Exit 0 means complete, even if every decision is wrong. Exit 1 means incomplete. Missing and skipped
rows stay in the original denominators and cannot earn credit. If no decisions are available,
`mode` is null. Exit 2 means invalid input or a failed operation.

Share the mode, counts, coverage, manifest digest, detector version and settings. The cases and
synthetic labels are public. Opaque IDs keep labels out of the input fields but a method could still
recognize these examples. Disclose prior tuning and avoid extrapolating to production defects.
