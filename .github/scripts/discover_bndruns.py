"""Discovers standalone EPP .bndrun files across all epp.* release folders and emits a GitHub Actions matrix JSON."""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

RUNNERS = {
    "linux": "ubuntu-latest",
    "win32": "windows-latest",
    "macosx": "macos-latest",
}


def detect_java_version(release_dir: pathlib.Path) -> str:
    shared = release_dir / "shared" / "eclipse.shared.bndrun"
    if shared.is_file():
        m = re.search(r"^-runee:\s*JavaSE-(\d+)", shared.read_text(encoding="utf-8"), re.M)
        if m:
            return m.group(1)
    return "25"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", default="", help="Optional release folder filter (e.g. epp.2026-12)")
    parser.add_argument("--package", default="", help="Optional package filter (e.g. java)")
    parser.add_argument("--os", default="all", help="Optional OS filter: all | linux | win32 | macosx")
    args = parser.parse_args()

    root = pathlib.Path(__file__).resolve().parents[2]
    include = []

    for release_dir in sorted(p for p in root.glob("epp.*") if p.is_dir()):
        release = release_dir.name
        if args.release and release != args.release:
            continue
        java_version = detect_java_version(release_dir)

        for common in sorted(release_dir.glob("*/*.common.bndrun")):
            pkg = common.parent.name
            if args.package and pkg != args.package:
                continue
            for os_name, runner in RUNNERS.items():
                if args.os and args.os != "all" and os_name != args.os:
                    continue
                bndrun = common.parent / f"{pkg}.{os_name}.bndrun"
                if bndrun.is_file():
                    include.append({
                        "release": release,
                        "package": pkg,
                        "os": os_name,
                        "runner": runner,
                        "java_version": java_version,
                    })

    if not include:
        print("No matching standalone .bndrun files found.", file=sys.stderr)
        return 1

    print(json.dumps({"include": include}, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
