"""Write findings for code scanning (SARIF 2.1.0) and GitLab Code Quality, without guide text.

The scanner's reasons and checks can repeat commands, names and values from the
guides. This module never copies them. It has one fixed title and one fixed
check for each rule. Quoted lines appear only on request.
"""

import hashlib
import json
import os
import re
from collections import Counter
from urllib.parse import quote

import clash_agents
from clash_inputs import _check_links

HOME = "https://github.com/aditi-p31/context-clash"
SCHEMA = "https://docs.oasis-open.org/sarif/sarif/v2.1.0/errata01/os/schemas/sarif-schema-2.1.0.json"
# A finding asks a person to compare two lines. It is never an "error", which
# SARIF keeps for a serious problem. "warning" is a direct match of two lines.
LEVELS = {"strong": "warning", "review": "note", "semantic": "note", "related": "note"}
SEVERITIES = {"strong": "minor", "review": "info", "semantic": "info", "related": "info"}
RULES = {
    "artifact-update": ("Directions about updating generated files may differ",
                        "Confirm who may regenerate these files and under which conditions."),
    "branch-base": ("Different starting branches", "Check the target branch of the intended pull request."),
    "branch-policy": ("Stay on the branch or start a new one", "Check the default when no branch is named."),
    "command-polarity": ("One guide uses a command that the other forbids",
                         "Check that both lines govern the same task and working directory."),
    "command-replaced": ("One guide replaces a command that the other still uses",
                         "Check the replacement and which workflow each guide covers."),
    "destination": ("Different places for the same kind of file",
                    "Check existing definitions, module boundaries and exports."),
    "edit-contrast": ("An edited line may disagree with another guide",
                      "Check the actor, the conditions and the exceptions in both lines."),
    "exclusive-output": ("Different exclusive destinations for one output",
                         "Check that both guides mean the same output, workflow and working directory."),
    "exclusive-package-manager": ("Different package managers",
                                  "Check the packageManager field, the lockfile and the package boundaries."),
    "file-type": ("A request to commit files overlaps a tracking restriction",
                  "Check the ignore rules and whether this file type has an exception."),
    "final-image": ("Different final container images", "Check the last build stage and the deployment target."),
    "git-action": ("A Git command meets a restriction on that action",
                   "Verify who can perform this action and whether an exception applies."),
    "http-response": ("Different success codes for an API response",
                      "Check the endpoint, the method and the API contract."),
    "import-policy": ("One guide restricts an import that the other asks for",
                      "Check the module boundary and the import rules of the linter."),
    "indentation": ("Different indentation", "Check the formatter settings and which files each guide covers."),
    "locale-format": ("Different formats for locale files", "Check which catalog each guide describes."),
    "merge-policy": ("One guide requires a merge method that the other forbids",
                     "Check merge settings and exceptions for the target branch."),
    "naming-prefix": ("Different naming prefixes",
                      "Check whether this component or library has an explicit exception."),
    "package-ban": ("One guide prohibits a package manager that the other names",
                    "Verify the package scope, the installation command and the lockfile."),
    "package-manager": ("Different package managers",
                        "Check the packageManager field, the lockfile and which part of the project each guide covers."),
    "protected-edit": ("A requested edit overlaps a protected path",
                       "Check whether to edit the source or regenerate the file instead."),
    "protected-object": ("A requested edit overlaps a protection rule",
                         "Check whether the protected files have an exception for this task."),
    "protected-tracking": ("One guide asks to track a path that the other keeps out of commits",
                           "Check version-control policy and whether this path is explicitly exempt."),
    "python-environment": ("Different Python setup steps", "Check which file the install command should use."),
    "quotes": ("Different quotes for strings", "Check the formatter settings and which files each guide covers."),
    "related-prose": ("Two related passages", "Compare the subject, conditions and exceptions."),
    "runtime-version": ("Different runtime versions",
                        "Compare the runtime pin with the build configuration and the CI matrix."),
    "script-manager": ("A script uses a different package manager than required",
                       "Check the working directory, packageManager and scripts in package.json for an exception."),
    "script-name": ("Different script names for a similar task",
                    "Compare the package scripts, working directories and lifecycle hooks."),
    "semantic-contrast": ("Two passages may contradict each other",
                          "Check the actor, the conditions and the exceptions in both lines."),
    "semicolons": ("Different rules for semicolons", "Check the formatter settings and which files each guide covers."),
    "task-runner": ("Different task runners",
                    "Check which task runners exist and whether one delegates to the other."),
    "tenant-filter": ("Different tenant filter rules", "Check the query scope and the data that each guide covers."),
    "test-environment": ("Different settings for the same test job",
                         "Check the intended test job, matrix entries and environment overrides."),
    "toolchain": ("Different tools for the same purpose",
                  "Check whether these serve separate components, suites or migration stages."),
    "validation-policy": ("Different rules about a resource during validation",
                          "Compare the test conditions and check whether both workflows may use the resource."),
    "writing-language": ("Different languages for the same kind of text",
                         "Check which text each guide covers."),
}
OTHER = ("Two guides may disagree", "Read both lines and check their scope.")
NOTES = {
    "nextjs-generated": "Next.js can rewrite this block. Keep project rules outside its markers.",
    "nextjs-marker": "Inspect the Next.js opening and closing markers before editing this section.",
    "claude-repeated-block": "The same marked block occurs in a guide and its import. Check which file should own it.",
    "claude-no-import": "No import of AGENTS.md was found. Check shared rules with /memory in Claude Code.",
    "claude-import-unresolved": "An import could not be traced. Check /memory in Claude Code.",
    "codex-no-auto-load": "Codex does not load CLAUDE.md by default. Check whether shared rules belong in AGENTS.md.",
    "agent-first-match": "One agent prefers one guide in this folder over another. Check which guide it loads.",
    "agent-link-skipped": "A link can lead to a guide that was not read. The scan follows no links.",
    "agent-root-only": "One agent reads this kind of guide from the project root only.",
    "agent-rule-discarded": "One agent drops this rule file because its front matter has no known trigger.",
    "agent-header-loads": "The header may not be valid YAML as written. By the page of a named agent, "
                          "this rule file then loads without a limit. Put the pattern in quotes.",
    "agent-header-unclear": "The header may not be valid YAML as written. Its scope stays unclear, unless the page "
                            "of a named agent says that the whole file loads. Put the pattern in quotes.",
}
# A problem in a header is private. The shared file holds only how many files have one.
COUNTED = ("agent-header-loads", "agent-header-unclear")
ADVICE = ("This is a candidate for review. Both lines can be right for different tasks. "
          "A scan without this result does not show that the guides agree.")


