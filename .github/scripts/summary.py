"""Aggregates the per-job result.json files into a Markdown table (stdout)."""
import glob
import json
import sys

PLATFORMS = ["linux", "win32", "macosx"]
rows = {}
for path in glob.glob(sys.argv[1] + "/**/*.json", recursive=True):
    with open(path, encoding="utf-8") as f:
        r = json.load(f)
    rows.setdefault(r["package"], {})[r["os"]] = r

print("## Resolve and launch time per package and platform\n")
print("Seconds, wall clock, one run per cell on GitHub-hosted runners. *Verify cold* = `resolve -x` "
      "including artifact downloads, *warm* = second run from `.cache`, *Launch* = `bnd run` until the "
      "Equinox console port accepts connections (headless, no UI). `FAIL` = verify or launch failed "
      "or a `BundleException` was logged.\n")
head = "| Package |"
sep = "|---|"
for p in PLATFORMS:
    head += f" {p} verify cold | {p} verify warm | {p} launch |"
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
        ok = r["verify_rc"] == 0 and r["verify_warm_rc"] == 0 and r["launch_rc"] == 0 and r["bundle_exceptions"] == 0
        cells = [r["verify_cold_s"], r["verify_warm_s"], r["launch_s"]]
        for i, c in enumerate(cells):
            sums[p][i] += c
        line += "".join(f" {c}{'' if ok else ' FAIL'} |" for c in cells)
    print(line)

line = "| **Sum** |"
for p in PLATFORMS:
    line += "".join(f" **{s:.1f}** |" for s in sums[p])
print(line)
