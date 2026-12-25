"""Join comparable claims and retain evidence from both instructions."""

import json
import re
from pathlib import PurePosixPath

from clash_artifacts import artifact_difference
from clash_commands import MANAGERS_JS, _script, script_key
from clash_contrast import strongest_related
from clash_facts import SCOPE, package_context, scope_of
from clash_inputs import _read
from clash_markdown import UNKNOWN_DIRECTORY, file_root, scopes_overlap
from clash_paths import path_rules
from clash_policies import PLAIN_RULES, plain_difference, policy_difference, same_place


_PACKAGE_PATH = (r"(?P<quote>`?)(?:\./)?(?P<path>(?:packages|apps|services|libs)/"
                 r"[\w-]+(?:\.[\w-]+)*)/?(?P=quote)")


def _named_package(fact):
    """Return path parts, () for no package qualifier or None for unclear scope."""
    packages = fact.scope[-1]
    if len(packages) > 1:
        return None
    # Use the spelling on disk rather than the case-folded overlap key.
    source = fact.source
    text = package_context(source)
    suffix = r"(?:,\s+run)?[.!:]?$" if source.shell else r"[.!]?$"
    match = re.search(r"\b(?:in|inside|within|from)\s+" + _PACKAGE_PATH + suffix,
                      text, re.IGNORECASE)
    if not match and not SCOPE.search(text):
        for heading in reversed(source.section.split(" / ")):
            match = re.fullmatch(_PACKAGE_PATH, heading, re.IGNORECASE)
            if match:
                break
    if match and (not packages or match["path"].casefold() in packages):
        return PurePosixPath(match["path"]).parts
    return None if packages else ()


def _package_directory(root, fact):
    """Resolve a guide's literal location only when the available clues agree."""
    named = _named_package(fact)
    if named is None:
        return None
    directory = fact.directory
    if directory and directory != ".":
        if (not re.fullmatch(r"[\w./-]+", directory) or directory.startswith("/")
                or ".." in directory.split("/")):
            return None
        folder = root + PurePosixPath(directory).parts
        return folder if not named or named == folder else None
    if named and root and root != named:
        return None
    return named or root


def _unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


def _invalid_constant(_):
    raise ValueError("nonstandard JSON value")


def package_scripts(path):
    """Ambiguous or malformed package files cannot establish a script alias."""
    obj = json.loads(_read(path)[0], object_pairs_hook=_unique_object, parse_constant=_invalid_constant)
    data = obj.get("scripts", {}) if isinstance(obj, dict) else None
    if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
        raise ValueError("invalid script definitions")
    return data


class PackageEvidence:
    """Read only literal package script definitions, never the files they invoke."""

    def __init__(self, root):
        self.root = root
        self.cache = {}
        self.aliases = set()

    def scripts(self, folder):
        if folder not in self.cache:
            path = self.root.joinpath(*folder, "package.json")
            data = {}
            if len(self.cache) < 128:
                try:
                    data = package_scripts(path)
                except (ValueError, OSError, RecursionError):
                    pass
            self.cache[folder] = data
        return self.cache[folder]

    def verify(self, paths, facts, scripts):
        """Record literal script matches. Never assume package scope across two roots."""
        root = file_root(paths[0])
        if root != file_root(paths[1]):
            return "The guides may refer to different package directories."
        folder, other = (_package_directory(root, f) for f in facts)
        if folder is None or folder != other:
            return "The guides may refer to different package directories."
        data = self.scripts(folder)
        x, y = scripts
        label = "/".join((*folder, "package.json"))
        if x in data and y in data:
            if (data[x].strip() and data[x] == data[y] and "npm_lifecycle" not in data[x]
                    and not any(prefix + name in data for name in scripts for prefix in ("pre", "post"))):
                self.aliases.add(f"{label} has matching script bodies for ‘{x}’ and ‘{y}’.")
                return None
            return f"Check {label} for different definitions, lifecycle variables or hooks."
        if (x in data) != (y in data):
            present, absent = (x, y) if x in data else (y, x)
            return f"{label} lists ‘{present}’ under scripts and has no entry for ‘{absent}’."
        return f"Could not verify either script in {label}."


def _locations(topic, paths, left, right):
    """Relate a literal cd to a named package before matching alternatives."""
    if topic not in {"script", "command"}:
        return {}
    facts = left + right
    root = file_root(paths[0])
    if root != file_root(paths[1]):
        return None  # Relative locations are ambiguous across guide roots.
    if not any(f.directory for f in facts) or not any(f.scope[-1] for f in facts):
        return {}
    # Leave unspecified and ambiguous locations open for review. Resolve once
    # per fact, including commands used to suppress compatible alternatives.
    locations = {}
    for f in facts:
        if f.scope[-1] or f.directory not in ("", "."):
            folder = _package_directory(root, f)
            if folder:
                locations[f] = tuple(part.casefold() for part in folder)
    return locations


