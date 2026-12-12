"""Find other instructions to revisit when a guide changes in a trusted checkout."""

from functools import lru_cache

from clash_semantic import _search_passages, focus_documents

MAX_QUERIES = 24


class _CachedLookup:
    """Reuse targets across line searches. The cache lasts only for this command."""

    def __init__(self, models):
        self.fits = lru_cache(maxsize=8192)(models.fits)
        self.neighbors = models.neighbors
        self._embed = lru_cache(maxsize=32)(lambda texts: models.vectors(list(texts)))

    def vectors(self, texts):
        return self._embed(tuple(texts))


def related_changes(documents, skipped, revision, selected, models):
    """Use exactly the single-line lookup ranker for each distinct edited line."""
    cache = _CachedLookup(models)
    missing = {(item["path"], item["reason"]) for item in skipped}
    queries, matches, comparisons, compared = [], [], [], set()
    excluded = 0
    for name in sorted(selected):
        _, entries, limited = _search_passages(documents[name], cache)
        if limited:
            missing.add((name, "some source lines exceeded the lookup limits"))
        candidates = selected[name].intersection(p.number for p, _ in entries)
        for number in sorted(candidates):
            if len(queries) >= MAX_QUERIES:
                missing.add((name, f"only the first {MAX_QUERIES} changed instruction lines were searched"))
                break
            key = f"{name}:{number}"
            lookup = focus_documents(documents, [], key, cache)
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
