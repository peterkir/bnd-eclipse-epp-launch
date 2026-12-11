---
name: add-eclipse-epp-release
description: >
  Add a new Eclipse simultaneous release (e.g. 2026-12) to this repository: create the release folder
  epp.<release> with bnd launch files for every EPP package from the EPP and SimRel p2 metadata, regenerate
  the indexes, resolve, document. Use when a new EPP/SimRel release or its packages should be launched with bnd.
---

# add-eclipse-epp-release

Argument: the release, e.g. `2026-12`. Result: `epp.<release>/` next to the existing release folders, with
`shared/` and one folder per EPP package (`java`, `jee`, ...), each launchable on win32, linux and macosx.

## Why only p2 metadata

No installed product is needed. Everything an installation has comes from two p2 repositories:

| Repository | Gives |
|---|---|
| `technology/epp/packages/<release>` | product IUs `epp.package.<id>`: root features, extra bundles (`slf4j.simple`), Java version; tooling units `toolingepp.package.<id>.ini\|config.<ws>.<os>.<arch>`: `eclipse.ini`, `config.ini`. Its artifacts are only the branding features/bundles and the native launchers. |
| `releases/<release>` (SimRel composite, contains the EPP repository as a child) | all bundles and features, units adding VM arguments (`org.eclipse.jdt.core`, `org.eclipse.linuxtools.docker.feature`) |

The bundles p2 installs outside the feature model (`p2.inf`, optional requirements) and the start levels are
handled once in `shared/eclipse.shared.bndrun`; with them `java` 2026-09 matched the `bundles.info` of the
installed package exactly.

## Steps

Run from the repository root in Git Bash (or Linux/macOS bash) with `JAVA_HOME` (the Java of the release) and
`BND_JAR` (bnd 7.6.0-SNAPSHOT or newer) set:

```bash
bash .github/skills/add-eclipse-epp-release/scripts/add-epp-release.sh <release>
```

The script runs the steps `generate`, `index`, `resolve`, `vmargs`, `docs` (see its header); restart at a step
with `-s <step>`, regenerate an existing folder with `-f`. Done when it ends without error.

1. **Check the generate output.** It prints the EPP and SimRel child repositories and, per package, the number of
   features, extra bundles and VM argument units. A package that is new or gone compared with the previous
   release needs a line in the README table (`## Packages`) and the CI `package` axis in
   `.github/workflows/ci.yml`. Done when every package of the EPP repository has a folder.
2. **Fix failing resolves.** Rerun a failing platform once (`-s resolve`): resolves of 2026-12 that ran in
   parallel failed now and then with a uses constraint violation that a rerun did not show. A failure that
   stays shows the missing requirement in `<product>/resolve-<os>.log`. A root feature
   whose `<requires><import>` cannot be satisfied (p2 tolerates it, bnd does not) goes into
   `EXCLUDED_FEATURES` of `scripts/add_epp_release.py` with the reason; then rerun with `-f -s generate`.
   A bundle of another platform in `-runbundles` goes into the `-runbundles+` decorator of
   `shared/eclipse.shared.bndrun` or `platform.foreign` of the platform file. Done when all 30 launch files
   resolve.
3. **Verify.** For every launch file `bash ../bnd.sh resolve resolve -x <p>/<p>.<os>.bndrun` from the release
   folder passes. Launch at least `java` on this machine (`bash ../bnd.sh run java/java.<os>.bndrun`): the window
   `workspace - Eclipse IDE` appears and `java/workspace/.metadata/.log` has no `!ENTRY ... 4` entries. Record
   what was verified in `epp.<release>/verified.json` (format in `scripts/gen_product_readme.py`) and rerun
   `-s docs`. Done when the checks pass and the READMEs state what was verified.
4. **Update the repository README**: the release list at the top and anything that names the newest release.
   Done when `grep -n <previous release> README.md` only shows intended mentions.

## Files

- `scripts/add-epp-release.sh`: the steps above.
- `scripts/add_epp_release.py`: reads the metadata, writes `shared/` (copied from the previous release, release
  name replaced, common features, `-runee`, `vmargs.common` recomputed), the product folders and `metadata.json`.
- `scripts/gen_product_readme.py`: `<product>/README.md` from `metadata.json` and `verified.json`.
