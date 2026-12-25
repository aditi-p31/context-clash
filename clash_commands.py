"""Parse command mentions as data. Never execute a command from an instruction file."""

import re

from clash_markdown import CAUTION, UNKNOWN_DIRECTORY, command_steps, shell_line

EXECUTABLE = re.compile(
    r"^(?:npm|pnpm|yarn|bun|bunx|npx|pip|pip3|pipenv|python(?:3(?:\.\d+)?)?|"
    r"uv|poetry|pdm|pytest|tox|ruff|mypy|black|make|gmake|just|task|bash|node|sh|"
    r"git|go|cargo|gradle|mvn|composer|dotnet|docker|docker-compose|kubectl|"
    r"eslint|prettier|deno|bundle|rake|swift|ruby|flutter|cmake|bazel|"
    r"\./[\w./-]+)(?:\s|$)")
MANAGER = re.compile(
    r"(?i)\b(?:only use|use only|always use|must use|use exclusively|"
    r"(?:this )?(?:repository|project|repo) (?:requires|uses only)|(?:we are )?using only)"
    r"\s+(npm|yarn|pnpm|bun|pip|uv|poetry|pdm|pipenv)\b(?!\s+(?:run |install |add |test ))"
    r"|\buse\s+(npm|yarn|pnpm|bun|pip|uv|poetry|pdm|pipenv)\s+(?:only|exclusively)\b"
    r"|\bpackage manager\s*:\s*(npm|yarn|pnpm|bun|pip|uv|poetry|pdm|pipenv)\b"
    r"|\b(npm|yarn|pnpm|bun|pip|uv|poetry|pdm|pipenv)-only (?:workspace|repo|project|package)\b")
DIRECT = re.compile(
    r"(?i)(?:^|[.!;:]\s+)(?:(?:you|agents?|developers?|contributors?)\s+)?"
    r"(?:(never|do not|don['’]t|must not|avoid|always|must|should not|should)\s+)?"
    r"(?:run|execute|use)\b(?:\s+the\s+command)?(?:\s+with)?(?:\s*:\s*|\s+)"
    r"(?P<body>`[^`]+`|[^\s`;.!][^`;]*$)")
NEGATIVE = {"never", "do not", "don't", "must not", "avoid", "should not"}
MANAGERS_JS = {"npm", "pnpm", "yarn", "bun"}
MANAGERS_PY = {"pip", "pip3", "poetry", "uv", "pdm", "pipenv"}
ACTION = re.compile(r"(?i)\b(?:test|tests|lint|check|build|generate|format|deploy|install|"
                    r"migrat\w*|start|run|use|execute|validate|verify|setup|command|launch|"
    r"bootstrap|serve|compile|require\w*|push|publish|invoke|call|commit)\b")
QUALIFIED = re.compile(r"(?i)\b(?:instead of|rather than|alternatively|or use|or run|"
                       r"old command|no longer|if needed|when needed|only if|unless|"
                       r"as an example|for example|e\.g\.|used to|previously)\b")

# Recognize a literal workspace without assuming a particular monorepo layout.
# Require a slash to avoid interpreting ordinary qualifiers such as "in CI"
# as directories. Do not infer a location from arguments inside a command.
_PART = r"\.?[\w-]+(?:\.[\w-]+)*"
_FOLDER = rf"(?P<quote>`?)(?=[\w.-]*/)(?:\./)?(?P<path>(?:{_PART}/){{0,31}}{_PART})/?(?P=quote)"
_WHERE = r"(?i)\b(?:in|inside|within|from|under)\s+"
_PREFIX = re.compile(_WHERE + _FOLDER + r"[:,]\s+")
_SUFFIX = re.compile(_WHERE + _FOLDER + r"(?:,\s+run)?[.!:]?$")
_POSSIBLE = re.compile(_WHERE + r"(?:`[^`\n]*/|[^\s`]*/)")


