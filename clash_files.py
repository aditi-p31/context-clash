"""Find files that a guide names but the project does not have. No guide text is ever run.

A wrong alarm costs more than a missed one here. A path counts only when the
project has its folder, and never when the line talks about creating the file,
gives it as an example, or says where else it lives.
"""

import difflib
import os
import posixpath
import re
import subprocess
import unicodedata
from collections import namedtuple
from pathlib import Path

from clash_inputs import (
    _IGNORE,
    MAX_ENTRIES,
    MAX_FILES,
    MAX_GIT_PATH_BYTES,
    MAX_TOTAL_BYTES,
    _git_reader,
    _project_root,
    _read,
    _reason,
)
from clash_markdown import FENCE, HEADING, HISTORY, LIST, MAX_LINE, SHELL, front_matter

MAX_FINDINGS = 200
MAX_TARGETS = 4_096
GROUP = 4
Listing = namedtuple("Listing", "files folders ignored prefix")
Listing.__doc__ = "Paths from the top of the project, a test for ignored paths, and the scanned folder's own place."

_GENERATED = _IGNORE | {".next", ".nuxt", ".output", ".turbo", ".cache", ".venv", ".tox", "tmp", "temp", "logs", "log",
                        "output", "outputs", "artifacts", "generated", "__generated__", "gen", "storybook-static", "results",
                        ".changeset", ".changes", "changelog.d"}
_PATH = re.compile(r"(?:\.{1,2}/|/)?(?:[\w.+@()\[\]-]+/)*[\w.+@()\[\]-]*\.[A-Za-z][A-Za-z0-9_]{0,11}")
_WINDOWS = re.compile(r"(?:\.\\)?[\w.-]+(?:\\[\w.-]+)+")
_CODE = re.compile(r"(`+)(.+?)\1")
_LINK = re.compile(r"\[[^\]]{0,300}\]\(\s{0,9}<?([^)\s>]{1,300})>?(?:\s{1,9}[\"'][^)]{0,300})?\)")
_URL = re.compile(r"\b[a-z][a-z0-9+.-]{0,20}://\S+|\bwww\.\S+", re.IGNORECASE)
_LINE_SUFFIX = re.compile(r"(?:[#?].*|:\d+(?:[-:]\d+)*)$")
_HOLDER = re.compile(
    r"(?i)(?:^|[/_.-])(?:foo|bar|baz|qux|foobar|x{2,}|y{3}|n{3,}|name|path|file|filename|folder|dir|your|some|any|"
    r"sample|dummy|placeholder|todo|yyyy)(?=$|[/_.-])|(?:^|/)(?:my|your|new|some|example)[-_A-Z]|"
    r"path/to|\.\.\.|example|yyyy|mm[_-]dd|(?:Foo|Bar|Baz)(?=[A-Z.]|$)")
# Words that say the file is made later, lives elsewhere, may be absent or is history.
_SKIP = re.compile(
    r"(?i)\b(?:creat(?:e[sd]?|ing|ion)|new files?|generat\w+|produc(?:e[sd]?|ing)|outputs?|writes?|writing|written|"
    r"saved?|saves|saving|persist\w*|stor(?:e[sd]?|ing)|dump(?:s|ed)?|emits?|emitted|scaffold\w*|copy|copies|copied|cp|mv|touch|mkdir|will be|would be|exists?|"
    r"if (?:present|available|needed|any)|when present|optional(?:ly)?|remov(?:e[sd]?|ing|al)|delet(?:e[sd]?|ing|ion)|"
    r"no longer|deprecated|legacy|obsolete|renam(?:e[sd]?|ing)|moved?|formerly|previously|used to|replaced|"
    r"missing|absent|git-?ignored?|ignored?|untracked|uncommitted|"
    r"not (?:available|committed|tracked|checked in|included|present|part of|in this)|"
    r"(?:other|another|separate|different|sibling|upstream|external|private) (?:repo(?:sitory)?|project|package)|"
    r"upstream|clon(?:e[sd]?|ing)|install(?:s|ed|ing)?|download\w*|unpack\w*|untar|Set-Content|Out-File|tee)\b"
    r"|(?:^|\s)\d?>{1,2}(?:\s|$)|\s(?:-o|--out(?:put|file|-file|-dir)?)\b")
