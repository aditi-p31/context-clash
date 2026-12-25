"""Build the offline zipapp from an explicit allowlist of runtime files."""

import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new .pyz file")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    modules = {name: (root / name).read_bytes()
               for name in ("context_clash_review.py", "clash_markdown.py", "clash_facts.py",
                            "clash_commands.py", "clash_compare.py", "clash_inputs.py", "clash_paths.py",
                            "clash_contrast.py", "clash_models.py", "clash_semantic.py",
                            "clash_policies.py", "clash_artifacts.py", "clash_changes.py",
                            "clash_generated.py", "clash_loading.py",
                            "review_packet.py", "clash_agents.py", "clash_sarif.py",
                            "clash_options.py", "clash_files.py", "LICENSE")}
    modules["__main__.py"] = b"from clash_options import run\nraise SystemExit(run())\n"
    with ZipFile(args.output, "x") as out:
        for name, data in modules.items():
            entry = ZipInfo(name, (2026, 12, 17, 0, 0, 0))
            entry.external_attr = 0o100644 << 16
            out.writestr(entry, data, compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    main()
