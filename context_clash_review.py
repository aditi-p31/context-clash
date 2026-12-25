"""Compare coding-agent instructions locally and show source lines worth reviewing."""

import argparse
import json
import sys
from itertools import combinations
from pathlib import Path

from clash_compare import PackageEvidence, compare, older_rules, without_repeats
from clash_facts import parse_document
from clash_generated import generated_notes
from clash_inputs import (
    MAX_BYTES,
    _read,
    _reason,
    changed_paths,
    is_policy_path,
    load_pair,
    load_project,
)
from clash_loading import loading_notes
from clash_markdown import related_directories, scopes_overlap

VERSION = "0.7.0.dev1"
__all__ = ["MAX_BYTES", "VERSION", "discover_documents", "main", "review_edits", "review_pair", "scan_documents"]
MAX_ALERTS = 2_000
MAX_SEMANTIC_PAIRS = 128
TOOL_PATHS = (
    ("AGENTS.md",),
    ("CLAUDE.md", ".claude/CLAUDE.md"),
    ("GEMINI.md", ".gemini/GEMINI.md"),
    (".github/copilot-instructions.md",),
    (".cursorrules",),
)
FAMILY = {p: paths[0] for paths in TOOL_PATHS for p in paths}


def discover_documents(root):
    """Compatibility entry point for the five original root policy families."""
    if not root.is_dir():
        raise ValueError("repository path must be a directory")
    documents, skipped = {}, []
    for alternatives in TOOL_PATHS:
        for relative in alternatives:
            try:
                documents[relative] = _read(root / relative)[0]
            except FileNotFoundError:
                continue
            except (OSError, ValueError) as error:
                skipped.append({"path": relative, "reason": _reason(error)})
            break
    return documents, skipped


def semantic_reviewer(directory):
    from clash_semantic import LocalModels, SemanticReviewer

    return SemanticReviewer(LocalModels(Path(directory)))


def review_pair(left_path, left_text, right_path, right_text, *, broad=False, semantic=None):
    """The benchmark API compares two recognized, repository-relative source files."""
    if not all(is_policy_path(p) for p in (left_path, right_path)):
        raise ValueError("Pass recognized, repository-relative instruction paths.")
    if (left_text == right_text or not related_directories(left_path, right_path)
            or FAMILY.get(left_path, left_path) == FAMILY.get(right_path, right_path)):
        return []
    paths = (left_path, right_path)
    left, right = parse_document(left_text, broad=broad), parse_document(right_text, broad=broad)
    if not scopes_overlap(left.globs, right.globs, *paths):
        return []
    found = compare(paths, left, right)
    if semantic is not None:
        found.extend(semantic.review(paths, (left_text, right_text), older_rules(found)))
        found = without_repeats(found, left, right)
    return found