_EXAMPLE = re.compile(
    r"(?i)\b(?:examples?|e\.?g|for instance|such as|like|say|sample|hypothetical|imagine|suppose|placeholders?|"
    r"templates?|patterns?|formats?|naming|convention|instead of|rather than|good|bad|wrong|incorrect|"
    r"typically|usually|normally|may (?:need|justify|want)|might|could|etc|your (?:apps?|projects?|repo\w*|code\w*|own|site)|"
    r"adds?|adding|define|defining|implement(?:s|ing)?|introduc(?:e|ing)|becomes?|maps? to|results? in|"
    r"for (?:each|every)|per[- ])\b|(?:→|->|=>)")
# Only a likely replacement counts in a line that forbids something or says where new files go.
_RULES = re.compile(
    r"(?i)\b(?:never|do(?:es)?n['’]t|do(?:es)? not|must not|should not|cannot|can['’]t|avoid|banned|forbidden|"
    r"there (?:is|are|was|were) no|not in git|put|place|keeps?|record|track|belongs?|goes in|go in|lives? next to|"
    r"next to|new (?!lines?\b)\w+|is gone|dropped|merged into|bundles?|bundled|compile[sd]?|single|one test|"
    r"docker|container|mounted|image has|routes?|endpoint|serve[sd]?|prefer(?:red|s)?|split|log your|goe?s? to|"
    r"pairs with|tested by|run `?(?:make|yarn|npm|pnpm|bun|just|cargo) \S+`?,? (?:and|then))\b|"
    # "Use a.ts, not b.ts" names a file that must not be there. "The name of the feature, not the variant" says nothing about files.
    r", not\b(?! (?:the|an?|its|their|your|only|just|every|each|all)\b)")
_RUNNER = re.compile(r"(?i)^\s*(?:\$ )?(?:[A-Z_]+=\S+ )*(?:(?:npx|bunx|pnpm|yarn|npm|bun|uv run|poetry run|bundle exec|python3? -m|"
                     r"deno|cargo|\./)\s*(?:run |exec |--\S+ )*)?"
                     r"(?:pytest|vitest|jest|rspec|mocha|test\S*|playwright|cypress|go test|phpunit|ctest|bats)\b")
_ELSEWHERE = re.compile(
    r"(?i)not (?:available|stored|included|present|checked in|part of|in this)|"
    r"(?:other|another|separate|sibling|upstream|external|private) (?:repo|project)|\bload (?:these|them) files? from\b|"
    r"\brelative to\b|\bskill['’]s\b")
# A guide that says this names files of another place. Only a likely replacement in this project counts then.
_AWAY = re.compile(r"(?i)not (?:available|stored|included|checked in) (?:locally|here|in this)|"
                   r"\bload (?:these |them |the )?(?:files? )?from `[\w.-]+/[\w.-]+`")
_SAMPLES = re.compile(r"(?i)\b(?:examples?|samples?|templates?|naming|sketch|walkthrough)\b")
# Skills, agents and commands of the project itself, and skills that it may ship to other people.
_MORE = re.compile(r"(?i)(?:^|/)\.(?:github|claude|agents|agent|cursor|codex|gemini|opencode)/"
                   r"(?:skills|agents|commands|prompts)/(?:[^/]+/)*[^/]+\.md$")
_SHIPPED = re.compile(r"(?i)(?:^|/)skills/(?:[^/]+/)+(?:SKILL|AGENTS|CLAUDE)\.md$")
# A guide about adding something names the new files as if they were there.
_ADDS = re.compile(r"(?i)(?:^|[/_-])(?:add|adding|create|creating|new|write|writing|scaffold|make|port|convert)[_-]|"
                   r"[_-](?:writer|creator|author|generator|builder)(?=/)")