def note_text(kind):
    """The fixed text of a note. It names the agent if the note is about one agent."""
    text, agent = NOTES.get(kind, "Review this guide locally."), getattr(kind, "agent", "")
    return text.replace("One agent", agent, 1) if agent else text


class Guidance(dict):
    """The Action's texts for notes. A note about one agent names it."""

    def get(self, kind, default=None):
        return note_text(kind) if getattr(kind, "agent", "") else super().get(kind, default)


def selection(agents):
    """Say for which agents a review was made. None means that no agents were named."""
    return "none named" if agents is None else "all" if agents == clash_agents.ALL else ",".join(agents)


def category(prefix="", agents=None, guides="all"):
    """Name the scope of a scan for automationDetails.id. Two scans with another scope get another name.

    guides is "all", "root-only" for the option of this name, or "five-families" for the Action without agents.
    GitHub replaces the results of an earlier file with the same category, so a scan that reads less must not
    share one. A quoted folder never holds a plain "=".
    """
    parts = ["context-clash", *([quote(prefix)] if prefix else [])]
    if agents is None or guides != "all":
        parts.append("guides=" + guides)
    if agents is not None:
        parts.append("agents=" + selection(agents))
    return "/".join(parts) + "/"


def below_top(folder):
    """Say whether a folder is inside a Git checkout and not its top. Its paths then need a prefix."""
    top = place = os.path.realpath(str(folder))
    while not os.path.lexists(os.path.join(place, ".git")):
        above = os.path.dirname(place)
        if above == place:
            return False
        place = above
    return place != top and os.path.isdir(top)


def simple_path(path):
    """The Action's rule for paths that it may show."""
    return bool(re.fullmatch(r"[a-zA-Z0-9_./ -]{1,180}", path)) and not path.startswith("/") \
        and ".." not in path.split("/")