def scan_documents(documents, skipped, *, root=None, changes=None, revision=None, explicit=False,
                   broad=False, semantic=None, edits=None):
    """Parse each file once. A change restricts pairs, not the set of available context."""
    parsed = {path: parse_document(body, broad=broad, preferred=edits.get(path, ()) if edits else ())
              for path, body in documents.items()}
    manifests = PackageEvidence(root) if root is not None else None
    results, pairs, excluded, partial = [], [], 0, list(skipped)
    scored, over_budget, counted = 0, 0, 0
    prior = semantic.shortlisted if semantic is not None else 0
    outside = getattr(semantic, "outside_shortlist", 0)
    for name, doc in parsed.items():
        if doc.long_lines:
            partial.append({"path": name, "reason": f"unsupported long lines skipped: {doc.long_lines} "
                            "(16,384 characters for prose, 4,096 for words and structured lines)"})
        if doc.truncated:
            partial.append({"path": name, "reason": "too many directives, review this file manually"})
    # Deleting an import can change coverage without adding any line to score.
    changed_for_scoring = set(edits) if edits is not None else changes
    for a, b in combinations(documents, 2):
        if changed_for_scoring is not None and not changed_for_scoring.intersection((a, b)):
            continue
        left, right = parsed[a], parsed[b]
        if not explicit and (not related_directories(a, b)
                             or not scopes_overlap(left.globs, right.globs, a, b)):
            excluded += 1
            continue
        if documents[a] != documents[b]:
            lines = (edits.get(a, ()), edits.get(b, ())) if edits is not None else None
            findings = compare((a, b), left, right, manifests, explicit=explicit, selected=lines)
            if semantic is not None:
                if scored < MAX_SEMANTIC_PAIRS:
                    findings.extend(semantic.review((a, b), (documents[a], documents[b]), older_rules(findings)))
                    findings = without_repeats(findings, left, right)
                    scored += 1
                else:
                    over_budget += 1
            # The plain-sentence rules have their own limit. They cannot stop a scan.
            older = older_rules(findings)
            counted += len(older)
            if len(results) - counted + len(findings) > MAX_ALERTS:
                findings = older
            if counted > MAX_ALERTS:
                partial.append({"path": ".", "reason": "too many matches, scan a smaller directory"})
                break
            results.extend(findings)
        pairs.append([a, b])
    if over_budget:
        partial.append({"path": ".", "reason": f"semantic pair limit reached, {over_budget} pairs used rules only"})
    if semantic is not None:
        for path in sorted(semantic.truncated.intersection(documents)):
            partial.append({"path": path, "reason": "semantic passage limit reached, review the entire guide"})
    results.sort(key=lambda m: ("strong", "review", "semantic", "related").index(m["confidence"]))
    state = "complete" if pairs else "no-comparable-pairs"
    if changes is not None and not changes:
        state = "no-policy-changes"
    if partial:
        state = "incomplete"
    # --pair flattens potentially unrelated paths, so co-location is unknown.
    # A change to a wrapper can expose an unchanged generated block. Use the
    # entire scanned guide graph for interpretation and scope the output last.
    generated = generated_notes(documents)
    imports = []
    routes = [] if explicit else loading_notes(documents, changes=changes, generated=generated, resolved=imports)
    if changes is not None:
        relevant = set(changes)
        for item in routes + imports:
            relevant.update((item["path"], item["target"]))
        generated = [note for note in generated if note["path"] in relevant]
    coverage = generated + routes
    report = {
        "version": VERSION, "status": state,
        "files": list(documents), "pairs": pairs, "pairs_reviewed": len(pairs),
        "excluded_by_scope": excluded, "candidates": results, "skipped": partial,
        "coverage_notes": coverage, "guide_imports": imports,
        "matching_scripts": sorted(manifests.aliases) if manifests else [],
        "broad": broad,
        "files_with_signals": [p for p, info in parsed.items() if info.facts or info.path_policies or info.claims],
    }
    if changes is not None:
        report.update(base_commit=revision, changed_policies=sorted(changes),
                      absent_or_unreadable=sorted(changes.difference(documents)))
    if semantic is not None:
        report["semantic"] = {"pairs_scanned": scored, "passage_pairs_scored": semantic.shortlisted - prior,
                              "rules_only_due_to_limit": over_budget,
                              "suggestions": sum(m["confidence"] == "semantic" for m in results)}
        extra = getattr(semantic, "outside_shortlist", 0) - outside
        if extra:
            report["semantic"]["passage_pairs_outside_shortlist"] = extra
        report["files_with_signals"] = [p for p in documents if p in report["files_with_signals"]
                                        or p in semantic.recognized]
    return report


def review_edits(documents, skipped, revision, selected, semantic, *, root=None, changed=None):
    """Review added and replaced lines using the current guides for context."""
    from clash_changes import combine_review, related_changes

    scan = scan_documents(documents, skipped, root=root, changes=set(selected) if changed is None else changed,
                          edits=selected,
                          revision=revision, semantic=semantic)
    try:
        lookup = related_changes(documents, [], revision, selected, semantic.models)
        return combine_review(documents, selected, semantic, scan, lookup)
    except Exception:  # noqa: BLE001 - model failures can include private source text
        raise ValueError("Local edit review failed. Check the semantic environment.") from None


def printable(text):
    return "".join(ch if ch.isprintable() else ascii(ch)[1:-1] for ch in text)


