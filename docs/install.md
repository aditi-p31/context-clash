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

After that it works offline.

No internet on the computer, or you want the newest checks? Use the [single file](../README.md#try-it-on-your-project). It also finds everyday wording such as "Use pnpm.", which `v0.4.0` does not.

## Review a project

```sh
context-clash --version
context-clash .
```

The first line prints `Context Clash 0.4.0`. The second checks the project folder you are in.

The output and the HTML report quote your guides, so keep them out of public logs. Next: [what the findings mean](reference.md#interpret-the-findings).

## Optional pre-commit hook

Add this to `.pre-commit-config.yaml` in your project. If the file already has a `repos` list, add the entry under it.

```yaml
repos:
  - repo: https://github.com/aditi-p31/context-clash
    rev: v0.4.0
    hooks:
      - id: context-clash
```

Then run:

```sh
pre-commit install --install-hooks
pre-commit run context-clash --all-files
```

The hook runs when a guide or a `package.json` changes, and checks the whole project once.

It prints only counts, and a conflict does not stop your commit. To see the lines, run `context-clash .` or the [single file](../README.md#try-it-on-your-project).

Details: [what the hook reads and counts](reference.md#pre-commit-hook-details).

## Remove the CLI

Run `uv tool uninstall context-clash` or `pipx uninstall context-clash`. To stop the hook, remove its entry from `.pre-commit-config.yaml`.
