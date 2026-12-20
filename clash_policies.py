"""Advisory facts for project policies with a concrete action and object.

Facts have the same shape as the command reader's records. All disagreements
require review, even if both sentences use mandatory language.
"""

import re

# Apply guards to complete sentences, before interpreting any shorter clause.
_GUARD = re.compile(
    r"\b(?:unless|except\w*|optional\w*|examples?|formerly|previously|may|might|could|can|"
    r"permission|approval|if|until|only when|allowed to|instead of|legacy|deprecated|"
    r"for instance|used to|such as|should we|not required)\b|\?", re.IGNORECASE)
_NEG = r"(?:never|do not|don't|must not|should not|avoid)"
_REQUIRE = r"(?:always|must|should|please|required to)"
_CHANGE = r"(?:edit|modify|rewrite|change|alter|update)"
_NOUN = r"(migration|snapshot|fixture|schema|release|artifact|lockfile|baseline|tag|commit)"
_STATE = r"(committed|applied|published|released|signed|merged|deployed|existing|generated|checked[- ]in)"
_IMMUTABLE = re.compile(
    rf"\b(?:{_STATE} )?{_NOUN}s? (?:is|are|must (?:remain|be)|should (?:remain|be)) "
    r"(?:immutable|read[- ]only|frozen|never (?:edited|modified|changed))\b", re.IGNORECASE)
_MODIFY = re.compile(
    rf"(?:^(?:(?:{_NEG}|{_REQUIRE}) )?|(?:{_NEG}|must|should) )"
    rf"(?:directly |manually )?(?:{_CHANGE}|(?:fix|correct|resolve)\b.{{0,90}}? by "
    r"(?:editing|modifying|changing|rewriting|updating)) "
    rf"(?:the |all |an? |any )?(?:{_STATE} )?{_NOUN}s?\b", re.IGNORECASE)

_TRACK = re.compile(
    rf"(?:^|: )(?:(?P<neg>{_NEG}) |{_REQUIRE} )?(?:git add|commit|check in|track|"
    r"(?:add|introduce)(?= .{1,135}\b(?:to|into) (?:the |this )?(?:repository|repo|version control)\b)) "
    r"(?:(?:a|an|any|all|new|the|every|generated|binary|raw) ){0,4}"
    r"(?P<list>\*?\.[a-z0-9][\w-]{0,13}\b(?:,? (?:and |or )?\*?\.[a-z0-9][\w-]{0,13}\b){0,15})", re.IGNORECASE)
_IMPORT = re.compile(
    rf"\b(?:(?P<neg>{_NEG}) |{_REQUIRE} )?(?:directly )?imports? "
    r"(?:(?:[^.;]{1,90} )?from )?[`'\"](?P<module>[a-zA-Z0-9_.@/-]{1,128})[`'\"]", re.IGNORECASE)
_ACTOR = re.compile(r"\b(ui|frontend|front-end|client|browser|backend|server|worker|cli|mobile|tests?)\b", re.IGNORECASE)
_ACTORS = {"front-end": "frontend", "ui": "frontend", "browser": "frontend", "client": "frontend",
           "server": "backend", "tests": "test"}


def _immutable(text):
    for match in _IMMUTABLE.finditer(text):
        if re.search(r"\b(?:new|draft|unpublished|uncommitted|unapplied|pending|not)\b", text[:match.start()], re.IGNORECASE):
            continue
        yield "protected-object", match[2].lower(), "protect:" + (match[1] or "").lower(), ""
    match = _MODIFY.search(text)
    if match and not re.search(r"\b(?:unless|without|instead|not to|rather than|in order to)\b", text, re.IGNORECASE):
        banned = bool(re.search(_NEG, match[0], re.IGNORECASE))
        if banned and re.search(r"\b(?:when|once|after|before|on|during)\b", text, re.IGNORECASE):
            return
        yield "protected-object", match[2].lower(), ("protect:" if banned else "modify:") + (match[1] or "").lower(), ""


def _tracking(text):
    for match in _TRACK.finditer(text):
        if match["neg"] and re.search(r"\b(?:when|after|before|during|under|inside|in (?!the repo))\b", text, re.IGNORECASE):
            continue
        if not match["neg"] and re.search(r"\b(?:or|not|never|without|avoid)\b", text, re.IGNORECASE):
            continue
        if re.match(r"(?:\.\w|/| (?:files? )?(?:from|under|within|in) )", text[match.end():], re.IGNORECASE):
            continue
        if not re.search(r"\b(?:files?|extensions?|assets?)\b|,|\*\.", text, re.IGNORECASE):
            continue  # Bare dotfiles are checked as literal paths.
        for suffix in re.findall(r"\.[\w-]+", match["list"]):
            yield "file-type", suffix, "forbid" if match["neg"] else "track", ""