def context_for(report):
    if report.get("mode") == "edit-review":
        return {"Reader": "Context Clash " + VERSION, "Edit review": report["status"].replace("-", " "),
                "Base commit": report["base_commit"], "Added or replaced lines": str(report["changed_line_count"]),
                "Lines searched": str(len(report["queries"])), "Possible conflicts": str(len(report["candidates"])),
                "Other related passages": str(len(report["related"]))}
    if "queries" in report:
        return {"Reader": "Context Clash " + VERSION, "Focus": report["focus"],
                "Lookup": report["status"].replace("-", " "), "Base commit": report["base_commit"],
                "Added or replaced lines": str(report["changed_line_count"]),
                "Edited lines without matches": str(sum(q["matches"] == 0 for q in report["queries"]))}
    if "focus" in report:
        return {"Reader": "Context Clash " + VERSION, "Focus": report["focus"],
                "Lookup": report["status"].replace("-", " "),
                "Pairs excluded by scope": str(report["excluded_by_scope"])}
    context = {"Reader": "Context Clash " + VERSION, "Scan": report["status"].replace("-", " "),
               "Files with conflict-check signals": f'{len(report["files_with_signals"])} of {len(report["files"])}',
               "Pairs excluded by scope": str(report["excluded_by_scope"])}
    if report["matching_scripts"]:
        context["Script matches set aside"] = " ".join(report["matching_scripts"])
    if report["broad"]:
        context["Additional prose review"] = "Related passages can contain compatible instructions."
    if "semantic" in report:
        stats = report["semantic"]
        context["Local semantic review"] = (
            f'{stats["pairs_scanned"]} file pairs, {stats["passage_pairs_scored"]} passage comparisons, '
            f'{stats["suggestions"]} suggestions. Verify scope and exceptions.')
        outside = stats.get("passage_pairs_outside_shortlist", 0)
        if outside:
            unit = "pair" if outside == 1 else "pairs"
            context["Semantic shortlist"] = (
                f"{outside} eligible passage {unit} exceeded the whole-guide limit. "
                "Check important instructions directly.")
    managed = {note["path"] for note in report.get("coverage_notes", ()) if note["kind"] == "nextjs-generated"}
    wrappers = {entry["path"] for entry in report.get("guide_imports", ()) if entry["wrapper"]}
    reviewed = set(report.get("changed_policies", report["files"]))
    for item in report.get("coverage_notes", []) + report.get("guide_imports", []):
        reviewed.update((item["path"], item["target"]))
    unmatched = [p for p in report["files"] if p in reviewed and p not in report["files_with_signals"]
                 and p not in managed | wrappers]
    if unmatched:
        context["No recognized instructions, check manually"] = ", ".join(unmatched)
    manual = sorted(managed.difference(report["files_with_signals"]))
    if manual:
        context["Managed files requiring manual instruction review"] = ", ".join(manual)
    if "base_commit" in report:
        context["Change base"] = report["base_commit"]
        context["Changed policies"] = ", ".join(report["changed_policies"]) or "None"
        if report["absent_or_unreadable"]:
            context["Removed or unavailable"] = ", ".join(report["absent_or_unreadable"])
    return context


