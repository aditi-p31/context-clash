"""Advisory facts for project policies with a concrete action and object.

Facts have the same shape as the command reader's records. All disagreements
require review, even if both sentences use mandatory language.
"""

import re
from bisect import bisect_right
from functools import lru_cache
from itertools import takewhile

from clash_commands import MANAGERS_JS, managers
from clash_markdown import (
    FENCE, HEADING, LIST, MAX_LINE, UNKNOWN_DIRECTORY, Passage, _visible, command_steps, file_root, shell_line)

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


# Plain sentences about package managers, indentation, quotes and semicolons.
# A sentence counts only if all of it fits one of the forms below. A condition,
# a second choice or a special purpose breaks the form, and the rule stays quiet.
PLAIN_RULES = {"package-manager", "indentation", "quotes", "semicolons"}
_JS = "npm|pnpm|yarn|bun"
_PY = "uv|poetry|pdm|pipenv|pip3?"
_TOOL = rf"(?:{_JS}|{_PY})"
_NAMED = rf"(?P<tool>{_JS}|{_PY})(?:(?:@| v?| version | \(v?)\d+(?:\.(?:\d+|x))*\+?\)?)?"
_REPO = r"(?:this|the|our) (?:(?:whole|entire) )?(?:repo(?:sitory)?|project|codebase|workspace|monorepo)"
_WHO = (r"(?:(?:please|now|always|must|should),? )*(?:(?:make|be) sure (?:to|you) )?"
        rf"(?:(?:we|you|agents|developers|contributors|{_REPO}|this app(?:lication)?) "
        r"(?:(?:now|always|only|must|should|exclusively) )*)?")
_USE = r"(?:(?:only|exclusively) )?(?:use|uses|(?:is|are) using|prefer|prefers|requires?)(?: only| exclusively)?"
_LANG = r"(?:js|javascript|typescript|node(?:\.?js)?|python)"
_DEPS = rf"(?:(?:all|the|any|new|project|npm|{_LANG}) )*(?:dependencies|deps|packages|node modules)"
_TO_INSTALL = rf"to (?:install|manage|add|update)(?:(?:,| and|, and| or) (?:install|manage|add|update|remove))* {_DEPS}"
_PURPOSE = (rf" (?:{_TO_INSTALL}|for (?:(?:all )?(?:package|dependency) (?:management|installs?|installation|operations|"
            rf"commands|tasks)(?: tasks)?|(?:installing|managing|adding) {_DEPS}|{_DEPS}|installs|installation|everything|"
            r"all commands|python(?: projects?)?)|as (?:(?:the|our|its|your|a) )?(?:(?:default|main|primary|only|sole) )?"
            rf"(?:{_LANG} )?(?:package|dependency) manager|(?:in|for|across|throughout) {_REPO}|here|everywhere)")
_INSTEAD = r"(?:[,;]| [-\u2013\u2014])? \(?(?:and |but )?(?:not|never|no|(?:never|do not|don't) use|instead of|rather than|over) "
_FOLDER = r"(?:\./)?[\w.-]+/[\w./-]*"
_IN_FOLDER = rf"(?: (?:in|inside|under|within|for) (?:the )?(?P<folder>{_FOLDER})(?: (?:folder|directory|package))?)?"
_TAIL = rf"(?:{_PURPOSE}|{_INSTEAD}{_TOOL}(?:(?:, (?:or |and )?| or | and |/){_TOOL})*\)?){{0,3}}{_IN_FOLDER}"
_MANAGER_FORMS = [re.compile(form + _TAIL) for form in (
    rf"{_WHO}{_USE} {_NAMED}(?: only| exclusively)?",
    rf"(?:(?:the|our|default|preferred|project|{_LANG}) )*(?:package|dependency) (?:manager|management)"
    rf"(?: (?:in|for) {_REPO})?(?: is|:| =| [-\u2013\u2014]) (?:always )?{_NAMED}",
    rf"{_NAMED} is (?:the|our|this project's) (?:(?:default|only|preferred|required) )*(?:{_LANG} )?"
    r"(?:package|dependency) manager",
    rf"{_NAMED}(?: is used)? for (?:package|dependency) management",
    rf"(?:(?:please|always) )?(?:install|manage|add)(?: and (?:install|manage|update))? {_DEPS} "
    rf"(?:with|using|via|through) {_NAMED}",
    rf"{_DEPS} (?:are|must be|should be) (?:managed|installed) (?:with|using|via|through|by) {_NAMED}")]
# Only flags that keep the same task. A folder, a filter, a package name or a
# global install is something else.
_SAME = (r"(?: (?:-r|--(?:frozen-lockfile|no-frozen-lockfile|immutable|pure-lockfile|legacy-peer-deps|"
         r"strict-peer-dependencies|prefer-offline|offline|ignore-scripts|no-audit|no-fund|force|silent|recursive|include=dev)))*")
_INSTALL = re.compile(
    rf"(?:(?:npm|pnpm|bun|yarn) (?:install|i|ci)|yarn){_SAME}"
    r"|uv sync(?: --(?:dev|frozen|locked|all-(?:extras|groups|packages)|(?:extra|group)[ =][\w-]+))*"
    r"|poetry install(?: --(?:no-root|sync|all-extras|with[ =][\w,-]+))*"
    r"|(?:pdm|pipenv) (?:install|sync)(?: (?:--dev|-d))*"
    r"|(?:uv |python3? -m )?pip3? install (?:(?:-r|--requirement) requirements[\w.-]*\.txt"
    r"|(?:-e|--editable) ['\"]?\.(?:\[[\w,-]+\])?['\"]?)", re.IGNORECASE)
_COMMAND_FORMS = [re.compile(form) for form in (
    rf"(?:(?:please|always|first|then|now),? )*(?:{_TO_INSTALL},? )?(?:run|use|execute):? (?P<command>.+?)"
    rf"(?: (?:{_TO_INSTALL}|to set up {_REPO}|first|(?:in|from|at) (?:the|{_REPO}) root))*",
    rf"(?:{_TO_INSTALL}|install(?:ation)?(?: {_DEPS})?|setup)(?: (?:with|using|via|by running)|:) (?P<command>.+)",
    rf"`(?P<command>.+?)`(?: ?[-\u2013\u2014:] ?installs? {_DEPS})?")]

_SOURCE = (r"(?:python|javascript|typescript|[jt]sx?|py|react|vue|svelte|angular|golang|go|rust|java|kotlin|swift|"
           r"objective-c|ruby|php|html|s?css|sass|sql|ya?ml|json|toml|xml|markdown|mdx?|shell|bash|powershell|"
           r"makefiles?|dockerfiles?|terraform|hcl|dart|flutter|scala|elixir|lua|graphql|proto(?:buf)?|perl|haskell|"
           r"julia|matlab|node(?:\.?js)?|next\.?js|django|flask|fastapi|rails|cpp|csharp|c\+\+|c#|c|\*?\.[a-z]\w{0,9})")
