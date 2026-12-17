# bnd standalone launches for the Eclipse IDE packages

One `-standalone` bndrun per Eclipse IDE package and platform. Each bndrun resolves the
package's root features with the OSGi resolver and launches the IDE on the local JVM through
bnd's launcher, without an Eclipse installation. The launch behaves like the installed package:
same bundles, start levels, `eclipse.ini` and `config.ini`, with bnd's launcher and
[`org.bndtools.applaunch`](https://github.com/bndtools/bnd/tree/master/org.bndtools.applaunch) in place
of the Equinox launcher.

A *release* has its own folder (`epp.<release>`) and is self-contained, so several releases live
side by side. Available:

| Release | EPP / SimRel | Eclipse platform | Java |
|---|---|---|---|
| [`epp.2026-12`](epp.2026-12) | [2026-12](https://www.eclipse.org/downloads/packages/release/2026-12/r) | 4.42 | 25 |
| [`epp.2026-09`](epp.2026-09) | [2026-09](https://www.eclipse.org/downloads/packages/release/2026-09/r) | 4.41 | 25 |

A new release is added with the skill
[`add-eclipse-epp-release`](.github/skills/add-eclipse-epp-release/SKILL.md) (see "Another release").

```
bnd.sh                      bnd wrapper that lifts the JDK XML entity limits
resolve.sh                  re-resolves a platform, reports time and drift (also used by CI)
cnf/build.bnd               empty bnd workspace marker, the bndruns do not use it
epp.2026-12/                one release (the same layout for every release)
  metadata.json             what the add-eclipse-epp-release skill read from the p2 metadata
  verified.json             what was verified, shown in the product READMEs (optional)
  shared/                   everything the products of this release have in common
    eclipse.shared.bndrun   -standalone repositories, -runfw, common root features, applaunch,
                            start levels, extra bundles, EclipseStarter defaults
    platform.<os>.<arch>.bndrun  target platform (osgi.os/ws/arch, VM args), one per platform
    index/                  OSGi XML indexes of the p2 repositories (generated)
    regenerate-indexes.bndrun    rebuilds index/ from download.eclipse.org
  <product>/                one folder per product (java, jee, ...), all platforms
    README.md               design (diagrams) and use of the product, including WSL Ubuntu/Debian
    <product>.common.bndrun root features, eclipse.ini and config.ini of the product (not launchable)
    <product>.<os>.bndrun   launch file for macosx | win32 | linux: includes the common file and
                            ../shared/platform.<os>.<arch>.bndrun, carries the resolved -runbundles
    workspace/              IDE workspace of the launches (not versioned)
    generated/              install and configuration area of the launches (not versioned)
  .cache/                   downloaded bundles (not versioned)
```

`org.bndtools.applaunch` (the Equinox launcher replacement) comes from Maven Central
(`org.bndtools:org.bndtools.applaunch:7.5.0`) through a `BndPomRepository` in `eclipse.shared.bndrun`.

## Use in another workspace

Copy `epp.2026-09/shared` and the folders of the products you want (e.g. `epp.2026-09/java`) into
any directory, keeping them side by side. Nothing else is needed: all includes, the indexes and
the bundle cache (`.cache`, created next to `shared`) are relative to those folders. Launch with
the `bnd.sh` of this repository or any bnd with Eclipse feature support (see below). A second
release is added the same way: another folder with its own `shared` and product folders.

## Packages

Both releases have the same ten packages and the same root features (EPP 2026-09 and 2026-12). Every
product has three launch files: `<product>.macosx.bndrun`, `<product>.win32.bndrun` and
`<product>.linux.bndrun` in its folder. Links point to the newest release.

| Product | Package | Product id | Root features |
|---|---|---|---|
| [`java`](epp.2026-12/java/README.md) | Eclipse IDE for Java Developers | `org.eclipse.epp.package.java.product` | 18 + 10 |
| [`jee`](epp.2026-12/jee/README.md) | Eclipse IDE for Enterprise Java and Web Developers | `...jee.product` | 82 + 10 |
| [`committers`](epp.2026-12/committers/README.md) | Eclipse IDE for Eclipse Committers | `...committers.product` | 26 + 10 |
| [`cpp`](epp.2026-12/cpp/README.md) | Eclipse IDE for C/C++ Developers | `...cpp.product` | 38 + 10 |
| [`dsl`](epp.2026-12/dsl/README.md) | Eclipse DSL Tools | `...dsl.product` | 13 + 10 |
| [`rcp`](epp.2026-12/rcp/README.md) | Eclipse for RCP and RAP Developers | `...rcp.product` | 29 + 10 |
| [`modeling`](epp.2026-12/modeling/README.md) | Eclipse Modeling Tools | `...modeling.product` | 32 + 10 |
| [`php`](epp.2026-12/php/README.md) | Eclipse IDE for PHP Developers | `...php.product` | 17 + 10 |
| [`embedcpp`](epp.2026-12/embedcpp/README.md) | Eclipse IDE for Embedded C/C++ Developers | `...embedcpp.product` | 51 + 10 |
| [`scout`](epp.2026-12/scout/README.md) | Eclipse for Scout Developers | `...scout.product` | 18 + 10 |

The root features, product id, application (`org.eclipse.ui.ide.workbench`), JVM arguments
and the Java 25 requirement come from the p2 metadata of
`https://download.eclipse.org/technology/epp/packages/<release>/`: the `epp.package.<id>`
product IU lists the root features, the `toolingepp.package.<id>.config|ini.*` IUs carry
the launcher configuration. The 10 common root features are shared by all packages
(`shared/eclipse.shared.bndrun`): `org.eclipse.platform`, `egit`, `jgit`, `epp.mpc`,
`epp.package.common.feature`, `mylyn.wikitext.feature`, `oomph.setup`, `terminal.feature`,
`tm4e.feature`, `tm4e.language_pack.feature`.

`committers`, `cpp`, `modeling`, `php`, `embedcpp` and `scout` also install the bundle
`slf4j.simple` and set `-Dorg.slf4j.simpleLogger.defaultLogLevel=off`, as the installed
packages do. `cpp` and `embedcpp` get the `--add-opens` VM arguments of
`org.eclipse.linuxtools.docker.feature`.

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

A launch opens the IDE on its own workspace `<release>/<product>/workspace` (`osgi.instance.area`,
ignored by git) without a workspace dialog, so products and releases do not share a workspace.
`bnd run` stays in the foreground until the IDE is closed.

### Other platforms

Platforms are suffixes of the launch files. A launch file only contains
`-include: ${.}/<product>.common.bndrun, ${.}/../shared/platform.<os>.<arch>.bndrun` and the
platform specific `-runbundles`. For another platform (e.g. Intel macOS `macosx/cocoa/x86_64`)
add `shared/platform.<os>.<arch>.bndrun` with `osgi.os`/`osgi.ws`/`osgi.arch` (macOS needs
`-XstartOnFirstThread`), create `<product>/<product>.<suffix>.bndrun` including it and resolve
with `-W`.

### Another release

```bash
bash .github/skills/add-eclipse-epp-release/scripts/add-epp-release.sh 2027-03
```

The skill [`add-eclipse-epp-release`](.github/skills/add-eclipse-epp-release/SKILL.md) creates
`epp.<release>` from the p2 metadata alone, no installed product is needed:

* The EPP repository (`technology/epp/packages/<release>`) holds the product definitions: root
  features, extra bundles, Java version (product IUs `epp.package.<id>`), `eclipse.ini` and `config.ini`
  (tooling units). Its artifacts are only the branding features and bundles and the native launchers, so
  it cannot provide the bundles on its own.
* The SimRel composite (`releases/<release>`, which also contains the EPP repository) provides all bundles
  and the units that add VM arguments (`org.eclipse.jdt.core`, `org.eclipse.linuxtools.docker.feature`).

It copies `shared/` from the previous release, regenerates the indexes (`regenerate-indexes.bndrun`,
about 2 minutes: the P2Repository reads the p2 metadata, not the jars), resolves all launch files,
writes the product READMEs and adds the release to the CI matrix.

### Launching like the installed packages

Every product recreates its installed package (`eclipse-<product>-2026-09-R`) with bnd's launcher and
[`org.bndtools.applaunch`](https://github.com/bndtools/bnd/tree/master/org.bndtools.applaunch) in place
of the Equinox launcher (`eclipse.exe`, `org.eclipse.equinox.launcher`, simpleconfigurator).
`<product>.common.bndrun` includes `~../shared/eclipse.shared.bndrun`; the product README shows the
design with diagrams (e.g. [`java`](epp.2026-09/java/README.md)).

* **applaunch** (`org.bndtools:org.bndtools.applaunch:7.5.0` from Maven Central, cached in `~/.m2/repository`)
  is added to the resolved `-runbundles` with start level 1. bnd's launcher only starts the bundles and waits for a
  `main.thread` service; applaunch processes `-runprogramargs` like the Equinox launcher, provides the
  `ApplicationLauncher` that `EclipseStarter` provides in an installation, and runs the workbench on the
  JVM main thread.
* **Bundles**: the feature resolve plus the bundles p2 installs through `p2.inf` or optional requirements
  (`org.eclipse.pde.runtime`, `org.eclipse.cdt.core.<os>`, `org.eclipse.nebula.widgets.cdatetime`) and the
  branding bundles `org.eclipse.egit` and `org.eclipse.rcp`. The `-runbundles+` decorator drops the
  `org.eclipse.cdt.core` and SWT fragments of other platforms. For `java` the result has the same bundles and
  versions as `bundles.info` of `eclipse-java-2026-09-R`, except the bundled JRE and the framework.
* **Start levels**: `bundles.info` level + 1 for the bundles the installation starts early
  (simpleconfigurator 2; logback, spifly, scr, equinox.common, equinox.event, slf4j.simple 3), the default
  4 + 1 for the rest, framework start level 6 + 1. Level 1 belongs to applaunch, which has to see the
  program arguments before the application container starts.
* **eclipse.ini**: from the `toolingepp.package.<id>.ini.*` units of the EPP repository and the units that
  add VM arguments (`org.eclipse.jdt.core`, `epp.package.common.feature`, `linuxtools.docker.feature`).
  The VM arguments are `-runvm`; `-runprogramargs` carries what the native launcher passes to Java:
  `-os/-ws/-arch`, `-product`, `-showsplash`, `--launcher.appendVmargs`, `-vmargs` and the VM arguments.
* **config.ini**: `eclipse.application`, `eclipse.product`, `eclipse.buildId`, `osgi.bundles.defaultStartLevel`.
  The workspace is `osgi.instance.area=<product>/workspace` instead of a dialog (as `-data` would set it).
  `osgi.install.area` is `<product>/generated`, the configuration area (`-runstorage`, kept with `-runkeep`)
  is `<product>/generated/configuration-<os>` (one per platform, so Windows and WSL can share a checkout),
  as `eclipse/` and `eclipse/configuration` in the installation.
* **EclipseStarter defaults**: `osgi.compatibility.bootdelegation=true` (without it
  `org.eclipse.equinox.p2.repository` fails with `NoClassDefFoundError: org/xml/sax/SAXException`)
  and `osgi.framework.useSystemProperties=true` (without it `eclipse.home.location` is missing from
  `System.getProperties()` and `org.eclipse.urischeme`'s `RegistrationMacOsX` aborts workbench
  startup on macOS with a `NullPointerException`).
* **Precedence**: by default an included file overwrites the properties of the including one; with the
  [`~` prefix](https://bnd.bndtools.org/instructions/include.html#explanation-of--include-instruction) it
  does not, so the product's `-runvm`/`-runprogramargs`/`-runproperties` win over `eclipse.shared.bndrun`.
## Verified

With applaunch (current launch model), bnd 7.6.0-SNAPSHOT:

* All 30 launch files pass `resolve resolve -x` (written fresh with `-W`).
* Windows 11 x86_64, Temurin 25.0.3: every product (`<product>.win32.bndrun`) brought up its workbench
  window `<product> - Eclipse IDE` within 21-92 s with no error or warning entries in the workspace log.
* WSL 2 Ubuntu 24.04 (WSLg), Temurin 25.0.5.1, checkout under `/mnt/c`: `java` and `cpp` brought up their
  workbench windows, no error entries. Debian 13: headless check of `java` (no GTK installed), 0
  `BundleException`, every bundle `ACTIV`, `STRTD` or `RSLVD`.
* macOS was not started.

The results below up to "Timing" were measured with the earlier launch model (a main-thread bridge on
the `-runpath` instead of applaunch, bnd's default start levels); the resolve and verify timings are
unaffected by the launcher.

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
* **`eclipse.platform` capability for all platforms, for the resolver only** (`-runprovidedcapabilities`
  in `eclipse.shared.bndrun`). A feature may `<requires>` the fragments of every platform (the terminal
  feature requires `org.eclipse.cdt.core.<os>.<arch>`, other features the SWT fragments), which the
  resolver treats as mandatory, so the resolver must see all platforms; the members of a feature are
  still selected by `osgi.os/ws/arch`. With `-runsystemcapabilities` the capability was also given to
  Equinox, which then resolved the fragments of all platforms: `cpp` and `scout` loaded the SWT cocoa
  fragment on Windows (`UnsatisfiedLinkError: no swt-cocoa`). The `-runbundles+` decorator drops the
  `org.eclipse.cdt.core` and SWT fragments of other platforms and, outside Windows,
  `org.eclipse.ecf.provider.filetransfer.httpclient5.win32` (`platform.foreign` in the platform files).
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