_TEST = re.compile(r"(?i)(?:^|/)(?:tests?|specs?|__tests__|e2e)/|(?:^|[/_.-])(?:tests?|spec)(?=[_.-]|$)|Tests?\.\w+$")
_COMMENT = re.compile(r"^\s*(?://|#|--|;|/\*|<!--)\s*(?:file(?:name)?:\s*)?(\S+)\s*(?:\*/|-->)?\s*$", re.IGNORECASE)
_RUN = re.compile(r"^(?:sudo\s+)?(?:(?:bash|sh|zsh|source|\.|python3?|node|deno run|bun(?: run)?|tsx|npx tsx|ruby|perl|php|"
                  r"pwsh|powershell|uv run|poetry run|uv run python)(?:\s+-{1,2}[\w-]+)*\s+)?(\S+)")
# An ending that no project file has must be a known one. Otherwise pkg/config.Settings is a name in the code.
_ENDINGS = set(
    "adoc bash bat bazel bzl c cc cfg cjs clj conf cpp cs css csv cts cue dart dockerfile env erl ex exs fish go gradle "
    "graphql h hcl hpp hs htm html ini ipynb java jinja jl js json json5 jsonc jsonl jsx kt kts less lock lua m make md "
    "mdc mdx mjs mk ml mm mts nix patch php pl plist png properties proto ps1 psm1 py pyi pyx r rb rst rs sass scala scss "
    "sh sln slnx sql svelte svg swift tcl template tex tf tfvars tmpl toml ts tsv tsx txt vue xml yaml yml zig zsh".split())
_COMMON = {"readme.md", "index.md", "index.ts", "index.tsx", "index.js", "package.json", "main.py", "main.go", "main.ts",
           "mod.rs", "lib.rs", "__init__.py", "config.json", "config.yaml", "config.yml", "config.ts", "types.ts",
           "utils.ts", "utils.py", "skill.md", "agents.md", "claude.md", "tsconfig.json", "makefile", "page.tsx",
           "route.ts", "setup.py", "settings.json", "app.tsx", "app.ts", "app.py", "schema.sql", "conftest.py"}
_USUAL = {"src", "app", "apps", "lib", "docs", "doc", "scripts", "test", "tests", "config", "public", "packages",
          "assets", "references", "server", "client", "components", "styles", "data", "examples"}
_HOMES = {".github", ".claude", ".cursor", ".gemini", ".agents", ".agent", "skills", "rules", "agents", "instructions"}
_SAME_SOURCE = {".js": (".ts", ".tsx", ".jsx", ".mts"), ".jsx": (".tsx",), ".mjs": (".mts", ".ts"), ".cjs": (".cts", ".ts")}


def _git_top(root):
    """Return the top of the checkout around root, or None outside Git."""
    top = place = Path(os.path.realpath(str(root)))
    while not os.path.lexists(str(place / ".git")):
        if place.parent == place:
            return None, ""
        place = place.parent
    return place, "" if place == top else top.relative_to(place).as_posix()


