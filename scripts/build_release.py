"""Build the standalone Python zipapp from the two public runtime modules."""

import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new .pyz file")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    modules = {name: (root / name).read_bytes()
               for name in ("context_clash_review.py", "review_packet.py", "LICENSE")}
    modules["__main__.py"] = b"from context_clash_review import main\nraise SystemExit(main())\n"
    with ZipFile(args.output, "x") as out:
        for name, data in modules.items():
            entry = ZipInfo(name, (2026, 12, 4, 0, 0, 0))
            entry.external_attr = 0o100644 << 16
            out.writestr(entry, data, compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    main()
