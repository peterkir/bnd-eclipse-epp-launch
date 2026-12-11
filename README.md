# bnd standalone launches for the Eclipse IDE packages

One `-standalone` bndrun per Eclipse IDE package and platform. Each bndrun resolves the
package's root features with the OSGi resolver and launches the IDE on the local JVM through
bnd's launcher, without an Eclipse installation.

A *release* has its own folder (`epp.<release>`) and is self-contained, so several releases live
side by side. Available: [`epp.2026-09`](epp.2026-09) (EPP
[2026-09](https://www.eclipse.org/downloads/packages/release/2026-09/r), Eclipse platform 4.41).

```
bnd.sh                      bnd wrapper that lifts the JDK XML entity limits
resolve.sh                  re-resolves a platform, reports time and drift (also used by CI)
cnf/build.bnd               empty bnd workspace marker, the bndruns do not use it
epp.2026-09/                one release
  shared/                   everything the products of this release have in common
    eclipse.shared.bndrun   -standalone repositories, -runfw, VM args, common root features
    platform.<os>.<arch>.bndrun  target platform (osgi.os/ws/arch, VM args), one per platform
    index/                  OSGi XML indexes of the p2 repositories (generated)
    regenerate-indexes.bndrun    rebuilds index/ from download.eclipse.org
    main-thread-bridge/     runpath jar that lets bnd's launcher start the workbench (source + build.sh)
  <product>/                one folder per product (java, jee, ...), all platforms
    <product>.common.bndrun root features of the product (platform independent, not launchable)
    <product>.<os>.bndrun   launch file for macosx | win32 | linux: includes the common file and
                            ../shared/platform.<os>.<arch>.bndrun, carries the resolved -runbundles
  .cache/                   downloaded bundles (not versioned)
```

## Use in another workspace

Copy `epp.2026-09/shared` and the folders of the products you want (e.g. `epp.2026-09/java`) into
any directory, keeping them side by side. Nothing else is needed: all includes, the indexes and
the bundle cache (`.cache`, created next to `shared`) are relative to those folders. Launch with
the `bnd.sh` of this repository or any bnd with Eclipse feature support (see below). A second
release is added the same way: another folder with its own `shared` and product folders.

## Packages (epp.2026-09)

Every product has three launch files: `<product>.macosx.bndrun`, `<product>.win32.bndrun` and
`<product>.linux.bndrun` in its folder.

| Product | Package | Product id | Root features |
|---|---|---|---|
| `java` | Eclipse IDE for Java Developers | `org.eclipse.epp.package.java.product` | 18 + 10 |
| `jee` | Eclipse IDE for Enterprise Java and Web Developers | `...jee.product` | 82 + 10 |
| `committers` | Eclipse IDE for Eclipse Committers | `...committers.product` | 26 + 10 |
| `cpp` | Eclipse IDE for C/C++ Developers | `...cpp.product` | 38 + 10 |
| `dsl` | Eclipse IDE for Java and DSL Developers | `...dsl.product` | 13 + 10 |
| `rcp` | Eclipse IDE for RCP and RAP Developers | `...rcp.product` | 29 + 10 |
| `modeling` | Eclipse Modeling Tools | `...modeling.product` | 32 + 10 |
| `php` | Eclipse IDE for PHP Developers | `...php.product` | 17 + 10 |
| `embedcpp` | Eclipse IDE for Embedded C/C++ Developers | `...embedcpp.product` | 51 + 10 |
| `scout` | Eclipse IDE for Scout Developers | `...scout.product` | 18 + 10 |

The root features, product id, application (`org.eclipse.ui.ide.workbench`), JVM arguments
and the Java 25 requirement come from the p2 metadata of
`https://download.eclipse.org/technology/epp/packages/2026-09/`: the `epp.package.<id>`
product IU lists the root features, the `toolingepp.package.<id>.config|ini.*` IUs carry
the launcher configuration. The 10 common root features are shared by all packages
(`shared/eclipse.shared.bndrun`): `org.eclipse.platform`, `egit`, `jgit`, `epp.mpc`,
`epp.package.common.feature`, `mylyn.wikitext.feature`, `oomph.setup`, `terminal.feature`,
`tm4e.feature`, `tm4e.language_pack.feature`.

`committers`, `cpp`, `modeling`, `php`, `embedcpp` and `scout` also install the bundle
`slf4j.simple` and set `-Dorg.slf4j.simpleLogger.defaultLogLevel=off`, as the installed
packages do.

## How the standalone mode is used

`shared/eclipse.shared.bndrun` starts with

```
-standalone: \
	${.}/index/simrel-2026-09.xml.gz;name=SimRel-2026-09;cache=${.}/../.cache/simrel-2026-09,\
	${.}/index/epp-2026-09.xml.gz;name=EPP-2026-09;cache=${.}/../.cache/epp-2026-09
```

`Run.createRun` sees `-standalone`, ignores any surrounding workspace and builds a synthetic
workspace (`WorkspaceLayout.STANDALONE`) whose only repositories are the two clauses, each an
`OSGiRepository`. Bundles are downloaded from download.eclipse.org on demand into the release's
`.cache/`. Because the repositories come from the file, the bndruns work wherever the folders
are, with or without `cnf/`.

The features are required with `bnd.identity;id=<feature>;type=org.eclipse.update.feature`
(macro `${feature;id}`); the resolver expands them into their plugins and included
features for the platform given by `osgi.os`/`osgi.ws`/`osgi.arch`.

## Use

bnd needs Eclipse feature support for `-runrequires`, which is in bnd master after PR #7543
(7.6.0-SNAPSHOT); the released 7.3.0 does not have it.

```bash
export JAVA_HOME=/path/to/jdk-25              # optional; defaults to `java` on PATH
export BND_JAR=/path/to/biz.aQute.bnd.jar     # or have a suitable `bnd` on the PATH
cd epp.2026-09

../bnd.sh run java/java.win32.bndrun                  # launch, uses the stored -runbundles
../bnd.sh resolve resolve -W java/java.win32.bndrun   # re-resolve and write -runbundles back
../bnd.sh resolve resolve -x java/java.win32.bndrun   # verify stored -runbundles match resolution
```

Run bnd from the release folder with the path of the launch file; bnd silently does nothing
(exit code 0, no work) when started inside a product folder.

To re-resolve all products of a platform and see time and drift against the stored `-runbundles`
use the script (also used by CI):

```bash
./resolve.sh                         # newest release, platform of this machine, restores the files
./resolve.sh win32 java php          # selected products of a platform
./resolve.sh -r epp.2026-09 -w linux # keep the new -runbundles
```

A launch should show the usual workspace dialog with
`~/eclipse-workspaces/bnd-standalone/<release>/<product>` as default workspace, so products and
releases do not share a workspace. `bnd run` stays in the foreground until the IDE is closed.

### Other platforms

Platforms are suffixes of the launch files. A launch file only contains
`-include: ${.}/<product>.common.bndrun, ${.}/../shared/platform.<os>.<arch>.bndrun` and the
platform specific `-runbundles`. For another platform (e.g. Intel macOS `macosx/cocoa/x86_64`)
add `shared/platform.<os>.<arch>.bndrun` with `osgi.os`/`osgi.ws`/`osgi.arch` (macOS needs
`-XstartOnFirstThread`), create `<product>/<product>.<suffix>.bndrun` including it and resolve
with `-W`.

### Another release

Create `epp.<release>` with a copy of `shared` and of the product folders of the previous one.
In `shared/regenerate-indexes.bndrun` change the urls and file names, adapt the `-standalone`
clauses in `shared/eclipse.shared.bndrun` and `-runee` / `-Dosgi.requiredJavaVersion` if needed,
run `./bnd.sh repo -w epp.<release>/shared/regenerate-indexes.bndrun list`, compare the product
definitions of the new EPP repository with the feature lists, re-resolve every launch file
(`./resolve.sh -w -r epp.<release> <os>` per platform), and add the release to the matrix in
`.github/workflows/ci.yml`.

### Why the main-thread bridge

bnd's launcher only starts the bundles and then waits for a `Callable` service with `main.thread=true`. The Eclipse application (`org.eclipse.ui.ide.workbench`) is handed by `org.eclipse.equinox.app` to an `ApplicationLauncher` service that normally only `EclipseStarter` provides, so without it no window ever appears. `shared/main-thread-bridge` provides both services through an `Embedded-Activator` on the `-runpath` (`version=file` is needed for a file path) and runs the application on the JVM main thread. Rebuild the jar with `shared/main-thread-bridge/build.sh` after changing the source.

## Verified

macOS aarch64: every bndrun passed `resolve resolve -x` (exact match against stored
`-runbundles`) and was started headless (`eclipse.ignoreApp=true`, Equinox/Gogo console `lb`) with
Temurin 25 (`25.0.5+8-LTS`): all bundles `Active`/`Starting`/`Resolved`, none `Installed`,
no `BundleException`, and no error or warning entries in the log. The Java package was also
started with the workbench (the IDE process came up on `java.version=25.0.5`); the other
packages were not started with the UI. After the split into common and platform files
`java.macosx.bndrun` still passes `resolve -x`.

Windows 11 x86_64 (Temurin 25, bnd 7.6.0-SNAPSHOT) and Linux x86_64 (WSL2 Ubuntu 24.04, Temurin
25.0.5.1, repository copy on the ext4 file system): every `*.win32.bndrun` and `*.linux.bndrun`
was resolved with `-W`, passes `resolve -x`, and starts headless
(`eclipse.ignoreApp=true`, `osgi.console=<port>`, `eclipse.consoleLog=true`) without any
`BundleException` in the log. The workbench UI was not started on these platforms.

### Timing

Seconds, wall clock, one run per cell, all artifacts already in `.cache` (no downloads), 6 (WSL) /
24 (Windows) logical CPUs. *Resolve* = `resolve resolve -W`, *Verify* = `resolve resolve -x`,
*Launch* = `bnd run` start until the Equinox console port accepts connections (framework started,
bundles activated; excludes UI). Windows has Defender and a slower file system, which is the
likely reason for the slower launches.

| Package | win32 Resolve | win32 Verify | win32 Launch | linux Resolve | linux Verify | linux Launch |
|---|---:|---:|---:|---:|---:|---:|
| java | 46 | 50 | 37.6 | 63 | 56 | 10.2 |
| jee | 110 | 110 | 66.9 | 114 | 93 | 13.6 |
| committers | 81 | 90 | 45.9 | 80 | 68 | 9.4 |
| cpp | 71 | 78 | 43.2 | 87 | 111 | 7.8 |
| dsl | 95 | 99 | 49.4 | 122 | 118 | 10.6 |
| rcp | 84 | 62 | 52.0 | 84 | 77 | 9.3 |
| modeling | 76 | 72 | 61.3 | 67 | 70 | 8.2 |
| php | 71 | 70 | 32.9 | 73 | 87 | 7.2 |
| embedcpp | 88 | 87 | 49.5 | 106 | 128 | 8.1 |
| scout | 82 | 82 | 43.3 | 95 | 93 | 7.2 |
| **Sum** | **804** | **800** | **482.0** | **891** | **901** | **91.6** |

## Deviations from the installed packages and workarounds

* **`org.eclipse.justj.epp`** (bundled JRE) is not part of the p2 repositories and not needed,
  bnd uses the local JVM.
* **JEE: Dali JPA tools left out.** `org.eclipse.jpt.jpa.feature` and
  `org.eclipse.jpt.jpa.eclipselink.feature` import `org.eclipse.datatools.*.feature` in version 2,
  SimRel provides 1.15.1. p2 accepts this, bnd's resolver treats the `<requires><import>` as
  mandatory and the resolve fails.
* **`eclipse.platform` capability for all platforms** (`eclipse.shared.bndrun`). A
  feature may `<requires>` the fragments of every platform (the terminal feature requires
  `org.eclipse.cdt.core.<os>.<arch>`), which the resolver treats as mandatory. The system therefore
  offers all platforms; the members of a feature are still selected by `osgi.os/ws/arch`.
  As a result a few fragments of other platforms are installed (`org.eclipse.cdt.core.linux.*`,
  `...win32.*`, `org.eclipse.ecf.provider.filetransfer.httpclient5.win32`). They are harmless.
* **Index based `-standalone` instead of p2 repositories.** With `P2Repository`, bundles that share
  id and version with a feature (`org.eclipse.jgit.ssh.apache`, `org.eclipse.jgit.http.apache`,
  `org.eclipse.jgit.gpg.bc`) are lost: `P2Indexer.versions()` returns no version, the launcher
  does not install them and `egit.core` cannot resolve. The `OSGiRepository` over the same
  index does not have the problem.
* **`bnd.sh`.** Reading the indexes fails on JDK 25 with `JAXP00010003` (entity larger than
  `jdk.xml.maxGeneralEntitySizeLimit`), so the wrapper sets `jdk.xml.maxGeneralEntitySizeLimit=0`
  and `jdk.xml.totalEntitySizeLimit=0`. It also honors `JAVA_HOME` and automatically adds
  `-Djdk.lang.Process.launchMechanism=FORK` if the selected JDK's `lib/jspawnhelper` lacks
  execute permission (which would otherwise cause `posix_spawn` failures when launching the
  child JVM).