def _ignored(top, targets):
    """Ask Git which paths its ignore rules cover. Those files are made on each machine."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0")
    try:
        done = subprocess.run(
            ["git", "-c", "core.fsmonitor=false", "check-ignore", "--no-index", "-z", "--stdin"], cwd=str(top), env=env,
            input=b"\0".join(os.fsencode(t) for t in targets), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return set()
    return {os.fsdecode(p) for p in done.stdout.split(b"\0") if p}


def _walk(root):
    files, count = set(), 0
    for folder, names, found in os.walk(str(root)):
        names[:] = [n for n in names if n not in {".git", "node_modules"}]
        count += len(names) + len(found)
        if count > MAX_ENTRIES:
            raise ValueError(f"scan exceeds {MAX_ENTRIES} entries, choose a smaller directory")
        base = Path(folder).relative_to(root)
        files.update((base / n).as_posix() for n in found)
        # A linked folder can hold anything. It is listed like a file, so nothing below it is judged.
        files.update((base / n).as_posix() for n in names if os.path.islink(os.path.join(folder, n)))
    return files


def with_folders(files):
    folders = set()
    for path in files:
        parent = posixpath.dirname(path)
        while parent and parent not in folders:
            folders.add(parent)
            parent = posixpath.dirname(parent)
    return folders


def project_listing(root):
    """List the project. In a Git checkout this starts at its top, also when a subfolder is scanned."""
    root = _project_root(root)
    top, prefix = _git_top(root)
    if top is not None:
        try:
            output = _git_reader(top)("ls-files", "--cached", "--others", "--exclude-standard", "-z", "--", ".",
                                      limit=MAX_GIT_PATH_BYTES)
            files = {os.fsdecode(p) for p in output.split(b"\0") if p}
            if files:
                return Listing(files, with_folders(files), lambda targets: _ignored(top, targets), prefix)
        except ValueError:
            pass
    files = _walk(root)
    return Listing(files, with_folders(files), lambda targets: set(), "")


def _clean(token):
    """Return a path in POSIX form, or None if the text is no plain path to one file."""
    token = re.sub(r"^\*\*|\*\*$", "", token.strip()).strip("`'\"“”‘’,;!").rstrip(".:")
    if token.startswith("(") and token.endswith(")"):
        token = token[1:-1]
    if token.startswith("@") and token.casefold().endswith((".md", ".mdc", ".txt")):
        token = token[1:]
    token = _LINE_SUFFIX.sub("", token)
    if _WINDOWS.fullmatch(token):
        token = token.replace("\\", "/")
    if len(token) > 300 or not _PATH.fullmatch(token) or token.startswith(("//", "@")):
        return None
    name = posixpath.basename(token)
    if name.startswith(".") and name.count(".") == 1 and "/" in token and not name.startswith((".git", ".env")):
        return None  # A hidden folder, such as skills/.experimental.
    if token.count("(") != token.count(")") or token.count("[") != token.count("]") or "()" in token:
        return None
    return token


def _mentions(text):
    """Yield line, path, how it is written, and the words around it that decide if it counts."""
    lines = text.splitlines()
    start, _ = front_matter(lines)
    fence = language = None
    section, lead = [], ""
    quiet = False
    first = False
    for number, raw in enumerate(lines[start:], start + 1):
        if len(raw) > MAX_LINE:
            continue
        if fence:
            stripped = raw.strip()
            if len(stripped) >= len(fence) and not stripped.strip(fence[0]):
                fence = None
                continue
            if quiet:
                continue
            if language in SHELL:
                if re.search(r"[├└│]", raw):
                    quiet = True  # A drawing of folders. Its names are relative to the lines above.
                    continue
                body = re.split(r"\s+#", raw, maxsplit=1)[0].strip()
                body = re.sub(r"^(?:\$|>|PS>)\s+", "", body)
                if body and not body.startswith("#"):
                    yield number, raw, body, "shell", lead
            elif first and raw.strip():
                header = _COMMENT.match(raw)
                if header:
                    yield number, raw, header[1], "header", lead
            first = first and not raw.strip()
            continue
        marker = FENCE.match(raw) or FENCE.match(raw.lstrip())
        if marker and not (marker[1][0] == "`" and "`" in marker[2]):
            fence, first = marker[1], True
            language = (marker[2].split() or [""])[0].strip("{}.").lower()
            quiet = any(HISTORY.search(name) or _SAMPLES.search(name) for _, name in section) or bool(
                _ELSEWHERE.search(lead))
            continue
        heading = HEADING.match(raw)
        if heading:
            depth = len(heading[1])
            section = [(d, name) for d, name in section if d < depth] + [(depth, heading[2])]
            lead = ""
        elif raw.strip() and not LIST.match(raw) and not raw.startswith((" ", "\t", "|")):
            lead = raw
        if raw.lstrip().startswith(">") or not raw.strip():
            continue
        if any(HISTORY.search(name) or _SAMPLES.search(name) for _, name in section):
            continue
        yield number, raw, raw, "prose", "" if lead is raw else lead


def _tokens(body, kind):
    """Yield each path in a line with True for a Markdown link, which always means a real file."""
    if kind == "header":
        yield body, False
        return
    if kind == "shell":
        run = _RUN.match(body)
        script = run[1] if run else ""
        for token in _URL.sub(" ", body).split():
            if not token.startswith("-") and "=" not in token:
                yield token, False
            if token == script:
                script = ""
        return
    # A link inside a code span shows how to write one.
    body = _CODE.sub(lambda m: " " if "](" in m[2] else m[0], body)
    if body.count("[") > 200:
        return  # No sentence. Looking for links here takes long.
    text = _URL.sub(" ", body)
    for match in _LINK.finditer(body):
        target = match[1]
        if not re.match(r"[a-z][a-z0-9+.-]*:|#|//", target, re.IGNORECASE):
            yield target, True
    text = _LINK.sub(" ", text)
    for match in _CODE.finditer(text):
        for token in match[2].split():
            yield token, False
    for token in re.split(r"[\s,;|()]+", _CODE.sub(" ", text)):
        if "/" in token:
            yield token, False


def _fold(path):
    """A Mac can keep an accented letter as two characters, and a guide as one."""
    return unicodedata.normalize("NFC", path).casefold() if not path.isascii() else path.casefold()


class _Project:
    def __init__(self, listing):
        self.files, self.folders = listing.files, listing.folders
        self.names, self.tails = {}, {}
        self.lower = {_fold(p) for p in listing.files} | {_fold(p) for p in listing.folders}
        self.endings = {posixpath.splitext(p)[1] for p in listing.files}
        for path in listing.files:
            self.names.setdefault(_fold(posixpath.basename(path)), []).append(path)
        for path in listing.folders:
            self.tails.setdefault(posixpath.basename(path), []).append(path)

    def bases(self, guide):
        """Folders a path can start from: the top, the guide's own folder and those between them."""
        result, current = [""], posixpath.dirname(guide)
        while current:
            result.append(current)
            current = posixpath.dirname(current)
        return result

    def has(self, target, bases):
        plain = target.lstrip("/")
        for base in bases:
            path = posixpath.normpath(posixpath.join(base, plain))
            if path.startswith("../") or _fold(path) in self.lower:
                return True
            stem, suffix = posixpath.splitext(path)
            if any(_fold(stem + other) in self.lower for other in _SAME_SOURCE.get(suffix, ())):
                return True
            # Below a submodule or a linked folder nothing can be said.
            above = posixpath.dirname(path)
            while above:
                if above in self.files:
                    return True
                above = posixpath.dirname(above)
        # The last form finds "my docs/setup.md", because a path in a sentence ends at a space.
        tail = _fold(re.sub(r"^(?:\.{1,2}/)+", "", plain))
        return any(("/" + _fold(path)).endswith(("/" + tail, " " + tail)) for path in
                   self.names.get(_fold(posixpath.basename(plain)), ()))

    def anchor(self, target, bases, shipped=False):
        """The project folder that a path points into. Without one the path may be about another project.

        A skill made for other people often names files of their projects. Only paths from the top count there.
        """
        plain = re.sub(r"^(?:\.{1,2}/)+", "", target.lstrip("/"))
        parent = posixpath.dirname(plain)
        if not parent:
            return None
        if target.startswith("/"):
            return parent if parent in self.folders else None  # Often a route or a path on a machine.
        top = parent.split("/")[0]
        if shipped and top.casefold() in _USUAL:
            return None
        for base in bases[:1] if shipped else bases:
            if posixpath.join(base, top) in self.folders:
                return posixpath.join(base, parent)
        if "/" in parent:
            near = tuple(base + "/" for base in bases if base and base.split("/")[-1] not in _HOMES)
            found = [] if shipped else [p for p in self.tails.get(posixpath.basename(parent), ()) if p.endswith("/" + parent)
                     and (not near or p.startswith(near))]
            if found:
                return min(found, key=lambda p: (len(p), p))
        return None

    def nearest(self, target, folder):
        """Suggest the file that was probably meant: the same name elsewhere, or a similar name in the folder."""
        name = posixpath.basename(target)
        same = self.names.get(_fold(name), ())
        if len(same) == 1 and name.casefold() not in _COMMON:
            shared = set(posixpath.dirname(target).casefold().split("/")) & set(
                posixpath.dirname(same[0]).casefold().split("/"))
            if shared.difference({"", ".", "..", "src", "lib", "docs"}) or len(name) >= 16:
                return same[0]
        parent = posixpath.dirname(re.sub(r"^(?:\.{0,2}/)+", "", target)).casefold()
        if parent and name.casefold() not in _COMMON and len(same) <= 50:
            close = [p for p in same if difflib.SequenceMatcher(
                None, parent, posixpath.dirname(p).casefold(), False).ratio() >= 0.9]
            if len(close) == 1:
                return close[0]
        if folder in self.folders:
            stem, suffix = posixpath.splitext(name)
            near = {posixpath.splitext(posixpath.basename(p))[0]: p for p in self.files
                    if posixpath.dirname(p) == folder and posixpath.splitext(p)[1].casefold() == suffix.casefold()}
            match = difflib.get_close_matches(stem, sorted(near), n=1, cutoff=0.9)
            if match and len(stem) >= 6 and re.sub(r"\D", "", match[0]) == re.sub(r"\D", "", stem):
                return near[match[0]]
        return None