_SOURCES = rf"(?:all )?{_SOURCE}(?:(?:,| and|, and| &|/| /) ?{_SOURCE})*(?: files?| code| sources?)?"
_FOR_SOURCES = re.compile(rf"(?:(?:in|for) )?{_SOURCES}[:,]? ")
_ONLY_THERE = rf"(?: (?:in|for|across|throughout) (?:{_REPO}|(?:the )?{_SOURCES}|(?:the )?{_FOLDER}(?: (?:folder|directory))?))?"
_WIDTH = r"(?:(?:[2348]|two|three|four|eight)[- ]spaces?|spaces|(?:hard )?tabs?(?: characters)?)"
_LEVEL = r"(?:(?: for)? (?:(?:all|code) )?(?:indentation|indenting|indents?|indent levels?))?(?: per (?:(?:indentation |indent )?level|indent))?"
_STYLE_FORMS = [(subject, re.compile(form + _ONLY_THERE)) for subject, form in (
    ("indentation", rf"{_WHO}(?:use|uses|prefer|prefers) (?:an? )?(?P<value>{_WIDTH}){_LEVEL}(?:{_INSTEAD}{_WIDTH}\)?)?{_LEVEL}"),
    ("indentation", rf"(?:{_WHO}indent|(?:(?:all|the) )*(?:code|files) (?:is|are|must be|should be) indented)"
                    rf"(?: (?:(?:all|the) )*(?:code|files))? (?:with|using|by) (?P<value>{_WIDTH}){_LEVEL}(?:{_INSTEAD}{_WIDTH}\)?)?"),
    ("indentation", rf"(?:code )?(?:indentation|indent(?: style)?)(?: is|:| =| [-\u2013\u2014]| uses| must be| should be) "
                    rf"(?P<value>{_WIDTH})(?:{_INSTEAD}{_WIDTH}\)?)?"),
    ("indentation", rf"(?:always )?(?P<value>{_WIDTH})(?: for)? (?:indentation|indenting|indents?)(?:{_INSTEAD}{_WIDTH}\)?)?"),
    ("quotes", rf"{_WHO}(?:(?:use|uses|prefer|prefers) )?(?P<value>single|double)[- ](?:quotes?|quotation marks|quoted strings?)"
               r"(?: (?:for|around) (?:all )?(?:strings?(?: literals?)?|everything))?"
               rf"(?:{_INSTEAD}(?:single|double)(?:[- ]quotes?)?\)?)?(?: for (?:all )?strings?)?"),
    ("quotes", r"(?:(?:all )?strings? (?:use|uses|must use|should use)|quotes?(?: style)?(?: is|:| =| [-\u2013\u2014])) "
               r"(?P<value>single|double)(?:[- ]quotes?)?"),
    ("semicolons", rf"(?:{_WHO}(?:use|uses|require|requires|include|add)|always) (?P<value>semicolons)"
                   r"(?: at the end of (?:all )?(?:statements|lines))?"),
    ("semicolons", r"(?:always )?end (?:all |every )?(?:statements?|lines?) with (?:a )?(?P<value>semicolons?)"),
    ("semicolons", r"(?P<value>semicolons)(?: are|:)? (?:always )?(?:required|mandatory|always|yes)"),
    ("semicolons", rf"(?:{_WHO}(?:never use|do not use|don't use|avoid|avoid using|omit|skip)|no|without) "
                   r"(?:trailing )?(?P<no>semicolons)"),
    ("semicolons", r"(?P<no>semicolons)(?: are|:)? (?:never|not used|omitted|forbidden|no|none|off)"))]
_NUMBERS = {"two": "2", "three": "3", "four": "4", "eight": "8"}

# What surrounds a sentence can also limit it: a heading, the line above a list
# or a shell block, a parent bullet, the next sentence, or the front matter.
_SPECIAL = re.compile(
    r"\b(?:legacy|deprecated|obsolete|archived|old(?:er)?|former(?:ly)?|previous(?:ly)?|used to|no longer|migrat\w*|"
    r"transition\w*|upgrad\w*|switching|examples?|samples?|demos?|templates?|publish\w*|releas\w*|registry|deploy\w*|"
    r"production|docker\w*|\w*container\w*|compose|kubernetes|global(?:ly)?|troubleshoot\w*|workarounds?|fallback|"
    r"third[- ]party|upstream|vendor\w*|submodules?|external|test apps?)\b", re.IGNORECASE)
_CONDITION = re.compile(
    r"\b(?:if|unless|when(?:ever)?|except\w*|exceptions?|only (?:for|in|on|if|when|with|under|applies)|until|"
    r"otherwise|alternat\w*|optional(?:ly)?|or|either|never|not|avoid|don't|without|wrong|bad|incorrect|forbidden|"
    r"prohibited|anti[- ]?patterns?|mistakes?)\b|\?", re.IGNORECASE)
_MOVING = re.compile(r"\b(?:legacy|deprecated|archived|migrat\w*|transition\w*)\b", re.IGNORECASE)
_UNDONE = re.compile(
    r"(?:but|however|except\w*|unless|only (?:for|in|on|when|if|to|with|under|during)|otherwise|or|alternatively|"
    r"optionally|exceptions?|th(?:is|at) (?:only )?applies|this is (?:only|just|for|optional))\b", re.IGNORECASE)
_SENTENCES = re.compile(r"(?i)(?<!e\.g\.)(?<!i\.e\.)(?<=[.!?])\s+")
_REFUSED = re.compile(r"\b(?:not|never|no|don't|isn't|aren't|avoid|forbidden)\b", re.IGNORECASE)
_LATER = re.compile(r"\b(?:for|in|on|at|by|during|while|under|within|inside|only the)\b", re.IGNORECASE)
# A heading or an introduction made of these words limits nothing. Any other word in it names a place of its own.
_NEUTRAL = re.compile(
    r"(?:a|an|the|this|that|these|those|all|any|every\w*|each|our|your|we|you|it|its|to|of|in|on|at|for|from|with|and|by|as|"
    r"is|are|be|do|how|what|before|after|into|via|up|here|below|following|above|have|has|needs?|should|will|can|get|getting|"
    r"then|next|now|finally|also|please|use|using|usage|make|sure|do's|"
    r"install\w*|dependenc\w*|deps|packages?|managers?|manage\w*|set|setup|setting|start\w*|tool|tools|tooling|toolchain|tech|"
    r"technical|technolog\w*|stack|commands?|common\w*|useful|frequent\w*|dev|develop\w*|workflows?|rules?|conventions?|"
    r"guid(?:es?|elines?|ance)|standards?|important|critical|key|core|essentials?|must|must-know|always|require\w*|"
    r"prerequisites?|follow\w*|general|projects?|repo|repos|repository|mono-?repo|codebase|workspace|styles?|format|"
    r"formatting|lint|linting|cod(?:e|ing)|quick\w*|first|once|build|building|run|running|scripts?|basics?|notes?|overview|"
    r"summary|information|info|about|context|instructions?|principles?|practices?|best|quality|environment|contribut\w*|"
    r"work|working|indent\w*|whitespace|spac(?:es|ing)|tabs?|quotes?|semicolons?|syntax|"
    r"prettier|eslint|biome|preferences?|preferred|default|steps?|clone|root|top|level|local|locally|app|application|apps|frontend|backend|"
    r"front-end|back-end|front|back|end|agents?|assistants?|ai|claude|copilot|cursor|developers?|contributors?|"
    r"tips?|(?:first-|one-)?time|initial|facts?|reference|users?|runtimes?|architecture|structure|naming|open|terminal|"
    r"shell|clon\w+|server|new|npm|pnpm|yarn|bun|uv|poetry|pdm|pipenv|pip|tl|dr)", re.IGNORECASE)
_TESTS = re.compile(r"(?:unit|integration|tests?|testing|verify\w*|check(?:s|ing)?|valid\w*)", re.IGNORECASE)
_WEB_AND_PYTHON = re.compile(r"\b(?:js|ts|javascript|typescript|node(?:\.?js)?|python|react|vue|svelte|next\.?js)\b", re.IGNORECASE)
_FORMATTERS = {"pep": "python", "ruff": "python", "black": "python", "flake8": "python", "gofmt": "go", "goimports": "go",
                 "rustfmt": "rust"}
_PART = re.compile(
    r"(?<![\w/.])(doc|documentation|site|website|blog|extension|plugin|sdk|dashboard|client|(?<!dev )(?<!development )"
    r"(?<!local )server|web|ui|android|ios|desktop|electron|api|service|playground|storybook|landing|admin|portal|"
    r"library|infra\w*|bot|notebook|mobile|cli|worker|e2e)s?(?![\w/])", re.IGNORECASE)
