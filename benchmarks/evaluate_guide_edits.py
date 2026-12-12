"""Replay one synthetic change at a time in pinned public guides, offline and in memory."""

import argparse
import hashlib
import json
from pathlib import Path

from clash_inputs import _read
from clash_semantic import focus_documents
from context_clash_review import scan_documents, semantic_reviewer

FIXTURES = Path(__file__).with_name("guide-edits.json")
SUITES = {"original": FIXTURES, "new-lines": FIXTURES.with_name("novel-guide-edits.json"),
          "new-projects": FIXTURES.with_name("unseen-project-edits.json")}


def evaluate(folder, models, suite="original"):
    out = []
    for case in json.loads(SUITES[suite].read_text(encoding="utf-8")):
        slug = case["repository"]
        source = {}
        for name, metadata in case["guides"].items():
            path = folder / slug / name
            try:
                path.resolve().relative_to(folder.resolve())
            except ValueError:
                raise ValueError("Guide is outside the selected folder.") from None
            text, _ = _read(path)
            if hashlib.sha256(text.encode("utf-8")).hexdigest() != metadata["sha256"]:
                raise ValueError(f"Wrong guide version for {slug}/{name}")
            source[name] = text
        reviewer = semantic_reviewer(models)
        original = scan_documents(source, [], semantic=reviewer)
        row = {"repository": slug, "original_alerts": len(original["candidates"]),
               "original_status": original["status"], "edits": []}
        for edit in case["edits"]:
            if (len(source) != 2 or edit["source"] not in source or type(edit["expected"]) is not bool
                    or not 1 <= edit["line"] <= len(source[edit["source"]].splitlines())
                    or len(edit["addition"].splitlines()) != 1):
                raise ValueError("Invalid edit or line number.")
            documents = source.copy()
            other, = (name for name in documents if name != edit["source"])
            documents[other] = edit["addition"] + "\n\n" + documents[other]
            alert = scan_documents(documents, [], semantic=reviewer)
            rules = scan_documents(documents, [])
            lookup = focus_documents(documents, [], other + ":1", reviewer.models)
            anchor = {other: 1, edit["source"]: edit["line"]}

            def aligned(item, anchor=anchor, documents=documents):
                for e in item["evidence"]:
                    if e["text"] != documents[e["path"]].splitlines()[e["line"] - 1]:
                        raise ValueError("Reported evidence does not match the source.")
                return {e["path"]: e["line"] for e in item["evidence"]} == anchor

            ranks = [item["rank"] for item in lookup["matches"] if aligned(item)]
            row["edits"].append({
                "conflict_expected": edit["expected"], "automatic_alerts": len(alert["candidates"]),
                "automatic_match": any(aligned(item) for item in alert["candidates"]),
                "rule_match": any(aligned(item) for item in rules["candidates"]),
                "other_alerts_on_insert": sum(
                    not aligned(item) and any(e["path"] == other and e["line"] == 1 for e in item["evidence"])
                    for item in alert["candidates"]),
                "counterpart_rank": min(ranks, default=None),
                "lookup_status": lookup["status"], "automatic_status": alert["status"],
            })
        out.append(row)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--guides", required=True, type=Path, help="root with owner/project/guide paths")
    parser.add_argument("--semantic", required=True, type=Path, help="local model directory")
    parser.add_argument("--suite", choices=SUITES, default="original")
    args = parser.parse_args()
    try:
        results = evaluate(args.guides, args.semantic, args.suite)
    except OSError:
        parser.exit(1, "Unable to read a pinned input file.\n")
    except ValueError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
