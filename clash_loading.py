"""Static guide-loading hints. Only inspect documents already selected by the scanner."""

import posixpath
import re
from collections import deque
from dataclasses import dataclass, field
from functools import lru_cache

from clash_markdown import FENCE, front_matter

# Claude Code expands relative @file imports up to four hops from a guide.
# https://code.claude.com/docs/en/memory#import-additional-files
# https://developers.openai.com/codex/guides/agents-md
_MAX_HOPS = 4
_MAX_IMPORTS = 512
_IMPORT = re.compile(r"(?<!\S)@((?:\\ |[^\s\\`'\"<>])+)")
_MARKUP = re.compile(r"`+|<!--|-->")
_WRAPPER = re.compile(r"^(?:[-+*] )?(?:see|read|follow|include|import)?[\s.:]*$", re.IGNORECASE)
_TITLE = re.compile(
    r"^ {0,3}#{1,6}\s+(?:shared|(?:claude|agents)\.md|"
    r"(?:(?:project|shared|repository|agent|claude(?: code)?) )?"
    r"(?:rules|notes|context|guidance|guide|instructions))\s*$", re.IGNORECASE)
_HANDLE = re.compile(r"[a-z0-9_-]+(?:/[a-z0-9_-]+)?")


@dataclass
class _Guide:
    imports: set = field(default_factory=set)
    unknown: bool = False
    extra: bool = False


def _mask(raw, delimiter):
    """Ignore comment delimiters within code spans, and backticks within comments."""
    parts = []
    start = 0
    for match in _MARKUP.finditer(raw):
        symbol = match[0]
        if delimiter:
            if symbol == delimiter:
                start = match.end()
                delimiter = None
        elif symbol != "-->":
            parts.append(raw[start:match.start()])
            delimiter = "-->" if symbol == "<!--" else symbol
            if symbol != "<!--":
                parts.append("`code`")
    if not delimiter:
        parts.append(raw[start:])
    return "".join(parts), delimiter


def _prose(text):
    """Mask examples for imports. Keep visible lines verbatim for copy checks."""
    fence = delimiter = None
    lines = text.splitlines()
    start, _ = front_matter(lines)
    for i in range(start, len(lines)):
        raw = lines[i]
        if fence:
            stripped = raw.strip()
            if len(stripped) >= len(fence) and not stripped.strip(fence[0]):
                fence = None
            continue
        if not delimiter:
            marker = FENCE.match(raw)
            if marker and not (marker[1][0] == "`" and "`" in marker[2]):
                fence = marker[1]
                yield "code", "\0"
                continue
            if raw.startswith(("    ", "\t")) or raw.lstrip().startswith(">"):
                yield "code", "\0"
                continue
        elif delimiter != "-->" and not raw.strip():
            delimiter = None
        prior = delimiter
        line, delimiter = _mask(raw, delimiter)
        if line.strip():
            yield line, "\0" if prior or delimiter else raw


def _visible_copy(body, other):
    """A copy must occupy whole lines outside quotes, code blocks and comments."""
    if body.strip("\r\n") not in other:
        return False
    wanted = "\n".join(line for _, line in _prose(body))
    if not wanted or "\0" in wanted:
        return False
    visible = "\n".join(line for _, line in _prose(other))
    return "\n" + wanted + "\n" in "\n" + visible + "\n"


def _guide(path, documents, changed):
    if path not in documents:
        # A changed import can be deleted. Keep it in the affected traversal.
        return _Guide(unknown=True)
    result = _Guide()
    base = posixpath.dirname(path)
    count = 0
    for line, _ in _prose(documents[path]):
        for mention in _IMPORT.finditer(line):
            count += 1
            if count > _MAX_IMPORTS:
                result.unknown = True
                return result
            name = mention[1].replace("\\ ", " ").rstrip(".,;:!?)")
            if not name or name.startswith(("/", "~")) or ":" in name:
                result.unknown = True
                continue
            target = posixpath.normpath(posixpath.join(base, name))
            known = target in documents or (changed is not None and target in changed)
            if known and target != ".." and not target.startswith("../"):
                result.imports.add(target)
            elif not _HANDLE.fullmatch(name):
                # Ignore bare user handles and scoped package names unless supplied.
                result.unknown = True
        if not _TITLE.fullmatch(line) and not _WRAPPER.fullmatch(_IMPORT.sub("", line).strip()):
            result.extra = True
    return result


def _trace(source, target, read):
    """Breadth first so the depth budget follows the shortest route, even in cycles."""
    queue = deque([(source, 0)])
    visited = {source}
    unknown = extra = False
    while queue:
        current, depth = queue.popleft()
        if current == target:
            continue
        guide = read(current)
        extra |= guide.extra
        unknown |= guide.unknown
        for path in guide.imports - visited:
            if depth == _MAX_HOPS:
                unknown = True
                continue
            visited.add(path)
            queue.append((path, depth + 1))
    return visited, unknown, extra


def loading_notes(documents, *, changes=None, generated=(), resolved=None):
    """Report default guide gaps. Optionally append observed import routes to resolved."""
    changed = None if changes is None else set(changes)

    @lru_cache(maxsize=None)
    def read(path):
        return _guide(path, documents, changed)

    notes = []
    managed = {n["path"] for n in generated if n["kind"] == "nextjs-generated"}
    for agents in sorted(documents):
        base, name = posixpath.split(agents)
        if name != "AGENTS.md":
            continue
        covered = unknown = False
        reverse = []
        paths = [posixpath.join(base, guide) for guide in ("CLAUDE.md", ".claude/CLAUDE.md")]
        affected = []
        for claude in paths:
            if claude not in documents:
                continue
            visited, partial, extra = _trace(claude, agents, read)
            identical = documents[claude].strip("\r\n") == documents[agents].strip("\r\n")
            covered |= identical or agents in visited
            unknown |= partial
            if changed is not None and agents not in changed and changed.isdisjoint(visited):
                continue
            affected.append(claude)
            if resolved is not None and agents in visited:
                resolved.append({"path": claude, "target": agents, "wrapper": not (extra or partial)})
            if not identical and (extra or partial):
                if not (partial or read(claude).imports) and _visible_copy(documents[claude], documents[agents]):
                    continue
                reverse.append(claude)
        if not affected:
            continue
        if not covered and (agents in managed or read(agents).extra or read(agents).unknown):
            source = affected[0]
            if unknown:
                kind = "claude-import-unresolved"
                message = "An import could not be traced. AGENTS.md coverage in Claude Code is uncertain."
                check = "Check /memory in Claude Code and review imports outside the scanned guides."
            else:
                kind = "claude-no-import"
                message = "No import of AGENTS.md found. Claude Code defaults to CLAUDE.md here."
                link = "@AGENTS.md" if source == paths[0] else "@../AGENTS.md"
                check = f"If these rules should be shared, consider {link} in CLAUDE.md. Verify with /memory."
            notes.append({"kind": kind, "path": source, "line": None, "target": agents,
                          "message": message, "check": check})
        for claude in reverse:
            check = "Keep shared rules in AGENTS.md and check for AGENTS.override.md."
            if agents in managed:
                check = "Keep shared rules outside the generated block in AGENTS.md."
            notes.append({"kind": "codex-no-auto-load", "path": agents, "line": None, "target": claude,
                          "message": "Codex skips CLAUDE.md during default guide discovery.",
                          "check": check})
    return notes