_PLACE = re.compile(
    rf"`([^`]+)`|(?<![\w./:@-])((?:\./)?(?:(?:apps|packages|services|libs|src|docs|frontend|backend|client|server|web|"
    rf"api|examples|crates|tools|site|website|ui|infra|internal|tests?|e2e)/[\w./-]*|[\w.-]+/)(?![\w]))"
    r"|\b([\w-]+) (?:sub)?(?:folder|directory)\b", re.IGNORECASE)
_LANGUAGE_NAME = re.compile(rf"(?<![\w.+#/-])(?:{_SOURCE})(?![\w+#]|\.\w)", re.IGNORECASE)
_SAME_LANGUAGE = {"js": "javascript", "ts": "typescript", "py": "python", "yml": "yaml", "golang": "go", "md": "markdown",
                  "cpp": "c++", "csharp": "c#", "nodejs": "node", "node.js": "node", "nextjs": "next.js",
                  "makefiles": "makefile", "dockerfiles": "dockerfile"}
_HINT = re.compile(rf"\b(?:{_JS}|{_PY}|python3?|spaces?|tabs?|quot\w+|semicolons?)\b", re.IGNORECASE)

# The text before a rule can name the place that the rule is about: "The docs site lives in `website/`. Use npm."
_VERBS = (r"(?:is|are|isn't|aren't|lives?|sits?|stays?|uses?|has|have|needs?|runs?|ships?|comes?|contains?|holds?|belongs?|"
          r"depends?|requires?|gets?|keeps?|resides?|builds?)")
_WORD = r"(?:`[^`]+`|[^\s`:,]+)"
_TOPIC = re.compile(
    rf"(?P<label>(?:`[^`]+`|[^`:.])" r"{1,40}?)(?::| [-\u2013\u2014]) "
    rf"|(?:in|on|inside|under|at|within|for|from) (?P<lead>{_WORD}(?: {_WORD}){{0,6}}?)(?:,| (?=(?:we|you|it|the|all|there)\b))"
    rf"|(?P<the>the |our |everything |anything )?(?P<what>{_WORD}(?: {_WORD}){{0,8}}?) {_VERBS}\b", re.IGNORECASE)
_GOES = re.compile(
    r"\b(?:(?:cd|pushd)(?: (?:in)?to)?|(?:go|change|switch|navigate|move|head|step) (?:back )?(?:in)?to|open|enter|"
    r"(?:start|work|stay) (?:in|from|inside|on)|"
    r"(?:open|start|get|run) an? (?:new )?(?:shell|terminal|session) (?:in|inside|on)|"
    r"(?:run|do) (?:all|every\w*|these|the (?:following|commands?|steps?))\b[^.`]*? (?:in|from|inside|under)) "
    r"(?P<where>(?:`[^`]+`|[^.;:,`])+)", re.IGNORECASE)
_ROOT = re.compile(r"\b(?:root|top[- ]level|repo(?:sitory)?|project)\b", re.IGNORECASE)
_APART = re.compile(r"\b(?:separate(?:ly)?|standalone|independent(?:ly)?|isolated|(?:its|their) own|not (?:a )?part of|"
                    r"outside|different)\b", re.IGNORECASE)
_KNOWN = re.compile(r"(?:lock-?files?|main|branch|goal|idea|lint\w*|types?|node_modules|everything|anything|one)", re.IGNORECASE)
# Everyday setup steps. The words in them that look like a place name none.
_EVERYDAY = re.compile(
    r"^(?:install|start|launch|set up|run|open) (?:[\w.-]+ ){0,6}?docker(?:[- ]compose| desktop)?\b(?! (?:image|container))"
    r"|\b(?:example|sample|template)s?(?= (?:env\w*|\.env|config\w*|settings)\b)|\bapi (?=(?:keys?|tokens?|calls?)\b)"
    r"|^(?:read|see|check) (?:the )?(?:docs|documentation)\b", re.IGNORECASE)
# A guide that leaves the manager open somewhere gets no finding about managers.
_ANY_MANAGER = re.compile(
    r"\b(?:any|all|other|another|different|alternative|either|every|whichever|whatever|your|favou?rite|or)(?: [\w-]+){0,2} "
    r"(?:package|dependency) managers?\b|\bsupported (?:package|dependency) managers\b"
    r"|\bpackage managers? (?:of (?:your )?choice|you (?:like|prefer|want|use|have|choose))\b", re.IGNORECASE)
_NO_MATTER = re.compile(r"(?:\bnot|n't) (?:matter|care)\b.{0,80}\bpackage manager", re.IGNORECASE)
_ONE_OF = re.compile(rf"(?<![\w./-])({_TOOL})(?: [\w-]+){{0,2}}(?: ?[/|] ?| or (?:(?:use|run|with) )?)({_TOOL})(?![\w/-]|\.\w)",
                     re.IGNORECASE)
_ALL_FINE = re.compile(r"\b(?:also|both|between|too|fine|ok(?:ay)?|allowed|acceptable|works?|support(?:s|ed)?|"
                       r"you (?:can|may|could))\b", re.IGNORECASE)
_NO_CHOICE = re.compile(r"(?!\W*if you\b).*?\b(?:not|never|no|\w+n't|cannot|avoid|instead of|than|over|unlike|without|forbidden|"
                        r"blocked|unsupported|break\w*|fail\w*)\b", re.IGNORECASE)
_CLAUSES = re.compile(r"[.!?;:,)]+(?:\s+|$)|\s\(|\s[-\u2013\u2014]+\s|\n")
_WRONG = re.compile(r"(?:bad|wrong|incorrect)\b|(?:this|that|the (?:following|next)[\w ]*) is (?:\w+ )?"
                    r"(?:wrong|bad|incorrect|outdated)\b", re.IGNORECASE)
_LACKING = re.compile(r"\b(?:not (?:have|installed|available)|do(?:es)?n't have|unavailable|missing|(?:has|have|there is) no|"
                      r"can(?:not|'t) (?:use|install|run)|optional)\b", re.IGNORECASE)
_NAMED_TOOL = re.compile(rf"(?<![\w./-]){_TOOL}(?![\w/-]|\.\w)", re.IGNORECASE)
_OR = re.compile(r"(?:or|alternatively|optionally)\b", re.IGNORECASE)
_OTHER_TASK = re.compile(rf"\b{_TOOL} (?:run|test|start|scripts?|registry|publish|version|link|exec|dlx|packages?|modules?|"
                         r"dependenc(?:y|ies)|deps|lock-?files?)\b", re.IGNORECASE)
_FOR_ANOTHER = re.compile(r"(?:if you (?:(?:do not|don't|cannot|can't) )?(?:prefer|use|like|have|want)|with|for|using)\b|.*\?",
                          re.IGNORECASE)
_NOT_THESE = re.compile(rf"\b(?:not|never|no|don't|instead of|than|over|(?:moved|switched) (?:away )?from) "
                        rf"(?:(?:use|using|run) )?{_TOOL}(?:(?:, (?:or )?| or |/){_TOOL})*\b", re.IGNORECASE)
# A later sentence with one of these openings is about the rule before it, as in "Only the docs need it."
_ABOUT_IT = re.compile(
    rf"[*_]*\(|[\W_]*(?!{_REPO}\b)(?:this|these|that|those|it|they|just|needed|required|appl(?:y|ies)|"
    r"(?:please )?(?:do|run|use|execute) (?:this|these|that|it|them)|(?:the )?(?:commands?|steps?|lines?|block|code) (?:above|here)|"
    r"the above|[^.]{0,60}\bonly)\b", re.IGNORECASE)
