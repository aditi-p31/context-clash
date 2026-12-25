"""Run the checker with more agents, SARIF, GitLab and count-only output.

Every option of context_clash_review.py works here too. This file reads its own
options first and passes the rest on.
"""

import argparse
import json
import sys
from contextlib import contextmanager
from pathlib import Path

import clash_agents
import clash_files
import clash_sarif
from clash_inputs import _reason
from clash_loading import codex_budget
import context_clash_review as review
import review_packet

_active = []


def running():
    return bool(_active)


Once = review.Once


def _parser():
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False, usage=argparse.SUPPRESS)
    group = parser.add_argument_group("agents, code scanning and CI")
    group.add_argument("--list-agents", action="store_true",
                       help="print the agents, their guides, the pages and the date, then exit")
    group.add_argument("--codex-budget", metavar="DIR", action=Once,
                       help="estimate project guide bytes from the repository root to DIR, a relative path. "
                            "Use --fail-on any to exit 1 on overflow.")
    group.add_argument("--project-doc-max-bytes", metavar="N", type=int, action=Once,
                       help="limit for --codex-budget only (default: 32768)")
    group.add_argument("--agents", metavar="LIST", action=Once,
                       help="review the guides read by selected agents, such as claude,cline. "
                            "By default the CLI checks every supported guide. Use all to name every agent. "
                            "The Action and pre-commit hook default to five guide families.")
    group.add_argument("--sarif", type=Path, metavar="FILE", action=Once,
                       help="create a new SARIF 2.1.0 file without guide text")
    group.add_argument("--sarif-include-text", action="store_true",
                       help="add the quoted lines to the SARIF file, for private use")
    group.add_argument("--gitlab", type=Path, metavar="FILE", action=Once,
                       help="create a new GitLab Code Quality .json file without guide text")
    group.add_argument("--path-prefix", metavar="FOLDER", action=Once,
                       help="place of the scanned folder in the repository, for the paths in both files")
    group.add_argument("--missing-files", action="store_true",
                       help="only list files that a guide names but the project does not have. One guide is enough. "
                            "Skills, agents and commands of the project are read too")
    group.add_argument("--counts-only", action="store_true",
                       help="print status and counts, with no path and no guide text")
    return parser


def _names(arguments, *options):
    """Notice an option of the main parser, also in a shortened form."""
    used = {item.split("=", 1)[0] for item in arguments if item.startswith("--") and len(item) > 2}
    return any(option.startswith(name) for name in used for option in options)


def _counts(report):
    candidates = report.get("candidates", ())
    strong = sum(item["confidence"] == "strong" for item in candidates)
    print(f"Context Clash {report['status']}. Guides read: {len(report['files'])}. "
          f"Pairs compared: {report['pairs_reviewed']}. Candidates: {len(candidates)} ({strong} strong). "
          f"Coverage notes: {len(report.get('coverage_notes', ()))}. Scan limitations: {len(report['skipped'])}.")