def _location(passage, directive):
    """Return a literal command folder, an unknown marker or no qualifier."""
    text = directive
    if passage.shell:
        text = passage.caption if _POSSIBLE.search(passage.caption) else passage.fence_caption
    else:
        prefix = _PREFIX.match(text)
        if prefix:
            directive = text[prefix.end():]
            return UNKNOWN_DIRECTORY if _POSSIBLE.search(directive) else prefix["path"], directive
    # Only consider a trailing qualifier outside a code span. A partial path,
    # glob or list of folders cannot establish an alias or rule out a match.
    location = _POSSIBLE.search(text)
    if location and text[:location.start()].count("`") % 2 == 0:
        match = _SUFFIX.match(text, location.start())
        if not match:
            return UNKNOWN_DIRECTORY, directive
        return match["path"], directive if passage.shell else directive[:location.start()].rstrip()
    for heading in reversed(passage.section.split(" / ")):
        match = re.fullmatch(_FOLDER, heading) or _SUFFIX.match(heading)
        if match:
            return match["path"], directive
    return "", directive


def managers(text):
    plain = text.replace("`", "")
    if re.search(r"(?i)\b(?:if|unless|except|examples?|previously|instead of|or|not|never)\b", plain):
        return
    for match in MANAGER.finditer(plain):
        tool = next(g for g in match.groups() if g).lower()
        after = plain[match.end():].strip()
        if after and not re.match(r"(?i)^(?:[.,;:!()\-]|(?:as (?:the |our )?package manager|"
                                  r"for (?:all )?(?:package management|dependencies|packages|dependency installation)|"
                                  r"to (?:install|manage) dependencies|in this (?:repository|project|repo))\b)", after):
            continue
        yield ("JavaScript" if tool in MANAGERS_JS else "Python"), tool


def _commands(passage, text):
    if passage.shell:
        text = shell_line(text)
        if not text.startswith(("#", ">", "//")) and not QUALIFIED.search(passage.caption):
            yield text, "example"
        return
    if re.match(r"(?i)^(?:if|unless|when|whenever|optionally|e\.g\.|you can)\b", text):
        return
    # In "Use A instead of B", B is not another suggested action.
    replacement = re.search(r"(?i)\b(?:use|run|execute) `([^`]+)` (?:instead|in place) of `([^`]+)`", text)
    if replacement:
        if EXECUTABLE.match(replacement[2]) and not re.search(r"(?i)\b(?:not|never|unless|if|or)\b", text):
            yield replacement[2], "replaced"
        return
    taken = set()
    for match in DIRECT.finditer(text):
        command = match["body"].strip()
        if command.startswith("`"):
            suffix = text[match.end():].lstrip()
            if re.match(r"(?i)^(?:,?\s*(?:only )?(?:if|unless|when|except|or|while|after approval)\b"
                        r"|as an example|in (?:the )?examples)", suffix):
                taken.add(command[1:-1].strip())
                continue
            command = command[1:-1].strip()
        else:
            command = command.rstrip(".!")
        # Handle an inline working directory only for a literal code span.
        # A prohibition on a chain does not prohibit its individual steps.
        inline_cd = (match["body"].startswith("`") and command.startswith("cd ")
                     and "&&" in command)
        if not EXECUTABLE.match(command) and not inline_cd:
            continue
        taken.add(command)
        directive = (match[1] or "").lower().replace("’", "'")
        if directive in NEGATIVE:
            yield command, "forbid"
        elif not QUALIFIED.search(text):
            yield command, "example" if inline_cd or directive == "should" else "run"
    # Inline snippets with a task label or a command table. Don't treat a
    # casual mention as a prohibition or mine prose about deprecated options.
    if re.search(r"(?i)\b(?:avoid|never|don't|not|optional|previously|instead|cannot|deprecated|"
                 r"or|unless|if|fails?|failed|broken|removed|unsupported|when|might|may|could)\b", text):
        return
    for match in re.finditer(r"`([^`]+)`", text):
        command = match[1].strip()
        if command in taken or not EXECUTABLE.match(command):
            continue
        if (ACTION.search(text[:match.start()]) or
                (match.start() == 0 and (ACTION.search(passage.section) or
                                         text[match.end():].lstrip().startswith(("-", "–", "—")))) or
                any(h in {"command", "commands"} for h in passage.table)):
            yield command, "example"


