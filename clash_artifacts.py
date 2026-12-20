"""Concrete outputs, localization files and required tenant filters in guides."""

import re
from pathlib import PurePosixPath

_QUALIFIED = re.compile(
    r"(?i)\b(?:if|unless|except|optional(?:ly)?|can|may|might|could|alternatively|or|"
    r"examples?|sample|previously|legacy|deprecated|instead|never|not|avoid|"
    r"without|don['’]t|migrat\w*|convert\w*|generated|export\w*|import\w*)\b|\?")
_LOCALE = re.compile(r"(?i)\b(?:locales?|translations?|locali[sz]ation|i18n|l10n)\b")
_MAINTAIN = re.compile(r"(?i)\b(?:add|create|edit|maintain|store|update|write|keep|put|save)\b")
_TREE = re.compile(r"^[│\s]*[├└]─+")
_CATALOG = re.compile(
    r"(?i)(?<![\w.-])([a-z]{2,3}(?:[-_][a-z]{4})?(?:[-_](?:[a-z]{2}|\d{3}))?"
    r"|\{(?:lang(?:uage)?|locale)\})\."
    r"(json|toml|ya?ml|po|arb|properties|xliff|xlf|ftl|strings|resx|xml|ini)(?![\w./-])")


def _catalogs(text):
    for name, extension in _CATALOG.findall(text):
        ext = extension.lower()
        yield name.lower().replace("_", "-"), {"yml": "yaml", "xlf": "xliff"}.get(ext, ext)


_TENANT = re.compile(r"(?i)\b(?:multi[- ]?)?tenan(?:ts?|cy)\b")
_QUERY = re.compile(r"(?i)\b(?:quer(?:y|ies)|where\s+(?:clauses?|predicates?|filters?)|row[- ]level)\b")
_PREDICATE = re.compile(r"(?i)\b(?:where|filters?|filtering|filtered|isolat\w*|scop\w*|partition\w*|row[- ]level)\b")
_SPECIFIC = re.compile(r"(?i)\b(?:table|view|join|query (?:string|parameters?)|select list|logs?|headers?)\b")
_REQUIRED = re.compile(r"(?i)\b(?:always|must|mandatory|required|shall)\b")
_BINDING = re.compile(
    r"(?i)\b(?:include|use|require|(?:filter(?:ed)?|isolat(?:e|ed)|scop(?:e|ed)|partition(?:ed)?)"
    r"(?:\s+(?:(?:all|each|every)\s+)?(?:tenant\s+)?(?:data|rows?|quer(?:y|ies)))?\s+(?:by|on|via|using))"
    r"\s+(?:the\s+)?[`\"]?(?:[a-z_]\w*\.)?([a-z_][a-z0-9_]{1,62})\b")
_KEY = re.compile(r"(?:_(?:id|key|uuid|ref|code|slug)|Id|ID|Key|Uuid|UUID|Ref|Code|Slug)$")

_OUTPUT = re.compile(
    r"(?i)(?:always )?(?:write|save|store) the (?:same )?"
    r"((?:[a-z][\w-]{0,30} ){0,4}(?:report|log|summary|manifest|schema|index|trace)) "
    r"(?:only|exclusively) (?:to|at|as) `([\w./-]{1,180})`[.!]?")


def exclusive_output(p, text):
    """Require one named artifact and a literal relative file on a directive line."""
    match = _OUTPUT.fullmatch(text)
    if not match or p.table:
        return
    context = p.section + " " + p.introduction
    if (_QUALIFIED.search(context) or _QUALIFIED.search(match[1])
            or re.search(r"(?i)\b(?:forbidden|prohibited|when|only after)\b", context)):
        return
    path = PurePosixPath(match[2])
    if path.is_absolute() or ".." in path.parts or not path.suffix or match[2].endswith(("/", "/.")):
        return
    return match[1].casefold(), str(path)


def artifact_facts(p):
    """Accept concrete file evidence in a tree, and directives in ordinary prose."""
    text = p.body.replace("**", "")
    if (len(text) > 600 or p.table or _QUALIFIED.search(text) or
            _QUALIFIED.search(p.section) or re.search(r"(?i)\b(?:forbidden|prohibited)\b", p.section)):
        return
    if _LOCALE.search(text) and (_TREE.match(text) or (not p.shell and _MAINTAIN.search(text))):
        formats = {ext for _, ext in _catalogs(text)}
        if len(formats) == 1:
            yield "data-locale", "translation files", formats.pop(), ""
    if p.shell:
        return
    for clause in re.split(r"[.!?;]\s+", text):
        # Reporting a field with the results or joining a particular table
        # does not define a common row filter.
        context = clause + " " + p.section
        if (not _TENANT.search(context) or not _QUERY.search(clause) or not _PREDICATE.search(clause)
                or not _REQUIRED.search(clause) or _SPECIFIC.search(context)):
            continue
        keys = {word for word in re.findall(r"\b[a-zA-Z_]\w*\b", clause) if _KEY.search(word)}
        if len(keys) == 1 and keys.intersection(_BINDING.findall(clause)):
            yield "data-tenant", "tenant filter", keys.pop(), ""


def artifact_difference(topic, a, b):
    if a.value == b.value:
        return
    if topic == "data-locale":
        left, right = ({name for name, _ in _catalogs(f.source.body)} for f in (a, b))
        if left.isdisjoint(right) and not any(n.startswith("{") for n in left | right):
            return
        return ("locale-format",
                f"Translation files use different formats (.{a.value} and .{b.value}).",
                "Check which catalog the application loads and whether one file is generated.", False)
    if topic == "data-tenant":
        return ("tenant-filter",
                f"The guides name different tenant filter columns ({a.value} and {b.value}).",
                "Check the table schema and which column scopes queries to the current tenant.", False)