def overlap(a, b, locations):
    if locations is None or UNKNOWN_DIRECTORY in (a.directory, b.directory):
        # A partial package prefix such as apps/red in apps/red/../blue
        # cannot rule out a match. Keep the other scope axes in force.
        return all(not x or not y or not x.isdisjoint(y) for x, y in zip(a.scope[:-1], b.scope[:-1]))
    if a.directory and b.directory:
        # A package-level instruction may also apply to a nested workspace.
        first, second = a.directory.casefold() + "/", b.directory.casefold() + "/"
        if not (first.startswith(second) or second.startswith(first)):
            return False
    elif locations:
        first, second = locations.get(a), locations.get(b)
        if first and second and first != second:
            return False
    return all(not x or not y or not x.isdisjoint(y) for x, y in zip(a.scope, b.scope))


def _compatible_versions(a, b):
    x = tuple(int(v) for v in a.lstrip(">=<").split("."))
    y = tuple(int(v) for v in b.lstrip(">=<").split("."))
    def pad(version):
        return version + (0,) * (3 - len(version))
    # Pins denote prefixes. Use the first version in that prefix when
    # testing whether any patch release is below a strict upper bound.
    if a.startswith("<") or b.startswith("<"):
        if a.startswith("<") and b.startswith("<"):
            return True
        return pad(y) < pad(x) if a.startswith("<") else pad(x) < pad(y)
    if a.startswith(">=") and b.startswith(">="):
        return pad(x) == pad(y)
    if a.startswith(">="):
        return y >= x[:len(y)]
    if b.startswith(">="):
        return x >= y[:len(x)]
    return x[:min(len(x), len(y))] == y[:min(len(x), len(y))]


def _script_difference(a, b, paths, manifests):
    first, second = _script(a.value), _script(b.value)
    if script_key(first) == script_key(second):
        # npm run test and pnpm test may both dispatch the very same script.
        return
    both_js = first[0] in MANAGERS_JS and second[0] in MANAGERS_JS
    if a.subject in {"test", "lint", "build", "clean", "install", "start", "dev", "run"} and (
            (first[0] in MANAGERS_JS) != (second[0] in MANAGERS_JS)):
        # A generic root task and a language-specific test are often complementary.
        return
    note = ""
    if both_js and manifests:
        note = manifests.verify(paths, (a, b), (first[1], second[1]))
        if note is None:
            return
    reason = f"Check whether ‘{a.value}’ and ‘{b.value}’ run the same task."
    if both_js:
        check = "Compare the package scripts, working directories and lifecycle hooks."
    else:
        check = "Check which task runners exist and whether one delegates to the other."
    return ("script-name" if both_js else "task-runner", reason, (note + " " + check).strip(), False)


