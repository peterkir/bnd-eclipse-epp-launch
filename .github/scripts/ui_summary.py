"""Aggregates per-job ui-result.json files into a Markdown table (stdout)."""
from __future__ import annotations

import glob
import json
import sys

PLATFORMS = ["linux", "win32", "macosx"]
releases: dict[str, dict[str, dict[str, dict]]] = {}
for path in glob.glob(sys.argv[1] + "/**/*.json", recursive=True):
    with open(path, encoding="utf-8") as f:
        r = json.load(f)
    releases.setdefault(r["release"], {}).setdefault(r["package"], {})[r["os"]] = r

print("## Standalone UI launch verification per release, package and platform\n")
print(
    "Wall-clock seconds from `bnd.sh run` until the Eclipse workbench UI window appeared "
    "(including artifact downloads). `FAIL` indicates the workbench window did not appear, "
    "the workspace was not initialized, a `BundleException` occurred, or a severity-4 error "
    "entry was logged in `.metadata/.log`.\n"
)

for release in sorted(releases):
    rows = releases[release]
    print(f"\n### {release}\n")
    head = "| Package |"
    sep = "|---|"
    for p in PLATFORMS:
        head += f" {p} UI (s) | {p} status |"
        sep += "---:|:---:|"
    print(head)
    print(sep)

    for pkg in sorted(rows):
        line = f"| {pkg} |"
        for p in PLATFORMS:
            r = rows[pkg].get(p)
            if r is None:
                line += " n/a | n/a |"
                continue
            ok = (
                r.get("ui_rc") == 0
                and r.get("workspace_initialized") is True
                and r.get("bundle_exceptions", 1) == 0
                and r.get("log_errors", 1) == 0
            )
            status = "PASS" if ok else "FAIL"
            if not ok:
                reasons = []
                if r.get("ui_rc") != 0:
                    reasons.append("no UI")
                if not r.get("workspace_initialized"):
                    reasons.append("no workspace")
                if r.get("bundle_exceptions", 0) > 0:
                    reasons.append(f"{r['bundle_exceptions']} BundleEx")
                if r.get("log_errors", 0) > 0:
                    reasons.append(f"{r['log_errors']} log err")
                if reasons:
                    status += f" ({', '.join(reasons)})"
            line += f" {r.get('ui_s', -1)} | {status} |"
        print(line)
