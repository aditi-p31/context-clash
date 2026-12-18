"""Read local instruction files and identify files changed since a Git revision."""

import os
import re
import stat
import subprocess
import sys
from concurrent.futures import Future
from concurrent.futures import TimeoutError as FutureTimeout
from io import BytesIO
from pathlib import Path, PurePosixPath
from threading import Thread
from time import monotonic

MAX_BYTES = 1024 * 1024
MAX_TOTAL_BYTES = 8 * MAX_BYTES
MAX_FILES = 128
MAX_ENTRIES = 250_000
MAX_GIT_PATH_BYTES = 16 * MAX_BYTES
MAX_GIT_DIFF_BYTES = 16 * MAX_BYTES
MAX_CHANGED_LINES = 16_384
_GIT_TIMEOUT = 20

_IGNORE = {
    "node_modules", "bower_components", "vendor", "dist", "build", "target",
    "coverage", "__pycache__", "venv", "site-packages", "out", "obj", "bin",
}
_GUIDES = {
    "": {"agents.md", "claude.md", "gemini.md", ".cursorrules"},
    ".claude": {"claude.md"},
    ".gemini": {"gemini.md"},
    ".github": {"copilot-instructions.md"},
}
_RULES = {
    ".github/instructions": ".instructions.md",
    ".claude/rules": ".md",
    ".cursor/rules": ".mdc",
}
_CONFIG = {".claude", ".cursor", ".gemini", ".github"}


def _child(mode, name):
    """Limit traversal within hidden configuration folders to recognized rules."""
    if name in _IGNORE:
        return None
    if mode in _CONFIG:
        branch = mode + "/" + name
        return branch if branch in _RULES else None
    if name.startswith("."):
        return name if not mode and name in _CONFIG else None
    return mode


def _matches(mode, name):
    if mode in _RULES:
        return not name.startswith(".") and name.endswith(_RULES[mode])
    return name in _GUIDES.get(mode, ())


def is_policy_path(relative):
    """Recognize a repository-relative POSIX path, including a deleted file."""
    path = PurePosixPath(relative)
    if path.is_absolute() or ".." in path.parts:
        return False
    mode = ""
    for directory in path.parts[:-1]:
        mode = _child(mode, directory.lower())
        if mode is None:
            return False
    return _matches(mode, path.name.lower())


def _check_links(path):
    # macOS exposes its normal temporary directories via these system aliases.
    path = path.absolute()
    for item in (*reversed(path.parents), path):
        if sys.platform == "darwin" and str(item) in {"/var", "/tmp", "/etc"}:
            continue
        if item.is_symlink() or (hasattr(item, "is_junction") and item.is_junction()):
            raise ValueError("symbolic links are skipped")


def _read(path):
    _check_links(path)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("expected a regular file")
    if info.st_size > MAX_BYTES:
        raise ValueError("file exceeds the 1 MiB limit")

    def opener(name, flags):
        return os.open(name, flags | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))

    with open(path, "rb", opener=opener) as stream:
        current = os.fstat(stream.fileno())
        if not stat.S_ISREG(current.st_mode) or not os.path.samestat(current, info):
            raise ValueError("file changed during discovery")
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("file exceeds the 1 MiB limit")
    if b"\0" in raw:
        raise ValueError("binary data, expected UTF-8 text")
    try:
        return raw.decode("utf-8-sig"), len(raw)
    except UnicodeDecodeError:
        raise ValueError("expected UTF-8 text") from None


def _reason(error):
    # OSError.__str__ often contains an absolute filename.
    if isinstance(error, OSError):
        return error.strerror or "cannot read input"
    return str(error)


def load_pair(path_a, path_b):
    """Read two explicitly selected UTF-8 files, using only names as report labels."""
    a, b = Path(path_a), Path(path_b)
    names = [a.name, b.name]
    if a.name.lower() == b.name.lower():
        names = ["left/" + a.name, "right/" + b.name]
    documents = {}
    for side, label, path in zip(("first", "second"), names, (a, b)):
        try:
            if not label.isprintable():
                raise ValueError("unsafe input filename")
            documents[label] = _read(path)[0]
        except (OSError, ValueError) as error:
            raise ValueError(f"cannot read {side} file: " + _reason(error)) from None
    try:
        if a.samefile(b):
            raise ValueError("choose two distinct files")
    except OSError as error:
        raise ValueError("cannot compare files: " + _reason(error)) from None
    return documents