def _generated(target):
    parts = [p.casefold() for p in target.split("/")]
    return bool(_GENERATED.intersection(parts[:-1])) or parts[-1].startswith(".env") or ".local." in parts[-1] \
        or re.search(r"[._](?:generated|gen|pb|g|min|designer)\.|_pb2(?:_grpc)?\.pyi?$|\.(?:log|lock|tsbuildinfo)$", parts[-1])


def missing_files(documents, listing, *, only=None):
    """Return one finding for each guide and path, with every line that names it."""
    project = _Project(listing)
    found, order, places = {}, [], {}
    checked = 0
    for guide, text in documents.items():
        if only is not None and guide not in only:
            continue
        place = posixpath.join(listing.prefix, guide) if listing.prefix else guide
        bases, shipped = project.bases(place), bool(_SHIPPED.search(place)) and not _MORE.search(place)
        away, adds = bool(_AWAY.search(text)), bool(_ADDS.search(place))
        for number, raw, body, kind, lead in _mentions(text):
            seen = set()
            for token, link in _tokens(body, kind):
                target = _clean(token)
                if target is None or target in seen or (("/" not in target) and not link):
                    continue
                seen.add(target)
                checked += 1
                if checked > MAX_TARGETS:
                    break
                if _HOLDER.search(target) or _generated(target) or project.has(target, bases):
                    continue
                folder = project.anchor(target, bases, shipped)
                if folder is None and (not link or target.startswith("/")):
                    continue
                words = " ".join(w for w in re.split(r"\s+", re.sub(r"^git add\b", "", body))
                                 if target not in w.replace("\\", "/"))
                if _SKIP.search(words) or _ELSEWHERE.search(lead) or _ELSEWHERE.search(words):
                    continue
                likely = project.nearest(target, folder)
                if likely is None:
                    if adds and (folder is None or folder in project.folders) or re.search(r"\d\.\d", posixpath.basename(target)):
                        continue
                    if re.search(r"\bNEW\b", raw) or _is_repository(target, text):
                        continue
                    if away or kind == "header" or (kind == "shell" and _TEST.search(target)):
                        continue
                    if not link and (_EXAMPLE.search(words) or _EXAMPLE.search(lead) or _RULES.search(words)):
                        continue
                    if _TEST.search(target) and any(target in span[2] and _RUNNER.search(span[2]) for span in _CODE.finditer(body)):
                        continue
                    ending = posixpath.splitext(target)[1]
                    if not link and ending not in project.endings and ending[1:].casefold() not in _ENDINGS:
                        continue
                key = (guide, target)
                if key not in found:
                    order.append(key)
                    path = posixpath.normpath(posixpath.join(folder, posixpath.basename(target))) if folder is not None \
                        else posixpath.normpath(posixpath.join(posixpath.dirname(place), target.lstrip("/")))
                    found[key] = {"path": guide, "line": number, "lines": [], "text": raw, "target": target,
                                  "looked_for": path, "likely": likely}
                    places[key] = {path} | {posixpath.normpath(posixpath.join(base, target.lstrip("/"))) for base in bases}
                if number not in found[key]["lines"]:
                    found[key]["lines"].append(number)
    # Each folder of a project can have ignore rules of its own.
    ignored = listing.ignored(sorted({p for some in places.values() for p in some if not p.startswith("../")})) if found else ()
    result = [found[key] for key in order if not places[key].intersection(ignored)]
    return _grouped(result, project)[:MAX_FINDINGS]