def check_prefix(value):
    """Accept the scanned folder's place in the repository, such as apps/web."""
    value = value.strip("/") if value not in {"", "."} else ""
    if value and (not value.isprintable() or "\\" in value or ":" in value
                  or any(part in {"", ".", ".."} for part in value.split("/"))):
        raise ValueError("Give --path-prefix as a folder inside the repository, such as apps/web.")
    return value


def _join(prefix, path):
    return prefix + "/" + path if prefix else path


def fingerprints(candidates, prefix=""):
    """Identify findings by rule, both guide paths and their order in those guides.

    Nothing here comes from guide text, not even as a hash. A short line could
    be guessed from its hash.
    """
    groups = {}
    for index, item in enumerate(candidates):
        a, b = item["evidence"]
        groups.setdefault((item["rule"], _join(prefix, a["path"]), _join(prefix, b["path"])), []).append(
            (a["line"], b["line"], index))
    result = [""] * len(candidates)
    for key, members in groups.items():
        digest = hashlib.sha256("\0".join(("context-clash/v1", *key)).encode("utf-8", "surrogatepass")).hexdigest()
        for number, (_, _, index) in enumerate(sorted(members), 1):
            result[index] = f"{digest[:32]}:{number}"
    return result


def _location(path, prefix, line=None, text=None):
    place = {"artifactLocation": {"uri": quote(_join(prefix, path).encode("utf-8", "surrogateescape"), safe="/"),
                                  "uriBaseId": "%SRCROOT%"}}
    if line:
        place["region"] = {"startLine": line}
        if text is not None:
            place["region"]["snippet"] = {"text": text}
    return {"physicalLocation": place}


def _escape(text):
    # Square brackets start a link in a SARIF message. Braces start an argument.
    return re.sub(r"([\\\[\]])", r"\\\1", text).replace("{", "{{").replace("}", "}}")


def _with_agents(check, item):
    """Add for which agents a finding holds. The names come from the agent table."""
    return f"{check} {clash_agents.holds(item)}".rstrip()


