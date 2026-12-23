"""Advisory local review. Keep all repository text out of commit logs."""

import sys
from pathlib import Path

from clash_inputs import load_project
from context_clash_review import scan_documents


def main():
    root = Path(".")
    try:
        documents, skipped = load_project(root)
        report = scan_documents(documents, skipped, root=root)
    except Exception:  # noqa: BLE001 - never expose input text in a hook traceback
        # Even an exception message can quote a private path or instruction.
        print("Context Clash could not run. Retry in a private terminal.", file=sys.stderr)
        return 2

    candidates = report["candidates"]
    coverage_notes = len(report["coverage_notes"])
    strong = sum(item["confidence"] == "strong" for item in candidates)
    print(f"Context Clash {report['status']}. Guides read: {len(documents)}. "
          f"Pairs compared: {report['pairs_reviewed']}. Candidates: {len(candidates)} "
          f"({strong} strong). Coverage notes: {coverage_notes}. Scan limitations: {len(report['skipped'])}.")
    print("The hook checks five guide families. For details across all supported guides, "
          "run 'context-clash .' in a private terminal.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