def _script(command):
    runner, *args = command.split()
    if runner not in MANAGERS_JS | {"make", "gmake", "task", "just"} or not args:
        return None
    if runner in MANAGERS_JS:
        if args[0] in ("run", "run-script"):
            args = args[1:]
        if not args or args[0] in {"add", "install", "remove", "ci", "i", "exec", "dlx", "init", "link", "update"}:
            return None
    if len(args) > 5 or not all(re.fullmatch(r"[\w:.-]+", s) and not s.startswith("-") for s in args):
        return None
    return runner, " ".join(args)


def script_key(cmd):
    # Keep argument order intact. Only normalize a task namespace, never arbitrary shell arguments.
    runner, task = cmd
    if runner in MANAGERS_JS and " " not in task:
        return ("js", task)
    return runner, task


def script_task(cmd):
    """Candidate join key. Matching keys suggest checking the actual definitions."""
    _, task = cmd
    parts = re.split(r"[-:_ .]+", task.lower())
    if len(parts) > 1 and parts[0] in {"e2e", "cypress", "playwright", "selenium"}:
        return "browser " + " ".join(parts[1:])
    # build:client and client-build have the same words. Don't reorder
    # arguments to e.g. make db migrate up.
    if (len(parts) > 1 and len(set(parts)) == len(parts) and " " not in task
            and set(parts).intersection({"build", "test", "lint", "dev"})):
        return " ".join(sorted(parts))
    if len(parts) == 1 and parts[0] in {"prettier", "format", "fmt", "formatting"}:
        return "format"
    return task


# A package manager preference, or a restriction on installs alone, need
# not cover scripts. Require an explicit, unqualified exclusive policy.
_JS = r"(?:npm|pnpm|yarn|bun)"
_PROJECT = r"(?:workspace|repo|repository|project|monorepo)"
_ONLY = re.compile(
    rf"(?i)(?:package manager\s*:\s*({_JS}) (?:only|exclusively)|"
    rf"(?:(?:this is )?a )?({_JS})-only {_PROJECT}|"
    rf"this {_PROJECT} (?:uses only|only uses) ({_JS})|"
    rf"only ({_JS}) is allowed in this {_PROJECT}|"
    rf"use ({_JS}) (?:only|exclusively) for (?:all )?(?:package )?scripts|"
    rf"(?:only use|use only|always use|must use|use exclusively) ({_JS}) "
    rf"(?:for (?:all )?(?:package )?scripts|in this {_PROJECT}))"
    rf"(?: \(never (?:use )?{_JS}(?: (?:or|and) {_JS})*\))?[.!]?")
_EXCEPTION = re.compile(
    r"(?i)\b(?:examples?|previously|legacy|deprecated|migration|fallback|unless|except\w*|"
    r"if|when|optional\w*|however|but|alternativ\w*|instead|warnings?|troubleshooting|"
    r"no longer|prohibited|forbidden|discouraged|avoid|disallowed|banned|do not|don't|not allowed|"
    r"replaced|disabled|obsolete|unsupported)\b")
_TASK = re.compile(
    rf"({_JS}) (?:run(?:-script)? [\w][\w:.-]*|(?:test|lint|build|start|dev|format|"
    r"check|typecheck|e2e|ios|android)(?:[:.-][\w:.-]+)?)")


def _script_context(passage, directive):
    """Skip conditional instructions, counterexamples and historical commands."""
    if not re.search(rf"(?i)\b{_JS}\b", directive):
        return False
    for context in (passage.section, passage.introduction, passage.caption, passage.fence_caption):
        if CAUTION.search(context) or _EXCEPTION.search(context):
            return False
        if re.search(r"(?i)\b(?:install(?:s|ing|ation)?|dependencies)\b", context):
            return False
        if re.match(_WHERE, context) and not _SUFFIX.match(context):
            return False
    return not _EXCEPTION.search(directive)