def _project_root(root):
    path = Path(root)
    try:
        _check_links(path)
        if not path.is_dir():
            raise ValueError("repository path must be a directory")
    except OSError as error:
        raise ValueError(_reason(error)) from None
    return path


def load_project(root):
    """Return an ordered map of instruction text and explicit discovery failures."""
    root = _project_root(root)
    pending = [(root, "")]
    paths, skipped, documents = [], [], {}
    entries = total = 0

    def skip(path, reason):
        name = path.relative_to(root).as_posix()
        skipped.append({"path": name if name.isprintable() else ascii(name), "reason": reason})

    while pending:
        current, mode = pending.pop()
        try:
            _check_links(current)
            with os.scandir(current) as listing:
                for entry in listing:
                    entries += 1
                    if entries > MAX_ENTRIES:
                        skip(root, f"scan exceeds {MAX_ENTRIES} entries, choose a smaller directory")
                        return {}, skipped
                    name = entry.name.lower()
                    if _matches(mode, name):
                        paths.append(Path(entry.path))
                        if len(paths) > MAX_FILES:
                            skip(root, f"more than {MAX_FILES} instruction files, choose a smaller directory")
                            return {}, skipped
                        continue
                    child = _child(mode, name)
                    if child is None:
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        pending.append((Path(entry.path), child))
                    elif entry.is_symlink() and child != mode:
                        skip(Path(entry.path), "linked configuration directory is skipped")
        except (OSError, ValueError) as error:
            skip(current, _reason(error))

    for path in sorted(paths):
        name = path.relative_to(root).as_posix()
        try:
            if not name.isprintable():
                raise ValueError("unsafe input filename")
            text, size = _read(path)
            total += size
            if total > MAX_TOTAL_BYTES:
                skip(root, "instruction files exceed 8 MiB in total, choose a smaller directory")
                return {}, skipped
            documents[name] = text
        except (OSError, ValueError) as error:
            skip(path, _reason(error))
    return documents, sorted(skipped, key=lambda entry: entry["path"])


