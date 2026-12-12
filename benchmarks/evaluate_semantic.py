"""Score the 60 fixed synthetic prose and Markdown pairs offline."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from benchmarks.evaluate_dev import _checked_alert
from context_clash_review import review_pair, semantic_reviewer

SOURCE = Path(__file__).with_name("semantic-60.json")
SHA256 = "b63e1125280f935db6bf37f0aed589113d1343c74a3f971384f68962e3d16c05"


def _metrics(counts):
    tp, fp, fn, tn = (counts[key] for key in ("tp", "fp", "fn", "tn"))
    return {
        "pairs": tp + fp + fn + tn, "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
    }


def evaluate(*, broad=False, details=False, semantic=None):
    if semantic is not None and broad:
        raise ValueError("Choose either broad or semantic review.")
    raw = SOURCE.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError("The synthetic semantic benchmark has changed.")
    cases = json.loads(raw)
    groups = {"prose": Counter(), "markdown": Counter()}
    rows = []
    for index, case in enumerate(cases, 1):
        group = "prose" if index <= 30 else "markdown"
        left = ("AGENTS.md", case["left"])
        right = ("CLAUDE.md", case["right"])
        findings = review_pair(*left, *right, semantic=semantic, broad=broad)
        if semantic is not None and semantic.truncated:
            raise ValueError(f"Case {index}: semantic scan was truncated.")
        for item in findings:
            _checked_alert(index, item, (left, right))
        outcome = ("t" if bool(findings) == case["expected"] else "f") + ("p" if findings else "n")
        groups[group][outcome] += 1
        if details:
            rows.append({"case": index, "group": group, "outcome": outcome,
                         "rules": [item["rule"] for item in findings]})
    result = {
        "suite": "semantic-60", "broad": broad, "semantic": semantic is not None,
        **_metrics(groups["prose"] + groups["markdown"]),
        "groups": {group: _metrics(counts) for group, counts in groups.items()},
    }
    if details:
        result["results"] = rows
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--broad", action="store_true", help="include optional prose suggestions")
    mode.add_argument("--semantic", type=Path, metavar="DIR", help="use local models for semantic review")
    parser.add_argument("--details", action="store_true", help="include case numbers, outcomes and rule names")
    args = parser.parse_args(argv)
    try:
        model = semantic_reviewer(args.semantic) if args.semantic else None
        result = evaluate(broad=args.broad, details=args.details, semantic=model)
    except ValueError as error:
        parser.exit(1, f"{error}\n")
    except OSError:
        parser.exit(1, "Could not read the benchmark or local model files.\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