def print_text(report):
    if "focus" in report:
        print(f"Related instructions for {printable(report['focus'])}. Similarity alone cannot establish a conflict.")
        if "queries" in report:
            print(f"Lookup: {report['status']}. Added or replaced lines: {report['changed_line_count']}.")
            for query in report["queries"]:
                if not query["matches"]:
                    print(f"No close match for {printable(query['path'])}:{query['line']}")
        print(f"Guides compared: {report['pairs_reviewed']}. Matches: {len(report['matches'])}.")
        for item in report["matches"]:
            if "queries" in report and item["rank"] == 1:
                line = item["evidence"][0]
                print(f"\n{printable(line['path'])}:{line['line']}  {printable(line['text'])}")
            target = item["evidence"][1]
            print(f"{item['rank']}. {printable(target['path'])}:{target['line']}  {printable(target['text'])}")
        for entry in report["skipped"]:
            print(f"Skipped {printable(entry['path'])}: {printable(entry['reason'])}", file=sys.stderr)
        return
    pairs = report["pairs_reviewed"]
    label = "Cross-tool file pairs" if all(
        a in FAMILY and b in FAMILY and FAMILY[a] != FAMILY[b] for a, b in report["pairs"]
    ) and pairs else "Instruction file pairs"
    print(f"{label} compared: {pairs}. Instruction files read: {len(report['files'])}.")
    for key, value in context_for(report).items():
        print(f"{key}: {printable(value)}")
    if pairs <= 12:
        for left, right in report["pairs"]:
            print(f"  {printable(left)}  <->  {printable(right)}")
    count = len(report["candidates"])
    print(f"Review candidates: {count}. A scan cannot establish that the files agree.")
    for item in report["candidates"]:
        print(f"\n[{item['confidence']} / {item['rule']}] {printable(item['reason'])}")
        for e in item["evidence"]:
            print(f"  {printable(e['path'])}:{e['line']}  {printable(e['text'])}")
        print(f"  Check: {printable(item['check'])}")
    notes = report.get("coverage_notes", ())
    for entry in report.get("guide_imports", ()):
        print(f"Import found: {printable(entry['path'])} → {printable(entry['target'])}")
    if notes:
        unit = "note" if len(notes) == 1 else "notes"
        print(f"\nGuide coverage ({len(notes)} advisory {unit}). Static checks of the files on disk.")
        for note in notes:
            location = printable(note["path"])
            if note["line"] is not None:
                location += f":{note['line']}"
                if note.get("end_line") and note["end_line"] != note["line"]:
                    location += f"–{note['end_line']}"
            if note.get("target"):
                location += " → " + printable(note["target"])
            print(f"  {location}  {printable(note['message'])}")
            print(f"    {printable(note['check'])}")
    if report.get("mode") == "edit-review":
        if report["related"]:
            print("\nRelated passages for manual review. These may agree with the edit.")
        for item in report["related"]:
            a, b = item["evidence"]
            print(f"  {printable(a['path'])}:{a['line']} → {printable(b['path'])}:{b['line']}"
                  f"  {printable(b['text'])}")
        for entry in report["queries"]:
            if not entry["matches"]:
                print(f"No close lookup match for {printable(entry['path'])}:{entry['line']}")
    if not pairs and "base_commit" not in report:
        print("Choose two readable files with overlapping scope, or use --pair.")
    for entry in report["skipped"]:
        print(f"Skipped {printable(entry['path'])}: {printable(entry['reason'])}", file=sys.stderr)


