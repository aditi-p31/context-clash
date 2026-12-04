"""Find explicit, cross-tool instruction disagreements for a maintainer to review."""

import argparse
import json
import os
import re
import stat
import sys
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

# The same tool families and root-file preference used in Context Clash §3.3.
TOOL_PATHS = (
    ("AGENTS.md",),
    ("CLAUDE.md", ".claude/CLAUDE.md"),
    ("GEMINI.md", ".gemini/GEMINI.md"),
    (".github/copilot-instructions.md",),
    (".cursorrules",),
)
FAMILY = {path: paths[0] for paths in TOOL_PATHS for path in paths}
MAX_BYTES = 1024 * 1024
MANAGERS = r"(?:npm|pnpm|yarn|bun)"
EXECUTABLES = frozenset(
    "bash bun cargo composer dotnet eslint go gradle make mvn node npm npx pnpm "
    "poetry prettier pytest python python3 ruff sh tox uv yarn".split()
)
COMMAND = re.compile(
    r"(?P<directive>(?:do not|don't|never|always|must(?: not)?)\s+)?"
    r"(?:run|execute|use)(?:\s+the\s+command)?\s*:?\s*"
    r"`(?P<command>[^`]+)`[.!]?$", re.IGNORECASE,
)
MANAGER = re.compile(
    rf"(?:(?:this (?:repository|project) (?:requires|uses only)|(?:you )?must use|"
    rf"always use|only use|use only)\s+`?(?P<required>{MANAGERS})`?"
    rf"|use\s+`?(?P<exclusive>{MANAGERS})`?\s+(?:only|exclusively))"
    r"(?:\s+(?:as (?:the|our) package manager|for (?:all )?(?:package management|dependencies)"
    r"|to (?:install|manage) dependencies|in this (?:repository|project|repo)))?[.!]?$",
    re.IGNORECASE,
)
FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})(.*)$")
HEADING = re.compile(r"^ {0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
PLATFORMS = {
    "windows": "windows", "win32": "windows", "linux": "linux",
    "macos": "macos", "osx": "macos", "darwin": "macos",
}


@dataclass(frozen=True)
class Instruction:
    kind: str
    value: str
    line: int
    text: str
    section: str
    platforms: frozenset

    def evidence(self, path):
        return {"path": path, "line": self.line, "text": self.text, "section": self.section}

    def shares_platform_with(self, other):
        return not self.platforms or not other.platforms or bool(self.platforms & other.platforms)


def instructions(text):
    """Recognize complete directives in Markdown prose; leave examples in code blocks alone."""
    fence = None
    headings = []
    section = ""
    platforms = frozenset()
    in_comment = False
    for number, original in enumerate(text.splitlines(), 1):
        if fence:
            stripped = original.lstrip(" ")
            marker = stripped.rstrip()
            if (len(original) - len(stripped) < 4 and len(marker) >= len(fence)
                    and not marker.strip(fence[0])):
                fence = None
            continue
        if in_comment or "<!--" in original:
            in_comment = original.rfind("-->") < original.rfind("<!--") or "-->" not in original
            continue
        marker = FENCE.match(original)
        if marker:
            fence = marker.group(1)
            continue
        if original.startswith(("    ", "\t")):
            continue
        heading = HEADING.match(original)
        if heading:
            level, title = len(heading[1]), heading[2]
            headings = [(depth, label) for depth, label in headings if depth < level]
            headings.append((level, title))
            section = " / ".join(label for _, label in headings)
            words = re.findall(r"\w+", section.lower())
            platforms = frozenset(PLATFORMS[word] for word in words if word in PLATFORMS)
            continue
        line = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", original).strip()
        match = COMMAND.fullmatch(line)
        if match:
            command = match["command"].strip()
            if command.split(" ", 1)[0] in EXECUTABLES:
                directive = (match["directive"] or "").strip().lower()
                kind = "forbid" if directive in {"never", "do not", "don't", "must not"} else "require"
                yield Instruction(kind, command, number, original, section, platforms)
        match = MANAGER.fullmatch(line)
        if match:
            manager = match["required"] or match["exclusive"]
            yield Instruction("manager", manager.lower(), number, original, section, platforms)


def index_instructions(text):
    # Each scope gets one representative line, even when the same directive repeats.
    index = {}
    for instruction in instructions(text):
        key = (instruction.kind, instruction.value)
        index.setdefault(key, {}).setdefault(instruction.platforms, instruction)
    return index


def review_pair(left_path, left_text, right_path, right_text):
    """Return candidate dicts with two verbatim source lines, one per directive disagreement."""
    if left_path not in FAMILY or right_path not in FAMILY:
        raise ValueError("Pass recognized, repository-relative instruction paths.")
    if FAMILY[left_path] == FAMILY[right_path] or left_text == right_text:
        return []
    left = index_instructions(left_text)
    right = index_instructions(right_text)
    results = []
    manager_keys = [key for key in right if key[0] == "manager"]
    for (kind, value), by_scope in left.items():
        if kind == "manager":
            targets = [key for key in manager_keys if key[1] != value]
        else:
            targets = [("forbid" if kind == "require" else "require", value)]
        for target in targets:
            other = right.get(target, {})
            matches = ((a, b) for a in by_scope.values() for b in other.values()
                       if a.shares_platform_with(b))
            match = next(matches, None)
            if match is None:
                continue
            a, b = match
            if kind == "manager":
                rule = "exclusive-package-manager"
                reason = f"The files specify different required package managers ({a.value} and {b.value})."
            else:
                rule = "command-polarity"
                reason = f"One file directs use of a command that the other forbids: {value}"
            results.append({"rule": rule, "reason": reason,
                            "evidence": [a.evidence(left_path), b.evidence(right_path)]})
    return results


def read_instruction(root, relative):
    path = root / relative
    if path.parent != root and path.parent.is_symlink():
        raise ValueError("containing directory is a symbolic link")
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("expected a regular file (symbolic links are skipped)")
    if info.st_size > MAX_BYTES:
        raise ValueError("file exceeds the 1 MiB limit")

    def open_regular(name, flags):
        return os.open(name, flags | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))

    with open(path, "rb", opener=open_regular) as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("expected a regular file")
        contents = stream.read(MAX_BYTES + 1)
    if len(contents) > MAX_BYTES:
        raise ValueError("file exceeds the 1 MiB limit")
    return contents.decode("utf-8-sig")


