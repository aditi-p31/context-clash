"""Conservative Markdown passage extraction. No includes, shell, YAML or template execution."""

import re
from dataclasses import dataclass
from pathlib import PurePosixPath


@dataclass(frozen=True)
class Passage:
    number: int
    original: str
    section: str
    body: str
    shell: bool = False
    caption: str = ""
    directory: str = ""
    table: tuple = ()
    fence_caption: str = ""
    introduction: str = ""

    def evidence(self, path):
        return {"path": path, "line": self.number, "text": self.original, "section": self.section}


FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
HEADING = re.compile(r"^ {0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
LIST = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?")
NEG_HEADING = re.compile(r"(?i)^(?:do not|don['’]ts?|never|forbidden(?: actions)?|prohibited(?: actions)?|things to avoid)\s*:?$")
HISTORY = re.compile(r"\b(?:history|historical|legacy examples?|deprecated|obsolete|"
                     r"previously|old commands?|old instructions?|anti[- ]patterns?|"
                     r"bad examples?|changelog|before migration|what not to do)\b", re.IGNORECASE)
MAX_LINE = 4096
MAX_PARAGRAPH = 16_384
CAUTION = re.compile(r"\b(?:don['’]t|do not|never|avoid|forbidden|wrong|obsolete|optional|"
                     r"examples? only|not recommended|incorrect|only if|unless)\b", re.IGNORECASE)
SHELL = {"", "shell", "sh", "bash", "zsh", "console", "shellsession", "terminal", "powershell", "pwsh"}
POLICY_DIRS = {".github", ".cursor", ".claude", ".gemini"}
UNKNOWN_DIRECTORY = "?"


def shell_line(text):
    """Remove a console prompt and trailing shell comment without running anything."""
    line = re.split(r"\s+#", text, maxsplit=1)[0].strip()
    return re.sub(r"^\$\s+", "", line)


def _change_directory(current, command):
    # Only literal relative paths. Once a location is unknown, even another
    # relative cd cannot recover it. Bound work across long runs of cd lines.
    match = re.fullmatch(r"""cd\s+(?P<quote>["']?)(?P<path>[\w./-]+)(?P=quote)""", command)
    if not match or current == UNKNOWN_DIRECTORY or match["path"].startswith(("/", "-")):
        return UNKNOWN_DIRECTORY
    folder = PurePosixPath(current, match["path"])
    if ".." in folder.parts or len(folder.parts) > 32 or len(str(folder)) > 1024:
        return UNKNOWN_DIRECTORY
    return str(folder)


def command_steps(line, directory):
    """Track the working directory of each step in a simple && chain."""
    for step in line.split("&&"):
        command = step.strip()
        if re.match(r"^cd(?:\s|$)", command):
            directory = _change_directory(directory, command)
            command = ""
        yield command, directory


def file_root(path):
    parts = PurePosixPath(path).parts[:-1]
    for i, part in enumerate(parts):
        if part.lower() in POLICY_DIRS:
            return parts[:i]
    return parts


def related_directories(left, right):
    """Ancestor and descendant guidelines might both apply. Sibling trees are separate."""
    a, b = file_root(left), file_root(right)
    n = min(len(a), len(b))
    return a[:n] == b[:n]


def _simple_globs(lines):
    # Only positive, simple scalar, comma-separated or list forms. Unknown means
    # keep the pair for review, never discard it on the strength of a partial parse.
    values = []
    active = False
    for line in lines:
        field = re.match(r"^(applyTo|paths|globs)\s*:\s*(.*)", line, re.IGNORECASE)
        if field:
            active = True
            value = field[2]
        elif active and re.match(r"^\s*-\s+", line):
            value = line.strip()[1:]
        else:
            if active and line.startswith(" ") and line.strip():
                return ()
            active = False
            continue
        if not value.strip():
            continue
        for item in value.strip().strip("[]").split(","):
            pattern = item.strip().strip("'\"").strip().lstrip("/")
            if pattern.startswith("./"):
                pattern = pattern[2:]
            if not re.fullmatch(r"[a-zA-Z0-9_.*/-]+", pattern) or ".." in pattern.split("/"):
                return ()
            values.append(pattern)
    return tuple(values) if len(values) <= 40 else ()


def front_matter(lines):
    if lines and lines[0].strip() == "---":
        for i, text in enumerate(lines[1:101], 1):
            if text.strip() == "---":
                return i + 1, _simple_globs(lines[1:i])
    return 0, ()


def _could_intersect(a, b):
    for x, y in zip(a.split("/"), b.split("/")):
        if "*" in x or "*" in y:
            break
        if x.casefold() != y.casefold():
            return False
    # Only use a suffix when it is explicit on both sides.
    suffix_a, suffix_b = PurePosixPath(a).suffix, PurePosixPath(b).suffix
    return not (suffix_a and suffix_b and "*" not in suffix_a + suffix_b and
                suffix_a.casefold() != suffix_b.casefold())


def scopes_overlap(first, second, first_path, second_path):
    """A conservative filter, not a simulation of any client's loading semantics."""
    def choices(globs, path):
        root = "/".join(file_root(path))
        if not root:
            return globs
        return tuple(root + "/" + item for item in (globs or ("**",)))
    a, b = choices(first, first_path), choices(second, second_path)
    return not a or not b or any(_could_intersect(x, y) for x in a for y in b)


def _visible(original, inside):
    result, start = [], 0
    while True:
        if inside:
            end = original.find("-->", start)
            if end == -1:
                return "".join(result), True
            start = end + 3
            inside = False
        mark = original.find("<!--", start)
        if mark < 0:
            return "".join(result) + original[start:], False
        result.append(original[start:mark])
        inside, start = True, mark + 4


def _cells(line):
    return tuple(cell.strip().strip("`*").casefold() for cell in line.strip("|").split("|"))


def _plain_paragraph(line):
    # Neither a heading, a table nor an opaque token is a paragraph. Never
    # break one up to make it look like prose.
    return (line.count("|") < 2 and not re.match(r"^ {0,3}#{1,6}\s", line)
            and all(len(word) <= MAX_LINE for word in line.split()))


_EXAMPLE = re.compile(r"\b(?:examples?|samples?|formerly|used to)\b|\be\.g\.", re.IGNORECASE)
_CONDITION = re.compile(
    r"\b(?:(?:only )?(?:if|when(?:ever)?)|unless|except|provided that|with approval|only after|"
    r"otherwise|instead|optional(?:ly)?)\b", re.IGNORECASE)
_NEGATIVE = re.compile(r"\b(?:never|do not|don['’]t|must not|should not|avoid|not|cannot)\b", re.IGNORECASE)


def _sentences(body):
    # Never bisect a sentence, command, or quoted example at a character
    # count. A qualifying introduction can govern the rest of the paragraph.
    for sentence in re.split(r"(?<=[.?!])\s+(?=[A-Z])", body):
        plain = re.sub(r"`[^`]*`", "code", sentence).strip("*_ ")
        if "`" in plain or HISTORY.search(plain) or _EXAMPLE.search(plain):
            return
        if _CONDITION.match(plain) or re.search(r"""[“‘]|(?<!\w)'""", plain) or plain.count('"') % 2:
            return
        # A balanced quote or embedded condition excludes this sentence.
        # A new sentence can still contribute its own independent directive.
        if '"' in plain or _CONDITION.search(plain):
            continue
        negative = _NEGATIVE.search(plain)
        if negative:
            if negative.start() == 0 and not re.search(r"[:;]", plain):
                yield sentence
            return
        yield sentence


def passages(lines, start=0, *, line_limit=None):
    # Line lookup supplies a separate limit and handles its own windows.
    automatic = line_limit is None
    if automatic:
        line_limit = MAX_LINE
    fence = None
    language = ""
    headings = []
    section = caption = fence_caption = directory = ""
    inside = False
    historical = False
    table = ()
    previous = ""
    ban_list = ""
    list_intro = None
    for index in range(start, len(lines)):
        original = lines[index]
        line, inside = _visible(original, inside)
        marker = FENCE.match(line)
        if fence:
            stripped = line.strip()
            if marker and len(marker[1]) >= len(fence) and not stripped.strip(fence[0]):
                fence = None
                directory = caption = fence_caption = ""
            elif (not historical and language in SHELL and stripped and len(line) <= line_limit
                  and (not automatic or len(original) <= MAX_LINE)):
                if stripped.startswith("#"):
                    caption = stripped.lstrip("# ")[:140]
                    continue
                note = re.split(r"\s+#", stripped, maxsplit=1)
                # A filtered command may still change the directory of later
                # commands. Never certify them using the old manifest.
                before = directory
                has_command = False
                for command, directory in command_steps(shell_line(stripped), directory):
                    has_command = has_command or bool(command)
                if any(HISTORY.search(s) or CAUTION.search(s) for s in (caption, *note[1:])):
                    if before != directory:
                        directory = UNKNOWN_DIRECTORY
                    continue
                if has_command:
                    yield Passage(index + 1, original, section, stripped, True, caption, before,
                                  fence_caption=fence_caption)
            continue
        if marker:
            ban_list = ""
            list_intro = None
            fence = marker[1]
            language = (marker[2].strip().lower().split() or [""])[0]
            if HISTORY.search(previous) or CAUTION.search(previous) or CAUTION.search(section):
                language = "ignored"
            caption = fence_caption = previous[:140]
            previous = ""
            table = ()
            continue
        paragraph = automatic and len(original) > MAX_LINE
        if paragraph:
            if len(original) > MAX_PARAGRAPH or not _plain_paragraph(line):
                continue
        elif len(line) > line_limit:
            continue
        heading = HEADING.match(line)
        if heading:
            ban_list = ""
            list_intro = None
            level, title = len(heading[1]), heading[2].strip("*")
            headings = [(n, t) for n, t in headings if n < level] + [(level, title[:180])]
            section = " / ".join(t for _, t in headings)
            historical = bool(HISTORY.search(section))
            previous = ""
            table = ()
            continue
        if historical or not line.strip() or line.lstrip().startswith(">"):
            table = ()
            continue
        if line.startswith(("    ", "\t")) and not LIST.match(line):
            continue
        body = LIST.sub("", line).strip()
        context = section
        lead_in = previous if previous.rstrip("* ").endswith(":") else ""
        introduction = lead_in
        if LIST.match(line):
            # Keep a list's lead-in separate from its heading so other rules
            # retain their original scope and evidence.
            if list_intro is None or lead_in:
                list_intro = previous
            introduction = list_intro
            if NEG_HEADING.fullmatch(previous.strip("* ")):
                ban_list = previous.strip("* ")
            if ban_list:
                context = (section + " / " + ban_list).strip(" /")
            if (ban_list or any(NEG_HEADING.fullmatch(t) for _, t in headings)) and not CAUTION.search(body):
                body = "Do not " + body
        else:
            ban_list = ""
            list_intro = None
        previous = body
        if body.count("|") >= 2:
            if index + 1 < len(lines) and re.fullmatch(r"[\s|:-]+", lines[index+1]) and "|" in lines[index+1]:
                table = _cells(body)
                continue
            if re.fullmatch(r"[\s|:-]+", body):
                continue
        else:
            table = ()
        if re.match(r"(?i)^(?:previously|formerly|example|for example|in the past|we used to|historical)\b", body):
            continue
        if paragraph:
            if any(_CONDITION.search(s) or _EXAMPLE.search(s) or _NEGATIVE.search(s)
                   for s in (context, lead_in)):
                continue
            for sentence in _sentences(body):
                yield Passage(index + 1, original, context, sentence)
            continue
        yield Passage(index + 1, original, context, body, table=table, introduction=introduction)
