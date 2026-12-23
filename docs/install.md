# Install Context Clash

You need Python 3.8 or newer. Choose one:

| With | Command |
|---|---|
| pip | `pip install context-clash` |
| uv, as a command | `uv tool install context-clash` |
| uv, without an install | `uvx context-clash .` |
| pipx | `pipx install context-clash` |

After that it works offline.

**No internet on the computer?** Get the single file elsewhere and copy it over:

```sh
curl -LO https://github.com/aditi-p31/context-clash/raw/refs/tags/v0.5.1/downloads/v0.5.1/context-clash-review.pyz
python3 context-clash-review.pyz .
```

## Review a project

```sh
context-clash --version
context-clash .
```

The first line prints `Context Clash 0.5.1`. The second checks the project folder you are in.

The output and the HTML report quote your guides, so keep them out of public logs. Next: [what the findings mean](reference.md#interpret-the-findings).

## Optional pre-commit hook

Add this to `.pre-commit-config.yaml` in your project. If the file already has a `repos` list, add the entry under it.

```yaml
repos:
  - repo: https://github.com/aditi-p31/context-clash
    rev: v0.5.1
    hooks:
      - id: context-clash
```

Then run:

```sh
pre-commit install --install-hooks
pre-commit run context-clash --all-files
```

The hook runs when a guide from the original five families or a `package.json` changes.
It checks those families across the project. They cover AGENTS, Claude, Gemini, Copilot and Cursor.

The summary omits private paths and guide text. Findings do not stop your commit.
Run `context-clash .` privately to read the lines and include [more agents](agent-files.md),
or use the [advisory Action](action.md) with `agents: all` on every pull request.

Details: [what the hook reads and counts](reference.md#pre-commit-hook-details).

## Remove it

Run `pip uninstall context-clash`, `uv tool uninstall context-clash` or `pipx uninstall context-clash`. To stop the hook, remove its entry from `.pre-commit-config.yaml`.
