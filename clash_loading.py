"""Static guide-loading hints and an explicit project-guide budget check."""

import posixpath
import re
import stat
from collections import deque
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path, PureWindowsPath

from clash_inputs import MAX_FILES, MAX_TOTAL_BYTES, _check_links, _project_root, _read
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


_BOUNDARY = re.compile(r" {0,3}<!--[ \t]*([a-zA-Z0-9_.:-]{1,64})(:|[ \t]+)(start|end)[ \t]*-->[ \t]*")


def _prose(text, *, boundaries=None):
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
        if boundaries is not None and not delimiter:
            marker = _BOUNDARY.fullmatch(raw)
            if marker and all(marker[1].split(":")):
                # Accept "team:rule start" without treating ordinary comments like
                # "example start" as generator markers.
                spaced = marker[2] != ":"
                if not spaced or ":" in marker[1]:
                    boundaries.append((i, marker[1], spaced, marker[3]))
        prior = delimiter
        line, delimiter = _mask(raw, delimiter)
        if line.strip():
            yield line, "\0" if prior or delimiter else raw


def _has_guide_text(lines):
    """An empty generator slot may contain only placeholder comments."""
    delimiter = None
    for raw in lines:
        visible, delimiter = _mask(raw, delimiter)
        if visible.strip():
            return True
    return False


def _marked_blocks(text):
    """Exact sections delimited by paired standalone HTML comments."""
    if "<!--" not in text or "start" not in text or "end" not in text:
        return {}
    markers = []
    for _ in _prose(text, boundaries=markers):
        pass
    lines, blocks, seen = text.splitlines(), {}, set()
    opened = None
    for i, tag, spaced, which in markers:
        # Ambiguous ownership or a broken pair is not evidence of a shared block.
        if which == "start":
            if opened is not None or tag in seen:
                return {}
            seen.add(tag)
            opened = (i, tag, spaced)
        elif opened is None or opened[1:] != (tag, spaced):
            return {}
        else:
            start = opened[0]
            if _has_guide_text(lines[start + 1:i]):
                blocks[tag] = (start + 1, i + 1, lines[start:i + 1])
            opened = None
    return {} if opened is not None else blocks


def _repeated_block(source, target, sections):
    """One content-free advisory per import, even for many matching blocks."""
    originals = sections(target)
    if originals:
        for name, (start, end, block) in sections(source).items():
            if name in originals and originals[name][2] == block:
                line = originals[name][0]
                return {"kind": "claude-repeated-block", "path": source, "line": start,
                        "end_line": end, "target": target,
                        "message": f"This marked block also appears in the imported AGENTS.md at line {line}.",
                        "check": "Check which guide should own these rules and whether a generator writes both copies."}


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

    @lru_cache(maxsize=None)
    def sections(path):
        return _marked_blocks(documents[path])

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
            if agents in visited and not identical:
                duplicate = _repeated_block(claude, agents, sections)
                if duplicate:
                    notes.append(duplicate)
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


# Optional single-directory estimate, separate from the conflict scan.
# https://github.com/openai/codex/blob/f8cc658d4616a071489aa0d2d67a04b57cb20412/codex-rs/core/src/agents_md.rs#L151-L211
def _codex_directories(root, directory):
    relative = Path(directory)
    if (not directory or not directory.isprintable() or relative.anchor or PureWindowsPath(directory).anchor
            or ".." in relative.parts or ".." in PureWindowsPath(directory).parts or ":" in directory):
        raise ValueError("choose a directory relative to the project root, without '..'")
    current = _project_root(root)
    _project_root(current / relative)
    yield current
    for part in relative.parts:
        current = current / part
        try:
            (current / ".git").lstat()
        except FileNotFoundError:
            pass
        else:
            raise ValueError("nested .git marker detected. Start at the nearest project root.")
        yield current


def _codex_guide(directory):
    # Selection precedes reading. An empty override also shadows the regular guide.
    for filename in ("AGENTS.override.md", "AGENTS.md"):
        path = directory / filename
        _check_links(path)
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError:
            continue
        if stat.S_ISREG(mode):
            return path


def codex_budget(root, directory, limit):
    """One trusted local environment. The source file sizes include a UTF-8 BOM and CRLF."""
    if limit <= 0:
        raise ValueError("give a positive byte limit. Zero disables project instructions in Codex.")
    total = required = 0
    remaining = limit
    files = []
    for folder in _codex_directories(root, directory):
        path = _codex_guide(folder)
        if path is None:
            continue
        if len(files) >= MAX_FILES:
            raise ValueError("too many project guides")
        text, size = _read(path)
        total += size
        if total > MAX_TOTAL_BYTES:
            raise ValueError("combined guide size exceeds the 8 MiB scan limit")
        # _read strips a leading UTF-8 signature for regular conflict scans.
        raw = text.encode("utf-8")
        if len(raw) < size:
            raw = b"\xef\xbb\xbf" + raw
        nonblank = bool(raw.decode("utf-8").strip())
        needed = size if nonblank else 0
        required += needed
        prefix = raw[:min(remaining, needed)]
        # The loader truncates before testing for blank text. A blank prefix is discarded.
        consumed = len(prefix) if prefix.decode("utf-8", "replace").strip() else 0
        remaining -= consumed
        omitted = needed - consumed
        files.append({"path": path.relative_to(root).as_posix(), "bytes": size,
                      "status": "blank" if not nonblank else "omitted" if not consumed else
                                "partial" if omitted else "full",
                      "counted_bytes": consumed, "omitted_bytes": omitted,
                      "first_omitted_line": raw[:consumed].count(b"\n") + 1 if omitted else None,
                      "split_utf8": bool(omitted and consumed and raw[consumed] & 0xc0 == 0x80)})
    return {"mode": "codex-budget", "directory": Path(directory).as_posix(),
            "status": "no-guides" if not files else "overflow" if required > limit else "fits",
            "limit_bytes": limit, "required_bytes": required, "over_bytes": max(0, required - limit),
            "remaining_bytes": remaining, "files": files}