def discover_documents(root):
    """Read at most one recognized file per tool, preserving root-file priority."""
    if not root.is_dir():
        raise ValueError("repository path must be a directory")
    documents = {}
    skipped = []
    for alternatives in TOOL_PATHS:
        for relative in alternatives:
            try:
                documents[relative] = read_instruction(root, relative)
            except FileNotFoundError:
                continue
            except (OSError, ValueError) as error:
                skipped.append({"path": relative, "reason": str(error)})
            break
    return documents, skipped


def scan_documents(documents, skipped):
    results = []
    pairs = list(combinations(documents, 2))
    for a, b in pairs:
        results.extend(review_pair(a, documents[a], b, documents[b]))
    return {"files": list(documents), "pairs": [list(pair) for pair in pairs], "pairs_reviewed": len(pairs),
            "candidates": results, "skipped": skipped}


def printable(text):
    return "".join(ch if ch.isprintable() else ascii(ch)[1:-1] for ch in text)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", nargs="?", default=".", type=Path)
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--html", type=Path, metavar="FILE", help="create a new local HTML review packet")
    args = parser.parse_args(argv)
    try:
        documents, skipped = discover_documents(args.repository)
        report = scan_documents(documents, skipped)
        if args.html:
            from review_packet import write_packet
            write_packet(args.html, documents, report["pairs"], report["candidates"], skipped=skipped)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    if args.format == "json":
        print(json.dumps(report, indent=2))
    else:
        count = len(report["candidates"])
        pairs = report["pairs_reviewed"]
        print(f"Cross-tool file pairs compared: {pairs}. Instruction files read: {len(report['files'])}.")
        for left, right in report["pairs"]:
            print(f"  {left}  <->  {right}")
        print(f"Review candidates: {count}. Check the scope and surrounding instructions.")
        for item in report["candidates"]:
            print(f"\n[{item['rule']}] {printable(item['reason'])}")
            for e in item["evidence"]:
                print(f"  {e['path']}:{e['line']}  {printable(e['text'])}")
        if not report["pairs_reviewed"]:
            print("At least two supported tool families are needed for a comparison.")
        for entry in report["skipped"]:
            print(f"Skipped {entry['path']}: {printable(entry['reason'])}", file=sys.stderr)
    return 2 if report["skipped"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
