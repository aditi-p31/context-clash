"""Find other instructions to revisit when a guide changes in a trusted checkout."""

from functools import lru_cache

from clash_semantic import _search_passages, focus_documents

MAX_QUERIES = 24


class _CachedLookup:
    """Reuse targets across line searches. The cache lasts only for this command."""

    def __init__(self, models):
        self.fits = lru_cache(maxsize=8192)(models.fits)
        self.neighbors = models.neighbors
        self._embed = lru_cache(maxsize=128)(lambda texts: models.vectors(list(texts)))

    def vectors(self, texts):
        return self._embed(tuple(texts))


def related_changes(documents, skipped, revision, selected, models):
    """Use exactly the single-line lookup ranker for each distinct edited line."""
    cache = _CachedLookup(models)

    @lru_cache(maxsize=128)
    def passages_for(path):
        return _search_passages(documents[path], cache)

    missing = {(item["path"], item["reason"]) for item in skipped}
    queries, matches, comparisons, compared = [], [], [], set()
    excluded = 0
    for name in sorted(selected):
        _, entries, limited = passages_for(name)
        if limited:
            missing.add((name, "some source lines exceeded the lookup limits"))
        candidates = selected[name].intersection(p.number for p, _ in entries)
        for number in sorted(candidates):
            if len(queries) >= MAX_QUERIES:
                missing.add((name, f"only the first {MAX_QUERIES} changed instruction lines were searched"))
                break
            key = f"{name}:{number}"
            lookup = focus_documents(documents, [], key, cache, passages_for=passages_for)
            queries.append({"path": name, "line": number, "matches": len(lookup["matches"])})
            for item in lookup["matches"]:
                item["reason"] = key + " · " + item["reason"]
                matches.append(item)
            missing.update((item["path"], item["reason"]) for item in lookup["skipped"])
            for pair in lookup["pairs"]:
                if frozenset(pair) not in compared:
                    compared.add(frozenset(pair))
                    comparisons.append(pair)
            excluded += lookup["excluded_by_scope"]
    status = "complete" if comparisons else ("no-comparable-pairs" if queries else "no-searchable-changes")
    return {
        "mode": "related-changes", "base_commit": revision, "queries": queries,
        "focus": f"{len(queries)} changed instruction line" + ("" if len(queries) == 1 else "s"),
        "changed_line_count": sum(map(len, selected.values())),
        "files": list(documents), "pairs": comparisons, "pairs_reviewed": len(comparisons),
        "matches": matches, "skipped": [{"path": k, "reason": v} for k, v in sorted(missing)],
        "excluded_by_scope": excluded,
        "status": "incomplete" if missing else status,
    }


def combine_review(documents, selected, reviewer, scan, lookup):
    """Keep existing alerts on edits, then check the nearest line for each edit.

    One line pair can appear in both directions when both guides changed.
    Keep distinct rule findings but never repeat them as model suggestions.
    """
    def key(item):
        return frozenset((e["path"], e["line"]) for e in item["evidence"])

    findings = [item for item in scan["candidates"]
                if any(n in selected.get(path, ()) for path, n in key(item))]
    checked = {key(item) for item in findings}
    # A full scan may stop early at its alert limit. Keep the additional
    # pairs visited by lookup so every excerpt in a partial report has a source.
    pairs = {frozenset(pair) for pair in scan["pairs"]}
    for pair in lookup["pairs"]:
        if frozenset(pair) not in pairs:
            pairs.add(frozenset(pair))
            scan["pairs"].append(pair)
    scan["pairs_reviewed"] = len(scan["pairs"])
    start = reviewer.shortlisted
    missing = {(e["path"], e["reason"]) for e in scan["skipped"] + lookup["skipped"]}
    extra = 0
    for match in lookup["matches"]:
        if match["rank"] != 1 or key(match) in checked:
            continue
        checked.add(key(match))
        candidate = reviewer.review_neighbor(documents, match)
        if candidate:
            findings.append(candidate)
            extra += 1
    seen = {key(item) for item in findings}
    related = []
    for match in lookup["matches"]:
        if key(match) not in seen:
            related.append(match)
            seen.add(key(match))
    scan["semantic"]["passage_pairs_scored"] += reviewer.shortlisted - start
    scan["semantic"]["suggestions"] = sum(item["confidence"] == "semantic" for item in findings)
    scan["semantic"]["additional_edit_alerts"] = extra
    scan.update(mode="edit-review", candidates=findings, related=related,
                queries=lookup["queries"], changed_line_count=lookup["changed_line_count"],
                skipped=[{"path": k, "reason": v} for k, v in sorted(missing)])
    if missing:
        scan["status"] = "incomplete"
    elif not lookup["queries"] and not findings:
        scan["status"] = "no-searchable-changes"
    return scan