def _script_runner(cmd, text):
    # _location has already removed a recognized literal qualifier. Don't
    # interpret an unresolved one (e.g. "in app") as the guide's own root.
    if CAUTION.search(text) or re.search(_WHERE, text) or re.search(
            r"(?i)\b(?:not|or|fails?|failed|broken|unsupported|removed|allowed|permitted)\b", text):
        return
    match = _TASK.fullmatch(cmd)
    if not match:
        return
    if match[1] == "npm" and not cmd.startswith(("npm run ", "npm run-script ")) and cmd not in {"npm test", "npm start"}:
        return
    # A built-in such as "bun test" is not a package script.
    if match[1] == "bun" and not cmd.startswith("bun run "):
        return
    return match[1]


def script_exception(text):
    """An exception can follow the policy on the next Markdown line."""
    return re.search(r"(?i)\b(?:except\w*|unless|however|but|allowed|permitted|may|can|does not apply)\b", text)


def commands(passage, text):
    """Return (kind, task, value, cwd) records. Task aliases are always review-only."""
    folder, directive = _location(passage, text)
    eligible = _script_context(passage, directive)
    if eligible and not passage.shell:
        sentence, *tail = re.split(r"(?<=[.!])\s+", directive.replace("`", ""), maxsplit=1)
        if passage.section.split(" / ")[-1].lower() == "package manager":
            sentence = "Package manager: " + sentence
        policy = _ONLY.fullmatch(sentence)
        if policy and not any(script_exception(t) for t in tail):
            yield "script-policy", "JavaScript", next(g.lower() for g in policy.groups() if g), folder
        # A bare command in a checklist or Scripts list need not start with
        # "Run". Keep it out of the stronger command-prohibition rules.
        if (re.search(r"(?i)\b(?:scripts|commands|checklist)\b", passage.section)
                or re.match(r"\s*[-*+] +\[[ xX]\] ", passage.original)):
            snippet = re.match(r"`([^`]+)`", directive)
            runner = snippet and _script_runner(snippet[1], directive)
            if runner:
                yield "script-runner", "JavaScript", runner, folder
    for raw, direction in _commands(passage, directive):
        if direction == "forbid" and "&&" in raw:
            # The prohibition can concern the combination alone.
            continue
        for cmd, cwd in command_steps(raw, passage.directory):
            if folder:
                cwd = folder if cwd in ("", ".", folder) else UNKNOWN_DIRECTORY
            if not EXECUTABLE.match(cmd) or len(cmd) > 320:
                continue
            # Preserve quoting and case. Exact prohibitions must not turn
            # into flags about substrings or commands with different arguments.
            if direction == "replaced":
                yield "replaced", cmd, "replaced", cwd
                continue
            if direction == "forbid" or not QUALIFIED.search(text):
                yield ("mention" if direction == "example" else "command"), cmd, direction, cwd
                if cmd in {"git push", "git commit"} and direction == "forbid":
                    yield "git-action", cmd, "forbid", cwd
                elif (direction != "forbid" and re.match(r"git (?:push|commit) \S", cmd)
                      and not re.search(r"(?:^| )(?:-n|--dry-run|--help|--version)(?: |$)", cmd)):
                    yield "git-action", " ".join(cmd.split()[:2]), "example", cwd
            if direction == "forbid" or QUALIFIED.search(text):
                continue
            script = _script(cmd)
            if script:
                yield "script", script_task(script), cmd, cwd
                runner = eligible and _script_runner(cmd, directive)
                if runner:
                    yield "script-runner", "JavaScript", runner, cwd
            install = re.fullmatch(r"(npm|pnpm|bun|yarn) (?:install|ci|i)(?: --[\w=-]+)*", cmd)
            if install:
                yield "install", "JavaScript", install[1], cwd
            # A sync instruction without its input and an install with a named
            # manifest warrant a check only when both identify the same folder.
            if cmd == "uv pip sync" or re.fullmatch(r"uv pip install (?:-r|--requirement) [\w./-]+", cmd):
                folder = cwd
                if not folder:
                    heading = re.search(r"(?:^| / )(?:\d+[.)] )?`([\w./-]+)`$", passage.section)
                    if heading:
                        folder = heading[1].strip("/")
                if folder and folder != UNKNOWN_DIRECTORY:
                    yield "python-environment", folder, cmd, folder