def difference(topic, a, b, paths, manifests):
    """Return rule, explanation, concrete verification step and direct-opposition flag."""
    x, y = a.value, b.value
    if topic == "package" and "ban" in (a.kind, b.kind):
        if a.kind != b.kind and x == y:
            return ("package-ban", f"One guide prohibits {x}. The other specifies it for dependencies.",
                    "Verify the package scope, installation command and lockfile.", False)
        return
    if x == y or (topic == "toolchain" and x.casefold() == y.casefold()):
        return
    if topic == "plain":
        return plain_difference(a, b)
    if topic.startswith("data-"):
        return artifact_difference(topic, a, b)
    if topic in {"import-policy", "file-type", "protected-object", "writing-language", "http-response", "final-image"}:
        return policy_difference(topic, a, b)
    if topic == "python-environment" and "uv pip sync" in (x, y):
        return ("python-environment", f"Compare the Python setup steps for ‘{a.subject}’.",
                "One install step names a manifest. Check which input the bare sync command should use.", False)
    if topic == "command":
        if "replaced" in (x, y):
            if "forbid" not in (x, y):
                return ("command-replaced", f"One guide replaces ‘{a.subject}’ but another still uses it.",
                        "Check the replacement and which workflow each guide covers.", False)
            return
        if "forbid" not in (x, y):
            return
        verb = "shows" if "example" in (x, y) else "calls for"
        certain = UNKNOWN_DIRECTORY not in (a.directory, b.directory) and (
            not a.directory or not b.directory or a.directory == b.directory)
        return ("command-polarity", f"One guide {verb} ‘{a.subject}’ and the other forbids it.",
                "Check that both lines govern the same task and working directory.", certain and "example" not in (x, y))
    if topic == "git-action" and "forbid" in (x, y):
        return ("git-action", f"Check a ‘{a.subject}’ command against a restriction on that action.",
                "Verify who can perform this action and whether an exception applies.", False)
    if topic == "artifact-update":
        return ("artifact-update", f"Check conflicting directions about a {a.subject} update.",
                "Confirm who may regenerate these files and under which conditions.", False)
    if topic == "package":
        if "manager" not in (a.kind, b.kind):
            return
        both = a.kind == b.kind == "manager"
        return ("exclusive-package-manager", f"The guides specify different {a.subject} managers ({x} and {y}).",
                "Check the packageManager field, lockfile and package boundaries.", both)
    if topic == "script-manager":
        if a.kind == b.kind or file_root(paths[0]) != file_root(paths[1]):
            return
        root = file_root(paths[0])
        folder = _package_directory(root, a)
        if folder is None or folder != _package_directory(root, b):
            return
        required, runner = (x, y) if a.kind == "script-policy" else (y, x)
        return ("script-manager", f"One guide requires {required}. The other runs a script with {runner}.",
                "Check the working directory, packageManager and scripts in package.json for an exception.", False)
    if topic == "script":
        return _script_difference(a, b, paths, manifests)
    if topic == "runtime":
        if _compatible_versions(x, y):
            return
        floors = x.startswith(">=") and y.startswith(">=")
        summary = "minimum versions" if floors else "version requirements"
        return ("runtime-version", f"Different {a.subject} {summary} ({x.lstrip('=')} and {y.lstrip('=')}).",
                ("A newer version may satisfy both. Verify the oldest supported version in CI and the manifest."
                 if floors else "Compare the runtime pin with the build configuration and CI matrix."), False)
    if topic == "toolchain":
        return ("toolchain", f"The guides name {x} and {y} for {a.subject}.",
                "Check whether these serve separate components, suites or migration stages.", False)
    if topic == "branch":
        return ("branch-policy", "One guide says to stay on the current branch. The other starts a new branch.",
                "Check the default when no branch is specified and whether permission is required.", False)
    if topic == "base":
        return ("branch-base", f"Different starting points for {a.subject} ({x} and {y}).",
                "Check the target branch of the intended pull request.", False)
    if topic == "merge":
        return ("merge-policy", f"One guide requires {a.subject} and the other forbids it.",
                "Check merge settings and exceptions for the target branch.", False)
    if topic == "location":
        if a.kind == b.kind == "output-location":
            return  # The dedicated comparison handles both scope and path normalization.
        if x == y or x.startswith(y.rstrip("/") + "/") or y.startswith(x.rstrip("/") + "/"):
            return
        return ("destination", f"Different destinations for ‘{a.subject}’ ({x} and {y}).",
                "Check existing definitions, module boundaries and exports.", False)
    if topic in {"exclusive-output", "test-environment"}:
        if (a.source.introduction != b.source.introduction or a.source.section != b.source.section
                or a.source.original[:1].isspace() or b.source.original[:1].isspace()
                or file_root(paths[0]) != file_root(paths[1])):
            return
        if topic == "test-environment":
            return (topic, f"Different literal settings for {a.subject}.",
                    "Check the intended test job, matrix entries and environment overrides.", False)
        if x.casefold() == y.casefold():
            return
        return (topic, f"Different exclusive destinations for the {a.subject} ({x} and {y}).",
                "Check that both guides mean the same output, workflow and working directory.", False)
    if topic == "prefix":
        if a.kind == b.kind == "exception":
            return
        return ("naming-prefix", f"A general prefix rule and another naming rule differ ({x} and {y}).",
                "Check whether this component or library has an explicit exception.", False)
    if topic == "validation":
        return ("validation-policy", f"Check whether validation may use this resource ({a.subject}).",
                "Compare the test conditions and check whether the resource is usable in both workflows.", False)


def _key(f):
    if f.kind == "script":
        return script_key(_script(f.value))
    return f.value.casefold()


def _single_settings(facts):
    # Several values listed together may describe a matrix of test runs.
    values = {}
    for f in facts:
        context = (f.source.section, f.source.introduction)
        values.setdefault(context, set()).add(f.value)
    return [f for f in facts if len(values[f.source.section, f.source.introduction]) == 1]


def _comparisons(topic, left, right, paths):
    if topic == "plain":
        yield from same_place(paths, left, right, scope_of)
        return
    if topic == "test-environment":
        left, right = _single_settings(left), _single_settings(right)
    locations = _locations(topic, paths, left, right)
    # Multiple tools can be intentional. Avoid cross-matching every alternative
    # when the other file already lists a compatible default.
    if topic in {"toolchain", "script", "runtime", "location"}:
        for a in left:
            matches = [b for b in right if overlap(a, b, locations)]
            if any(_key(a) == _key(b) for b in matches):
                continue
            for b in matches:
                if not any(overlap(c, b, locations) and _key(c) == _key(b) for c in left):
                    yield a, b
    else:
        for a in left:
            for b in right:
                if overlap(a, b, locations):
                    yield a, b