def sarif_log(report, *, prefix="", include_text=False, withhold=False, agents=None, guides="all"):
    """Build the log. With withhold, leave out every path that the Action would not show.

    agents is the value of parse_agents, or None if no agents were named. For guides see category().
    """
    from context_clash_review import VERSION

    def shown(path):
        return not withhold or simple_path(_join(prefix, path))

    names = sorted(RULES)
    results, hidden = [], 0
    prints = fingerprints(report["candidates"], prefix)
    for item, fingerprint in zip(report["candidates"], prints):
        a, b = item["evidence"]
        if not shown(a["path"]):
            hidden += 1
            continue
        title, check = RULES.get(item["rule"], OTHER)
        first = f"{_join(prefix, a['path'])}:{a['line']}"
        second = f"{_join(prefix, b['path'])}:{b['line']}"
        other = f"[{_escape(second)}](1)" if shown(b["path"]) else "a guide whose path is withheld"
        result = {
            "ruleId": item["rule"], "level": LEVELS.get(item["confidence"], "note"),
            "message": {"text": f"{title} ({item['rule']}, {item['confidence']}). "
                                f"Compare {_escape(first)} with {other}. {_with_agents(check, item)}"},
            "locations": [_location(a["path"], prefix, a["line"], a["text"] if include_text else None)],
            "partialFingerprints": {"primaryLocationLineHash": fingerprint},
            "properties": {"confidence": item["confidence"]},
        }
        if "agents" in item:
            result["properties"]["agents"] = item["agents"]
        if item["rule"] in RULES:
            result["ruleIndex"] = names.index(item["rule"])
        if shown(b["path"]):
            related = _location(b["path"], prefix, b["line"], b["text"] if include_text else None)
            result["relatedLocations"] = [dict(related, id=1, message={"text": "The other guide"})]
        results.append(result)

    notices = []
    for note in report.get("coverage_notes", ()):
        if note["kind"] in COUNTED:
            continue
        notice = {"descriptor": {"id": "coverage/" + note["kind"]}, "level": "note",
                  "message": {"text": "Guide coverage. " + note_text(note["kind"])}}
        if shown(note["path"]):
            notice["locations"] = [_location(note["path"], prefix, note.get("line"))]
        notices.append(notice)
    for kind in COUNTED:
        count = sum(note["kind"] == kind for note in report.get("coverage_notes", ()))
        if count:
            notices.append({"descriptor": {"id": "coverage/" + kind}, "level": "note",
                            "message": {"text": f"Rule files with a header that needs a look: {count}. "
                                                "Run a private local scan for the paths."}})
    for entry in report["skipped"]:
        notice = {"descriptor": {"id": "scan/limitation"}, "level": "warning",
                  "message": {"text": "Part of the project was not reviewed. Run a private local scan for the reason."}}
        if entry["path"] != "." and entry["path"].isprintable() and shown(entry["path"]):
            notice["locations"] = [_location(entry["path"], prefix)]
        notices.append(notice)
    if hidden:
        notices.append({"descriptor": {"id": "scan/withheld"}, "level": "warning",
                        "message": {"text": f"{hidden} findings are not listed because their paths are withheld."}})

    described = {"coverage/" + kind: text for kind, text in NOTES.items()}
    described.update({"scan/limitation": "Part of the project was not reviewed.",
                      "scan/withheld": "A finding was left out because its path is withheld."})
    return {
        "$schema": SCHEMA, "version": "2.1.0",
        "runs": [{
            "tool": {"driver": {
                "name": "Context Clash", "version": VERSION, "informationUri": HOME,
                "rules": [{"id": name, "name": name, "shortDescription": {"text": RULES[name][0] + "."},
                           "fullDescription": {"text": RULES[name][0] + ". " + ADVICE},
                           "help": {"text": RULES[name][1] + " " + ADVICE},
                           "defaultConfiguration": {"level": "note"},
                           "properties": {"tags": ["agent-instructions"]}} for name in names],
                "notifications": [{"id": name, "shortDescription": {"text": described[name]}}
                                  for name in sorted(described)],
            }},
            "automationDetails": {"id": category(prefix, agents, guides)},
            # A partial scan can miss findings, so it must not look like a clean run.
            "invocations": [{"executionSuccessful": report["status"] != "incomplete",
                             "toolExecutionNotifications": notices}],
            "originalUriBaseIds": {"%SRCROOT%": {"description": {"text": "The root of the repository."}}},
            "results": results,
            "properties": {"status": report["status"], "agents": selection(agents),
                           "guides": len(report["files"]), "pairs": report["pairs_reviewed"]},
        }],
    }


def gitlab_report(report, *, prefix=""):
    """Build the JSON array that GitLab reads as a Code Quality report."""
    rows = []
    for item, fingerprint in zip(report["candidates"], fingerprints(report["candidates"], prefix)):
        a, b = item["evidence"]
        title, check = RULES.get(item["rule"], OTHER)
        rows.append({
            "description": f"{title}. Compare with {_join(prefix, b['path'])}:{b['line']}. "
                           f"{_with_agents(check, item)}",
            "check_name": "context-clash/" + item["rule"], "fingerprint": fingerprint,
            "severity": SEVERITIES.get(item["confidence"], "info"),
            "location": {"path": _join(prefix, a["path"]), "lines": {"begin": a["line"]}},
        })
    return rows


def check_target(path, suffix):
    """Refuse a wrong ending or an existing file before the scan starts. A scan reads package.json."""
    if path.suffix.lower() != suffix or path.name.lower() == "package.json":
        raise ValueError(f"Choose a new {suffix} file for this report.")
    if os.path.lexists(str(path)):
        raise ValueError(f"The {suffix} report exists already. Choose a new file.")


def write_json(path, data):
    """Create a new UTF-8 file with LF line ends that only its owner can read on POSIX."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(str(path), flags, 0o600), "w", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, indent=2)
        stream.write("\n")


def summary(rules):
    """Count rule names for tables."""
    return dict(sorted(Counter(rules).items()))


def workspace_target(workspace, value):
    """Check the Action's output path. It is a new .sarif file inside the workspace."""
    parts = value.split("/")
    if (len(value) > 180 or not value.endswith(".sarif")
            or not all(re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*", part) for part in parts)):
        raise ValueError("invalid SARIF path")
    target = workspace.joinpath(*parts)
    _check_links(target)
    if not target.parent.is_dir() or os.path.lexists(str(target)):
        raise ValueError("invalid SARIF path")
    return target