@contextmanager
def _recording(selected, counts_only, check=lambda root: None):
    """Add the agent of each guide to the report, and keep the report and its scope for the export files.

    check gets the folder before anything in it is read.
    """
    seen = {"guides": "all"}
    state = {"text": False}
    known = {name: getattr(review, name) for name in (
        "scan_documents", "review_edits", "context_for", "print_text", "load_project", "discover_documents")}
    known_packet = review_packet.write_packet

    def load(root):
        check(root)
        return known["load_project"](root)

    def discover(root):
        check(root)
        seen["guides"] = "root-only"
        return known["discover_documents"](root)

    def with_agents(candidates):
        """Say after the check of each finding for which agents it holds. The JSON report has a key for it."""
        return [dict(item, check=f"{item['check']} {clash_agents.holds(item)}") if "agents" in item else item
                for item in candidates]

    def scan(documents, *args, **options):
        report = known["scan_documents"](documents, *args, **options)
        # Say nothing new about a project that has none of the new files.
        if not options.get("explicit") and (selected or any(map(clash_agents.is_new, documents))):
            report["agents"] = {"selected": list(selected) or None, "guides":
                                clash_agents.guide_agents(documents, selected)}
        if options.get("root") is not None and options.get("edits") is None:
            # Say nothing new about a project without such a path.
            missing = clash_files.look_up(options["root"], documents, only=options.get("changes"))
            if missing:
                report["missing_files"] = missing
        seen["report"] = report
        return report

    def edits(*args, **options):
        report = known["review_edits"](*args, **options)
        if "agents" in seen["report"]:
            report.setdefault("agents", seen["report"]["agents"])
        seen["report"] = report
        return report

    def context(report):
        result = known["context_for"](report)
        if "agents" in report and not state["text"]:
            result["Guides by agent"] = "; ".join(
                clash_agents.describe(report["agents"]["guides"])) or clash_agents.NO_GUIDE
        links = [note["path"] for note in report.get("coverage_notes", ()) if note["kind"] == "agent-link-skipped"]
        if report.get("missing_files") and not state["text"]:
            result["Files that a guide names but the project does not have"] = "; ".join(
                " ".join(clash_files.describe(item)) for item in report["missing_files"])
        if links and not state["text"]:
            result["Links that were not followed"] = ", ".join(links)
        away = [note["path"] for note in report.get("coverage_notes", ())
                if note["kind"] == "agent-root-only" and note["path"] not in report["files"]]
        if away and not state["text"]:
            result["Guides in a subfolder that were not read"] = ", ".join(away)
        return result

    def packet(output, documents, pairs, findings, **options):
        # The HTML report can only point at guides that were read. The other paths are in its list of facts.
        options["coverage"] = [note for note in options.get("coverage", ()) if note["path"] in documents]
        return known_packet(output, documents, pairs, with_agents(findings), **options)

    def text(report):
        if counts_only:
            return _counts(report)
        if "agents" in report:
            guides = clash_agents.describe(report["agents"]["guides"])
            print("Guides and the agents that read them." if guides else clash_agents.NO_GUIDE)
            for entry in guides:
                print("  " + review.printable(entry))
        state["text"] = True
        if "candidates" in report:
            report = dict(report, candidates=with_agents(report["candidates"]))
        known["print_text"](report)
        clash_files.print_section(report.get("missing_files"), review.printable)

    _active.append(True)
    try:
        for name, value in zip(known, (scan, edits, context, text, load, discover)):
            setattr(review, name, value)
        review_packet.write_packet = packet
        yield seen
    finally:
        for name, value in known.items():
            setattr(review, name, value)
        review_packet.write_packet = known_packet
        _active.pop()


def _missing_files(selected, rest):
    """Look only for files that are gone. Return 1 with --fail-on any if there is one."""
    parser = argparse.ArgumentParser(prog="context-clash --missing-files", allow_abbrev=False)
    parser.add_argument("repository", nargs="?", type=Path, default=Path("."))
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--fail-on", choices=("never", "any"), action="append")
    options = parser.parse_args(rest)
    if options.fail_on and len(set(options.fail_on)) > 1:
        parser.error("conflicting --fail-on thresholds")
    options.fail_on = options.fail_on[0] if options.fail_on else "never"
    try:
        with clash_agents.reading(selected):
            documents, skipped = review.load_project(options.repository)
        listing = clash_files.project_listing(options.repository)
        if not selected:
            more, unread = clash_files.more_guides(options.repository, listing, documents)
            documents.update(more)
            skipped = skipped + unread
        found = clash_files.missing_files(documents, listing)
    except (ValueError, OSError) as error:
        parser.error(review.printable(review._reason(error)))
    if options.format == "json":
        print(json.dumps({"version": review.VERSION, "files": sorted(documents), "missing_files": found,
                          "skipped": skipped}, indent=2))
    else:
        print(f"Context Clash {review.VERSION}. Guides read: {len(documents)}.")
        clash_files.print_section(found, review.printable)
        if not found:
            print("No missing file was found. Paths that may be examples or new files are left out.")
        for entry in skipped:
            print(f"Skipped {review.printable(entry['path'])}: {review.printable(entry['reason'])}", file=sys.stderr)
    if skipped or not documents:
        return 2
    return int(options.fail_on == "any" and bool(found))


def _budget(parser, args, rest):
    budget = argparse.ArgumentParser(prog="context-clash --codex-budget DIR", allow_abbrev=False)
    budget.add_argument("repository", nargs="?", type=Path, default=Path("."))
    budget.add_argument("--format", choices=("text", "json"), action=Once)
    budget.add_argument("--fail-on", choices=("never", "any"), action=Once)
    options = budget.parse_args(rest)
    if args.counts_only and options.format:
        parser.error("--counts-only replaces the text report. Leave out --format.")
    limit = 32768 if args.project_doc_max_bytes is None else args.project_doc_max_bytes
    try:
        report = codex_budget(options.repository, args.codex_budget, limit)
    except (OSError, ValueError) as error:
        parser.error(_reason(error))
    if options.format == "json":
        print(json.dumps(dict(version=review.VERSION, **report), indent=2))
    else:
        print(f"Codex project guide estimate: {report['status']}. {len(report['files'])} files. "
              f"{report['required_bytes']} bytes needed, {report['limit_bytes']} limit, {report['over_bytes']} over.")
        if not args.counts_only:
            for f in report["files"]:
                line = f", first omitted byte on line {f['first_omitted_line']}" if f["omitted_bytes"] else ""
                if f["split_utf8"]:
                    line += " (inside a UTF-8 character)"
                print(f"  {f['path']}: {f['status']}, {f['counted_bytes']} of {f['bytes']} bytes counted{line}")
            print("Static estimate for the selected root, default filenames and one working directory. "
                  "No client settings or prompt inspected.")
    if report["status"] == "no-guides":
        return 2
    return int(report["status"] == "overflow" and options.fail_on == "any")


