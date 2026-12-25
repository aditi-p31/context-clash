"""Export the 64 paired guide edits or score one checker's decisions offline."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from benchmarks.evaluate_edits import MANIFESTS, inserted, read_guides
from benchmarks.fetch_edit_guides import DIGEST
from clash_inputs import _check_links, _read, _reason
from context_clash_review import review_edits, scan_documents, semantic_reviewer


def encode(row):
    return json.dumps(row, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("utf-8")


def prepare(folder):
    """Give each detector only two guides and the position of the new line."""
    raw = MANIFESTS["mid-file"].read_bytes()
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("unexpected paired edit manifest")
    inputs, targets = {}, {}
    for project in json.loads(raw):
        originals = read_guides(project, [folder])
        for edit in project["edits"]:
            documents, name, n = inserted(originals, edit)
            other = edit["source"]
            data = {"documents": documents, "changed_path": name, "changed_line": n}
            key = hashlib.sha256(DIGEST.encode("ascii") + encode(data)).hexdigest()
            if key in inputs:
                raise ValueError("duplicate case")
            inputs[key] = dict(data, id=key)
            pair = (project["repository"], other, edit["line"], n)
            targets[key] = (edit["expected"], pair, len(documents[other].splitlines()))
    grouped = Counter((pair, label) for label, pair, _ in targets.values())
    if any(count != 1 or (pair, not label) not in grouped for (pair, label), count in grouped.items()):
        raise ValueError("expected paired edits")
    return inputs, targets


def example(row, reviewer=None):
    """Count only findings touching the inserted line. Never count related lines."""
    docs = row["documents"]
    name, n = row["changed_path"], row["changed_line"]
    if reviewer is None:
        report = scan_documents(docs, [], changes={name})
    else:
        report = review_edits(docs, [], "paired-edits", {name: {n}}, reviewer)
    if report["status"] != "complete":
        return {"id": row["id"], "skipped": True}
    lines = set()
    for item in report["candidates"]:
        left, right = item["evidence"]
        for point in (left, right):
            text = docs[point["path"]].splitlines()
            line = point["line"]
            if not 1 <= line <= len(text) or text[line - 1] != point["text"]:
                raise ValueError("unverified evidence")
        if right["path"] == name:
            left, right = right, left
        if left["path"] == name and left["line"] == n and right["path"] != name:
            lines.add(right["line"])
    return {"id": row["id"], "lines": sorted(lines)}


def unique(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate key")
    return fields


def predictions(text, targets):
    rows = {}
    mode = None
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    for i, line in enumerate(lines, 1):
        try:
            row = json.loads(line, object_pairs_hook=unique)
            if not isinstance(row, dict) or len(row) != 2:
                raise ValueError
            key = row.pop("id")
            if not isinstance(key, str) or key not in targets or key in rows:
                raise ValueError
            kind, value = row.popitem()
            if kind == "skipped" and value is True:
                rows[key] = None
                continue
            if kind == "flagged":
                if type(value) is not bool:
                    raise ValueError
            elif kind in ("lines", "related"):
                limit = targets[key][2]
                if (not isinstance(value, list) or (kind == "related" and len(value) > 3)
                        or any(type(n) is not int or not 1 <= n <= limit for n in value)
                        or len(value) != len(set(value))):
                    raise ValueError
            else:
                raise ValueError
            if mode is not None and mode != kind:
                raise ValueError
            mode = kind
            rows[key] = value
        except (TypeError, KeyError, ValueError, RecursionError):
            raise ValueError(f"invalid prediction on line {i}. Check ID, fields, mode and line numbers") from None
    return mode, rows


def score(text, targets):
    """Compute counts, always retaining the original class denominators."""
    mode, rows = predictions(text, targets)
    completed, correct = Counter(), Counter()
    pairs = set()
    groups = {}
    for label in ("conflict", "compatible"):
        group = dict(total=0, evaluated=0, missing=0, skipped=0)
        if mode == "related":
            group.update(first=0, top_three=0, suggestions=0)
        elif mode:
            group.update(flagged=0, silent=0)
            if mode == "lines":
                group.update(reference_flagged=0, other_lines=0)
        groups[label] = group
    for key, (positive, pair, _) in targets.items():
        group = groups["conflict" if positive else "compatible"]
        pairs.add(pair)
        group["total"] += 1
        value = rows.get(key)
        if value is None:
            group["skipped" if key in rows else "missing"] += 1
            continue
        group["evaluated"] += 1
        completed[pair] += 1
        source = pair[2]
        if mode == "related":
            group["first"] += int(value[:1] == [source])
            group["top_three"] += int(source in value)
            group["suggestions"] += len(value)
            continue
        group["flagged" if value else "silent"] += 1
        if mode == "lines":
            group["reference_flagged"] += int(source in value)
            group["other_lines"] += len(value) - int(source in value)
            hit = source in value
        else:
            hit = value
        correct[pair] += int(hit if positive else not value)
    pair_scores = dict(total=len(pairs), both_evaluated=sum(n == 2 for n in completed.values()))
    if mode in ("flagged", "lines"):
        field = "both_correct" if mode == "lines" else "both_decisions_correct"
        pair_scores[field] = sum(n == 2 for n in correct.values())
    status = "complete" if sum(completed.values()) == len(targets) else "incomplete"
    return dict(schema="context-clash.paired-edits.v1", manifest_sha256=DIGEST, status=status,
                mode=mode, **groups, pairs=pair_scores)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--guides", required=True, type=Path, help="folder of verified guide files")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--export", type=Path, help="write unlabeled inputs to a new JSONL file")
    action.add_argument("--example", type=Path, help="write the local checker's line decisions to a new JSONL file")
    action.add_argument("--predictions", type=Path, help="score one JSONL file and print JSON counts")
    parser.add_argument("--semantic", type=Path, help="use local edit review models with --example")
    args = parser.parse_args(argv)
    if args.semantic and not args.example:
        parser.error("--semantic is only for --example")
    try:
        cases, targets = prepare(args.guides)
        if args.predictions:
            text, _ = _read(args.predictions)
            result = score(text, targets)
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0 if result["status"] == "complete" else 1
        dest = args.export or args.example
        _check_links(dest)
        if dest.exists():
            raise ValueError("choose a new output file")
        reviewer = semantic_reviewer(args.semantic) if args.semantic else None
        data = [encode(cases[k] if args.export else example(cases[k], reviewer)) for k in sorted(cases)]
        with dest.open("xb") as stream:
            stream.write(b"\n".join(data) + b"\n")
    except (OSError, ValueError, RecursionError) as error:
        parser.exit(2, f"Cannot run paired edit benchmark: {_reason(error)}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
