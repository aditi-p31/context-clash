"""Locate framework-managed sections without trusting or executing their contents."""

from clash_markdown import FENCE, _visible, front_matter

# Next.js packages/next/src/server/lib/generate-agent-files.ts. Wording varies
# by version. Only delimiters identify a block, never prose or a package name.
_MARKERS = {
    f"<!-- {token}:nextjs-agent-{kind} -->": (kind, token == "BEGIN")
    for kind in ("rules", "feedback", "upgrade") for token in ("BEGIN", "END")
}
_LEGACY_START = "<!-- NEXT-AGENTS-MD-START -->"
_LEGACY_END = "<!-- NEXT-AGENTS-MD-END -->"
_MARKERS.update({_LEGACY_START: ("legacy", True), _LEGACY_END: ("legacy", False)})
_LABELS = {"rules": "agent rules", "feedback": "agent feedback",
           "upgrade": "upgrade reminders", "legacy": "legacy docs index"}


def _markers(text):
    """Read standalone HTML comments, skipping literal examples and metadata."""
    if "nextjs-agent-" not in text and "NEXT-AGENTS-MD-" not in text:
        return
    lines = text.lstrip("\ufeff").splitlines()
    start, _ = front_matter(lines)
    fence, comment = None, False
    for i in range(start, len(lines)):
        line = lines[i]
        if fence:
            closing = FENCE.match(line)
            if closing and closing[1].startswith(fence) and not closing[2].strip():
                fence = None
            continue
        if not comment:
            if line.lstrip(" ").startswith(("\t", ">")) or line.startswith("    "):
                continue
            opening = FENCE.match(line)
            if opening and not (opening[1][0] == "`" and "`" in opening[2]):
                fence = opening[1]
                continue
        stripped = line.strip(" \t")
        # The old agents-md codemod wrote the whole index on one line.
        if stripped.startswith(_LEGACY_START + "[Next.js Docs Index]"):
            if not comment:
                yield i + 1, "legacy", True
                if stripped.endswith(_LEGACY_END):
                    yield i + 1, "legacy", False
            continue
        marker = _MARKERS.get(stripped)
        if marker:
            if not comment:
                yield (i + 1, *marker)
            continue
        _, comment = _visible(line, comment)


def _blocks(text):
    """Bound output to one range per marker family, even for repeated tags."""
    ranges, pending, malformed = {}, set(), set()
    for number, family, begin in _markers(text):
        if (begin and (pending or family in ranges)) or (not begin and family not in pending):
            malformed.update(pending)
            malformed.add(family)
        if begin:
            pending.add(family)
        else:
            pending.discard(family)
        start = ranges[family][0] if family in ranges else number
        ranges[family] = (start, number)
    for family, (start, end) in ranges.items():
        yield family, start, end, family not in malformed and family not in pending


def generated_notes(documents, *, changes=None):
    """Describe marked ranges in AGENTS.md, including nested projects."""
    notes = []
    for path in sorted(documents):
        if path.rsplit("/", 1)[-1] != "AGENTS.md" or (changes is not None and path not in changes):
            continue
        for family, start, end, valid in _blocks(documents[path]):
            label = _LABELS[family]
            if not valid:
                message = f"The Next.js markers for {label} are incomplete, repeated or overlapping."
                check = "Check the opening and closing markers before editing this section."
            elif family == "legacy":
                message = "This block has legacy Next.js docs index markers. A newer generator may replace it."
                check = "Keep project instructions outside the index when updating Next.js."
            else:
                message = f"The markers identify a Next.js-managed block for {label}. Running next dev can rewrite it."
                check = "Put project-specific instructions outside these markers."
                if family == "feedback":
                    check = "Check experimental.agentFeedback before sharing data. Keep local guidance outside this block."
            notes.append({
                "kind": "nextjs-generated" if valid else "nextjs-marker",
                "path": path, "line": start, "end_line": end, "target": None,
                "message": message, "check": check,
            })
    return notes