def older_rules(results):
    return [item for item in results if item["rule"] not in PLAIN_RULES]


def _answers(item, left, right):
    """The two answers that a plain finding compares."""
    first, second = (e["line"] for e in item["evidence"])
    for (topic, subject), facts in left.facts.items():
        if topic == "plain" and (subject == item["rule"] or f" {subject} package" in item["reason"]):
            a = next((a for a in facts if a.source.number == first), None)
            b = next((b for b in right.facts.get((topic, subject), ()) if b.source.number == second), None)
            if a and b:
                return a, b
    return None


def _repeats(item, answers, other):
    """Does another finding already report the conflict behind this plain one?"""
    lines, others = ([e["line"] for e in result["evidence"]] for result in (item, other))
    if lines == others:
        return True
    if not answers:
        return False
    a, b = answers
    # Other lines of the two guides can say the same as the cited ones.
    if others[0] in a.lines and others[1] in b.lines:
        return True
    if other["rule"] == "exclusive-package-manager":
        return f"different {a.subject} managers" in other["reason"]
    # A ban on one of the two managers, or on its install command, is the same conflict.
    return bool(other["rule"] in {"package-ban", "command-polarity", "command-replaced"} and re.search(
        rf"prohibits (?:{a.value}|{b.value})\.|‘(?:{a.value}|{b.value})(?: (?:install|ci|i|sync)\b[^’]*)?’",
        other["reason"]))


def without_repeats(results, left, right):
    """One conflict gives one finding. A plain finding gives way to every other rule."""
    kept = older_rules(results)
    for item in results:
        if item["rule"] in PLAIN_RULES:
            answers = _answers(item, left, right)
            if not any(_repeats(item, answers, other) for other in kept):
                kept.append(item)
    return kept


def compare(paths, left, right, manifests=None, explicit=False, *, selected=None):
    if not explicit and not scopes_overlap(left.globs, right.globs, *paths):
        return []
    results, reported = [], set()
    # Prefer a specific multi-part action as the example of a runner disagreement.
    for key in sorted(left.facts, key=lambda k: -len(k[1].split()) if k[0] == "script" else 0):
        first = left.facts[key]
        if key not in right.facts:
            continue
        topic, subject = key
        second = right.facts[key]
        for a, b in _comparisons(topic, first, second, paths):
            # Retain full context for compatible alternatives but select evidence
            # before consolidating multiple differences under one rule.
            if selected is not None and a.source.number not in selected[0] and b.source.number not in selected[1]:
                continue
            found = difference(topic, a, b, paths, manifests)
            if not found:
                continue
            rule, reason, check, direct = found
            # Group multiple tasks that all disagree about the same runner.
            group = (rule, subject)
            if rule == "task-runner":
                group = (rule, a.value.split()[0], b.value.split()[0])
            if group in reported:
                break
            reported.add(group)
            results.append({
                "rule": rule, "reason": reason, "check": check,
                "confidence": "strong" if direct and not (left.globs or right.globs or left.uncertain or right.uncertain)
                and file_root(paths[0]) == file_root(paths[1]) else "review",
                "evidence": [f.source.evidence(path) for path, f in zip(paths, (a, b))],
            })
            break
    for rule, reason, check, a, b in path_rules(left, right, selected):
        if rule == "protected-tracking" and any(
            item["rule"] == "file-type" and [e["line"] for e in item["evidence"]] == [a.number, b.number]
            for item in results
        ):
            continue
        if all(not x or not y or not x.isdisjoint(y) for x, y in zip(scope_of(a), scope_of(b))):
            results.append({"rule": rule, "reason": reason, "check": check, "confidence": "review",
                            "evidence": [a.evidence(paths[0]), b.evidence(paths[1])]})
    # If commands for the same browser test were found, prefer those lines over
    # a second, less specific alert about the suite names.
    if any(r["rule"] == "script-name" and "headless" in r["reason"].lower() for r in results):
        results = [r for r in results if not (r["rule"] == "toolchain" and "browser tests" in r["reason"])]
    results = without_repeats(results, left, right)
    if not older_rules(results) and left.claims and right.claims:
        match = strongest_related(left, right)
        if match:
            reason, a, b = match
            results.append({
                "rule": "related-prose", "reason": reason + ".",
                "confidence": "related",
                "check": "Compare the subject, conditions and exceptions. Both directions may be valid.",
                "evidence": [a.evidence(paths[0]), b.evidence(paths[1])],
            })
            results = without_repeats(results, left, right)
    return sorted(results, key=lambda r: r["confidence"] != "strong")
