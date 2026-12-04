"""Compare pair-level review suggestions with the archived development labels.

Run from the tool repository: python3 -m benchmarks.evaluate_dev --help
"""

import argparse
import csv
import hashlib
import io
import json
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
    repo_path = relative.relative_to("files", row["repository_id"]).as_posix()
    data = (directory / relative).read_bytes()
    if hashlib.sha256(data).hexdigest() != row[f"sha256_{side}"]:
        raise ValueError(f"{relative}: source bytes differ from the development manifest")
    return repo_path, data.decode("utf-8-sig")


def evaluate(manifest, labels):
    predictions = {}
    repositories = set()
    for row in verified_rows(manifest, DEVELOPMENT_SHA256):
        left = document(manifest.parent, row, "a")
        right = document(manifest.parent, row, "b")
        predictions[row["pair_id"]] = bool(review_pair(*left, *right))
        repositories.add(row["repository_id"])

    # The labels CSV covers both splits. Access a label only for a scored development pair.
    counts = {"tp": 0, "fp": 0, "fn": 0, "tn": 0}
    for row in verified_rows(labels, LABELS_SHA256):
        if row["pair_id"] in predictions:
            predicted = predictions[row["pair_id"]]
            positive = row["final_pair_has_conflict"] == "yes"
            outcome = {(True, True): "tp", (True, False): "fp",
                       (False, True): "fn", (False, False): "tn"}[predicted, positive]
            counts[outcome] += 1
    if sum(counts.values()) != len(predictions):
        raise ValueError("Incomplete development labels")
    return {
        "split": "development",
        "pairs": len(predictions),
        "repositories": len(repositories),
        "flagged_pairs": sum(predictions.values()),
        "gold_positive_pairs": counts["tp"] + counts["fn"],
        **counts,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True,
                        help="development.csv from the replication package's input reconstruction")
    parser.add_argument("--labels", type=Path, required=True,
                        help="data/release/generated/labels/gold_pair_conflicts.csv from the release")
    args = parser.parse_args()
    try:
        result = evaluate(args.manifest, args.labels)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
