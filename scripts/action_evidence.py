"""Expand rule evidence before comparing snapshots. No guide contents leave this process."""

import json
from itertools import product

from clash_compare import PackageEvidence, _comparisons, compare
from clash_inputs import _read
from clash_facts import Document, parse_document
from context_clash_review import MAX_ALERTS

# A single file pair can yield a cross product of instructions. Stop filtering
# instead of silently treating a partial set of observations as a baseline.
MAX_CHECKS = 100_000


class EvidenceUnavailable(Exception):
    """The complete set of private evidence could not be established."""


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


class SnapshotPackages(PackageEvidence):
    """Remember only the two relevant scripts and their lifecycle hooks."""

    def verify(self, paths, facts, scripts):
        self.names = scripts
        self.definitions = ()
        return super().verify(paths, facts, scripts)

    def scripts(self, folder):
        # PackageEvidence treats unreadable manifests like missing definitions.
        # That is useful for full scans, but unsafe when suppressing findings.
        if folder not in self.cache:
            if len(self.cache) >= 128:
                raise EvidenceUnavailable("evidence-limit")
            try:
                data = package_scripts(self.root.joinpath(*folder, "package.json"))
            except FileNotFoundError:
                data = {}  # A missing manifest is a normal, unverified comparison.
            except (ValueError, OSError, RecursionError):
                raise EvidenceUnavailable("invalid-manifest") from None
            self.cache[folder] = data
        data = self.cache[folder]
        self.definitions = tuple(data.get(prefix + name)
                                 for name in self.names for prefix in ("", "pre", "post"))
        return data


def _members(left, right):
    # The normal scanner stops at the first conflict for a subject. Check
    # compatibility against all alternatives first, then ask the same scanner
    # to classify each surviving pair independently, including its confidence.
    for key, facts in left.facts.items():
        if key not in right.facts:
            continue
        for a, b in _comparisons(key[0], facts, right.facts[key]):
            context = tuple((f.scope, f.directory) for f in (a, b))
            yield (Document(left.globs, {key: [a]}, uncertain=left.uncertain),
                   Document(right.globs, {key: [b]}, uncertain=right.uncertain),
                   context)
    # A repeated path in different sections can have different applicability.
    for a, b in product(left.path_policies, right.path_policies):
        yield (Document(left.globs, {}, path_policies=(a,)),
               Document(right.globs, {}, path_policies=(b,)), ())


def observations(report, documents, root):
    """Return private observations in confidence order, or flag missing evidence."""
    parsed = {path: parse_document(text) for path, text in documents.items()}
    manifests = SnapshotPackages(root)
    results = []
    checks = 0
    for a, b in report["pairs"]:
        if documents[a] == documents[b]:
            continue
        paths = (a, b)
        left, right = parsed[a], parsed[b]
        matches = []
        for first, second, context in _members(left, right):
            checks += 1
            if checks > MAX_CHECKS:
                raise EvidenceUnavailable("evidence-limit")
            # The whole-project scan already established file scope overlap.
            for item in compare(paths, first, second, manifests, explicit=True):
                private = manifests.definitions if item["rule"] == "script-name" else ()
                item["_context"] = (left.globs, right.globs, context, private)
                matches.append(item)
                if len(results) + len(matches) > MAX_ALERTS:
                    raise EvidenceUnavailable("evidence-limit")
        # Preserve the whole-pair suppressions in clash_compare.compare.
        headless = any(m["rule"] == "script-name" and "headless" in m["reason"].lower()
                       for m in matches)
        file_types = {tuple(e["line"] for e in m["evidence"])
                      for m in matches if m["rule"] == "file-type"}
        for item in matches:
            if headless and item["rule"] == "toolchain" and "browser tests" in item["reason"]:
                continue
            if (item["rule"] == "protected-tracking"
                    and tuple(e["line"] for e in item["evidence"]) in file_types):
                continue
            results.append(item)
    return sorted(results, key=lambda m: m["confidence"] != "strong")
