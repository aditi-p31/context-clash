"""Extract reviewable statements with precise provenance from each document once."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from clash_artifacts import artifact_facts, exclusive_output
from clash_commands import NEGATIVE, commands, managers, script_exception
from clash_contrast import claim, index_claims
from clash_markdown import MAX_LINE, UNKNOWN_DIRECTORY, Passage, front_matter, passages
from clash_paths import extract_paths
from clash_policies import PlainSentences, policy_facts


@dataclass(frozen=True)
class Fact:
    kind: str
    subject: str
    value: str
    source: Passage
    scope: tuple[frozenset, ...]
    directory: str = ""
    lines: frozenset = frozenset()


@dataclass
class Document:
    globs: tuple
    facts: dict
    long_lines: int = 0
    truncated: bool = False
    uncertain: bool = False
    path_policies: tuple = ()
    claims: tuple = ()
    index: dict = field(default_factory=dict)


AXES = (
    {"linux": "linux", "macos": "macos", "osx": "macos", "darwin": "macos",
     "win32": "windows", "windows": "windows"},
    {"backend": "backend", "server-side": "backend", "frontend": "frontend", "client-side": "frontend",
     "api-service": "backend", "web-app": "frontend", "website": "site", "marketing-site": "site",
     "docs-site": "docs", "cli": "cli", "worker": "worker", "mobile": "mobile"},
    {"local": "local", "locally": "local", "ci": "ci", "production": "production", "staging": "staging"},
    {"unit": "unit", "integration": "integration", "e2e": "e2e", "end-to-end": "e2e"},
    {"manually": "manual", "by-hand": "manual", "automatically": "automatic",
     "from-script": "automatic", "automated": "automatic"},
)
SCOPE = re.compile(r"\b(?:for|under|inside|in|within|from|on|using)\s+(?:the\s+)?"
                   r"`?(?:\./)?((?:packages|apps|services|libs)/[\w.-]+)\b", re.IGNORECASE)


def package_context(p):
    if not p.shell:
        return p.body
    # A shell comment can introduce a new location. A plain comment about
    # the command must not discard the location above the fence.
    return p.caption if SCOPE.search(p.caption) else p.fence_caption


def scope_of(p):
    # Avoid extracting scope from arbitrary command arguments or the name
    # of a CI script. Prefer the nearest explicit qualifier.
    line = p.caption if p.shell else re.sub(r"`[^`]+`", "", p.body)
    contexts = [line] + list(reversed(p.section.split(" / ")))
    def tokens(text):
        text = re.sub(r"(?i)\b(?:from|inside|within|in) (?:a |the )?(?:\w+ )?script\b", "from-script", text)
        text = re.sub(r"(?i)\bby hand\b", "by-hand", text)
        text = re.sub(r"\b(?:api service|web app|docs site|marketing site)\b",
                      lambda match: match[0].replace(" ", "-"), text.lower())
        return set(re.findall(r"[\w-]+", text.replace("front-end", "frontend").replace("back-end", "backend")))
    word_sets = [tokens(s) for s in contexts]
    scopes = []
    for synonyms in AXES:
        scopes.append(next((frozenset(synonyms[w] for w in words if w in synonyms)
                            for words in word_sets if words.intersection(synonyms)), frozenset()))
    # Retain the package before deduplicating repeated commands in one guide.
    # Shell arguments are not location qualifiers. Look at the fence caption.
    subjects = SCOPE.findall(package_context(p)) or re.findall(
        r"\b(?:packages|apps|services|libs)/[\w.-]+", p.section, re.IGNORECASE)
    return tuple(scopes) + (frozenset(s.casefold() for s in subjects),)


RUNTIMES = {
    "node": "Node.js", "node.js": "Node.js", "nodejs": "Node.js",
    "jdk": "JDK", "java": "JDK", "python": "Python", "go": "Go",
    "golang": "Go", "rust": "Rust", "ruby": "Ruby", "php": "PHP",
    "dotnet": ".NET", ".net": ".NET", "deno": "Deno", "kotlin": "Kotlin",
}
VERSION = re.compile(
    r"(?i)(?<![\w.-])(node(?:\.?js)?|jdk|java|python|golang|go|rust|ruby|php|dotnet|\.net|deno|kotlin)"
    r"(?![\w-])(?:\s+(?:sdk|runtime|version|minimum|minimum version|version required))?"
    r"\s*(?:[:=]\s*)?(?:(>=|≥|at least|minimum|exactly|==|<)\s*)?v?"
    r"(\d{1,3}(?:\.\d{1,4}){0,2})(?:\.[x*])?(\+)?(?![\w+-]|\.\d)")
REQUIRED = re.compile(r"(?i)\b(?:use|require[sd]?|mandatory|pin(?:ned)?|must|prerequisite|only|install)\b")
LOWER = re.compile(r"(?i)\b(?:minimum|min|at least|or newer|or higher|or later|and above)\b")


def versions(p, plain):
    for m in VERSION.finditer(plain):
        prefix = re.split(r"[.!?]\s+", plain[max(0, m.start()-48):m.start()])[-1]
        suffix = re.split(r"[.!?]\s+", plain[m.end():m.end()+45])[0]
        context = prefix + m[0] + suffix
        if re.match(r"(?i)^\s+(?:is |was )?(?:no longer|unsupported|deprecated|not supported)", suffix):
            continue
        if re.search(r"(?i)\b(?:from|previously|upgrading|legacy|avoid|never|deprecated|support for|not)\b", prefix):
            continue
        if re.search(r"(?i)^(?:\s+or\s+(?:v?\d|node|python|java)|\s*(?:[-–/]|,\s*\d))", plain[m.end():]):
            continue
        runtime = RUNTIMES[m[1].lower()]
        # A language feature can predate the project's runtime minimum.
        # Require a statement about the runtime, not just an API's age.
        if re.search(r"(?i)\b(?:attribute[s]?|enums?|syntax|decorators?|feature[s]?|"
                     r"introduced|available since|deprecated|language feature[s]?)\b", plain) and not re.search(
                         r"(?i)\b(?:minimum|requires?|required|must (?:run|install)|runtime)\b", plain):
            continue
        if runtime == "JDK" and re.search(
                r"(?i)\b(?:language level|target|sourceCompatibility|bytecode|source level|release flag)\b", context):
            continue
        number = m[3].split(".")
        if m[2] == "<":
            # Only a standalone positive directive. A condition ("if you use
            # Python <3.12 ...") or one half of a range is not a project pin.
            before = plain[:m.start()].strip().lower()
            after = plain[m.end():].strip().lower().rstrip(".")
            if m[4] or re.search(r"(?i)\bminimum\b|\.[x*]$", m[0]):
                continue
            if not ((before in {"use", "require", "requires", "install", "must use"} and not after)
                    or (not before and after in {"required", "is required"})):
                continue
            kind = "<"
        elif m[2] in {">=", "≥"} or m[4] or LOWER.search(context):
            kind = ">="
        elif (m[2] or REQUIRED.search(context) or re.search(r"(?i)requirements|prerequisites", p.section)
              or re.search(r"(?i)\b(?:virtualenv|venv|runs? on|set up|uses?|build with|"
                           r"run [\w -]{1,24} on)\b", prefix)):
            kind = "="
        else:
            continue
        yield "runtime", runtime, kind + ".".join(number), ""


TEST_TOOLS = {
    "JVM": ("JUnit", "TestNG"),
    ".NET": ("xUnit", "TUnit", "NUnit", "MSTest"),
    "Python": ("pytest", "unittest", "nose2"),
    "JavaScript": ("Jest", "Vitest", "Mocha", "Jasmine"),
    "browser": ("Cypress", "Playwright", "WebdriverIO", "Selenium"),
}
UI_TOOLS = ("Next.js", "Nuxt", "Vite", "Angular CLI", "Webpack", "Create React App", "Parcel", "Remix")
SITE_TOOLS = ("VitePress", "Dumi", "Docusaurus", "MkDocs", "Sphinx", "Hugo", "Jekyll", "Astro", "VuePress")
TOOL_GROUPS = {key: re.compile(r"\b(" + "|".join(map(re.escape, vals)) + r")\b", re.IGNORECASE)
               for key, vals in {**TEST_TOOLS, "web": UI_TOOLS, "docs": SITE_TOOLS}.items()}


def tools(p, plain):
    if re.search(r"(?i)\b(?:replac\w*|alternative|migrat\w*|formerly|avoid|never|"
                 r"don't|do not|potential|trial|evaluation|evaluated|instead|experiment\w*)\b", plain):
        return
    for subject, regex in TOOL_GROUPS.items():
        hits = {s.lower() for s in regex.findall(plain)}
        if len(hits) != 1:
            continue
        if subject == "web":
            # Require a concrete app assignment. "React" by itself can go with many tools.
            segment = next((part for part in re.split(r",\s+", plain)
                            if regex.search(part)), plain)
            if not re.search(r"(?i)\b(?:frontend|front-end|webapp|web app)\b", segment):
                continue
            name = "frontend"
        elif subject == "docs":
            if not re.search(r"(?i)\b(?:documentation|docs|site)\b.{0,65}\b(?:uses?|built|powered|using|with)\b", plain):
                continue
            name = "documentation site"
        else:
            if not (re.search(r"(?i)\b(?:testing|tests?|e2e|test suite|test framework)\b", plain) or
                    (re.search(r"(?i)\btests?|testing", p.section) and REQUIRED.search(plain))):
                continue
            name = subject + " tests"
        yield "toolchain", name, regex.search(plain)[1], ""


BRANCH_STAY = re.compile(r"(?i)\b(?:stay on (?:the |your )?(?:current|existing) branch|"
                         r"(?:never|do not|don't|must not) (?:switch branches|(?:create|start|cut) "
                         r"(?:(?:a|any|new|additional|feature|work) )*branch(?:es)?))\b")
BRANCH_NEW = re.compile(r"(?i)(?:^|[:.!]\s+)(?:otherwise,\s*|by default,\s*)?"
                        r"(?:always |you must |must )?(?:create|start|cut|make) "
                        r"(?:(?:a|each|your|new|fresh|feature|work|topic|working) )+branch(?:es)?\b")
PUSH = re.compile(r"(?i)(?:^|[:.!]\s+)(?:(never|do not|don't|must not|always|must) )?"
                  r"(push|commit) (?:directly )?to (?:the )?([\w/-]+)")
BASE = re.compile(
    r"(?i)(?:^|[.:!]\s+)(?:always )?(?:base|create|start|cut|branch)"
    r"\s+(?:(?:all|a|new|every|your|each) )*(?:(feature|release|hotfix|topic|work) )?"
    r"branch(?:es)? (?:on|from|off(?: of)?) ([\w/-]+)")
MERGE = re.compile(r"(?i)\b(?:squash|rebase|merge commit|fast[- ]forward)\b")
FORBIDDEN_MANAGER = re.compile(r"(?i)\b(?:never|do not|must not|don't) "
                               r"(?:use|install (?:packages|dependencies) (?:via|with|using)) "
                               r"(npm|pnpm|yarn|bun)\b(?! (?:scripts?|run|test|build))")
PLACE = re.compile(r"(?i)\b(?:add|put|place|define|implement|create|store|write|locate) "
                   r"(?:all |new |the |your )?([a-z][\w -]{1,38}?) "
                   r"(?:functions? |files? |definitions? |classes? )?(?:to|in|under|inside) "
                   r"(?:the )?`([\w./-]+)`")
PREFIX = re.compile(r"(?i)\b(?:all|every) (?:\w+ )?(components?|selectors?|classes?|tables?|branches?) "
                    r"(?:must |should )?(?:use|uses|have|start with|be prefixed with) (?:the )?(?:prefix )?"
                    r"`([a-z0-9_.-]+)`")
VALIDATE = re.compile(r"(?i)\b(?:test|tests|testing|exercise|exercising|validate|validating|"
                      r"validation|regression (?:cases?|coverage|checks?))\b")
TARGETS = re.compile(r"(?i)\b(examples?|demos?|fixtures?|snapshots?|mocks?|stubs?|"
                     r"sample apps?|real databases?|live services?|production data)\b")
UPDATES = re.compile(r"(?i)\b(?:(never|do not|don't|must not|avoid) )?"
                     r"(?:regenerate|update|refresh|rewrite|re-record|overwrite|replace) "
                     r"(?:(?:the|existing|all|stored|test|failed|failing|affected) )*"
                     r"(snapshots?|fixtures?|golden files?|lockfiles?|baselines?|expected outputs?)\b")


def policies(p, text, plain):
    for sentence in re.split(r"[.!?]\s+", plain):
        if re.search(r"(?i)\b(?:may|optional|unless|approval|ask|let|someone|reviewer|instead|automatically)\b", sentence):
            continue
        for change in UPDATES.finditer(sentence):
            if change[1] and re.search(r"(?i)\b(?:if|when|except|without)\b", sentence):
                continue
            if not change[1] and re.search(r"(?i)\b(?:never|not|don't|cannot|can|avoid|skip|shouldn't)\b", sentence):
                continue
            yield "artifact-update", change[2].lower().rstrip("s"), "forbid" if change[1] else "update", ""
    if BRANCH_STAY.search(plain):
        yield "branch", "new work", "stay", ""
    # A directive after an exception may apply to a different subset of work.
    create = BRANCH_NEW.search(plain)
    if create and not re.search(r"(?i)unless|only if|if requested", plain[create.start():]):
        yield "branch", "new work", "create", ""
    for push in PUSH.finditer(plain):
        if re.search(r"(?i)\b(?:if|unless|when|except|only)\b", plain[push.end():].split(".")[0]):
            continue
        direction = "forbid" if (push[1] or "").lower() in NEGATIVE else "run"
        yield "command", push[2].lower() + " to " + push[3], direction, ""
    for base in BASE.finditer(plain):
        if base[2].lower() not in {"a", "the", "this", "your", "our", "each"}:
            yield "base", (base[1] or "new").lower() + " branches", base[2], ""
    for base in re.finditer(r"(?i)\bfor (feature|release|hotfix|topic|work)(?: work| branches)?, "
                            r"(?:always )?branch (?:off |from )([\w/-]+)", plain):
        yield "base", base[1].lower() + " branches", base[2], ""
    if re.search(r"(?i)\b(?:pull requests?|PRs?|merg(?:e|ing))\b", plain):
        for clause in re.split(r"[.;!]\s+", plain):
            modes = MERGE.findall(clause)
            if len(modes) == 1 and not re.search(r"(?i)\b(?:can|may|could|optional|if|unless|alternatively)\b", clause):
                forbid = re.search(r"(?i)\b(?:don't|do not|never|must not|avoid)\b", clause)
                if forbid or re.search(r"(?i)\b(?:only|always|must|require[ds]?)\b|^(?:squash|rebase) ", clause):
                    yield "merge", modes[0].lower().replace("-", " "), "forbid" if forbid else "require", ""
    for ban in FORBIDDEN_MANAGER.finditer(plain):
        if re.search(r"(?i)\b(?:if|unless|when|except|only|instead)\b", plain):
            continue
        yield "ban", "JavaScript", ban[1].lower(), ""
    output = exclusive_output(p, text)
    if output:
        # Otherwise PLACE can interpret "only" as part of the artifact name.
        subject, path = output
        yield "exclusive-output", subject, path, ""
    if not re.search(r"(?i)\b(?:never|do not|avoid|not|don't|can|could|may|either)\b", text):
        for match in PLACE.finditer(text):
            subject = match[1].lower().strip().rstrip("s")
            if "/" in match[2] or "." in match[2]:
                # Preserve location comparisons with other directive forms.
                yield "output-location" if output else "location", subject, match[2].lstrip("./"), ""
    for prefix in PREFIX.finditer(text):
        yield "universal", prefix[1].lower().rstrip("s"), prefix[2], ""
    if "prefix" in p.table:
        cells = text.strip("|").split("|")
        if len(cells) == len(p.table):
            value = cells[p.table.index("prefix")].strip(" `")
            if (re.fullmatch(r"[\w]+[-_.:]", value)
                    and set(p.table).intersection({"library", "component", "components", "selector", "module"})):
                yield "exception", "component", value, ""
    if VALIDATE.search(plain):
        for target in TARGETS.finditer(plain):
            if re.search(r"(?i)\b(?:never|don't|do not|must not|avoid)\s+(?:use|test|exercise|validate)\b", plain):
                stance = "exclude"
            elif re.search(r"(?i)\b(?:exercise|test against|test (?:the |both )?|validate against|"
                           r"run .{0,24}with|must use|always use)\b", plain):
                stance = "include"
            else:
                continue
            yield "validation", target[1].lower().rstrip("s"), stance, ""


def extract(p):
    # Do not strip emphasis characters from inside literal commands or file names.
    text = re.sub(r"`[^`]*`|\*\*|(?<!\w)__|__(?!\w)",
                  lambda m: m[0] if m[0].startswith("`") else "", p.body).replace("’", "'") if not p.shell else p.body
    plain = text.replace("`", "")
    yield from commands(p, text)
    yield from artifact_facts(p)
    if p.shell:
        return
    yield from versions(p, plain)
    yield from policy_facts(p)
    for sentence in re.split(r"[.!?]\s+", plain):
        yield from tools(p, sentence)
    yield from policies(p, text, plain)
    for subject, value in managers(text):
        yield "manager", subject, value, ""


def parse_document(text, *, broad=False, preferred=()):
    lines = text.splitlines()
    first, globs = front_matter(lines)
    by_task = {}
    truncated = False
    seen = {}
    manager_seen = {}
    path_lines = []
    claims = []
    plain = PlainSentences(lines, first, scope_of)
    # Several sentences can share a physical line. Count a line only once
    # and only if the Markdown reader couldn't expose a usable passage.
    oversized = {n for n, line in enumerate(lines, 1) if len(line) > MAX_LINE}
    for p in passages(lines, first):
        oversized.discard(p.number)
        if broad:
            item = claim(p, scope_of)
            if item:
                if len(claims) < 384:
                    claims.append(item)
                else:
                    truncated = True
        if not p.shell and ("`" in p.body or "/" in p.body or "." in p.body[:-1]):
            if len(path_lines) < 512:
                path_lines.append(p)
            else:
                truncated = True
        if len(seen) >= 1024:
            truncated = True
            break
        scope = None
        for kind, subject, value, directory in extract(p):
            index_by_key = seen
            if kind in {"script-policy", "script-runner"}:
                if directory == UNKNOWN_DIRECTORY:
                    continue
                if kind == "script-policy" and p.number < len(lines) and script_exception(lines[p.number]):
                    continue
                # One bucket per working directory. A large monorepo should
                # not exhaust the 24-fact limit or displace earlier rules.
                subject = str(PurePosixPath(directory))
                index_by_key = manager_seen
            if scope is None:
                scope = scope_of(p)
            key = (kind, subject, value.casefold() if kind == "toolchain" else value, scope, directory)
            if kind in {"exclusive-output", "test-environment"}:
                key += (p.section, p.introduction, p.original[:1].isspace())
            if key in index_by_key:
                # A repeated directive can be the line a maintainer just edited.
                if p.number in preferred and index_by_key[key] is not None:
                    bucket, index = index_by_key[key]
                    if bucket[index].source.number not in preferred:
                        bucket[index] = Fact(kind, subject, value, p, scope, directory)
                continue
            if index_by_key is manager_seen and len(manager_seen) >= 512:
                truncated = True
                continue
            index_by_key[key] = None
            if kind in {"mention", "replaced"}:
                topic = "command"
            elif kind == "output-location":
                topic = "location"
            elif kind in {"universal", "exception"}:
                topic = "prefix"
            elif kind in {"manager", "install", "ban"}:
                topic = "package"
            elif kind in {"script-policy", "script-runner"}:
                topic = "script-manager"
            else:
                topic = kind
            bucket = by_task.setdefault((topic, subject), [])
            if len(bucket) >= 24:
                truncated = True
                continue
            index_by_key[key] = (bucket, len(bucket))
            bucket.append(Fact(kind, subject, value, p, scope, directory))
        plain.read(p)
    # These come last and never use up the limits of the rules above.
    for subject, value, p, places, numbers in plain.answers(preferred):
        by_task.setdefault(("plain", subject), []).append(Fact("plain", subject, value, p, places, lines=numbers))
    path_policies = extract_paths(path_lines)
    return Document(globs, by_task, len(oversized),
                    truncated or len(path_policies) > 64, bool(lines and lines[0].strip() == "---" and not globs),
                    tuple(path_policies[:64]), tuple(claims), index_claims(claims))
