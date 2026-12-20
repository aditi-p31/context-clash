"""Replay three package.json changes against the offline Context Clash checker."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def check(checker, folder, threshold):
    command = [sys.executable, "-ISB", str(checker), ".", "--format", "json", "--fail-on", threshold]
    run = subprocess.run(command, cwd=folder, stdout=subprocess.PIPE, timeout=30)
    if run.returncode not in (0, 1):
        sys.exit(f"Check failed with exit code {run.returncode}.")
    report = json.loads(run.stdout)
    if report["status"] != "complete" or report["pairs_reviewed"] != 1:
        sys.exit("Expected a complete scan of one pair.")
    return run.returncode, (len(report["candidates"]), len(report["matching_scripts"]))


def replay(checker):
    checker = checker.resolve()
    if not checker.is_file():
        sys.exit("Pass the path to a trusted context-clash-review.pyz.")
    with tempfile.TemporaryDirectory() as folder:
        project = Path(folder)
        (project / "AGENTS.md").write_text("Run `npm run test:ui`.\n", encoding="utf-8")
        (project / "CLAUDE.md").write_text("Run `npm run ui-test`.\n", encoding="utf-8")
        scripts = {}
        print("Case     Candidates  Matching scripts  Exit strong  Exit any")
        for case, name, body in [
            ("Missing", "test:ui", "playwright test"),
            ("Alias", "ui-test", "playwright test"),
            ("Hook", "preui-test", "node seed.js"),
        ]:
            scripts[name] = body
            (project / "package.json").write_text(json.dumps({"scripts": scripts}), encoding="utf-8")
            strong, counts = check(checker, folder, "strong")
            any_exit, other = check(checker, folder, "any")
            if counts != other:
                sys.exit(f"{case} returned inconsistent counts between thresholds.")
            count, matches = counts
            print(f"{case:<9}{count:<12}{matches:<18}{strong:<13}{any_exit}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checker", type=Path, help="path to a trusted context-clash-review.pyz")
    replay(parser.parse_args().checker)
