"""Read the checkout as data and send a bounded, excerpt-free review to the runner."""

import os
import re
import stat
import sys
from pathlib import Path

# The composite launches this script with -I -S -B. Only add the trusted
# action distribution, never the repository being reviewed.
ACTION = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ACTION))

from clash_inputs import _check_links, load_project
from context_clash_review import scan_documents

LIMIT = 10
# Never render note messages, checks, import targets or unknown kind strings.
COVERAGE_GUIDANCE = {
    "nextjs-generated": "Next.js can rewrite this block. Keep project rules outside its markers.",
    "nextjs-marker": "Inspect the Next.js opening and closing markers before editing this section.",
    "claude-no-import": "No AGENTS.md import found. Check shared rules with `/memory` in Claude Code.",
    "claude-import-unresolved": "An import could not be traced. Check `/memory` in Claude Code.",
    "codex-no-auto-load": "Codex does not load CLAUDE.md by default. Check whether shared rules belong in AGENTS.md.",
}


def reference(evidence):
    # Neither general Markdown escaping nor GitHub log masking can guarantee
    # safe rendering of arbitrary filenames. Only show simple relative paths.
    path = evidence["path"]
    if (not re.fullmatch(r"[a-zA-Z0-9_./ -]{1,180}", path)
            or path.startswith("/") or ".." in path.split("/")):
        path = "path withheld"
    line, end = evidence.get("line"), evidence.get("end_line")
    if type(line) is int and line > 0:
        path += f":{line}"
        if type(end) is int and end > line:
            path += f"-{end}"
    return f"`{path}`"


def quantity(value, noun):
    return f"{value} {noun}" + ("" if value == 1 else "s")


def summary(report, counts):
    lines = [
        "## Context Clash",
        "",
        (f"**{counts['status'].replace('-', ' ').capitalize()}** · "
        f"{quantity(counts['files'], 'guide')} · {quantity(counts['pairs'], 'pair')} compared · "
        f"{quantity(counts['candidates'], 'candidate')} ({counts['strong']} strong) · "
        f"{quantity(counts['coverage_notes'], 'coverage note')}"),
    ]
    if counts["status"] == "incomplete":
        lines.extend(["", (f"**Partial results.** The scanner reported {quantity(counts['skipped'], 'limitation')}. "
                      "Check skipped files or size limits in a private local scan.")])
    elif counts["status"] == "no-comparable-pairs":
        lines.extend(["", "No comparison was possible. Check for two readable guides with overlapping scope."])
    if counts["candidates"]:
        lines.extend(["", "| Confidence | Rule | First guide | Second guide |", "| --- | --- | --- | --- |"])
        for candidate in report["candidates"][:LIMIT]:
            # Rule IDs and confidence are scanner constants. Reasons, checks,
            # section headings and excerpts can all contain repository text.
            a, b = candidate["evidence"]
            lines.append(f"| {candidate['confidence']} | `{candidate['rule']}` | "
                         f"{reference(a)} | {reference(b)} |")
        if counts["candidates"] > LIMIT:
            lines.extend(["", f"Showing the first {LIMIT} candidates. Run locally for the rest."])
    if counts["coverage_notes"]:
        lines.extend(["", "### Coverage notes (advisory)", "", "| Guide | What to check |", "| --- | --- |"])
        for note in report["coverage_notes"][:LIMIT]:
            guidance = COVERAGE_GUIDANCE.get(note["kind"], "Review this guide locally for coverage details.")
            lines.append(f"| {reference(note)} | {guidance} |")
        if counts["coverage_notes"] > LIMIT:
            lines.extend(["", f"Showing the first {LIMIT} coverage notes. Run locally for the rest."])
    lines.extend(["", ("This review covers the checkout, including unchanged guides. "
                  "Check scope and exceptions manually. A quiet scan can miss conflicts."), ""])
    return "\n".join(lines)


def append_runner_file(key, content, workspace):
    path = Path(os.environ[key])
    if not path.is_absolute() or ".." in path.parts or workspace in path.parents or ACTION in path.parents:
        raise ValueError("invalid runner path")
    _check_links(path)
    # Runner command files are pre-created. Refuse links and special files,
    # and never truncate or create a destination in the checkout.
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError("invalid runner file")
    flags = os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(path, flags), "a", encoding="utf-8") as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise ValueError("runner file changed")
        stream.write(content)


def main():
    gate = os.environ.get("CLASH_FAIL_ON", "never")
    if gate not in {"never", "strong", "any"}:
        print("Invalid fail-on value. Choose never, strong or any.", file=sys.stderr)
        return 2
    workspace = Path(os.environ["GITHUB_WORKSPACE"])
    if (not workspace.is_absolute() or ".." in workspace.parts or workspace == ACTION
            or workspace in ACTION.parents or ACTION in workspace.parents):
        raise ValueError("use a separate checkout")
    documents, skipped = load_project(workspace)
    report = scan_documents(documents, skipped, root=workspace)
    candidates = report["candidates"]
    counts = {
        "status": report["status"],
        "files": len(documents),
        "pairs": report["pairs_reviewed"],
        "candidates": len(candidates),
        "strong": sum(item["confidence"] == "strong" for item in candidates),
        "coverage_notes": len(report["coverage_notes"]),
        "skipped": len(report["skipped"]),
    }
    append_runner_file("GITHUB_STEP_SUMMARY", summary(report, counts), workspace)
    append_runner_file("GITHUB_OUTPUT", "".join(f"{k}={v}\n" for k, v in counts.items()), workspace)
    print(f"Context Clash {counts['status']}. Compared {quantity(counts['pairs'], 'pair')}. "
          f"Found {quantity(counts['candidates'], 'candidate')} ({counts['strong']} strong). "
          f"{quantity(counts['coverage_notes'], 'coverage note')}.")
    if gate == "never":
        return 0
    if counts["status"] != "complete":
        return 2
    return int(bool(counts["strong"] if gate == "strong" else candidates))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001 - input errors can quote private paths and guide text.
        print("Context Clash could not finish. Check the checkout and runner files, then retry locally.",
              file=sys.stderr)
        sys.exit(2)
