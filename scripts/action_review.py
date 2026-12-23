"""Read the checkout as data and send a bounded, excerpt-free review to the runner."""

import os
import re
import stat
import sys
from collections import Counter
from pathlib import Path

# The composite launches this script with -I -S -B. Only add the trusted
# action distribution, never the repository being reviewed.
ACTION = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ACTION))

from clash_agents import holds, parse_agents, reading
from clash_inputs import _check_links, load_project
from clash_sarif import NOTES, Guidance, sarif_log, selection, workspace_target, write_json
from context_clash_review import scan_documents
from scripts.action_evidence import EvidenceUnavailable, observations

LIMIT = 10
# Never render note messages, checks, import targets or unknown kind strings.
COVERAGE_GUIDANCE = {
    "nextjs-generated": "Next.js can rewrite this block. Keep project rules outside its markers.",
    "nextjs-marker": "Inspect the Next.js opening and closing markers before editing this section.",
    "claude-no-import": "No AGENTS.md import found. Check shared rules with `/memory` in Claude Code.",
    "claude-import-unresolved": "An import could not be traced. Check `/memory` in Claude Code.",
    "codex-no-auto-load": "Codex does not load CLAUDE.md by default. Check whether shared rules belong in AGENTS.md.",
}
COVERAGE_GUIDANCE.update((kind, text) for kind, text in NOTES.items() if kind.startswith("agent-"))
COVERAGE_GUIDANCE = Guidance(COVERAGE_GUIDANCE)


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


def snapshot_paths(workspace):
    """Accept two sibling directories, never a revision or a path inside the PR."""
    project = os.environ.get("CLASH_PROJECT_PATH", "")
    base = os.environ.get("CLASH_BASE_PATH", "")
    if not project and not base:
        return workspace, None
    for name in (project, base):
        if not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,79}", name):
            raise ValueError("expected two simple directory names")
        path = workspace / name
        _check_links(path)
        if not path.is_dir():
            raise ValueError("missing checkout")
    if (workspace / project).samefile(workspace / base):
        raise ValueError("checkouts must be distinct")
    return workspace / project, workspace / base


def identity(item, documents):
    """Compare the scanner's evidence privately. Never emit this key or its hash."""
    if "evidence" in item:
        # The verification step can change on a package.json-only edit.
        lines = tuple((e["path"], e["section"], e["text"]) for e in item["evidence"])
        return item["rule"], item["confidence"], item["reason"], item["check"], lines, item["_context"]
    # Loading gaps are about routes, even when the wrapper or a target changes.
    # Managed ranges can change internally or simply shift down the page.
    block = ()
    if item["line"] is not None:
        lines = documents[item["path"]].splitlines()
        block = tuple(lines[item["line"] - 1:item["end_line"]])
    return item["kind"], item["path"], item["target"], item["check"], block