def _imports(text):
    for match in _IMPORT.finditer(text):
        prefix = text[:match.start()]
        if not match["neg"] and (re.search(r"\b(?:without|avoid|not|never|no|or)\b", text, re.IGNORECASE)
                                 or (prefix and not re.search(r"\b(?:must|should|always|required to)\b", match[0], re.IGNORECASE))):
            continue
        if re.search(r"\b(?:before|when|after|during)\b", text, re.IGNORECASE):
            continue
        actors = {_ACTORS.get(a, a) for a in _ACTOR.findall(prefix.lower())}
        if len(actors) > 1:
            continue
        actor = next(iter(actors), "")
        module = match["module"].rstrip("/")
        if not module or ".." in module.split("/"):
            continue
        stance = "forbid" if match["neg"] else "require"
        yield "import-policy", module, stance + ":" + actor, ""


_LANGUAGE = re.compile(
    r"\b(English|French|German|Spanish|Japanese|Chinese|Portuguese|Dutch|Italian|Russian|Korean|"
    r"Polish|Arabic|Hindi|Turkish|Swedish|Danish|Norwegian|Finnish|Czech|Ukrainian|Vietnamese|"
    r"Indonesian|Thai|Hebrew|Catalan|Greek|Hungarian|Romanian)\b", re.IGNORECASE)
_TARGET = re.compile(r"\b((?:code |source )?comments?|docstrings?|docs|documentation|"
                     r"commit messages?|pull requests?|release notes?|error messages?)\b", re.IGNORECASE)


def _language(text):
    langs = {m.lower() for m in _LANGUAGE.findall(text)}
    if len(langs) != 1 or re.search(
            r"\b(?:not|no|never|other|or|prefer\w*|translat\w*|bilingual|also|except|without|"
            r"localiz\w*|locale|only when|avoid|support\w*|sample)\b", text, re.IGNORECASE):
        return
    language = next(iter(langs))
    if not re.search(rf"(?:^(?:use |write |keep |always |all |{language} for )|"
                     r"\b(?:must|should|exclusively|always|only|required)\b)", text, re.IGNORECASE):
        return
    if not re.search(rf"(?:\b(?:in |use |be )|^){language}\b|\b{language} only\b", text, re.IGNORECASE):
        return
    for target in _TARGET.findall(text.lower()):
        if target.endswith(("comment", "comments")):
            target = "comments"
        elif target == "docs":
            target = "documentation"
        yield "writing-language", target.rstrip("s"), language.title(), ""


_ENDPOINT = re.compile(r"`(GET|POST|PUT|PATCH|DELETE|HEAD) (/[A-Za-z0-9_{}.:/-]{1,128})`")
_STATUS = re.compile(r"\b(?:return|respond with|send|status(?: code)?(?: of| is|:)?)[ ]+`?(2\d\d)\b", re.IGNORECASE)
_FINAL = re.compile(r"\b(?:final|runtime|production) stage\b", re.IGNORECASE)
_BASE = re.compile(r"`FROM +([a-zA-Z0-9_./:@-]{1,180})`", re.IGNORECASE)


def _contracts(text):
    """Compare matching success responses and literal final image declarations."""
    if re.search(r"\b(?:or|not|never|instead|avoid|only when|fallback|default|either|failure|error)\b", text, re.IGNORECASE):
        return
    endpoints = _ENDPOINT.findall(text)
    if len(endpoints) == 1 and re.search(r"\bsuccess(?:ful(?:ly)?)?\b", text, re.IGNORECASE):
        codes = _STATUS.findall(text)
        if len(codes) == 1 and len(re.findall(r"\b[2-5]\d{2}\b", text)) == 1:
            yield "http-response", " ".join(endpoints[0]), codes[0], ""
    if _FINAL.search(text) and re.search(r"\b(?:must|should|use|always|required)\b", text, re.IGNORECASE):
        bases = _BASE.findall(text)
        if len(bases) == 1:
            yield "final-image", "final stage", bases[0], ""


# Keep the project or suite name. Two test jobs sharing a variable can
# legitimately need different settings. Accept whole, direct instructions only.
_TEST_JOB = (r"(?:(?:the|all|each|every) )?((?:[a-z][\w-]{0,24} ){0,4}?)"
             r"(?:tests?|test (?:runs?|suites?|jobs?|executions?)|suite)")
_VALUE = r"`[A-Z][A-Z_0-9]{0,31}=[A-Z0-9_+./-]{1,80}`"
_VALUES = rf"({_VALUE}(?:(?:, | and ){_VALUE}){{0,3}})"
_SET = r"(?:(?:you must|must|always) )?(?:set|use|export)"
_FOR_JOB = re.compile(rf"(?i)for {_TEST_JOB},? {_SET} {_VALUES}[.!]?")
_RUN_JOB = re.compile(rf"(?i)(?:you must |must |always )?run {_TEST_JOB} with {_VALUES}[.!]?")
_REQUIRES = re.compile(rf"(?i){_TEST_JOB} (?:must (?:run with|use|have)|requires?) {_VALUES}[.!]?")
_SET_FOR = re.compile(rf"(?i){_SET} {_VALUES} (?:for|(?:before|when) running|to run) {_TEST_JOB}[.!]?")
_REQUIRED = re.compile(rf"(?i){_VALUES} (?:is|are) (?:mandatory|required) for {_TEST_JOB}[.!]?")
_TEST_CONTEXT = re.compile(r"(?i)\b(?:never|not|avoid|prohibited|forbidden|when|unless|or|"
                           r"alternatives?|recommend\w*|suggest\w*|samples?|historical|matrix|variants?)\b")


