"""Run the fixed 48-pair synthetic stress test. No study data or network required."""

import argparse
import hashlib
import json
from pathlib import Path

from context_clash_review import review_pair

SOURCE = Path(__file__).with_name("contrast-48.json")
SHA256 = "440ed9042af6ba01f7373f1ff720a3bb1e3568d4d394c32213b0e37f0a8936ba"


def evaluate(*, broad=False, details=False, semantic=None):
    raw = SOURCE.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError("The synthetic stress test has changed")
    cases = json.loads(raw)
    counts = {"tp": 0, "fp": 0, "fn": 0, "tn": 0}
    rows = []
    for index, row in enumerate(cases, 1):
        args = ("AGENTS.md", row["left"], "CLAUDE.md", row["right"])
        options = {"semantic": semantic} if semantic is not None else ({"broad": True} if broad else {})
        events = review_pair(*args, **options)
        expected = row["expected"]
        if not isinstance(expected, bool):
            raise TypeError("Invalid expectation")
        key = ("t" if bool(events) == expected else "f") + ("p" if events else "n")
        counts[key] += 1
        if details:
            rows.append({"case": index, "outcome": key, "rules": [item["rule"] for item in events]})
    result = {"suite": "synthetic-48", "broad": broad, "pairs": len(cases), **counts}
    if semantic is not None:
        result["semantic"] = True
    if details:
        result["results"] = rows
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    extra = parser.add_mutually_exclusive_group()
    extra.add_argument("--broad", action="store_true")
    extra.add_argument("--semantic", type=Path, metavar="DIR")
    parser.add_argument("--details", action="store_true", help="include 1-based case outcomes and rule names")
    args = parser.parse_args()
    semantic = None
    if args.semantic:
        from context_clash_review import semantic_reviewer
        try:
            semantic = semantic_reviewer(args.semantic)
        except ValueError as error:
            parser.error(str(error))
    print(json.dumps(evaluate(broad=args.broad, details=args.details, semantic=semantic), indent=2))


if __name__ == "__main__":
    main()
