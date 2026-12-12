"""Compare whole-guide semantic checks with v0.3 edit review on pinned synthetic changes."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from benchmarks.evaluate_guide_edits import SUITES
from clash_inputs import _read
from context_clash_review import review_edits, scan_documents, semantic_reviewer

MANIFESTS = {**SUITES, "mid-file": Path(__file__).with_name("paired-guide-edits.json")}


def read_guides(case, folders):
    result = {}
    for name, meta in case["guides"].items():
        relative = Path(case["repository"]) / name
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Expected a repository-relative path")
        for root in folders:
            try:
                data, _ = _read(root / relative)
            except FileNotFoundError:
                continue
            if hashlib.sha256(data.encode("utf-8")).hexdigest() != meta["sha256"]:
                raise ValueError(f"Guide digest mismatch for {relative}")
            result[name] = data
            break
        else:
            raise ValueError(f"Missing pinned guide {relative}")
    if len(result) != 2:
        raise ValueError("Expected exactly two guides")
    return result


def inserted(docs, edit):
    """Use published blank-line separation for the original prefix edits only."""
    target = edit["source"]
    if target not in docs or not 1 <= edit["line"] <= len(docs[target].splitlines()):
        raise ValueError("Bad reference line")
    other, = set(docs).difference([target])
    line = edit["addition"]
    if not line.strip() or line.splitlines() != [line] or type(edit["expected"]) is not bool:
        raise ValueError("Bad change")
    changed = docs.copy()
    pos = edit.get("after", 0)
    if "after" in edit:
        lines = docs[other].splitlines()
        if type(pos) is not int or not 1 <= pos < len(lines):
            raise ValueError("Bad insertion point")
        lines.insert(pos, line)
        changed[other] = "\n".join(lines) + "\n"
    else:
        changed[other] = line + "\n\n" + docs[other]
    return changed, other, pos + 1


def evaluate(folders, reviewer, suite):
    rows = []
    for case in json.loads(MANIFESTS[suite].read_text(encoding="utf-8")):
        docs = read_guides(case, folders)
        for index, edit in enumerate(case["edits"]):
            changed, name, n = inserted(docs, edit)
            expected = {edit["source"]: edit["line"], name: n}
            selected = {name: {n}}
            original = scan_documents(changed, [], changes={name}, semantic=reviewer)
            current = review_edits(changed, [], case["commit"], selected, reviewer)
            row = {"repository": case["repository"], "index": index, "conflict": edit["expected"]}
            for method, report in [("whole", original), ("edit", current)]:
                pairs = set()
                for item in report["candidates"]:
                    coords = {}
                    for e in item["evidence"]:
                        lines = changed[e["path"]].splitlines()
                        if not 0 < e["line"] <= len(lines) or e["text"] != lines[e["line"] - 1]:
                            raise ValueError("Unverified evidence")
                        coords[e["path"]] = e["line"]
                    if coords.get(name) == n:
                        pairs.add(frozenset(coords.items()))
                exact = frozenset(expected.items()) in pairs
                row[method] = {"exact": exact, "others": len(pairs) - int(exact), "status": report["status"]}
            rows.append(row)
    return rows


def summarize(rows, method):
    counts = Counter()
    for row in rows:
        entry = row[method]
        counts["conflicts" if row["conflict"] else "compatible"] += 1
        counts["found"] += int(row["conflict"] and entry["exact"])
        counts["compatible_flagged"] += int(not row["conflict"] and (entry["exact"] or entry["others"] > 0))
        counts["other_pairs"] += entry["others"]
        counts["partial"] += int(entry["status"] != "complete")
    return dict(counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--guides", type=Path, action="append", required=True)
    parser.add_argument("--semantic", type=Path, required=True)
    parser.add_argument("--suite", choices=MANIFESTS, default="mid-file")
    args = parser.parse_args()
    rows = evaluate(args.guides, semantic_reviewer(args.semantic), args.suite)
    print(json.dumps({"suite": args.suite, "whole": summarize(rows, "whole"),
                      "edit": summarize(rows, "edit"), "results": rows}, indent=2))


if __name__ == "__main__":
    main()
