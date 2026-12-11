"""Aggregates the per-job result.json files into a Markdown table (stdout)."""
import glob
import json
import sys

PLATFORMS = ["linux", "win32", "macosx"]
releases = {}
for path in glob.glob(sys.argv[1] + "/**/*.json", recursive=True):
    with open(path, encoding="utf-8") as f:
        r = json.load(f)
    releases.setdefault(r["release"], {}).setdefault(r["package"], {})[r["os"]] = r

print("## Resolve and launch time per package and platform\n")
print("Seconds, wall clock, one run per cell on GitHub-hosted runners. *Resolve* = `resolve -W` "
      "(includes artifact downloads), *Verify* = `resolve -x` on the stored result, *Launch* = `bnd run` until the "
      "Equinox console port accepts connections (headless, no UI). `FAIL` = resolve, verify or launch "
      "failed, the stored `-runbundles` differ from the resolution (drift) or a `BundleException` was logged.\n")
for release in sorted(releases):
    rows = releases[release]
    print(f"\n### {release}\n")
    head = "| Package |"
    sep = "|---|"
    for p in PLATFORMS:
        head += f" {p} resolve | {p} verify | {p} launch |"
        sep += "---:|---:|---:|"
    print(head)
    print(sep)

    sums = {p: [0.0, 0.0, 0.0] for p in PLATFORMS}
    for pkg in sorted(rows):
        line = f"| {pkg} |"
        for p in PLATFORMS:
            r = rows[pkg].get(p)
            if r is None:
                line += " n/a | n/a | n/a |"
                continue
            ok = (r["resolve_rc"] == 0 and r["drift"] == 0 and r["verify_rc"] == 0
                  and r["launch_rc"] == 0 and r["bundle_exceptions"] == 0)
            cells = [r["resolve_s"], r["verify_s"], r["launch_s"]]
            for i, c in enumerate(cells):
                sums[p][i] += c
            line += "".join(f" {c}{'' if ok else ' FAIL'} |" for c in cells)
        print(line)

    line = "| **Sum** |"
    for p in PLATFORMS:
        line += "".join(f" **{s:.1f}** |" for s in sums[p])
    print(line)