def _git_output(root, env, args, limit):
    """Bound stdout without spooling paths to disk or blocking on a stalled Git."""
    child = subprocess.Popen(
        ["git", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=" + os.devnull,
         "--literal-pathspecs", *args],
        cwd=root, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    # A pipe read can block on either platform. The reader owns the stream
    # so even a descendant holding the pipe open cannot delay the caller.
    result = Future()

    def read():
        try:
            with child.stdout as stream:
                data = stream.read(limit + 1)
        except OSError as error:
            result.set_exception(error)
        else:
            result.set_result(data)

    try:
        deadline = monotonic() + _GIT_TIMEOUT
        Thread(target=read, daemon=True).start()
        output = result.result(timeout=_GIT_TIMEOUT)
        if len(output) > limit:
            raise ValueError("Git output exceeds the size limit, choose a smaller directory")
        if child.wait(timeout=max(0, deadline - monotonic())):
            raise subprocess.SubprocessError()
        return output
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()


def _git_reader(root):
    root = _project_root(root)

    # An inherited worktree override could silently select a different project.
    env = os.environ.copy()
    for key in ("GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
                "GIT_GLOB_PATHSPECS", "GIT_NOGLOB_PATHSPECS", "GIT_ICASE_PATHSPECS", "GIT_LITERAL_PATHSPECS",
                "GIT_DIFF_OPTS", "GIT_EXTERNAL_DIFF"):
        env.pop(key, None)
    env.update(GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="", GIT_OPTIONAL_LOCKS="0")

    def git(*args, limit=128):
        try:
            return _git_output(root, env, args, limit)
        except (OSError, subprocess.SubprocessError, FutureTimeout):
            raise ValueError("cannot inspect changes, check Git, repository and base revision") from None

    return git


_DIFF = ("diff", "--relative", "--no-ext-diff", "--no-textconv", "--ignore-submodules=all", "--no-renames")


def _changed_files(git, base):
    if not base or base.startswith("-") or "\0" in base:
        raise ValueError("expected a Git commit or ref")
    commit = git("rev-parse", "--verify", "--end-of-options", base + "^{commit}").strip().decode("ascii")
    remaining = MAX_GIT_PATH_BYTES
    entries = 0

    def list_paths(*args):
        nonlocal remaining, entries
        output = git(*args, limit=remaining)
        remaining -= len(output)
        entries += output.count(b"\0")
        if entries > MAX_ENTRIES:
            raise ValueError(f"Git lists more than {MAX_ENTRIES} paths, choose a smaller directory")
        return {os.fsdecode(path) for path in output.split(b"\0") if path}

    tracked = list_paths(*_DIFF, "--name-only", "-z", commit, "--", ".")
    untracked = list_paths("ls-files", "--others", "--exclude-standard", "-z", "--", ".")
    return commit, tracked, untracked


def changed_paths(root, base, *, with_revision=False):
    """List net worktree changes, including untracked files and both sides of renames."""
    commit, tracked, untracked = _changed_files(_git_reader(root), base)
    paths = tracked | untracked
    return (commit, paths) if with_revision else paths


_HUNK = re.compile(rb"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


def _new_lines(patch, text, budget):
    """Map the new side of zero-context hunks to the supplied document snapshot."""
    lines = text.splitlines()
    if len(lines) != text.count("\n") + int(bool(text) and not text.endswith("\n")):
        raise ValueError("line separators do not match Git line numbering")
    selected = set()
    pending = 0
    for row in BytesIO(patch):
        hunk = _HUNK.match(row)
        if hunk:
            if pending:
                raise ValueError("incomplete Git hunk")
            number = int(hunk[1])
            pending = int(hunk[2] or b"1")
            if len(selected) + pending > budget:
                raise ValueError("too many changed lines, choose a smaller change")
        elif pending and row.startswith(b"+"):
            # Reject stale coordinates and transformations by local Git attributes.
            content = row[1:].rstrip(b"\r\n")
            if number == 1 and content.startswith(b"\xef\xbb\xbf"):
                content = content[3:]
            if not 1 <= number <= len(lines) or content != lines[number - 1].encode("utf-8"):
                raise ValueError("Git changes differ from the discovered text, check the file and retry")
            selected.add(number)
            number += 1
            pending -= 1
    if pending:
        raise ValueError("incomplete Git hunk")
    return selected


def changed_lines(root, base, documents, *, with_paths=False):
    """Return edited line numbers and optionally all affected guides, including deletions."""
    git = _git_reader(root)
    commit, tracked, untracked = _changed_files(git, base)
    changes = sorted(path for path in tracked | untracked if is_policy_path(path))
    selected, skipped = {}, []
    remaining, budget = MAX_GIT_DIFF_BYTES, MAX_CHANGED_LINES
    if len(changes) > MAX_FILES:
        skipped.append({"path": ".", "reason": "too many changed guides, choose a smaller directory"})
    for path in changes[:MAX_FILES]:
        if path not in documents:
            skipped.append({"path": path if path.isprintable() else ascii(path),
                            "reason": "changed guide was removed or is unavailable"})
            continue
        try:
            text = documents[path]
            if path in untracked:
                count = len(text.splitlines())
                if count > budget:
                    raise ValueError("too many changed lines, choose a smaller change")
                numbers = set(range(1, count + 1))
            else:
                allowance = min(4 * MAX_BYTES, remaining)
                if not allowance:
                    raise ValueError("Git patch size limit reached, choose a smaller change")
                remaining -= allowance
                patch = git(*_DIFF, "--no-color", "--text", "--unified=0", "--inter-hunk-context=0",
                            commit, "--", path, limit=allowance)
                remaining += allowance - len(patch)
                numbers = _new_lines(patch, text, budget)
            if numbers:
                selected[path] = numbers
                budget -= len(numbers)
        except ValueError as error:
            skipped.append({"path": path, "reason": str(error)})
    if with_paths:
        return commit, selected, skipped, set(changes[:MAX_FILES])
    return commit, selected, skipped
