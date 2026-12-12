"""Compare literal path instructions without touching any referenced file."""

import re

_QUALIFIED = re.compile(
    r"\b(?:except\w*|unless|permission|approval|approved|authorized|allowed|requested|consent|"
    r"may|could|can|optional|example|formerly|instead|alternatively|ignore|gitignore)\b|\?",
    re.IGNORECASE,
)
_NEG = r"(?:never|do not|don't|must not|should not|avoid)"
_ACT = (r"(?P<action>hand[- ]edit|edit|change|modify|rewrite|update|touch|write|create|"
        r"append|add|insert|patch|commit|track|check in|git add)")
_BAN = re.compile(r"\b" + _NEG + r"\s+(?:(?:manually|directly|ever)\s+)?" + _ACT + r"\b", re.IGNORECASE)
_DO = re.compile(r"^(?:(?:you|developers|agents|contributors)\s+)?"
                 r"(?:(?:always|must|please|manually|directly|then|also)\s+){0,3}" + _ACT + r"\b", re.IGNORECASE)
_AUTO = re.compile(r"\b(?:regenerate|generate|codegen|autogenerate|automatically|generator)\b", re.IGNORECASE)
_FILE = re.compile(r"(?<![\w.:/~$@*-])(?:\./)?[\w.-]+(?:/[\w.-]+)*(?:/\*\*|/)?"
                   r"(?=[`'\")\s,;:!?]|\.$|$)")


def _literal(text):
    paths = []
    for match in _FILE.finditer(text):
        value = match[0].rstrip(".")
        if value.startswith("./"):
            value = value[2:]
        if not value or not ("/" in value or "." in value):
            continue
        root = value.rstrip("*/")
        if len(root) > 240 or any(s in {"", ".", ".."} for s in root.split("/")):
            return None
        paths.append(root)
    return paths[0] if len(paths) == 1 else None


def extract_paths(passages):
    rules = []
    for p in passages:
        if p.shell or len(p.body) > 512:
            continue
        text = p.body.replace("**", "").replace("’", "'").strip()
        if _QUALIFIED.search(text) or _QUALIFIED.search(p.section):
            continue
        # An explicit manual step for one task can contradict a blanket ban.
        conditional = re.match(r"^(?:if|when|after|for)\b[^,;]{1,120},\s+", text, re.IGNORECASE)
        if conditional:
            text = text[conditional.end():]
        if re.search(r"\b(?:if|when)\b", text, re.IGNORECASE):
            continue
        ban = _BAN.search(text)
        if ban and conditional:
            continue
        match = ban or _DO.match(text)
        if not match:
            continue
        action = match["action"].lower()
        track = action in {"git add", "commit", "track", "check in"}
        if not ban and not track and _AUTO.search(text) and not re.search(r"(?i)\b(?:hand-edit|manually)\b", text):
            continue
        if not ban and re.search(r"\b(?:not|never|without|from|via|using|by running)\b", text, re.IGNORECASE):
            continue
        target = _literal(text)
        if target:
            rules.append((track, bool(ban), target, p))
        if len(rules) > 64:
            break
    return rules


def path_rules(a, b, selected=None):
    """Keep source order and require an exact path or a slash-delimited child."""
    left, right = a.path_policies, b.path_policies
    seen = set()
    for track, banned, x, first in left:
        for other_track, other_banned, y, second in right:
            if selected is not None and first.number not in selected[0] and second.number not in selected[1]:
                continue
            if track != other_track or banned == other_banned:
                continue
            root, target = (x, y) if banned else (y, x)
            if target != root and not target.startswith(root + "/"):
                continue
            if (track, target) in seen:
                continue
            seen.add((track, target))
            if track:
                yield ("protected-tracking", f"A guide asks to track ‘{target}’ under a no-commit rule.",
                       "Check version-control policy and whether this path is explicitly exempt.", first, second)
            else:
                yield ("protected-edit", f"A requested edit to ‘{target}’ overlaps a protected path.",
                       "Check whether to edit the source or regenerate the file instead.", first, second)
            if len(seen) >= 16:
                return
