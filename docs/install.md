# Install Context Clash

Use Python 3.8 or newer and Git. Choose one command to install the checker from the `v0.4.0` tag in its own environment.

**With uv**

```sh
uv tool install 'git+https://github.com/aditi-p31/context-clash.git@v0.4.0'
```

**With pipx**

```sh
pipx install 'git+https://github.com/aditi-p31/context-clash.git@v0.4.0'
```

Installation fetches the source and build tools. The default rules run offline with the Python standard library. For a single file you can transfer to an offline computer, use the [standalone checker](../README.md#review-a-repository).

## Review a project

```sh
context-clash --version
context-clash /path/to/project
```

Expect `Context Clash 0.4.0` on the first line. The second command compares guides with overlapping scope and checks local package scripts when available. For a sample, run `context-clash examples/change-review` from a Context Clash checkout. Expect five comparisons and two candidates.

**Use a private terminal.** The CLI can print full lines from Git-ignored or untracked guides. HTML reports can include entire guides. Keep them out of public logs. See [what the checker reads](../README.md#what-the-checker-reads) and [how to interpret the findings](../README.md#interpret-the-findings).

## Optional pre-commit hook

Add this entry to the project's `.pre-commit-config.yaml`. If the file already has a `repos` list, append the entry under it. The hook has its own environment and works without a separate CLI installation.

```yaml
repos:
  - repo: https://github.com/aditi-p31/context-clash
    rev: v0.4.0
    hooks:
      - id: context-clash
```

With pre-commit installed, run these commands in the project root.

```sh
pre-commit install --install-hooks
pre-commit run context-clash --all-files
```

A matching guide or `package.json` triggers one project scan. This lets the hook compare an edit with unchanged guides and notice when a package script changes. It reads the working tree visible to the hook, including recognized untracked and ignored guides. If no path matches, pre-commit skips the hook.

The hook shows only status and counts. Anyone with access to the logs can see those counts. Coverage notes count generated sections and possible guide-loading issues separately from conflict candidates and scan limitations. All three are advisory, as is a lack of comparable pairs. An installation or execution error can stop the commit. For source lines and skipped files, run `context-clash .` privately. A quiet review can still miss conflicts.

## Remove the CLI

Run `uv tool uninstall context-clash` or `pipx uninstall context-clash` with the installer you chose. To stop the hook, remove its entry from `.pre-commit-config.yaml`.