class Once(argparse.Action):
    """Refuse an option that is given twice. The first value would be lost without a word."""

    def __call__(self, parser, namespace, values, option=None):
        if getattr(namespace, self.dest) is not None:
            parser.error(f"Give {option} only once.")
        setattr(namespace, self.dest, values)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version="Context Clash " + VERSION)
    parser.add_argument("repository", nargs="?", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--pair", action=Once, nargs=2, type=Path, metavar=("FILE_A", "FILE_B"),
                      help="review two named UTF-8 documents without repository discovery")
    mode.add_argument("--changed-since", action=Once, metavar="REV",
                      help="compare changed policy files with applicable current guides")
    mode.add_argument("--root-only", action="store_true", help="scan the original five root tool families")
    mode.add_argument("--focus", action=Once, metavar="GUIDE:LINE",
                      help="with --semantic, look up the three closest instructions in other guides")
    mode.add_argument("--related-since", action=Once, metavar="REV",
                      help="with --semantic, look up related passages for added or edited instruction lines")
    mode.add_argument("--review-since", action=Once, metavar="REV",
                      help="with --semantic, flag possible conflicts on added or edited lines and show related passages")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    extra = parser.add_mutually_exclusive_group()
    extra.add_argument("--broad", action="store_true",
                        help="also suggest related prose for pairs without a direct rule match")
    extra.add_argument("--semantic", type=Path, metavar="DIR",
                       help="use verified local models to compare related instructions offline")
    extra.add_argument("--setup-semantic", type=Path, metavar="DIR",
                       help="download and verify the optional models, without scanning any files")
    parser.add_argument("--html", type=Path, metavar="FILE", help="create a new offline report containing source text")
    parser.add_argument("--fail-on", choices=("never", "strong", "any"), action="append",
                        help="exit 1 on selected candidates (default: advisory)")
    args = parser.parse_args(argv)
    if args.fail_on and len(set(args.fail_on)) > 1:
        parser.error("conflicting --fail-on thresholds")
    args.fail_on = args.fail_on[0] if args.fail_on else "never"
    if args.pair and args.repository:
        parser.error("--pair takes two paths and no repository argument")
    line_mode = any(arg is not None for arg in (args.focus, args.related_since, args.review_since))
    if line_mode and (not args.semantic or args.fail_on != "never"):
        parser.error("Line lookup and edit review need --semantic DIR and cannot act as a failure gate")
    root = args.repository or Path(".")
    changes = revision = None
    try:
        if args.setup_semantic is not None:
            if (args.pair or args.repository or args.changed_since is not None or args.root_only
                    or args.html or args.fail_on != "never" or args.format != "text"):
                parser.error("Run --setup-semantic DIR by itself.")
            from clash_models import install_models

            install_models(args.setup_semantic)
            print("Semantic model files verified. Use --semantic DIR with the same directory for offline review.")
            return 0
        semantic = semantic_reviewer(args.semantic) if args.semantic else None
        if args.pair:
            documents, skipped = load_pair(*args.pair), []
        else:
            if args.changed_since is not None:
                revision, paths = changed_paths(root, args.changed_since, with_revision=True)
                changes = {p for p in paths if is_policy_path(p)}
            documents, skipped = discover_documents(root) if args.root_only else load_project(root)
        if args.review_since is not None:
            from clash_inputs import changed_lines

            revision, selected, omitted, affected = changed_lines(root, args.review_since, documents, with_paths=True)
            report = review_edits(documents, skipped + omitted, revision, selected, semantic, root=root,
                                  changed=affected)
        elif args.related_since is not None:
            from clash_changes import related_changes
            from clash_inputs import changed_lines

            revision, selected, omitted = changed_lines(root, args.related_since, documents)
            try:
                report = related_changes(documents, skipped + omitted, revision, selected, semantic.models)
            except Exception:  # noqa: BLE001 - don't print private input in native errors
                raise ValueError("Local change lookup failed. Check the semantic environment.") from None
            report["version"] = VERSION
        elif args.focus is not None:
            from clash_semantic import focus_documents

            try:
                report = focus_documents(documents, skipped, args.focus, semantic.models)
            except ValueError:
                raise
            except Exception:  # noqa: BLE001 - prevent local model errors from exposing file text
                raise ValueError("Local line lookup failed. Check the semantic environment.") from None
            report["version"] = VERSION
        else:
            report = scan_documents(documents, skipped, root=None if args.pair else root,
                                    explicit=bool(args.pair), changes=changes, revision=revision, broad=args.broad,
                                    semantic=semantic)
        if args.html:
            from review_packet import write_packet
            findings = report["matches"] if "matches" in report else report["candidates"] + report.get("related", [])
            context = context_for(report)
            if report.get("guide_imports"):
                context["Imports found"] = ", ".join(f"{i['path']} → {i['target']}" for i in report["guide_imports"])
            write_packet(args.html, documents, report["pairs"], findings,
                         skipped=report["skipped"], context=context,
                         coverage=report.get("coverage_notes", ()))
    except (ValueError, OSError) as error:
        parser.error(printable(_reason(error)))
    if args.format == "json":
        print(json.dumps(report, indent=2))
    else:
        print_text(report)
    if report["skipped"] or (not report["pairs"] and changes is None and report["status"] != "no-searchable-changes"):
        return 2
    return int(any(args.fail_on in {"any", c["confidence"]} for c in report.get("candidates", ())))


if __name__ == "__main__":
    raise SystemExit(main())
