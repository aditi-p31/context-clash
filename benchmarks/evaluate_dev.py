"""Compare pair-level review suggestions with the archived development labels.

Run from the tool repository: python3 -m benchmarks.evaluate_dev --help
"""

import argparse
import csv
import hashlib
import io
import json
from collections import Counter
from pathlib import Path

from context_clash_review import review_pair

# Zenodo 10.5281/zenodo.24599998: reconstructed development.csv and released labels.
DEVELOPMENT_SHA256 = "ef6160f14f07887f57fd5baef5451d6ccbe7655c022c7986583cb95cf5914eca"
LABELS_SHA256 = "7a90d53296d65ba1a8ecc7e8203f64d2ff5144b4a342d172cf0a1da2e8392c0c"


def verified_rows(path, expected_hash):
    data = path.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(data).hexdigest() != expected_hash:
        raise ValueError(f"{path}: file does not match the benchmark release")
    return csv.DictReader(io.StringIO(data.decode("utf-8")))


def document(directory, row, side):
    relative = Path(row[f"file_{side}"])
    repo_path = relative.relative_to(Path("files") / row["repository_id"]).as_posix()
    data = (directory / relative).read_bytes()
    if hashlib.sha256(data).hexdigest() != row[f"sha256_{side}"]:
        raise ValueError(f"{relative}: source bytes differ from the development manifest")
    return repo_path, data.decode("utf-8-sig")


def _checked_alert(pair, finding, sources):
    """Check both quotations before returning only non-text metadata."""
    evidence = finding.get("evidence")
    if not isinstance(evidence, list) or len(evidence) != 2:
        raise ValueError(f"{pair}: expected two evidence records")
    lines = []
    for span, (path, text) in zip(evidence, sources):
        number = span.get("line") if isinstance(span, dict) else None
        original = text.splitlines()
        if (type(number) is not int or not 1 <= number <= len(original)
                or span.get("path") != path or span.get("text") != original[number - 1]):
            raise ValueError(f"{pair}: evidence does not match its source line")
        lines.append(number)
    # The archived v0.1.0 checker predates confidence tiers.
    return {"pair_id": pair, "lines": lines, "rule": finding["rule"],
            "confidence": finding.get("confidence", "unrated")}


def evaluate(manifest, labels, *, details=False, broad=False, semantic=None):
    rows = list(verified_rows(manifest, DEVELOPMENT_SHA256))
    ids = {row["pair_id"] for row in rows}
    repositories = {row["repository_id"] for row in rows}
    if len(rows) != 92 or len(ids) != 92 or not all(ids):
        raise ValueError("Expected 92 unique development pairs")
    if len(repositories) != 51 or not all(repositories):
        raise ValueError("Expected 51 development repositories")

    predictions = {}
    alerts = []
    for row in rows:
        left = document(manifest.parent, row, "a")
        right = document(manifest.parent, row, "b")
        pair = row["pair_id"]
        options = {"semantic": semantic} if semantic is not None else ({"broad": True} if broad else {})
        findings = review_pair(*left, *right, **options)
        predictions[pair] = bool(findings)
        alerts.extend(_checked_alert(pair, item, (left, right)) for item in findings)

    # The labels CSV covers both splits. Access a label only for a scored development pair.
    gold = {}
    for row in verified_rows(labels, LABELS_SHA256):
        pair = row["pair_id"]
        if pair not in predictions:
            continue
        if pair in gold or row["final_pair_has_conflict"] not in ("yes", "no"):
            raise ValueError(f"{pair}: duplicate or invalid development label")
        gold[pair] = row["final_pair_has_conflict"] == "yes"
    if gold.keys() != ids:
        raise ValueError("Incomplete development labels")

    # Multiple alerts for one pair count once in the confusion matrix.
    tp = sum(predicted and gold[pair] for pair, predicted in predictions.items())
    flagged, positives = sum(predictions.values()), sum(gold.values())
    fp, fn = flagged - tp, positives - tp
    result = {
        "split": "development",
        "pairs": len(predictions),
        "repositories": len(repositories),
        "flagged_pairs": flagged,
        "gold_positive_pairs": positives,
        "tp": tp, "fp": fp, "fn": fn, "tn": len(predictions) - tp - fp - fn,
        "precision": tp / flagged if flagged else None,
        "recall": tp / positives if positives else None,
        "f1": 2 * tp / (flagged + positives) if flagged + positives else None,
        "alert_count": len(alerts),
        "rule_counts": dict(Counter(a["rule"] for a in alerts)),
        "confidence_counts": dict(Counter(a["confidence"] for a in alerts)),
    }
    if details:
        result["alerts"] = alerts
    if semantic is not None:
        result["semantic_truncated"] = sorted(semantic.truncated)
        result["passage_pairs_scored"] = semantic.shortlisted
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True,
                        help="development.csv from the replication package's input reconstruction")
    parser.add_argument("--labels", type=Path, required=True,
                        help="data/release/generated/labels/gold_pair_conflicts.csv from the release")
    parser.add_argument("--details", action="store_true",
                        help="include alert IDs, source line numbers, rule and confidence")
    extra = parser.add_mutually_exclusive_group()
    extra.add_argument("--broad", action="store_true", help="include optional prose suggestions")
    extra.add_argument("--semantic", type=Path, metavar="DIR", help="use local models for semantic review")
    args = parser.parse_args()
    try:
        semantic = None
        if args.semantic:
            from context_clash_review import semantic_reviewer
            semantic = semantic_reviewer(args.semantic)
        result = evaluate(args.manifest, args.labels, details=args.details, broad=args.broad, semantic=semantic)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