# A command in a shell block counts only if the comments next to it are made of these words, digits and signs.
_NOTE = re.compile(r"\s*(?:#|//|::|--|[;(\[]|(?:rem|or|alternatively)\b)(.*)", re.IGNORECASE)
_SETUP = re.compile(
    rf"(?:[\s\d.,:;!()\[\]/*#=+&\u2013\u2014-]|\b(?:{_TOOL}|install\w*|add|get|set|up|setup|update|sync|run|use|using|with|via|first|then|next|now|"
    r"once|one|time|step|finally|always|please|after|cloning|clone|checkout|clean|fresh|from|in|at|to|for|of|and|the|a|an|all|any|"
    r"your|our|we|you|this|is|as|project(?:'s)?|repo|repository|monorepo|codebase|workspaces?|root|dependenc(?:y|ies)|deps|"
    r"packages?|managers?|modules?|requirements|required|everything|lock-?file|node|node_modules|js|javascript|typescript|"
    r"python|dev(?:elopment)?(?= (?:dep|pack|env))|environment|getting started|quick ?start)\b)*", re.IGNORECASE)

# A tag such as <example> or <docs_site> works like a heading for the lines inside it.
_TAG = re.compile(r"(?<![\w<])<(?P<close>/?)(?P<name>[a-z][\w-]*)"
                  r"(?P<rest>(?:\s+[\w:-]+(?:\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s\"'>/]+))?)*)\s*(?P<empty>/?)>", re.IGNORECASE)
_LAYOUT = re.compile(r"details|summary|div|p|section|article|main|span|center|table|tbody|thead|tr|td|th|ul|ol|li|b|strong|"
                     r"em|a|picture|header|footer|nav|h[1-6]|html|body", re.IGNORECASE)
_VOID = re.compile(r"br|hr|img|input|link|meta|source|wbr", re.IGNORECASE)
_WRAPPER = re.compile(r"\b(?:constraints?|directives?|polic(?:y|ies)|system|prompt|reminder|mandatory|memory)\b", re.IGNORECASE)
_VALUE = re.compile(r"(?<![\w-])(?!(?:id|class|style|align|open|width|height|priority|importance|severity|version|level)\s*=)"
                    r"[\w:-]+\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s\"'>/]+))", re.IGNORECASE)


def _languages(text):
    """The languages and file types that a text names."""
    names = {m[0].lower().lstrip("*.") for m in _LANGUAGE_NAME.finditer(text) if m[0] != "c"}
    return {("language", _SAME_LANGUAGE.get(name, name)) for name in names}


def _parts(texts, packages=()):
    """The parts of a project and the folders that headings and other short texts name."""
    found = {("folder", name) for name in packages}
    for text in texts:
        found.update(("part", word.lower().replace("documentation", "doc")) for word in _PART.findall(text))
        for quoted, folder, word in _PLACE.findall(text):
            name = re.sub(r"^\./", "", (quoted or folder or word).lower()).strip("/")
            if not re.search(rf"\b{_TOOL}\b", name) and name not in {
                    "", "root", "project", "repo", "repository", "current", "working", "same", "this", "top-level"}:
                found.add(("folder", name))
    return frozenset(found)


def _tag_text(tag):
    """The words of a tag: its name and the values of its attributes."""
    name = "" if _LAYOUT.fullmatch(tag["name"]) else re.sub(r"(?<=[a-z])(?=[A-Z])", " ", tag["name"])
    values = ["".join(value) for value in _VALUE.findall(tag["rest"])]
    return " ".join(_WRAPPER.sub(" ", re.sub(r"[_-]", " ", " ".join([name, *values]))).split())


def _outline(lines, start):
    """Split a guide into blocks (kind, indent, first line, last line). Also list the open tags of each line.

    The kinds are "text", "item", "fence" and "break". A heading, a table, a quote or a tag is a break.
    """
    blocks, tags, stack = [], [()] * (len(lines) + 2), []
    closed = {}
    for number, line in enumerate(lines, 1):
        for name in re.findall(r"</([a-zA-Z][\w-]*)", line):
            closed[name.lower()] = number
    fence, inside, lead = None, False, ""
    for number, original in enumerate(lines[start:], start + 1):
        tags[number] = tuple(dict.fromkeys(text for _, texts in stack for text in texts))
        line, inside = _visible(original, inside)
        marker = FENCE.match(line)
        if fence:
            blocks[-1][3] = number
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = None
            continue
        if marker:
            fence = marker[1]
            blocks.append(["fence", 0, number, number])
            continue
        if not line.strip():
            if blocks and blocks[-1][0] in {"text", "item"}:
                blocks.append(["blank", 0, number, number])
            continue
        bare = re.sub(r"`[^`]*`", "", line)[:MAX_LINE] if "<" in line else ""
        found = list(_TAG.finditer(bare))
        for tag in found:
            name = tag["name"].lower()
            alone = tag[0] == bare.strip()
            if tag["close"]:
                while any(name == other for other, _ in stack) and stack.pop()[0] != name:
                    pass
            elif not tag["empty"] and not _VOID.fullmatch(name) and len(stack) < 16 and (alone or closed.get(name, 0) > number):
                # The line before a tag can introduce it, as in "Avoid this:".
                stack.append((name, [text for text in (lead if lead.endswith(":") else "", _tag_text(tag)) if text]))
        summary = re.search(r"<summary>(.*?)(?:</summary>|$)", bare, re.IGNORECASE)
        if summary and any(name == "details" for name, _ in stack):
            next(texts for name, texts in reversed(stack) if name == "details").append(re.sub(r"<[^>]*>", "", summary[1]).strip())
        if (found and not _TAG.sub("", bare).strip()) or summary or not _is_prose(line):
            blocks.append(["break", 0, number, number])
        else:
            indent, item = len(line) - len(line.lstrip()), LIST.match(line)
            if item or not blocks or blocks[-1][0] not in {"text", "item"}:
                blocks.append(["item" if item else "text", indent, number, number])
            blocks[-1][3] = number
        lead = line.strip()
    return [block for block in blocks if block[0] != "blank"], tags


def _guide_title(lines, start):
    """The only level-1 heading, if the guide opens with it. It names the project."""
    fence, found = None, []
    for line in lines[start:]:
        marker = FENCE.match(line)
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = None
        elif marker:
            fence = marker[1]
        else:
            heading = HEADING.match(line)
            if heading:
                found.append((len(heading[1]), heading[2].strip("*")[:180]))
    titles = [title for level, title in found if level == 1]
    return titles[0] if len(titles) == 1 and found[0][0] == 1 else ""


def _is_prose(line):
    return bool(line.strip()) and not FENCE.match(line) and not HEADING.match(line) and not re.match(
        r"\s*(?:>|\||<!--|---|===)", line)


def _installer(command):
    """The package manager behind a whole install command."""
    if _INSTALL.fullmatch(command):
        tool = command.split()[0].lower()
        return "pip" if tool.startswith(("python", "pip3")) else tool


def _family(tool):
    return "JavaScript" if tool in MANAGERS_JS else "Python"


def _read_sentence(raw):
    """Return (kind, subject, value, folder) for a sentence that fits a form completely."""
    folder = ""
    raw = re.sub(r"(?<=\S)[.!]+$", "", raw.strip())  # The dot in "pip install -e ." is a folder.
    for chain in re.findall(r"`([^`]*&&[^`]*)`", raw):
        steps = [(step, place) for step, place in command_steps(chain.replace("pushd ", "cd "), "") if _installer(step)]
        if len(steps) != 1 or _SPECIAL.search(chain):
            return None
        raw, folder = raw.replace(chain, steps[0][0]), steps[0][1]
    text = " ".join(raw.replace("`", "").split()).lower()
    if not text or len(text) > 240:
        return None
    lead = re.match(rf"(?:in|inside|under|for) (?:the )?({_FOLDER})(?: (?:folder|directory))?[:,] ", text)
    if lead:
        text, folder = text[lead.end():], lead[1]
    for form in _MANAGER_FORMS:
        match = form.fullmatch(text)
        if match:
            tool = match["tool"].replace("pip3", "pip")
            return "says", _family(tool), tool, match["folder"] or folder
    for form in _COMMAND_FORMS:
        match = form.fullmatch(" ".join(raw.split()).lower() if form is _COMMAND_FORMS[-1] else text)
        tool = match and _installer(match["command"])
        if tool:
            return "shows", _family(tool), tool, folder
    lead = _FOR_SOURCES.match(text)
    for subject, form in _STYLE_FORMS:
        match = form.fullmatch(text) or (lead and form.fullmatch(text[lead.end():]))
        if match:
            value = match.groupdict().get("value") or "none"
            if subject == "indentation":
                width = re.split(r"[- ]", value)[0]
                value = "tabs" if "tab" in value else value if value == "spaces" else _NUMBERS.get(width, width) + " spaces"
            return "says", subject, value, folder
    return None