def run(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = _parser()
    args, rest = parser.parse_known_args(argv)
    options = rest[:rest.index("--")] if "--" in rest else rest  # What follows is no option for the main parser.
    helped = "-h" in options or _names([item for item in options if item.split("=", 1)[0] != "--h"], "--help")
    # The main parser also takes -hh for help.
    if (args.sarif is not None or args.gitlab is not None or _names(options, "--html")) and (
            args.list_agents or helped or _names(options, "--version") or any(o.startswith("-h") for o in options)):
        parser.error("This call scans nothing and writes no file. Leave out --sarif, --gitlab and --html.")
    if args.list_agents:
        if rest not in ([], ["--format", "json"], ["--format=json"]) or args != parser.parse_args(["--list-agents"]):
            parser.error("Use --list-agents alone or with --format json.")
        if rest:
            print(json.dumps(clash_agents.listing(), indent=2))
        else:
            clash_agents.print_listing()
        return 0
    # The main parser refuses --h, because it can also mean --html.
    if helped:
        try:
            with _recording((), False):
                review.main(["--help"])
        except SystemExit:
            print("\n" + parser.format_help().strip())
        return 0
    if args.codex_budget is not None:
        if args.missing_files:
            parser.error("Run --missing-files and --codex-budget separately.")
        if (args.agents not in (None, "codex") or args.sarif or args.sarif_include_text or args.gitlab
                or args.path_prefix is not None):
            parser.error("--codex-budget is a separate check for Codex. Leave out other agents and code scanning options.")
        return _budget(parser, args, rest)
    if args.project_doc_max_bytes is not None:
        parser.error("--project-doc-max-bytes needs --codex-budget DIR.")
    selected, named = (), None
    try:
        if args.agents is not None:
            selected = named = clash_agents.parse_agents(args.agents)
            if _names(rest, "--pair", "--setup-semantic"):
                raise ValueError("--agents needs a project. It cannot be used with --pair or --setup-semantic.")
        if args.missing_files:
            if args.sarif or args.gitlab or args.path_prefix or args.counts_only or args.sarif_include_text:
                raise ValueError("--missing-files writes text or JSON. Use it with a folder, --agents, --format "
                                 "and --fail-on any.")
            return _missing_files(selected, rest)
        prefix = clash_sarif.check_prefix(args.path_prefix or "")
        exports = [item for item in ((args.sarif, ".sarif"), (args.gitlab, ".json")) if item[0] is not None]
        if exports and _names(rest, "--changed-since", "--review-since", "--related-since"):
            raise ValueError("--sarif and --gitlab cannot be used with --changed-since, --review-since or "
                             "--related-since. A file with only part of the findings makes the other alerts "
                             "look closed when it is uploaded.")
        if exports and _names(rest, "--pair", "--focus", "--setup-semantic"):
            raise ValueError("--sarif and --gitlab need a project review with conflict candidates.")
        if args.sarif_include_text and args.sarif is None:
            raise ValueError("--sarif-include-text needs --sarif FILE.")
        if prefix and not exports:
            raise ValueError("--path-prefix needs --sarif FILE or --gitlab FILE.")
        if args.counts_only and _names(rest, "--format", "--focus", "--related-since", "--setup-semantic"):
            raise ValueError("--counts-only replaces the text report. Leave out --format and line lookup.")
        for path, suffix in exports:
            clash_sarif.check_target(path, suffix)
    except ValueError as error:
        parser.error(str(error))

    def check(root):
        if exports and not prefix and clash_sarif.below_top(root):
            parser.error("This folder is a part of a Git checkout. Give its place from the top with --path-prefix, "
                         "such as --path-prefix apps/web.")

    with clash_agents.reading(selected), _recording(selected, args.counts_only, check) as seen:
        code = review.main(rest)
    try:
        if args.sarif is not None:
            clash_sarif.write_json(args.sarif, clash_sarif.sarif_log(
                seen["report"], prefix=prefix, include_text=args.sarif_include_text, agents=named,
                guides=seen["guides"]))
        if args.gitlab is not None:
            clash_sarif.write_json(args.gitlab, clash_sarif.gitlab_report(seen["report"], prefix=prefix))
    except OSError:
        print("A report file could not be created. Check the folder and choose a new file.", file=sys.stderr)
        return 2
    return code


if __name__ == "__main__":
    raise SystemExit(run())
