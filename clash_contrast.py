"""Optional prose triage. Surface shared subjects and a possible contrast for a human."""

import re
from collections import defaultdict
from dataclasses import dataclass

STOP = set("""
all allow always any are before after both can change changes changed check checks code command commands
commit commits could create current default developer developers development different direct directly each
every existing file files first following for from has have here how include including into its just local
locally make more must never new not now off old once one only open other our over patch please project pull
request repository repo require required requires run runs same set should skip source step submit task
that the their them then these they this those through two update updated updates use used uses using
when where which while will with without work working would write you your and but also any add adding
ensure edit correct modify user guide avoid keep made per issue
""".split())  # noqa: SIM905
DISTINCT = {
    "test", "unit", "build", "install", "version", "fix", "feature", "package", "command",
    "review", "branch", "main", "release", "merge", "config", "example", "always", "need",
}
NEGATIVE = re.compile(r"\b(?:never|avoid|forbid(?:s|den)?|banned|prohibited|mustn['’]t|"
                      r"do not|must not|don['’]t|cannot|no longer|not allowed|"
                      r"keep .{1,52} (?:out of|free of)|without (?:a |an )?)\b", re.IGNORECASE)
GUARDED = re.compile(r"\b(?:unless|exception|except|permission|approv\w*|may|might|could|"
                     r"optional|formerly|legacy|deprecated|historical|previously|for example|"
                     r"signs? off|if requested|no need|dry-run|instead|unprotected|previously)\b|\?", re.IGNORECASE)
ASSERT = re.compile(r"\b(?:use|always|must|should|make|needs?|requires?|keep|put|apply|add|"
                    r"edit|run|write|commit|push|install|change|include|submit|start|set|"
                    r"update|create|ensure|send|maintain|sync|merge|format|generate|replace|"
                    r"remove|delete|refresh|store|move|retain|enable|disable|indent|implement)\b", re.IGNORECASE)
# Each group is a *possible* choice for one task. The subject and scope checks
# still apply. A match never proves that the options are mutually exclusive.
CHOICES = (
    ("indentation", (r"spaces?", r"tabs?")),
    ("naming", (r"snake_case", r"(?:lower)?camelcase", r"(?:uppercamelcase|pascalcase)", r"kebab-case")),
    ("package manager", ("npm", "yarn", "pnpm", "bun")),
    ("execution environment", (r"containers?|docker", r"host(?: machine)?", r"virtual machine")),
    ("network access", ("offline", "online|live")),
    ("file placement", ("colocated|co-located|next to|alongside", "central|centralized|separate directory")),
    ("data retention", ("retain|preserve", "remove|delete")),
    ("branch update", (r"rebas(?:e|ing)", r"merg(?:e|ing)")),
    ("time zone", ("utc|gmt", r"(?:america|europe|asia|africa|australia|pacific)/[\w_]+", "local time")),
    ("dependency scope", ("runtime|production", "development-only|dev-only")),
    ("line endings", ("crlf", "lf")),
)
OPTIONS = [(label, [re.compile(r"\b(?:" + pattern + r")\b", re.IGNORECASE) for pattern in group])
           for label, group in CHOICES]
VERBS = {
    "edit": ["modify", "change", "update", "refresh", "rewrite", "alter", "append", "edit", "regenerate"],
    "run": ["run", "invoke", "execute", "launch", "apply"],
    "commit": ["commit", "commits", "track", "stage"],
    "install": ["install", "add", "introduce"],
    "push": ["push", "publish"],
    "access": ["contact", "requests", "access", "connect", "query"],
    "include": ["include", "add", "require", "needs"],
}
RESTRICTION = re.compile(r"\b(?:never|do not|don['’]t|must not|avoid)\s+"
                         r"(?:(?:ever|manually|directly)\s+)?([a-z]+)\b")


@dataclass
class Claim:
    source: object
    anchors: frozenset
    negative: bool
    actions: frozenset
    options: dict
    scope: tuple


def _stem(word):
    if word.endswith("ies") and len(word) > 5:
        return word[:-3] + "y"
    if word.endswith("s") and not word.endswith(("ss", "us", "is", "js")) and len(word) > 3:
        return word[:-1]
    return word


def claim(line, scope_of):
    if line.shell or len(line.body) > 420 or GUARDED.search(line.body):
        return
    body = line.body.lower()
    negative = bool(NEGATIVE.search(body))
    if not negative and not ASSERT.search(body):
        return
    if negative and re.search(r"\b(?:only if|without approval|only when|until|without permission)\b", body):
        return
    words = set(re.findall(r"[a-z][a-z0-9_]{2,}", body))
    anchors = frozenset(_stem(w) for w in words - STOP)
    if not anchors:
        return
    # Don't attribute an unrelated prohibition on the same line to the
    # primary task. Only use the verb governed by the negative, when known.
    governed = set(RESTRICTION.findall(body))
    actions = frozenset(k for k, names in VERBS.items() if (governed or words).intersection(names))
    options = {}
    positive = re.sub(r"\bno (?:tabs?|spaces?)\b", "", body)
    for label, group in OPTIONS:
        values = [i for i, pattern in enumerate(group) if pattern.search(positive)]
        if len(values) == 1:
            options[label] = values[0]
    return Claim(line, anchors, negative, actions, options, scope_of(line))


def _contrast(a, b, shared):
    for label, value in a.options.items():
        if label not in b.options or value == b.options[label]:
            continue
        if label == "package manager" and not all("install" in c.actions or
                c.anchors.intersection({"dependency", "manager", "installer", "install"}) for c in (a, b)):
            continue
        if a.negative == b.negative and not a.negative and (len(shared) >= 2 or shared - DISTINCT):
            return f"Different choices for {label}"
    if a.negative != b.negative:
        # Topic overlap alone returns too many unrelated passages in long guides.
        if a.actions & b.actions and shared - DISTINCT:
            return "Possible exception to a restriction"
        if "commit" in a.actions & b.actions and shared.intersection({"main", "master", "trunk"}):
            return "Check which commits may go directly to the branch"


def index_claims(claims):
    index = defaultdict(list)
    for item in claims:
        for token in sorted(item.anchors):
            index[token].append(item)
    return index


def strongest_related(first, second):
    """At most one related passage per pair, prioritizing specific shared terms."""
    best, high = None, 0
    for a in first.claims:
        seen = set()
        for word in sorted(a.anchors):
            matches = second.index.get(word, ())
            if len(matches) > 12:
                continue
            for b in matches:
                if b.source.number in seen:
                    continue
                seen.add(b.source.number)
                shared = a.anchors & b.anchors
                weight = len(shared) + len(shared - DISTINCT)
                if weight <= high or a.source.body == b.source.body:
                    continue
                if any(x and y and x.isdisjoint(y) for x, y in zip(a.scope, b.scope)):
                    continue
                why = _contrast(a, b, shared)
                if why:
                    best = (why, a.source, b.source)
                    high = weight
    return best