def compare_snapshots(current, documents, base_path, project, *, on_edit=None, unpaired_paths=None,
                      prior_pairs=None, prior_alerts=None):
    """Keep only unmatched current findings, or show all when coverage is partial."""
    previous, skipped = load_project(base_path)
    base = scan_documents(previous, skipped, root=base_path)
    issue = "partial-scan"
    if "incomplete" not in (base["status"], current["status"]):
        # Validate the proposal first. A broken base must not mask an
        # ambiguous manifest that suppressed a proposal finding.
        expanded = []
        for report, files, root in ((current, documents, project), (base, previous, base_path)):
            try:
                expanded.append(observations(report, files, root))
            except EvidenceUnavailable as error:
                issue = str(error)
                if report is current and issue == "invalid-manifest":
                    # The released scanner tolerates duplicate JSON keys.
                    # Recheck without trusting any aliases on this incomplete
                    # proposal. Do not treat the resulting hints as a delta.
                    current["candidates"] = scan_documents(documents, [])["candidates"]
                report["skipped"].append({"path": ".", "reason": issue})
                report["status"] = "incomplete"
                break
        else:
            current["candidates"], base["candidates"] = expanded
    counts = {"base_status": base["status"], "base_skipped": len(base["skipped"]),
              "base_files": len(previous), "base_pairs": base["pairs_reviewed"]}
    if "incomplete" in (base["status"], current["status"]):
        counts["comparison"] = "unavailable"
        counts["comparison_issue"] = issue
        current["status"] = "incomplete"
        return counts
    counts["comparison"] = "compared"
    # Reviewers also need to see that guide text changed when no rule fired.
    # Share only an aggregate count. A local caller can opt into locations.
    edited = sorted(path for path in previous.keys() | documents.keys()
                    if previous.get(path) != documents.get(path))
    counts["edited_guides"] = len(edited)
    # An unrelated pair can keep both scans complete. Check the snapshot
    # that contains each edit, using the base only for a removed guide.
    before = {name for pair in base["pairs"] for name in pair}
    after = {name for pair in current["pairs"] for name in pair}
    unpaired = {path for path in edited if path not in (after if path in documents else before)}
    counts["unpaired_edits"] = len(unpaired)
    if unpaired_paths is not None:
        unpaired_paths.update(unpaired)  # Private local display only. Never add paths to counts.
    if on_edit is not None:
        for path in edited:
            on_edit(path, previous.get(path), documents.get(path))
    base_pairs = set(map(tuple, base["pairs"]))
    counts["lost_pairs"] = len(base_pairs - set(map(tuple, current["pairs"])))
    if prior_pairs is not None:
        prior_pairs.update(base_pairs)  # Private local display only. Reuse the same scan.
    for field in ("candidates", "coverage_notes"):
        # Match once per occurrence, preserving the scanner's confidence order.
        remaining = Counter(identity(item, previous) for item in base[field])
        added = []
        for item in current[field]:
            key = identity(item, documents)
            if remaining[key]:
                remaining[key] -= 1
            else:
                added.append(item)
        counts["unchanged_" + field] = len(current[field]) - len(added)
        counts["absent_" + field] = sum(remaining.values())
        if field == "candidates" and prior_alerts is not None and counts["absent_candidates"]:
            # Private local display only. Repeated identical evidence has no
            # reliable mapping between snapshots. Show every possible source.
            for item in base[field]:
                if remaining[identity(item, previous)]:
                    refs = tuple(reference(e) for e in item["evidence"])
                    prior_alerts.append((item["rule"], refs))
        current[field] = added
    return counts


