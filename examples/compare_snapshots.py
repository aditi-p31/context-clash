"""Try two isolated snapshot comparisons without GitHub, Git or npm."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
ACTION = HERE.parent


def trial(grouped=False):
    with tempfile.TemporaryDirectory() as td:
        runner = Path(td).resolve()
        workspace = runner / "workspace"
        if grouped:
            # Keep an existing Linux example, then introduce an explicit
            # Windows conflict for the same command on the proposal only.
            sample = "## Linux\n```sh\nnpm ci\n```\n"
            ban = "## Linux\nNever run `npm ci`.\n## Windows\nNever run `npm ci`.\n"
            for name in ("base", "proposed"):
                folder = workspace / name
                folder.mkdir(parents=True)
                extra = "## Windows\nRun `npm ci`.\n" if name == "proposed" else ""
                (folder / "AGENTS.md").write_text(sample + extra, encoding="utf-8")
                (folder / "CLAUDE.md").write_text(ban, encoding="utf-8")
        else:
            # The existing example contains two issues, one in the command names
            # and one in the Node.js versions. Restore the old alias on the base.
            for folder in ("base", "proposed"):
                shutil.copytree(HERE / "change-review", workspace / folder)
            path = workspace / "base" / "package.json"
            manifest = json.loads(path.read_text(encoding="utf-8"))
            manifest["scripts"]["ui-test"] = manifest["scripts"]["test:ui"]
            path.write_text(json.dumps(manifest), encoding="utf-8")

        report = runner / "summary"
        counts = runner / "output"
        report.touch()
        counts.touch()
        env = dict(os.environ, GITHUB_WORKSPACE=str(workspace), CLASH_PROJECT_PATH="proposed",
                   CLASH_BASE_PATH="base", CLASH_FAIL_ON="never", GITHUB_STEP_SUMMARY=str(report),
                   GITHUB_OUTPUT=str(counts))
        subprocess.run([sys.executable, "-I", "-S", "-B", str(ACTION / "scripts" / "action_review.py")],
                       cwd=ACTION, env=env, check=True, timeout=30)
        values = dict(line.split("=", 1) for line in counts.read_text().splitlines())
        markdown = report.read_text(encoding="utf-8")
        print(markdown)
        expected = "`command-polarity`" if grouped else "`script-name`"
        if (values.get("comparison") != "compared" or values.get("candidates") != "1"
                or values.get("unchanged_candidates") != "1" or expected not in markdown
                or values.get("strong") != str(int(grouped))
                or (grouped and "`AGENTS.md:6`" not in markdown)):
            sys.exit("Unexpected comparison. Inspect the counts above.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grouped", action="store_true", help="find a new conflict behind an earlier example")
    trial(parser.parse_args().grouped)