def _places_only(text):
    """Leave out quoted commands, values and file names. A quoted folder stays."""
    def keep(match):
        name = re.sub(r"(?i)/readme(?:\.\w+)?$", "/", match[1].strip())
        step = re.match(r"(?:cd|pushd)\s+([\w./-]+)", name)
        if step:
            return f"cd `{step[1]}`"
        if not re.fullmatch(r"(?:\./)?[\w.-]+(?:/[\w.-]+)*/?", name) or re.search(r"[^/.]\.\w+$", name):
            return " "
        near = re.search(r"\b(?:in(?:to|side)?|under|within|open|enter|cd|(?:go|change|switch|navigate|move|head) (?:in)?to)"
                         r"(?: the)? $", text[:match.start()], re.IGNORECASE)
        after = re.match(r" (?:sub)?(?:folder|directory|package|app|site|workspace)\b", text[match.end():], re.IGNORECASE)
        return f"`{name}`" if ("/" in name or ((near or after) and not name.startswith("."))) else " "
    return re.sub(r"`([^`]*)`", keep, text)


@lru_cache(maxsize=4096)
def _mention(sentence):
    """What an earlier sentence says about the place of the rule that follows it."""
    text = " ".join(_places_only(sentence[:400]).split())
    text = re.sub(r"^(?:note|important|tip|warning|info|remember|first|then|next|finally),?:? ", "", text, flags=re.IGNORECASE)
    text = _EVERYDAY.sub(" ", text)
    topic = _TOPIC.match(text)
    goes = _GOES.search(text)
    where = goes["where"] if goes else ""
    about, known = "", False
    if topic:
        about = topic["label"] or topic["lead"] or topic["what"]
        known = bool(topic["lead"] or topic["the"])
        # Without "the", the first word must be the place. "Make sure the docs are current" names none.
        if not (known or topic["label"] or re.match(r"`|(?:ci|windows|macos|linux)\b", about, re.IGNORECASE)
                or _PART.match(about) or _SPECIAL.match(about)):
            about = ""
    # "This is a web app" describes the whole project.
    whole = re.match(rf"(?:this|it|{_REPO}) is an? ", text, re.IGNORECASE) and not _APART.search(text)
    close = frozenset() if whole else _parts([text])
    far = _parts([about, where])
    rest = _WEB_AND_PYTHON.sub(" ", re.sub(r"`[^`]*`", " ", about))
    if known and any(not _NEUTRAL.fullmatch(word) and not _TESTS.fullmatch(word) and not _KNOWN.fullmatch(word)
                     for word in re.findall(r"[^\W\d][\w'-]*", rest)):
        own = frozenset({("heading", about.lower())})
        close |= own
        if _APART.search(text) or any(kind == "folder" for kind, _ in _parts([text])):
            far |= own
    return {
        "rule": _read_sentence(sentence), "text": sentence.replace("`", ""), "topic": about, "close": close, "far": far,
        "goes": _parts([where]), "back": bool(where and not _parts([where]) and _ROOT.search(where)),
        "special": bool(_SPECIAL.search(text) or _WRONG.match(text)), "special topic": bool(_SPECIAL.search(f"{about} {where}")),
        "asks": sentence.rstrip().endswith("?") and not re.match(r"(?:which|what)\b", text, re.IGNORECASE)}


@lru_cache(maxsize=4096)
def _systems_and_jobs(text, scope_of):
    systems, _, jobs, *_ = scope_of(Passage(0, "", "", text))
    return systems, jobs


def _tools_in(text):
    text = re.sub(rf"(?i)\b({_TOOL})/(?={_TOOL}\b)", r"\1 / ", text)
    return {name.lower().replace("pip3", "pip") for name in _NAMED_TOOL.findall(text)}


def _other_tools(text, tool):
    """The other managers of the same language in a text."""
    return {name for name in _tools_in(_OTHER_TASK.sub(" ", text)) if name != tool and _family(name) == _family(tool)}


@lru_cache(maxsize=4096)
def _names_another(text, tool, apart=False):
    """Does a sentence near a rule bring in another manager, as in "The rest of the repo uses pnpm"?

    A whole rule speaks for itself. So does a bullet or a paragraph of its own (`apart`) about one part of the project.
    """
    if not _other_tools(text, tool) or _mention(text)["rule"]:
        return False
    if _FOR_ANOTHER.match(re.sub(r"^[\W_]+", "", text)):
        return True
    return bool(_other_tools(_NOT_THESE.sub(" ", text), tool)) and not (
        _REFUSED.search(text) or (apart and not _ALL_FINE.search(text) and _parts([_places_only(text)])))


def _open_choice(lines):
    """The languages for which a guide lets the reader choose the manager, anywhere in its text."""
    text = "\n".join(lines).replace("`", "").replace("**", "").replace("’", "'")
    text = re.sub(r"\n[ \t]*(?=[a-z(])", " ", text)  # A wrapped sentence.
    text = re.sub(rf"(?i)\b({_TOOL}), (?=(?:(?:and|or) )?{_TOOL}\b)", r"\1 & ", text).replace("& or ", "or ")
    found = set()
    for clause in _CLAUSES.split(text):
        if _NO_MATTER.search(clause):
            return {"JavaScript", "Python"}
        if _NO_CHOICE.match(clause):
            continue
        tools = _tools_in(clause)
        if _ANY_MANAGER.search(clause):
            found.update({_family(tool) for tool in tools} or {"JavaScript", "Python"})
        elif len(tools) > 1:
            for names in [tools] if _ALL_FINE.search(clause) else map(set, _ONE_OF.findall(clause.lower())):
                families = [_family(tool) for tool in names]
                found.update(family for family in families if families.count(family) > 1)
    return found


@lru_cache(maxsize=4096)
def _lacks_another(text, tool):
    """Does a sentence say that another manager is not there, as in "The container has no pnpm"?"""
    return bool(_LACKING.search(text) and _other_tools(text, tool))


@lru_cache(maxsize=512)
def _rule_file(path, style, scope_of):
    """The parts and platforms in the name of a rule file such as python.mdc."""
    name = re.sub(r"\.(?:instructions\.md|mdc?)$", "", path.rsplit("/", 1)[-1])
    if name in {"AGENTS", "CLAUDE", "GEMINI", "copilot-instructions", ".cursorrules"}:
        name = ""
    name = re.sub(r"[-_.]", " ", name)
    *axes, _ = scope_of(Passage(0, "", name, ""))
    extra = _languages(name) | {("scope", value) for values in axes for value in values} if style else set()
    return None if _SPECIAL.search(name) else (_parts([name]) | extra, axes, bool(name))