def summary(report, counts):
    lines = [
        "## Context Clash",
        "",
        (f"**{counts['status'].replace('-', ' ').capitalize()}** · "
        f"{quantity(counts['files'], 'guide')} · {quantity(counts['pairs'], 'pair')} compared · "
        f"{quantity(counts['candidates'], 'candidate')} ({counts['strong']} strong) · "
        f"{quantity(counts['coverage_notes'], 'coverage note')}"),
    ]
    comparison = counts.get("comparison")
    if comparison == "compared":
        lines.extend(["", "**New or changed findings only.** Both snapshots were scanned in full.",
                      f"The base scan compared {quantity(counts['base_pairs'], 'pair')} across "
                      f"{quantity(counts['base_files'], 'guide')}. "
                      f"Unchanged findings include {quantity(counts['unchanged_candidates'], 'candidate')} and "
                      f"{quantity(counts['unchanged_coverage_notes'], 'coverage note')}."])
        if counts["edited_guides"]:
            lines.extend(["", f"**Read the guide changes.** Review {quantity(counts['edited_guides'], 'guide')} "
                          "added, modified or removed. A change can affect instructions even when no rule fires."])
        if counts["unpaired_edits"]:
            lines.extend(["", f"**Edits with no comparison partner** · {counts['unpaired_edits']}. "
                          "Check the changed guides in the proposal and removed guides in the base. "
                          "Verify directory scope and file patterns manually."])
        if counts["absent_candidates"] or counts["absent_coverage_notes"]:
            lines.append(f"The proposal no longer shows {quantity(counts['absent_candidates'], 'candidate')} and "
                         f"{quantity(counts['absent_coverage_notes'], 'coverage note')}. "
                         "Removed guides and changes of scope can also hide earlier findings. "
                         "Formatting changes can do this even when both guides are still compared. "
                         "Check both original instructions before closing an issue.")
        if not counts["base_pairs"]:
            lines.extend(["", "**No comparable base pair.** Confirm the base checkout. "
                          "Every proposal conflict is being reviewed."])
        if counts["lost_pairs"]:
            lines.extend(["", f"**Check lost coverage.** The scanner could no longer compare "
                          f"{quantity(counts['lost_pairs'], 'base pair')}. "
                          "Check deletions, renames and scope changes."])
            if counts["pairs"] == counts["base_pairs"]:
                lines.append("The total stayed the same because new pairs replaced lost ones. "
                             "Compare both scans' `pairs` lists privately with `--format json`.")
    elif comparison == "unavailable":
        lines.extend(["", "**Comparison unavailable.** Showing all observed proposal findings. "
                      f"The base scan was {counts['base_status']} "
                      f"({quantity(counts['base_skipped'], 'limitation')})."])
        if counts["comparison_issue"] == "invalid-manifest":
            lines.append("Check that the relevant package.json files are readable and contain valid scripts.")
        elif counts["comparison_issue"] == "evidence-limit":
            lines.append("Too many matches or checks. Compare smaller, corresponding project directories.")
    if counts["status"] == "incomplete":
        lines.extend(["", (f"**Partial results.** The scanner reported {quantity(counts['skipped'], 'limitation')}. "
                      "Check skipped files or size limits in a private local scan.")])
    elif counts["status"] == "no-comparable-pairs":
        lines.extend(["", "No comparison was possible. Check for two readable guides with overlapping scope."])
    if counts["candidates"]:
        # With named agents each finding says for which of them it holds. The names are constants too.
        named = any("agents" in candidate for candidate in report["candidates"])
        lines.extend(["", "| Confidence | Rule | First guide | Second guide |" + " Agents |" * named,
                      "| --- | --- | --- | --- |" + " --- |" * named])
        for candidate in report["candidates"][:LIMIT]:
            # Rule IDs and confidence are scanner constants. Reasons, checks,
            # section headings and excerpts can all contain repository text.
            a, b = candidate["evidence"]
            lines.append(f"| {candidate['confidence']} | `{candidate['rule']}` | "
                         f"{reference(a)} | {reference(b)} |" + f" {holds(candidate)} |" * named)
        if counts["candidates"] > LIMIT:
            lines.extend(["", f"Showing the first {LIMIT} candidates. Run locally for the rest."])
    if counts["coverage_notes"]:
        lines.extend(["", "### Coverage notes (advisory)", "", "| Guide | What to check |", "| --- | --- |"])
        for note in report["coverage_notes"][:LIMIT]:
            guidance = COVERAGE_GUIDANCE.get(note["kind"], "Review this guide locally for coverage details.")
            lines.append(f"| {reference(note)} | {guidance} |")
        if counts["coverage_notes"] > LIMIT:
            lines.extend(["", f"Showing the first {LIMIT} coverage notes. Run locally for the rest."])
    scope = "" if comparison else "This review covers the checkout, including unchanged guides. "
    lines.extend(["", scope + "Check scope and exceptions manually. A quiet scan can miss conflicts.", ""])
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
    try:
        project, base = snapshot_paths(workspace)
    except (OSError, ValueError):
        print("Cannot compare checkouts. Set both base-path and project-path to distinct, "
              "existing workspace directories without links, or leave both empty.", file=sys.stderr)
        return 2
    sarif = os.environ.get("CLASH_SARIF_FILE", "")
    if sarif:
        try:
            if base is not None:
                raise ValueError("a filtered review would close findings that still exist")
            sarif = workspace_target(workspace, sarif)
        except (OSError, ValueError):
            print("Cannot create the SARIF file. Set sarif-file to a new .sarif file in an existing workspace "
                  "directory without links, and leave base-path and project-path empty.", file=sys.stderr)
            return 2
    documents, skipped = load_project(project)
    report = scan_documents(documents, skipped, root=project)
    missing = sarif and report["status"] == "incomplete"
    if sarif and not missing:
        # Uploading a partial file could close alerts whose findings still exist.
        agents = os.environ.get("CLASH_AGENTS", "")
        write_json(sarif, sarif_log(report, withhold=True, agents=parse_agents(agents) if agents else None,
                                    guides="all" if agents else "five-families"))
    extra = compare_snapshots(report, documents, base, project) if base is not None else {}
    candidates = report["candidates"]
    counts = {
        "status": report["status"],
        "files": len(documents),
        "pairs": report["pairs_reviewed"],
        "candidates": len(candidates),
        "strong": sum(item["confidence"] == "strong" for item in candidates),
        "coverage_notes": len(report["coverage_notes"]),
        "skipped": len(report["skipped"]) + extra.get("base_skipped", 0),
        **extra,
    }
    message = summary(report, counts)
    if not os.environ.get("CLASH_AGENTS"):
        message += ("\nThe default Action checks five guide families. "
                    "Set `agents: all` to include all supported agents.\n")
    append_runner_file("GITHUB_STEP_SUMMARY", message, workspace)
    append_runner_file("GITHUB_OUTPUT", "".join(f"{k}={v}\n" for k, v in counts.items()), workspace)
    if base is not None:
        print("New or changed findings only." if extra["comparison"] == "compared" else
              "Comparison unavailable. Showing all observed proposal findings.")
    print(f"Context Clash {counts['status']}. Compared {quantity(counts['pairs'], 'pair')}. "
          f"Found {quantity(counts['candidates'], 'candidate')} ({counts['strong']} strong). "
          f"{quantity(counts['coverage_notes'], 'coverage note')}.")
    if missing:
        print("No SARIF file was created, because the scan is incomplete.", file=sys.stderr)
        return 2
    if gate == "never":
        return 0
    if counts["status"] != "complete":
        print("Cannot enforce the conflict threshold. Check scan coverage and the checkout paths.",
              file=sys.stderr)
        return 2
    blocking = counts["strong"] if gate == "strong" else counts["candidates"]
    if blocking:
        print(f"The fail-on {gate} threshold was reached. Review both cited lines in the job summary.",
              file=sys.stderr)
        return 1
    return 0


def summary_size():
    try:
        return os.path.getsize(os.environ.get("GITHUB_STEP_SUMMARY", ""))
    except OSError:
        return 0


def run():
    """Read the five original families, or the agents that the workflow asks for."""
    agents = os.environ.get("CLASH_AGENTS", "")
    if not agents:
        return main()
    try:
        selected = parse_agents(agents)
    except ValueError:
        print("Invalid agents value. Choose all, or names from --list-agents such as cline,codex.", file=sys.stderr)
        return 2
    before = summary_size()
    with reading(selected):
        code = main()
    if summary_size() > before:
        append_runner_file("GITHUB_STEP_SUMMARY", f"\nAgents in this review: `{selection(selected)}`.\n",
                           Path(os.environ["GITHUB_WORKSPACE"]))
    return code


if __name__ == "__main__":
    try:
        sys.exit(run())
    except Exception:  # noqa: BLE001 - input errors can quote private paths and guide text.
        print("Context Clash could not finish. Check the checkout and runner files, then retry locally.",
              file=sys.stderr)
        sys.exit(2)
