# Show findings in code scanning

GitHub can show each conflict as an alert beside the line it is about. GitLab can show it in the merge request. Context Clash writes the file that both need.

This is newer than v0.4.0. The files were checked against the SARIF 2.1.0 schema, but the workflow below has not been run on GitHub yet, and the GitLab job has not been run on GitLab.

## On GitHub

Save this as `.github/workflows/context-clash.yml`. Replace `REVISION` with the full ID of the newest [commit](https://github.com/aditi-p31/context-clash/commits/main).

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
      - uses: aditi-p31/context-clash@REVISION
        with:
          agents: all
          sarif-file: context-clash.sarif
      - if: ${{ !cancelled() && hashFiles('context-clash.sarif') != '' }}
        uses: github/codeql-action/upload-sarif@v4
        with:
          sarif_file: context-clash.sarif
```

The alerts name the files, the lines and the rule. They never quote your guides. To stop the build on a clear conflict, add `fail-on: strong` under `agents: all`.

## On your computer or in GitLab

Get the source with `git clone https://github.com/aditi-p31/context-clash.git`, then run in that folder:

```sh
python3 clash_options.py /path/to/project --sarif context-clash.sarif
python3 clash_options.py /path/to/project --gitlab context-clash.json
```

For GitLab, copy the [ready job](sarif-reference.md#gitlab-job).

## Good to know

- **No upload after a partial scan.** If a guide could not be read, the step fails and older alerts stay open.
- **At least two guides are needed.** With fewer there is nothing to compare.
- **A closed alert is not proof of a fix.** Renaming a guide can close it too.
- **The upload step logs one warning per finding.** It is about fingerprints and is not an error.

**More:** [every option, limit and field](sarif-reference.md)
