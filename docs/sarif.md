# Show findings in code scanning

GitHub can show each conflict as an alert beside the line it is about. GitLab can show it in the merge request. Context Clash writes the file that each of them needs.

This is new and has not been run on GitHub or GitLab yet. [Tell us](https://github.com/aditi-p31/context-clash/issues/new) how it goes.

## On GitHub

Code scanning works in public repositories, and in private ones with GitHub Code Security. Save this as `.github/workflows/context-clash.yml`. If your default branch is not `main`, change that name too:

```yaml
name: Review agent instructions
on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read

jobs:
  instructions:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    permissions:
      actions: read
      contents: read
      security-events: write
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
        with:
          persist-credentials: false
      - uses: aditi-p31/context-clash@0347aed2c05300a693eaea715ae4925a8e0ee325
        with:
          agents: all
          sarif-file: context-clash.sarif
      - if: ${{ !cancelled() && hashFiles('context-clash.sarif') != '' }}
        uses: github/codeql-action/upload-sarif@v4
        with:
          sarif_file: context-clash.sarif
```

The uploaded file holds file names, line numbers and rule names, never the text of your guides. To stop the build on a clear conflict, add `fail-on: strong` under `agents: all`.

## On your computer or in GitLab

Get the source with `git clone https://github.com/aditi-p31/context-clash.git`, then run in that folder. Use a new file name each time:

```sh
python3 clash_options.py /path/to/project --sarif context-clash.sarif
python3 clash_options.py /path/to/project --gitlab context-clash.json
```

For GitLab, copy the [ready job](sarif-reference.md#gitlab-job).

## Good to know

- **The workflow uploads nothing after a partial scan.** If a guide was not read, for example because `CLAUDE.md` is a link, the step fails and older alerts stay open.
- **You need at least two guides.** With fewer, the workflow uploads an empty result, and with `fail-on` the step fails.
- **A closed alert is not proof of a fix.** Renaming a guide can close it too.

**More:** [every option, limit and field](sarif-reference.md)
