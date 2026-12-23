# What semantic review adds in v0.2.1

If you are changing a specific instruction, start with line lookup. If you are reviewing a small pair of guides, automatic semantic suggestions can help you notice contradictory wording. Neither mode certifies consistency.

The [packaged checker](../downloads/v0.2.1/context-clash-review.pyz) supplements the original study. The paper’s 149 held-out pairs were excluded from development and evaluation of this checker.

## A fresh test of short instructions

Each of the [60 synthetic pairs](semantic-60.json) has an intended answer and a rationale. The examples were generated separately from the implementation. The automatic detector and its thresholds were fixed before the first run. The later addition of line lookup left the original decisions unchanged. The first half uses ordinary prose and the other half uses Markdown or code. Each half contains 15 conflicting and 15 compatible pairs.

| Setting | Conflicts found | Compatible pairs flagged | Precision | Recall |
| --- | ---: | ---: | ---: | ---: |
| Default rules | 0/30 | 0/30 | Undefined | 0% |
| Rules with `--broad` | 2/30 | 0/30 | 100% | 6.7% |
| Rules with `--semantic` | 19/30 | 4/30 | 82.6% | 63.3% |

Semantic review found 10 of 15 conflicts in prose and 9 of 15 in Markdown. It flagged two compatible pairs in each group. The false alarms involved opaque identifiers versus personal details, cleanup after different build outcomes, an environment variable versus its fallback, and installing dependencies without changing a lockfile. These examples illustrate why the reviewer should establish whether both rules apply under the same conditions.

The answers reflect how the examples were constructed. They did not receive the independent human annotation used in the study. Half the examples were deliberately positive, so these precision figures cannot be transferred to a typical repository.

## Edits to longer guides

For a small integration check, eight real files were pinned from four public projects. The two guides in each project can cross-reference one another. No automatic alerts appeared on the original files. These guides have no complete reference labels, so that result says nothing about their underlying conflict rate.

Two edits per project were tried independently in memory. One contradicted an existing instruction in the other guide. One added a compatible clarification. Matching required an alert or a retrieval result to point to both the inserted line and the intended original line.

| Project snapshot | Topic | Automatic conflict alerts on the two edits | Counterpart rank for conflict / clarification |
| --- | --- | ---: | ---: |
| [open-claude-ui](https://github.com/Caho1/open-claude-ui/tree/c89e1b38cfe49412964b567f762ced95b82ab3a7) | Font files | 0 | 1 / 1 |
| [Videohub](https://github.com/TensaikunYT/Videohub/tree/0b42d672a251ceab7513bc05cc7b6f9f803b9ce8) | UI imports | 0 | 1 / 1 |
| [haben](https://github.com/Speicherstadt/haben/tree/c958eb0a5778f6386b33b00bb79401f07cbf7498) | Language for comments | 0 | 1 / 1 |
| [agentes-chat](https://github.com/agentes-chat/agentes-chat/tree/0e5307b867fb8eda0aadd5a5d390de1719d611f5) | Committed migrations | 0 | 1 / 1 |

**Automatic review missed all four inserted conflicts.** One project, agentes-chat, exceeded the automatic scan’s 4,096-character line limit on two other lines. Its automatic reports carried an incomplete status. Those lines were within the lookup reader’s longer limit.

The observed misses motivated `--focus`. It found the intended counterpart first in all eight trials, including each compatible clarification. This is a demonstration of retrieval on examples used to design the feature. Ranking a relevant line first leaves the conflict decision to the reader. The edits are synthetic and make no claim about an actual project defect or adoption by its maintainers.

## Development checks

On the 92 development pairs from 51 repositories, v0.2.1 returned the same 16 default findings as the [earlier checker](development-v0.2.md). The optional semantic pass scored 156 passage comparisons without adding a finding. Both modes identified 15 of 15 positive pairs and flagged none of the 77 compatible pairs. Their source lines explained 16 of 21 individual conflict occurrences. The rules and semantic filters were tuned on these examples.

The [previous 48-case exercise](contrast-48.json) also informed semantic development. On this set, the revised default rules found 2 of 24 positives with zero false alarms. Broad review found 6 with one false alarm. Semantic review found 13 with two false alarms.

## How it works

The reader removes comments and skips quoted or historical examples. It uses simple file selectors, directory boundaries and explicit scope qualifiers to narrow comparisons. The rule engine also recognizes direct prohibitions in list headings.

Optional semantic review embeds eligible passages with [MiniLM](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41). As the pool of possible combinations increases, the minimum cosine similarity rises from 0.50 to 0.61 and then 0.70 to reduce unrelated matches. At most six comparisons per pair reach [DeBERTa NLI](https://huggingface.co/cross-encoder/nli-deberta-v3-small/tree/fa2804872c3b4bd748f38c0185cc85775361e735), which scores both orderings. The [selection code](../clash_semantic.py) retains up to two additional suggestions per pair. These cutoffs can hide genuine conflicts in long guides.

Line lookup searches from a user-selected line. It ranks up to three related lines across overlapping guides with cosine similarity of at least 0.30. It omits the contradiction filter and can return agreement. It splits long paragraphs into shorter windows and reports the original physical line number.

## Reproduce

To run the prior reader, use the archived checker first on the import path in a fresh shell. Follow the [model setup instructions](../docs/reference.md#look-up-a-line-or-compare-meaning) from the checkout root. The tested configuration used Python 3.12 on Apple silicon, CPU inference and the [pinned dependencies](../requirements-semantic.txt). Quantized model scores may vary across runtime versions and hardware. The model files come from the pinned upstream repositories during explicit setup and are excluded from the program archive.

```sh
PY=.venv-semantic/bin/python
export PYTHONPATH="$PWD/downloads/v0.2.1/context-clash-review.pyz:$PWD"
MODELS="$HOME/.context-clash-models"
"$PY" -P -m benchmarks.evaluate_semantic
"$PY" -P -m benchmarks.evaluate_semantic --broad
"$PY" -P -m benchmarks.evaluate_semantic --semantic "$MODELS" --details
"$PY" -P -m benchmarks.evaluate_contrast --semantic "$MODELS"
```

For the 92 research pairs, use the same `MANIFEST` and `LABELS` variables as in the [development reproduction steps](development-v0.2.md#reproduce-the-checks).

```sh
"$PY" -P -m benchmarks.evaluate_dev --manifest "$MANIFEST" --labels "$LABELS" --semantic "$MODELS" --details
```

For the four project trials, the [edit manifest](guide-edits.json) contains links to the exact revisions, the SHA-256 digests of the guides and the eight insertions. Save each original guide under `guides/owner/project/` using the original filename. The replay verifies the files and makes its changes in memory. Each source project retains its own terms.

```sh
"$PY" -P -m benchmarks.evaluate_guide_edits --guides guides --semantic "$MODELS"
```

The SHA-256 of the v0.2.1 checker is `6e0699bb5317c31bc35a63424aa9d6424e4d49e536c1383e67fae301178180bd`.
