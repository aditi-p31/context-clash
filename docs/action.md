# Review coding-agent instructions on pull requests

Context Clash compares the guides in the checked-out tree, including unchanged guides. The job summary shows which lines to read together. A separate section points out generated blocks and potential gaps in which guides a tool loads. A candidate can predate the pull request, and a quiet review can miss a conflict.

## See the action on four examples

Open the [example runs](https://github.com/aditi-p31/context-clash/actions/workflows/check-action.yml) and select a run to see the summaries. The [workflow](../.github/workflows/check-action.yml) runs v0.3.0 on synthetic files in an empty workspace. That release predates the `coverage_notes` output and two-checkout mode. It requests no repository permissions and never executes an npm script. The table describes conflict candidates only.

| Instructions | What changes | Expected result |
| --- | --- | --- |
| Two guides name different UI test commands | Only one script exists | Review the missing script |
| The same guides | Both names now run the same script | No candidate |
| Require `npm run lint` and prohibit `npm run release` | The scripts have different names and bodies | No candidate |
| Keep the first rule and prohibit `npm run lint` | The rules now address the same command | One strong finding |

The [interactive example](https://aditi-p31.github.io/context-clash/demo.html) lets you switch between the first two cases. The workflow verifies the reported counts and coverage for all four.

## Add the check

Save this as `.github/workflows/context-clash.yml` in the project you want to review. Use a fresh GitHub-hosted Ubuntu runner with Python 3. The [checkout step](https://github.com/actions/checkout/tree/3d3c42e5aac5ba805825da76410c181273ba90b1) fetches the pull request snapshot with read-only contents access. The scanner runs offline after checkout.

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
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
        with:
          persist-credentials: false
      - id: clash
        uses: aditi-p31/context-clash@v0.4.0
```

For an immutable pin, replace `v0.4.0` with the full commit SHA you verified in the [Context Clash release](https://github.com/aditi-p31/context-clash/releases/tag/v0.4.0). GitHub explains [how to pin third-party actions](https://docs.github.com/en/actions/reference/security/secure-use#using-third-party-actions).

Keep the action and the project checkout separate. Avoid `uses: ./`, which would load action code from the pull request. Keep this job on `pull_request`, avoid `pull_request_target`, and leave out secrets, installs and project build steps.

## Compare two snapshots

Try a local comparison on Linux or macOS with Python 3.9+ from this checkout.

```sh
python3 examples/compare_snapshots.py
python3 examples/compare_snapshots.py --grouped
```

Both examples run in temporary directories without GitHub access.

- The first removes a package script alias while leaving all four guides untouched. The summary flags two UI test commands. A pre-existing Node.js disagreement and two unchanged coverage notes stay hidden.
- The second keeps a Linux command example and adds a Windows requirement for the same command. The other guide already prohibits both. Expect one new strong finding at `AGENTS.md:6` and `CLAUDE.md:4`. The Linux example stays hidden.

**Unreleased Action option.** The v0.4.0 tag supports the full scan above. To try this comparison after publication, replace `REVIEWED_COMMIT_SHA` below with a verified 40-character commit that includes the two new inputs. Both checkouts must succeed. Set the paths in the workflow and keep them independent of pull request text.

```yaml
name: Review changes to agent instructions
on: pull_request
permissions:
  contents: read

jobs:
  instructions:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
        with:
          ref: ${{ github.event.pull_request.base.sha }}
          path: base
          persist-credentials: false
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
        with:
          ref: ${{ github.sha }}
          path: proposed
          persist-credentials: false
      - id: clash
        uses: aditi-p31/context-clash@REVIEWED_COMMIT_SHA
        with:
          base-path: base
          project-path: proposed
          fail-on: never
      - name: Verify two-checkout mode
        env:
          COMPARISON: ${{ steps.clash.outputs.comparison }}
        shell: bash
        run: |
          if [[ -z "$COMPARISON" ]]; then
            echo "Check the Context Clash revision and set both base-path and project-path." >&2
            exit 1
          fi
```

A full scan can report `status: complete` while reading both folders together. The last step catches a full scan caused by using v0.4.0 or omitting both paths. It accepts both `compared` and `unavailable`, so findings and gaps in coverage remain advisory.

Use the base tip and the proposed merge snapshot for the same event. Each path must name a distinct, real directory immediately under the workspace. Use up to 80 letters, digits, hyphens, underscores or dots, with no leading dot. Missing, linked, nested or identical directories fail the step. Leaving **both** inputs empty keeps the original workspace scan. The Action reads supplied directories as data. It cannot verify which commits the workflow checked out.

Both trees receive the same whole-project rule scan. The two-checkout comparison also checks each applicable disagreement within a rule. For example, a Linux example no longer conceals a new Windows requirement. Counts reflect individual evidence pairs and can exceed a full scan’s grouped totals. A line moving down a page keeps its earlier finding. A changed command, heading, recognized scope, confidence or path can bring it back.

A `package.json` change can expose a stale command even if both guides stay unchanged. The comparison checks the relevant literal script definitions and their pre- and post-hooks privately. An edit to an unrelated script stays quiet. A missing manifest leaves scripts unverified. A linked, unreadable or malformed manifest needed for comparison disables filtering. Duplicate JSON fields and nonstandard values such as `NaN` also disable filtering. When a relevant proposal manifest is invalid, the incomplete comparison shows whole-tree hints without relying on any package aliases. This can include commands confirmed as equivalent in other folders. The scanner does not follow scripts or infer behavior from their contents.

For example, two root guides can name `npm run test:ui` and `npm run ui-test` with both commands followed by `in apps/web`. If the proposal removes one alias in `apps/web/package.json`, the comparison flags a `script-name` candidate even when both aliases remain in the root manifest. Choose `fail-on: any` to flag this for review in CI. Script-name findings are below the `strong` threshold.

Each named location has its own evidence. If both guides repeat the same commands in `./apps/admin` and `./apps/web`, an existing mismatch in the first package does not hide a new one in the second. Simple relative `cd` steps in a common shell block can also establish a location. Review complex shell commands yourself. A dynamic working directory can leave the same unresolved hint in both snapshots. The paired report counts such hints as unchanged.

For example, both root guides may agree on `npm run test:ui` in `apps/admin`. In the web package one guide says “Run `cd apps/web && npm run test:ui`.” The other says “Run `npm run ui-test` in `apps/web`.” The source preview checks the web aliases separately. Deleting the web `ui-test` alias raises a review candidate. Deleting only the unused admin alias leaves this comparison quiet. If the guides live under different project roots, verify their working directories manually.

Loading notes compare the affected guide paths and the kind of gap. Removing an import can expose a gap even when no new lines were added. Next.js sections compare their marked contents, so edits inside a block remain visible while simple line shifts disappear. Notes are always advisory. The Action uses no semantic models. For changed-line lookup on a trusted local checkout, see [edit review](../README.md#review-your-changes).

| `comparison` | How to interpret this run |
| --- | --- |
| `compared` | `candidates`, `strong` and `coverage_notes` count new or changed observations. Only these conflict candidates can trip a conflict threshold. A base with no comparable pair allows the first pair to be reviewed. A proposal with no comparable pair retains that status and fails strict modes. |
| `unavailable` | At least one scan was incomplete. The summary shows all observed proposal findings. `status` is `incomplete`, strict modes fail and no unchanged or absent counts are emitted. |
| Empty | Default full scan, or an action that did not produce a report. Check the step outcome before reading its outputs. |

`files` and `pairs` describe the proposal. `base_status`, `base_files`, `base_pairs` and `base_skipped` describe the base. If `base_pairs` is zero, verify that the base checkout really has no applicable guides. Every proposal conflict will be reviewed. `lost_pairs` counts base pairs that disappeared, even when enough pairs remain for a complete scan. Review renamed guides and changes of scope. Lost pairs are advisory unless no proposal pair remains and a strict mode is selected.

`comparison_issue` is empty on a successful comparison. When filtering stops, `partial-scan` identifies an incomplete whole-tree scan, `invalid-manifest` calls for a package file check, and `evidence-limit` means the comparison budget was exceeded. Each snapshot allows 100,000 checks of eligible evidence pairs, 2,000 matches and 128 package directories. Try corresponding smaller project roots after hitting a limit.

`skipped` sums both snapshots' limitations. `unchanged_candidates` and `unchanged_coverage_notes` count matched occurrences. `absent_candidates` and `absent_coverage_notes` count unmatched base observations. An edit can produce both an absent and a new observation. Scope changes or deleted guides can also remove findings, so these counts cannot establish fixes.

### Require comparable coverage in CI

The example above is advisory. To require both snapshots to have coverage, set `fail-on: strong` (or `any`) and replace the last step with this one. It stops on missing outputs, a partial comparison, an empty base or lost pairs. This stricter policy requires manual review for intentional renames, removals and a project's first guide pair.

```yaml
      - name: Require both snapshots and retain existing guide pairs
        env:
          COMPARISON: ${{ steps.clash.outputs.comparison }}
          BASE_SCAN: ${{ steps.clash.outputs.base_status }}
          PROPOSAL_SCAN: ${{ steps.clash.outputs.status }}
          LOST: ${{ steps.clash.outputs.lost_pairs }}
        shell: bash
        run: |
          if [[ "$COMPARISON" != compared || "$BASE_SCAN" != complete || "$PROPOSAL_SCAN" != complete || "$LOST" != 0 ]]; then
            echo "Review checkout paths and lost guide coverage in the job summary." >&2
            exit 1
          fi
```

## Read the result

Open the [workflow run summary](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-commands#adding-a-job-summary). Each candidate row gives the confidence, rule and two one-based line references. For example, a `command-polarity` match means one guide may require a command the other prohibits. Read both lines and check whether the same task, directory and conditions apply.

**Coverage notes** can appear even with zero candidates. For example, if Next.js manages lines 1–5 of `AGENTS.md`, the summary points to `AGENTS.md:1-5`. Put project-specific guidance outside that range. If the scan finds no import from `CLAUDE.md`, check which guides Claude Code actually loads with `/memory`. These notes describe the files in the checkout. Local tool settings can change what an agent reads.

| Output `steps.clash.outputs.status` | What to check |
| --- | --- |
| `complete` | At least one pair was compared. Check the candidate count and the cited lines. |
| `incomplete` | An unreadable guide or a scanner limit affected coverage. Inspect skipped inputs in a private [local review](../README.md#review-a-repository). |
| `no-comparable-pairs` | No pair could be checked. Look for two readable guides with overlapping scope. |

The default scan's other [step outputs](../action.yml) are decimal counts, returned as strings. `files` counts guides read, `pairs` counts comparisons, `candidates` counts possible conflicts, `strong` counts the strongest matches, `coverage_notes` counts advisory notes and `skipped` counts reported limitations. Use `fromJSON(steps.clash.outputs.coverage_notes)` for a numeric comparison.

By default, `fail-on: never` keeps findings and coverage gaps advisory. To fail the job on direct matches, add the following under the Context Clash step at the same indentation as `uses`.

```yaml
with:
  fail-on: strong
```

Use `any` to fail on any conflict candidate. Coverage notes never fail a step. Both opt-in settings also fail an incomplete review or a run with no comparable pairs. Invalid settings and runner errors fail the step in every mode.

## What the job can reveal

The action uses isolated Python to run code from the [action directory](https://docs.github.com/en/actions/reference/workflows-and-actions/contexts#github-context). It reads [recognized guides and literal package scripts](../README.md#what-the-checker-reads) as data and skips symbolic links. It never invokes Git, installs dependencies, runs project commands, downloads models or uploads a report. It writes only the runner's summary and output files.

The log records aggregate counts and status. The summary can reveal relative filenames, line numbers and rule names for up to ten candidates and ten coverage notes. Notes use fixed guidance. The summary withholds unusual or long paths and omits import targets, source text, command values and package script bodies. If filenames are sensitive, run the checker locally.

## Test without GitHub

The [pull request tests](../.github/workflows/test-action.yml) exercise the proposed source and synthetic snapshots separately from the released Action demo. From a trusted Context Clash checkout, run `python3 -B -m unittest discover -s tests -p 'test_action.py' -v`. The tests create separate temporary checkouts and runner files. The [change-review example](../examples/change-review) produces five comparisons, two candidates and zero strong matches. The same test passes with `strong` and exercises the expected failure with `any`.
