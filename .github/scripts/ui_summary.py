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
    "the workspace was not initialized, or a `BundleException` occurred. Any severity-4 "
    "entries in `.metadata/.log` are noted alongside the status.\n"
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
            )
            log_errors = r.get("log_errors", 0)
            if ok:
                status = f"PASS ({log_errors} log err)" if log_errors > 0 else "PASS"
            else:
                reasons = []
                if r.get("ui_rc") != 0:
                    reasons.append("no UI")
                if not r.get("workspace_initialized"):
                    reasons.append("no workspace")
                if r.get("bundle_exceptions", 0) > 0:
                    reasons.append(f"{r['bundle_exceptions']} BundleEx")
                if log_errors > 0:
                    reasons.append(f"{log_errors} log err")
                status = f"FAIL ({', '.join(reasons)})" if reasons else "FAIL"
            line += f" {r.get('ui_s', -1)} | {status} |"
        print(line)