def same_place(paths, left, right, scope_of):
    """Pair the answers of two guides about one place.

    A folder or a part of the project that only one of them names has no partner.
    Platforms and jobs overlap as they do for the other rules.
    """
    style = left[0].subject not in {"JavaScript", "Python"}
    files = [_rule_file(path, style, scope_of) for path in paths]
    if None in files or (style and file_root(paths[0]) != file_root(paths[1])):
        return
    places = {}
    roots = [file_root(path) for path in paths]
    for side, (facts, (parts, axes, is_rule_file)) in enumerate(zip((left, right), files)):
        # A root guide can name the folder that the other guide lives in.
        folder = ("folder", "/".join(roots[side][len(roots[1 - side]):]).lower())
        if any(folder in other.scope[0] for other in (right, left)[side]):
            parts = parts | {folder}
        for fact in facts:
            place, title, *around = fact.scope
            # The title of AGENTS.md names the project. The title of a rule file names its topic.
            if is_rule_file:
                place, title = place | title, frozenset()
            if ("title", "special") in place:
                continue
            scope = [title - {("title", "special")}, *(x | y for x, y in zip(around, axes))]
            places.setdefault(place | parts, ([], []))[side].append((fact, scope))
    for first, second in places.values():
        pairs = [(a, b) for a, x in first for b, y in second
                 if all(not i or not j or not i.isdisjoint(j) for i, j in zip(x, y))]
        # A guide that also names the other choice for the same place agrees with it.
        agreed = {id(fact) for a, b in pairs if a.value == b.value for fact in (a, b)}
        yield from ((a, b) for a, b in pairs if id(a) not in agreed and id(b) not in agreed)


