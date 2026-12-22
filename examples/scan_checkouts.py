"""Scan several local checkouts and write one table without guide text.

Each checkout gives one row in a CSV file and one line in a JSONL file. The
rows hold the tool version, the agents, counts, rule names and two digests of the inputs, so
that a reader with the same checkouts can repeat the scan and compare. One digest
covers the guides. The other covers each package.json that the command check
looked for, and the @ mentions that were followed when one agent was selected.
The JSONL file also names each package.json and gives it its own digest. A word
after an @ can be anything, so the files hold only two counts for the mentions
and no name or digest of a single one. Nothing is cloned or run.
"""

import argparse
import csv
import hashlib
import json
import os
import platform
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import clash_agents
import clash_inputs
import context_clash_review as review
from clash_sarif import summary

COLUMNS = ("checkout", "tool_version", "agent_table", "agents", "python", "status", "guides", "pairs", "candidates",
           "strong", "coverage_notes", "limitations", "rules", "guides_sha256", "other_files", "mentions_read",
           "mentions_not_found", "other_files_sha256")


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Manifests(review.PackageEvidence):
    """The scanner's own manifest reader. It also keeps a digest of each file that it looked for."""

    def __init__(self, root):
        super().__init__(root)
        self.inputs = {}

    def scripts(self, folder):
        path = "/".join((*folder, "package.json"))
        if path not in self.inputs:
            self.inputs[path] = "not-read" if len(self.cache) >= 128 else self.state(path)
        return super().scripts(folder)

    def state(self, path):
        """Return the digest, or say that there is no file or that the scanner cannot read it."""
        target = self.root / path
        try:
            return digest(clash_inputs._read(target)[0])
        except (ValueError, OSError):
            return "unreadable" if os.path.lexists(str(target)) else "absent"


def lines(entries):
    """One line for each file in path order, so that the order of a scan does not matter."""
    return "".join(f"{value}  {path}\n" for path, value in sorted(entries))


def scan(folder, label, selected=()):
    row = dict.fromkeys(COLUMNS, "")
    row.update(checkout=label, tool_version=review.VERSION, agent_table=clash_agents.VERIFIED,
               agents=" ".join(selected) or "all", python=platform.python_version())
    readers = []

    def evidence(root):
        readers.append(Manifests(root))
        return readers[-1]

    known, review.PackageEvidence = review.PackageEvidence, evidence
    try:
        documents, skipped = clash_inputs.load_project(folder)
        report = review.scan_documents(documents, skipped, root=folder)
    except (OSError, ValueError):
        # An error message can hold a private path.
        row["status"] = "unreadable"
        return row, [], []
    finally:
        review.PackageEvidence = known
    candidates = report["candidates"]
    agents = clash_agents.guide_agents(documents, selected)
    guides = [{"path": path, "sha256": digest(documents[path]), "agents": agents[path]} for path in sorted(documents)]
    others = sorted({path: state for reader in readers for path, state in reader.inputs.items()}.items())
    mentions, counts = [], (0, 0)
    if len(selected) == 1:
        # What one agent loads can depend on files that its guides mention. The scan looked at the same ones.
        seen = {}
        clash_agents.unused_guides(selected[0], documents, folder, seen)
        states = [state for state, _ in seen.values()]
        counts = states.count("read"), states.count("absent")
        if "not-read" in states:
            # Past the limit, the files that were read can differ from run to run.
            seen, counts = {".": ("not-read", "")}, ("", "")
        # The guides and the files that were read decide which targets are absent, so the count is enough for these.
        mentions = [(path, digest(text) if state == "read" else state) for path, (state, text) in seen.items()
                    if state != "absent"]
    row.update(status=report["status"], guides=len(documents), pairs=report["pairs_reviewed"],
               candidates=len(candidates), strong=sum(c["confidence"] == "strong" for c in candidates),
               coverage_notes=len(report["coverage_notes"]), limitations=len(report["skipped"]),
               rules=summary(c["rule"] for c in candidates),
               guides_sha256=digest(lines((g["path"], g["sha256"]) for g in guides)),
               other_files=len(others), mentions_read=counts[0], mentions_not_found=counts[1],
               other_files_sha256=digest(lines(others) + lines(mentions)) if others or mentions else "")
    return row, guides, [{"path": path, "sha256": state} for path, state in others]


def cell(value):
    """Keep a spreadsheet from reading a folder name as a formula."""
    if isinstance(value, dict):
        return " ".join(f"{rule}={count}" for rule, count in value.items())
    return "'" + value if isinstance(value, str) and value[:1] in "=+-@" and value else value


def main(argv=None):
    parser = argparse.ArgumentParser(description="Scan local checkouts into one table without guide text.")
    parser.add_argument("checkouts", nargs="+", type=Path, help="local project folders")
    parser.add_argument("--csv", type=Path, required=True, metavar="FILE", help="new table file")
    parser.add_argument("--jsonl", type=Path, required=True, metavar="FILE", help="new file with guide digests")
    parser.add_argument("--agents", metavar="LIST", help="read only the guides of these agents")
    args = parser.parse_args(argv)
    labels = [folder.resolve().name for folder in args.checkouts]
    if len(set(labels)) != len(labels) or not all(label and label.isprintable() for label in labels):
        parser.error("Each checkout needs its own printable folder name.")
    try:
        selected = clash_agents.parse_agents(args.agents) if args.agents is not None else ()
    except ValueError as error:
        parser.error(str(error))
    if args.csv == args.jsonl or any(os.path.lexists(str(path)) for path in (args.csv, args.jsonl)):
        parser.error("Choose two new output files.")
    with clash_agents.reading(selected):
        rows = [scan(folder, label, selected) for folder, label in zip(args.checkouts, labels)]
    with open(args.csv, "x", encoding="utf-8", newline="") as stream:
        table = csv.writer(stream, lineterminator="\n")
        table.writerow(COLUMNS)
        table.writerows([cell(row[name]) for name in COLUMNS] for row, *_ in rows)
    with open(args.jsonl, "x", encoding="utf-8", newline="\n") as stream:
        for row, guides, others in rows:
            stream.write(json.dumps(dict(row, selected_agents=list(selected), files=guides,
                                         other_files_read=others)) + "\n")
    print(f"Scanned {len(rows)} checkouts. Complete: {sum(row['status'] == 'complete' for row, *_ in rows)}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