def _setting_value(variable, value):
    """Normalize simple aliases and skip unknown variables or expressions."""
    if variable == "TZ":
        if value in {"UTC", "GMT", "Etc/UTC", "Etc/GMT", "UTC0", "GMT0", "Zulu"}:
            return "UTC"
        if re.fullmatch(r"[A-Z][A-Za-z_]+(?:/[A-Za-z0-9_+-]+){1,2}", value):
            return value
    elif variable == "NODE_ENV":
        if re.fullmatch(r"[a-z][a-z0-9_-]*", value):
            return value
    elif variable in {"LANG", "LC_ALL"}:
        if value in {"POSIX", "C"}:
            return "C"
        if re.fullmatch(r"(?:[a-z]{2,3}_[A-Z]{2}|C)(?:\.(?i:utf-?8))?", value):
            return re.sub(r"(?i)\.utf-?8$", ".UTF-8", value)
    elif variable == "PYTHONHASHSEED" and value == "random":
        return value
    elif re.fullmatch(r"[0-9]{1,10}", value):
        number = int(value)
        if variable == "PYTHONHASHSEED" and number < 2**32:
            return str(number)
        if variable in {"RUST_TEST_THREADS", "OMP_NUM_THREADS", "RAYON_NUM_THREADS"} and number > 0:
            return str(number)


def _test_environment(p, text):
    context = p.section + " " + p.introduction
    if p.table or p.original[:1].isspace() or _GUARD.search(context) or _TEST_CONTEXT.search(context):
        return
    match = _FOR_JOB.fullmatch(text) or _RUN_JOB.fullmatch(text) or _REQUIRES.fullmatch(text)
    if match:
        task, settings = match.groups()
    else:
        match = _SET_FOR.fullmatch(text) or _REQUIRED.fullmatch(text)
        if not match:
            return
        settings, task = match.groups()
    if not task and not re.search(r"(?i)\btests?\b", text.replace(settings, "")):
        return
    if _GUARD.search(task) or _TEST_CONTEXT.search(task):
        return
    # Treat repeated assignments or mixed directives as ambiguous.
    variables = {}
    for assignment in re.findall(r"`([^`]+)`", settings):
        variable, raw = assignment.split("=")
        value = _setting_value(variable, raw)
        if value is None or variable in variables:
            return
        variables[variable] = value
    task = re.sub(r"\be2e\b", "end-to-end", task.lower())
    for variable, value in variables.items():
        yield "test-environment", f"{variable} for {task}tests", value, ""


def policy_facts(p):
    if p.shell or len(p.body) > 1024 or _GUARD.search(p.section):
        return
    raw = " ".join(p.body.replace("**", "").replace("’", "'").split())
    if "=" in raw and "`" in raw:
        yield from _test_environment(p, raw)
    for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z])", raw):
        if _GUARD.search(sentence):
            continue
        plain = sentence.replace("`", "")
        if "`" in sentence:
            yield from _contracts(sentence)
        yield from _tracking(plain)
        yield from _imports(sentence)
        yield from _immutable(plain)
        yield from _language(plain)


def policy_difference(topic, a, b):
    """Keep qualifiers with their original policy, even when inputs are reversed."""
    obj = a.subject
    if topic == "http-response":
        return (topic, f"Different success codes for {obj} ({a.value} and {b.value}).",
                "Check the API version, response body and any asynchronous behavior.", False)
    if topic == "final-image":
        return (topic, f"Different final image references ({a.value} and {b.value}).",
                "Check the Dockerfile, target platform and build stage for each instruction.", False)
    if topic == "file-type":
        return (topic, f"A request to commit {obj} files overlaps a tracking restriction.",
                "Check the file type, destination and any exceptions for generated files.", False)
    if topic == "writing-language":
        return (topic, f"The guides specify {a.value} and {b.value} for {obj} text.",
                "Verify the audience, component and whether translations are expected.", False)
    if topic in {"import-policy", "protected-object"}:
        first, x = a.value.split(":", 1)
        second, y = b.value.split(":", 1)
        if first == second:
            return
        if topic == "import-policy":
            if x and y and x != y:
                return
            return (topic, f"One guide restricts imports from ‘{obj}’ and another asks for an import.",
                    "Verify which components may depend on this module.", False)
        protected, changed = (x, y) if first == "protect" else (y, x)
        if protected and protected != changed:
            return
        subject = (protected + " " + obj).strip()
        return (topic, f"Check the edit against the protection rule for this {subject}.",
                "Check the artifact’s lifecycle. Is it already protected or still a draft?", False)