class PlainSentences:
    """Collect what one guide says in plain sentences, then keep one answer per place."""

    def __init__(self, lines, start, scope_of):
        self.lines = lines
        self.scope_of = scope_of
        self.blocks, self.tags = _outline(lines, start)
        self.starts = [block[2] for block in self.blocks]
        self.texts = {}
        self.title = _guide_title(lines, start)
        self.found = []
        self.block, self.cloned = (0, 0, set()), set()
        front = lines[1:start - 1] if start else []
        about = [line.split(":", 1)[1] for line in front if re.match(r"description\s*:", line, re.IGNORECASE)]
        selectors = " ".join(line for line in front if re.match(r"(?:applyTo|paths|globs)\s*:|\s*-\s", line, re.IGNORECASE))
        files = {s for s in re.split(r"[\s,\[\]'\"]+|\b(?:applyTo|paths|globs)\s*:", selectors, flags=re.IGNORECASE)
                 if s and s not in {"-", "*", "**", "**/*"}}
        self.limited = any(_SPECIAL.search(text) for text in about) or bool(_MOVING.search(self.title))
        self.project = _parts([self.title]) | (
            {("title", "special")} if _SPECIAL.search(self.title) or _CONDITION.search(self.title) else set())
        self.about = about
        self.files = frozenset({("files", s) for s in files} | _languages(" ".join([self.title, *about])))

    def _surroundings(self, p):
        """Headings, parent bullets and introductions. None if one of them limits the sentence."""
        section = p.section[len(self.title):] if self.title and p.section.startswith(self.title) else p.section
        texts = section.split(" / ")
        if p.shell:
            texts += [p.caption, p.fence_caption]
        elif not p.introduction.endswith("."):  # An ordinary sentence before a list does not introduce it.
            texts.append(p.introduction)
        indent = len(p.original) - len(p.original.lstrip())
        if indent and not p.shell and LIST.match(p.original):
            for line in reversed(self.lines[max(0, p.number - 60):p.number - 1]):
                if LIST.match(line) and len(line) - len(line.lstrip()) < indent:
                    indent = len(line) - len(line.lstrip())
                    texts.append(line)
                if not indent:
                    break
        # The tags of this line are listed apart, so a tag is no introduction.
        texts = [_TAG.sub(" ", text) if "<" in text else text for text in texts] + list(self.tags[p.number])
        texts = [LIST.sub("", text.replace("**", "").replace("’", "'")).strip(" /") for text in texts]
        texts = [text for text in texts if text]
        return None if any(_SPECIAL.search(text) or _CONDITION.search(text) for text in texts) else texts

    def _place(self, texts, folder, style):
        """What the surroundings name. An unknown heading is a place that only the same heading shares."""
        packages = self.scope_of(Passage(0, "", " / ".join([*self.about, *texts]), ""))[-1]
        place = set(_parts([*self.about, *texts], packages))
        for text in texts:
            if _parts([text]):
                continue
            rest = (_LANGUAGE_NAME if style else _WEB_AND_PYTHON).sub(" ", text)
            if any(not _NEUTRAL.fullmatch(word) and (style or not _TESTS.fullmatch(word))
                   for word in re.findall(r"[^\W\d][\w'-]*", rest)):
                place.add(("heading", text.lower().rstrip(":")))
        folder = re.sub(r"^\./", "", folder).strip("/").lower()
        if folder not in {"", "."}:
            place.add(("folder", folder))
        return place

    def _formatters(self, number):
        """The lines around a style rule can name a formatter of one language, such as Black."""
        near = []
        for lines in (reversed(self.lines[max(0, number - 9):number - 1]), self.lines[number - 1:number + 8]):
            near += takewhile(_is_prose, lines)
        words = re.findall(r"\b(?:pep(?=[ -]?8\b)|ruff|black|flake8|gofmt|goimports|rustfmt)\b", " ".join(near).lower())
        return {("language", _FORMATTERS[word]) for word in words}

    def _paragraph(self, p):
        """Join a wrapped line with the lines after it. Also return the line that follows them."""
        text = p.body.replace("**", "").replace("’", "'").strip()
        text = re.sub(r"\[([^\]]+)\]\([^)\s]*\)", r"\1", text)
        own = len(text)
        if len(p.original) > MAX_LINE:
            return text, own, "", False
        before = self.lines[p.number - 2].rstrip() if p.number > 1 else ""
        fragment = (not LIST.match(p.original) and _is_prose(before) and before[-1] not in ".!?:"
                    and (text[:1].islower() or before[-1] in ",;(-\u2013\u2014"))
        after = ""
        for line in self.lines[p.number:p.number + 12]:
            if not _is_prose(line):
                break
            if text[-1:] in ".!?:" or LIST.match(line) or line.strip()[0].isupper():
                after = line
                break
            text += " " + line.strip().replace("**", "").replace("’", "'")
        return text, own, after, fragment

    def _text(self, index, stop=None):
        """The words of a paragraph or a list item: its first 12 lines, or the 12 lines before the line `stop`.

        At most 1,000 characters, so that very long lines stay cheap.
        """
        if (index, stop) not in self.texts:
            _, _, first, last = self.blocks[index]
            first, last = (first, min(last, first + 11)) if stop is None else (max(first, stop - 12), stop - 1)
            text = " ".join(line[:MAX_LINE].strip() for line in self.lines[first - 1:last])
            text = LIST.sub("", text).replace("**", "").replace("’", "'")
            if len(self.texts) > 100:
                self.texts.clear()
            self.texts[index, stop] = text[:1000] if stop is None else text[-1000:]
        return self.texts[index, stop]

    def _next(self, number):
        """The paragraph, list item or quote after the block of a line."""
        index = bisect_right(self.starts, number)
        if index == len(self.blocks):
            return ""
        if self.blocks[index][0] in {"text", "item"}:
            return self._text(index)
        first = self.blocks[index][2]
        quote = takewhile(lambda line: line.startswith(">"), self.lines[first - 1:first + 2])
        return " ".join(line.strip("> ")[:240] for line in quote)

    def _title(self, index):
        """A short line without a full stop works like a heading, as in "**Docs site**"."""
        kind, _, first, last = self.blocks[index]
        text = self._text(index).strip("*_ ")
        if kind != "text" or first != last or text[-1:] in ".!?:;," or len(text.split()) > 5:
            return None
        if re.fullmatch(r"\s*\*\*[^*]+\*\*\s*", self.lines[first - 1]):
            return text, "bold"
        return (text, "title") if index else None  # The first line of a guide names the project.

    def _steps_after(self, number):
        """The later steps of a numbered list."""
        index = bisect_right(self.starts, number)
        if index and self.blocks[index - 1][0] == "item" and re.match(r"\s*\d", self.lines[self.blocks[index - 1][2] - 1]):
            for later in takewhile(lambda n: self.blocks[n][0] != "break", range(index, min(index + 8, len(self.blocks)))):
                if self.blocks[later][0] == "item":
                    yield self._text(later)

    def _above(self, number):
        """Yield (text, distance) for the text before a line, nearest first.

        "close" is the same paragraph or the numbered step before. "far" is the bullet or the paragraph before.
        "title" and "bold" are lines that work like a heading.
        "step" is an earlier numbered step, and "shell" an earlier bullet or shell block. Both count only if they
        change the folder, and "shell" only for a command.
        """
        index = bisect_right(self.starts, number) - 1
        if index < 0:
            return
        kind, indent, first, _ = self.blocks[index]
        if kind == "fence":  # The text above a shell block belongs to it.
            index -= 1
            if index < 0 or self.blocks[index][0] not in {"text", "item"}:
                index += 1
            else:
                kind, indent, first, _ = self.blocks[index]
                yield self._text(index), "close"
        elif first < number:
            yield self._text(index, number), "close"
        numbered = re.match(r"\s*\d", self.lines[first - 1])
        found = False
        for before in range(index - 1, max(-1, index - 13), -1):
            other, depth, start, last = self.blocks[before]
            if other == "break":
                # A line of = or - below a line makes that line a heading.
                if re.fullmatch(r"\s*(?:=+|-+)\s*", self.lines[start - 1]) and before and self.blocks[before - 1][3] == start - 1:
                    title = self._title(before - 1)
                    if title:
                        yield title
                return
            if other == "fence":
                block = "\n".join(self.lines[start:min(last, start + 40)])
                steps = re.findall(r"(?m)(?:^|&&)\s*(?:\$ )?(?:cd|pushd)\s+([\w./-]+)", block)
                if steps:
                    cloned = any("git clone" in line for line in self.lines[max(0, start - 15):last])
                    yield "Go to the root" if cloned or ".." in steps[-1] else f"Go to `{steps[-1]}`", "shell"
                continue
            text = self._text(before)
            continued = re.match(r"(?:it|its|they|their|there)\b", text, re.IGNORECASE)
            if kind == "item":
                if other == "item" and depth > indent:
                    continue
                if other == "item" and depth < indent:
                    return  # A parent bullet works like a heading.
                if other == "text" and not depth:  # The paragraph before the list.
                    yield self._title(before) or (text, "far")
                    return
                yield text, ("step" if found else "close") if numbered else ("shell" if found else "far")
                found = found or not continued
            else:
                yield self._title(before) or (text, "close" if depth < indent else "far")
                if not continued:
                    return

    def _before(self, number, earlier, fact):
        """Return the places that the text before a rule names, and "either", "maybe" or "" for the rule.

        "either": that text offers another manager. "maybe": it limits the rule in a way that no place can express.
        """
        kind, subject, value, folder = fact[:4]
        manager = subject in {"JavaScript", "Python"}
        place, moved, choice, guess = set(), bool(folder), False, False
        texts = list(self._above(number))
        if earlier and texts and texts[0][1] == "close" and not LIST.match(self.lines[number - 1]):
            texts[0] = (f"{texts[0][0]} {earlier}", "close")
        elif earlier:
            texts.insert(0, (earlier, "close"))
        for text, distance in texts:
            if distance in {"title", "bold"}:
                if _SPECIAL.search(text) or _CONDITION.search(text):
                    return set(), "maybe"
                if not folder:
                    place |= self._place([text], "", not manager) if distance == "bold" else _parts([text])
                    guess = True
                continue
            for sentence in reversed(_SENTENCES.split(text)):
                said = _mention(sentence[:400])
                if distance in {"step", "shell"}:
                    if not moved and (distance == "step" or kind == "shows"):
                        place |= said["goes"]
                        moved = bool(said["goes"] or said["back"])
                    continue
                rule = said["rule"]
                if rule:  # A whole rule speaks for itself. It passes on its folder, but not to a different answer.
                    same = rule[1:3] == (subject, value)
                    if rule[3] and not folder and (same or (distance == "close" and rule[1] != subject)):
                        place |= _parts([f"`{rule[3]}`"])
                        guess = guess or kind != "shows"
                    continue
                choice = choice or (manager and _names_another(sentence[:400], value, distance == "far"))
                if manager and distance == "close" and (said["asks"] or _lacks_another(said["text"], value)):
                    return set(), "maybe"
                if said["special" if distance == "close" else "special topic"]:
                    return set(), "maybe"
                # Quotes also belong to prose, search terms and data files.
                if subject == "quotes" and distance == "close" and self._place([said["text"]], "", True):
                    return set(), "maybe"
                if not folder:
                    named = {part for part in said[distance] if manager or part[0] != "heading"}
                    place |= named
                    # "Go to `website/`." moves a command for sure. Other texts only suggest a place.
                    guess = guess or kind != "shows" or not named <= said["goes"]
                    if distance == "close":
                        if said["topic"]:
                            place.add(("topic", said["topic"]))
                        systems, jobs = _systems_and_jobs(said["text"], self.scope_of)
                        # A sentence that names all platforms limits nothing.
                        place |= {("scope", name) for name in (systems if len(systems) == 1 else frozenset()) | jobs - {"local"}}
                    moved = moved or bool(said["goes"] or said["back"])
        if guess:
            place.add(("topic", ""))
        return place, "either" if choice else ""

    def _in_context(self, number, earlier, following, apart, fact, text):
        """Yield a rule with the places around it.

        The value "either" marks a rule with a second choice or a limit next to it. A kind such as "maybe says"
        marks a rule that the text before it limits. It is no answer, but it can contradict one.
        """
        kind, subject, value, folder = fact
        manager = subject in {"JavaScript", "Python"}
        following, apart = ([sentence[:240] for later in texts for sentence in _SENTENCES.split(later) if sentence]
                            for texts in (following, apart))
        choice = manager and (
            any(self._limits(_places_only(sentence)) for sentence in takewhile(_ABOUT_IT.match, following))
            or any(_names_another(sentence, value) for sentence in following)
            or any(_names_another(sentence, value, True) for sentence in apart))
        following = [re.sub(r"^[\W_]+", "", sentence) for sentence in [*following, *apart]] or [""]
        choice = choice or (manager and _OR.match(following[0]))
        if not choice and _UNDONE.match(following[0]):
            return
        if kind == "shows" and any(re.search(rf"\b{_TOOL} publish\b|\bdocker (?:run|exec)\b", later) for later in following):
            return
        place, status = self._before(number, earlier, fact)
        if status == "maybe":
            kind = "maybe " + kind
        yield kind, subject, "either" if choice or status == "either" else value, folder, text, place

    def _limits(self, text):
        """Does a sentence about a rule name a place or a part?"""
        where = _LATER.search(text)
        return bool(_parts([text]) or _SPECIAL.search(text) or (where and self._place([text[where.end():]], "", False)))

    def _block(self, number):
        """The managers that the lines of one shell block start with, and the managers that these lines install."""
        start, end, found = self.block
        if not start < number < end:
            last = len(self.lines) + 1
            start = next((n for n in range(number - 1, 0, -1) if FENCE.match(self.lines[n - 1])), 0)
            end = next((n for n in range(number + 1, last) if FENCE.match(self.lines[n - 1])), last)
            found = set()
            self.cloned = set(re.findall(r"\bgit clone \S*/([\w.-]+?)(?:\.git)?(?=\s|$)",
                                         "\n".join(self.lines[start:end - 1])))
            for line in self.lines[start:end - 1]:
                # A comment can name a second choice, as in "# or pnpm install".
                note = _NOTE.match(line) or re.search(r"\s#(.*)", line)
                if note:
                    text = re.sub(r"(?i)\bnpm (?=(?:dependenc|packages?|modules?|registry|scripts?|deps)\w*)", "", note[1])
                    if not re.search(r"\b(?:if|unless|when|without)\b|\?", text, re.IGNORECASE):
                        text = _NOT_THESE.sub(" ", text)
                    adds = re.search(r"(?i) (?:install|i|add) (.+)", text)
                    installed = frozenset(_tools_in(adds[1])) if adds else frozenset()
                    found.update((name, installed) for name in _tools_in(text))
                line = shell_line(line.strip()).replace("pip3", "pip")
                first = re.match(rf"{_TOOL}\b", line)
                if re.search(r"\bpublish\b|\bdocker (?:run|exec)\b|\bpushd\b", line):
                    found.add((None, frozenset()))
                elif first:
                    adds = re.search(r" (?:install|i|add) (.+)", line)
                    found.add((first[0], frozenset(re.findall(rf"\b{_TOOL}\b", adds[1]) if adds else ())))
            self.block = start, end, found
        return found

    def _comments(self, p):
        """The comments at the end of a command line, right above it and right under it."""
        start, end, _ = self.block
        yield from re.split(r"\s+#", p.body, maxsplit=1)[1:]
        yield from takewhile(_NOTE.match, (self.lines[n] for n in range(p.number - 2, start - 1, -1)))
        under = list(takewhile(_NOTE.match, (self.lines[n] for n in range(p.number, end - 1))))
        after = self.lines[p.number + len(under)] if p.number + len(under) < end - 1 else ""
        # A comment right above the next command belongs to that one.
        if under and (not after.strip() or _ABOUT_IT.match(under[0].strip("# "))):
            yield from under

    def _shell(self, p):
        """An install command on a line of a shell block that shows no other manager."""
        steps = [(_installer(step), place) for step, place in command_steps(shell_line(p.body), p.directory)]
        steps = [(tool, place) for tool, place in steps if tool and place != UNKNOWN_DIRECTORY]
        if len(steps) != 1:
            return
        (tool, folder), = steps
        # Another manager can install this one. That is no second choice.
        found = self._block(p.number)
        if any(other and other != tool and _family(other) == _family(tool) and tool not in installed
               for other, installed in found):
            yield "shows", _family(tool), "either", folder, p.body, set()
            return
        if any(other is None for other, _ in found) or not all(map(_SETUP.fullmatch, self._comments(p))):
            yield "maybe shows", _family(tool), tool, folder, p.body, set()
            return
        name, _, rest = folder.partition("/")
        if name in self.cloned and not _parts([name]):  # The folder of a fresh clone is the root.
            folder = rest
        yield from self._in_context(p.number, "", [self._next(p.number)], [], ("shows", _family(tool), tool, folder), p.body)

    def _prose(self, p):
        text, own, after, fragment = self._paragraph(p)
        if "|" in text or not _HINT.search(text) or _MOVING.search(text):
            return
        sentences = _SENTENCES.split(text)
        limited = _SPECIAL.search(text) or _CONDITION.search(text)
        nested = len(after) - len(after.lstrip()) > len(p.original) - len(p.original.lstrip())
        block = bisect_right(self.starts, p.number)
        another = LIST.match(after) if after else block < len(self.blocks) and self.blocks[block][0] == "item"
        another = another and not nested and LIST.match(p.original)
        after = LIST.sub("", after).strip().replace("’", "'")
        if nested and re.match(r"(?:for|in|on|when|if|inside|under|to)\b", after, re.IGNORECASE):
            after = "only " + after
        after = after or self._next(p.number)
        # A very long line comes one sentence at a time.
        cut = p.original.find(p.body) if len(p.original) > MAX_LINE else 0
        start = 0
        for index, sentence in enumerate(sentences):
            following, apart = [*sentences[index + 1:], after], [*self._steps_after(p.number)]
            if another:  # The next bullet speaks for itself.
                apart.insert(0, following.pop())
            begins, start = start, start + len(sentence) + 1
            if begins >= own or (fragment and not begins) or not _HINT.search(sentence):
                continue
            fact = _read_sentence(sentence)
            if not fact and not limited:
                # The older, stricter forms name a manager as well.
                fact = next((("says", subject, tool.replace("pip3", "pip"), "") for subject, tool in managers(sentence)
                             if not _LATER.search(sentence.lower().split(tool, 1)[1]) and not _parts([sentence])), None)
            if not fact:
                continue
            earlier = " ".join(sentences[:index])[-1000:] or p.original[max(0, cut - 1000):max(0, cut)].strip()
            yield from self._in_context(p.number, earlier, following, apart, fact, text)

    def read(self, p):
        if self.limited or p.table or (p.shell and not _HINT.search(p.body)):
            return
        if re.match(r"\s*(?:[-*+]|\d+[.)])\s+\[[ xX]\]\s", p.original):  # A check box is a task, not a rule.
            return
        facts = list(self._shell(p) if p.shell else self._prose(p))
        texts = self._surroundings(p) if facts else None
        if texts is None:
            return
        for kind, subject, value, folder, text, before in facts:
            topics = sorted(name for part, name in before if part == "topic")
            around = [self.title, *self.about, *texts]
            *axes, _ = self.scope_of(Passage(0, "", " / ".join([*around, *topics]), ""))
            style = subject not in {"JavaScript", "Python"}
            place = self._place(texts, folder, style)
            if style:
                # Languages often differ in style. Look at the whole line for one.
                line = text.replace("`", "")
                *near, packages = self.scope_of(Passage(0, "", " / ".join([*self.about, *texts, line]), ""))
                place |= self.files | _languages(" ".join([text, *texts])) | _parts([line], packages)
                if not any(kind == "language" for kind, _ in place):
                    place |= self._formatters(p.number)
                place |= {("scope", value) for values in near for value in values if value != "local"}
            nearer = {part for part in before if part[0] != "topic"} - place
            self.found.append((subject, (frozenset(place | nearer), self.project, *axes), kind, value, p))
            if topics and not kind.startswith("maybe"):
                *wider, _ = self.scope_of(Passage(0, "", " / ".join(around), ""))
                if nearer or wider != axes:  # The rule can still be meant for the wider place.
                    self.found.append((subject, (frozenset(place), self.project, *wider), "maybe " + kind, value, p))

    def answers(self, preferred):
        """Leave out a guide that names two choices for one place. A sentence outranks a command."""
        groups = {}
        choice = _open_choice(self.lines) if any(found[0] in {"JavaScript", "Python"} for found in self.found) else ()
        for subject, place, kind, value, p in self.found:
            if subject in choice:
                continue
            groups.setdefault((subject, place), {}).setdefault(kind, []).append((value, p))
        for (subject, place), kinds in groups.items():
            values = {value for value, _ in kinds.get("says") or kinds.get("shows") or ()}
            if len(values) > 1:
                values.discard("spaces")  # "4 spaces" says the same with a number.
            doubts = {value for kind in ("maybe says", "maybe shows")[:1 if "says" in kinds else 2]
                      for value, _ in kinds.get(kind, ())}
            if len(values) != 1 or "either" in values or doubts - values - {"spaces"}:
                continue
            answer, = values
            lines = [p for kind in ("says", "shows") for value, p in kinds.get(kind, ())
                     if value in (answer, "spaces")]
            source = next((p for p in lines if p.number in preferred), lines[0])
            yield subject, answer, source, place, frozenset(p.number for p in lines)


def plain_difference(a, b):
    """Describe two different answers to one everyday question."""
    x, y = a.value, b.value
    if a.subject in {"JavaScript", "Python"}:
        return ("package-manager", f"The guides name different {a.subject} package managers ({x} and {y}).",
                "Check the packageManager field, lockfile and package boundaries." if a.subject == "JavaScript" else
                "Check pyproject.toml, the lockfile and package boundaries.", False)
    if a.subject == "indentation":
        if "spaces" in (x, y) and "tabs" not in (x, y):
            return None
        return ("indentation", f"The guides ask for different indentation ({x} and {y}).",
                "Check the formatter settings and which files each line covers.", False)
    if a.subject == "quotes":
        return ("quotes", f"The guides ask for different quotes ({x} and {y}).",
                "Check the formatter settings and which files each line covers.", False)
    return ("semicolons", "One guide asks for semicolons and the other asks for none.",
            "Check the formatter settings and which files each line covers.", False)
