# Context Clash v0.2.0 evaluation

The checker found at least one real issue in each positive development pair. It still missed five individual conflicts and most of the conflicts in a fresh synthetic test. A reviewer should read the surrounding instructions even when the report shows no findings.

This evaluation covers the companion checker built after the SAC study. The study's 149 held-out pairs were left out. The published scorecard remains a comparison of the original research methods.

## Development results

The development split contains 92 file pairs from 51 repositories. A pair counts as flagged when it produces at least one finding. All underlying file bytes, manifest entries, candidate paths and exact evidence lines were checked. The input is the two original guides for each pair. Repository discovery, Git filtering and package inspection are separate features.

| Version and setting | True positives | False positives | False negatives | True negatives | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.1.0 | 0 | 0 | 15 | 77 | undefined | 0% | 0% |
| v0.2.0 default | 15 | 0 | 0 | 77 | 100% | 100% | 100% |
| v0.2.0 including related prose | 15 | 5 | 0 | 72 | 75% | 100% | 85.7% |

**These are in-sample results.** The examples and labels informed the rules. Several file pairs share repositories and instructions. None of the 16 default findings met the strong tier. Using only strong matches to stop a build would miss all 15 positive pairs. The optional broad setting adds five compatible pairs to the review queue here.

### Which individual conflicts did the lines explain?

A separate comparison of the two highlighted lines with the adjudication records matched 16 of 21 recorded conflict occurrences (76.2%). Twelve positive pairs had complete coverage. The other three had a valid alert and at least one additional issue the checker missed.

| Type of evidence | Matched occurrences |
| --- | ---: |
| Package script names | 4 |
| Task runners | 3 |
| Framework or toolchain | 3 |
| Runtime requirements | 2 |
| Branch policy, validation, naming prefix and file destination | 1 each |

Two pairs from the same project each had an additional disagreement about a query column and another about localization file formats. The fifth miss concerned Python dependency installation versus synchronization. Occurrences count within each pair, so a repeated instruction can contribute to more than one miss.

The evaluation command below reproduces **pair counts**. Its `--details` option lists pair identifiers, rule names, tiers and line numbers without source text. Rechecking the occurrence count requires comparing those lines with the recorded conflicts. A pair label alone cannot establish that a particular alert explains the conflict.

## Separate synthetic stress test

The [48 synthetic cases](contrast-48.json) were written independently of the checker implementation. The expected answers came from the example construction and did not undergo the study’s human adjudication procedure. The v0.2.0 package was fixed before this set was first scored. Earlier synthetic exercises used for rule development are excluded from this table.

| Version and setting | Conflicts found out of 24 | Compatible pairs flagged out of 24 | Precision | Recall |
| --- | ---: | ---: | ---: | ---: |
| v0.1.0 | 0 | 0 | undefined | 0% |
| v0.2.0 default | 2 | 1 | 66.7% | 8.3% |
| v0.2.0 including related prose | 6 | 2 | 75% | 25% |

Each half includes 12 conflicts and 12 compatible pairs. In the half with code snippets, default rules found two conflicts and the broad option found five. In the prose-only half, default rules found none and broad review found one. The sample is small and deliberately balanced. Its precision does not predict precision at a typical project's conflict rate.

The strong alert in case 33 illustrates why a human still has to check the actor. A release script cannot push, while a person may push after it finishes. Broad mode additionally flagged case 10, where generating files complies with a prohibition on hand edits. Misses included unchanged migrations, version-field syntax and mandatory versus prohibited formatter flags.

Earlier trials also exposed large wording effects. Successive prototypes initially recovered 10 of 15, 4 of 16 and 0 of 20 synthetic conflicts on three different exercises. Those examples then informed implementation. Their scores cannot measure generalization or be pooled with the final test. The published 48 examples can now serve as regression cases for later versions.

## Reproduce the checks

Use Python 3.8 or later in the root of this checkout. Select the archived checker to reproduce the original results. The synthetic exercise needs no downloads.

```sh
python3 -c 'import sys; sys.path.insert(0,"downloads/v0.2.0/context-clash-review.pyz"); from benchmarks.evaluate_contrast import main; main()' --details
python3 -c 'import sys; sys.path.insert(0,"downloads/v0.2.0/context-clash-review.pyz"); from benchmarks.evaluate_contrast import main; main()' --broad --details
python3 -c 'import sys; sys.path.insert(0,"downloads/v0.1.0/context-clash-review.pyz"); from benchmarks.evaluate_contrast import main; main()'
```

For the research split, follow the source reconstruction instructions in the [archived replication package](https://doi.org/10.5281/zenodo.24599998). Set `PACKAGE` to its extracted directory. Use the reconstructed development manifest, keeping the relative files tree intact.

```sh
PACKAGE=/path/to/replication
MANIFEST="$PACKAGE/reproduced/inputs/development.csv"
LABELS="$PACKAGE/data/release/generated/labels/gold_pair_conflicts.csv"
python3 -c 'import sys; sys.path.insert(0,"downloads/v0.2.0/context-clash-review.pyz"); from benchmarks.evaluate_dev import main; main()' --manifest "$MANIFEST" --labels "$LABELS" --details
python3 -c 'import sys; sys.path.insert(0,"downloads/v0.2.0/context-clash-review.pyz"); from benchmarks.evaluate_dev import main; main()' --manifest "$MANIFEST" --labels "$LABELS" --broad
python3 -c 'import sys; sys.path.insert(0,"downloads/v0.1.0/context-clash-review.pyz"); from benchmarks.evaluate_dev import main; main()' --manifest "$MANIFEST" --labels "$LABELS"
```

The evaluator validates SHA-256 digests and scores only IDs from the development manifest. No model calls or network connections are needed for scoring. Run `python3 -m unittest discover -s tests` to check the current program against the source and exercise the example report.

| File | SHA-256 |
| --- | --- |
| [v0.1.0 checker](../downloads/v0.1.0/context-clash-review.pyz) | `1c374c285ed23efe97edac996999cdf691fd8534e24eb7a2be57588fa3f3a8b7` |
| [v0.2.0 checker](../downloads/v0.2.0/context-clash-review.pyz) | `c2b33067ba173d8722a3fa9add82511a7a1aacf5f3502ff4d3303ef0f5ffac2e` |
| [Synthetic examples](contrast-48.json) | `440ed9042af6ba01f7373f1ff720a3bb1e3568d4d394c32213b0e37f0a8936ba` |
