"""Fetch the 14 pinned public guide files for the optional paired-edit exercise."""

import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.request import HTTPRedirectHandler, build_opener

DIGEST = "e09584db40fcd309c8afd4287dae7c95d37b42fd2e23feffedc4fcdbd6566c0d"
LIMIT = 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch(root, manifest, client):
    if hashlib.sha256(manifest).hexdigest() != DIGEST:
        raise ValueError("Unexpected manifest. Use the file from the v0.3.0 tag.")
    if root.is_symlink():
        raise ValueError("Use a new directory or an existing directory without symlinks.")
    root.mkdir(parents=True, exist_ok=True)
    for case in json.loads(manifest):
        repo, commit = case["repository"], case["commit"]
        if not re.fullmatch(r"[\w-]+/[\w.-]+", repo) or repo.split("/")[1] in {".", ".."}:
            raise ValueError("Unexpected project name.")
        if not re.fullmatch("[a-f0-9]{40}", commit):
            raise ValueError("Expected a pinned revision.")
        folder = root
        for component in repo.split("/"):
            folder = folder / component
            if folder.is_symlink():
                raise ValueError("Unexpected link inside the destination.")
            folder.mkdir(exist_ok=True)
        for name, info in case["guides"].items():
            url = f"https://raw.githubusercontent.com/{repo}/{commit}/{name}"
            if name not in {"AGENTS.md", "CLAUDE.md"} or url != info["url"]:
                raise ValueError("Unexpected guide URL.")
            target = folder / name
            if target.is_symlink() or (target.exists() and not target.is_file()):
                raise ValueError("Expected an ordinary file.")
            existing = target.exists()
            with (target.open("rb") if existing else client.open(url, timeout=30)) as src:
                data = src.read(LIMIT + 1)
            if len(data) > LIMIT or hashlib.sha256(data).hexdigest() != info["sha256"]:
                raise ValueError(f"Content mismatch for {repo}/{name}. No file was replaced.")
            if not existing:
                with target.open("xb") as out:
                    out.write(data)
        print(f"Verified both guides for {repo}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        fetch(args.destination, Path(__file__).with_name("paired-guide-edits.json").read_bytes(),
              build_opener(NoRedirect))
    except (OSError, ValueError) as error:
        parser.exit(1, f"Could not verify guides: {error}\n")