def _is_repository(target, text):
    """Notice a path into another repository, when the guide also names owner/repo alone."""
    parts = target.split("/")
    return len(parts) > 2 and bool(re.search(
        r"(?<![\w/.-])" + re.escape("/".join(parts[:2])) + r"(?![\w/-]|\.\w)", text))


def _grouped(findings, project):
    """Show one entry when a guide names many files of one folder that is gone."""
    groups = {}
    for item in findings:
        folder = posixpath.dirname(item["looked_for"])
        if not item["likely"] and folder and folder not in project.folders:
            groups.setdefault((item["path"], folder), []).append(item)
    result, done = [], set()
    for item in findings:
        key = (item["path"], posixpath.dirname(item["looked_for"]))
        members = groups.get(key, ())
        if len(members) < GROUP or item not in members:
            result.append(item)
        elif key not in done:
            done.add(key)
            lines = sorted({n for m in members for n in m["lines"]})
            result.append(dict(members[0], target=posixpath.dirname(item["target"]) + "/", looked_for=key[1] + "/",
                               lines=lines, line=lines[0], count=len(members)))
    return result


def more_guides(root, listing, documents):
    """Read the skills, agents and commands of a project. They hold paths too, but no pair is compared."""
    root, found, skipped = _project_root(root), {}, []
    start = listing.prefix + "/" if listing.prefix else ""
    names = sorted(path[len(start):] for path in listing.files if path.startswith(start) and path.isprintable()
                   and (_MORE.search(path) or _SHIPPED.search(path))
                   and not _IGNORE.intersection(path.casefold().split("/")[:-1]))
    total = 0
    for name in names:
        if name in documents:
            continue
        if len(found) >= 4 * MAX_FILES or total > MAX_TOTAL_BYTES:
            skipped.append({"path": ".", "reason": "too many skills and agents, choose a smaller directory"})
            break
        try:
            found[name], size = _read(root / name)
            total += size
        except FileNotFoundError:
            continue
        except (OSError, ValueError) as error:
            skipped.append({"path": name, "reason": _reason(error)})
    return found, skipped


def describe(item):
    """Return the two lines of text for one finding."""
    others = [str(n) for n in item["lines"][1:]]
    where = f"{item['path']}:{item['line']}  {item['target']}"
    if item.get("count"):
        return where, f"{item['count']} files of this folder are named here. The project has no such folder."
    if others:
        where += f"  (also line{'s' if len(others) > 1 else ''} {', '.join(others[:8])}{' and more' if len(others) > 8 else ''})"
    return where, f"Did you mean {item['likely']}?" if item["likely"] else "The project has no such file."


def look_up(root, documents, only=None):
    """Check the guides of a normal scan. A problem here never stops the comparison of the guides."""
    try:
        return missing_files(documents, project_listing(root), only=only)
    except (ValueError, OSError):
        return []


def print_section(findings, printable):
    if not findings:
        return
    print(f"\nFiles that a guide names but the project does not have: {len(findings)}.")
    for item in findings:
        where, hint = describe(item)
        print(f"  {printable(where)}\n    {printable(hint)}")
