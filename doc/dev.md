# Development notes

## Measurements: resolve and launch time per platform

Date: 2026-12-07. One run per cell, wall clock in seconds, all artifacts already in `.cache`
(no downloads).

| | win32 | linux |
|---|---|---|
| OS | Windows 11 x86_64, 24 logical CPUs | WSL2 Ubuntu 24.04, 6 logical CPUs, repository copy on ext4 |
| JDK | Temurin 25 | Temurin 25.0.5.1 |
| bnd | 7.6.0-SNAPSHOT | 7.6.0-SNAPSHOT |

Definitions:

* **Resolve**: `bnd.sh resolve resolve -W <pkg>/<pkg>.<os>.bndrun` (via `resolve.sh`)
* **Verify**: `bnd.sh resolve resolve -x <pkg>/<pkg>.<os>.bndrun`
* **Launch**: `bnd.sh run` with `eclipse.ignoreApp=true` and `osgi.console=<port>` until the
  Equinox console port accepts connections (framework started, bundles activated, no UI).
  `BundleException` count in the log: 0 for all 20 launches.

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

Notes:

* Resolve and verify take about the same on both platforms.
* Linux launches are about 5x faster than Windows, probably Defender and the slower file system.
* The workbench UI was not started on win32 or linux.
* WSL had no proxy access (HTTP 407), so the linux jars came from a Windows launch and the
  `.cache` directory was copied into the WSL repository copy.

## CI measurements

The CI workflow (`.github/workflows/ci.yml`) repeats the measurement on GitHub-hosted runners (linux, win32, macosx) for every release folder, product and platform: `resolve.sh` (resolve plus drift check against the stored `-runbundles`), `resolve -x` and a headless launch. The result table is published in the summary of each run. The tables above were measured locally and are not comparable with the runner numbers.

The UI launch workflow (`.github/workflows/ui-launch.yml`) dynamically discovers all `epp.*` release folders and their standalone `<product>.<os>.bndrun` files (via `.github/scripts/discover_bndruns.py`), launches each package to its Eclipse workbench UI on `ubuntu-latest` (Xvfb + Openbox), `windows-latest` and `macos-latest` (via `.github/scripts/verify_ui_launch.py`), checks for `BundleException` and workspace `.metadata/.log` errors, uploads a UI screenshot, and publishes a summary table (via `.github/scripts/ui_summary.py`).

Check a platform locally with `./resolve.sh [-r <release>] [os] [product...]`, see the README.

## Launching an installed product through bnd and applaunch

`installed/install2bndrun.sh [-r] <eclipse-dir> [name]` generates `installed/<name>/<name>.bndrun` for
an existing Eclipse installation (tried with `eclipse-java-2026-06-R-win32-x86_64`, Java package,
win32). `org.bndtools.applaunch` (jar copied to `installed/applaunch`) runs the Eclipse application
on bnd's main thread and processes the program arguments like the Equinox launcher.

* `-runprogramargs`: the arguments of `eclipse.ini` without what only the native launcher uses
  (`-startup`, `--launcher.*`), plus `-os/-ws/-arch`; `-vmargs` and the VM arguments follow, as the
  launcher passes them. The VM arguments are also `-runvm`. `config.ini` properties go to
  `-runproperties`. bnd runs on the JRE of the installation (`JAVA_HOME`).
* `-runbundles`: all bundles of `bundles.info`, each with `startlevel` = level of `bundles.info` + 1;
  `org.bndtools.applaunch` has level 1 and starts first. bnd then starts bundles at level 7. Directory
  shaped bundles are jarred into `generated/dirs`, the 170 MB JRE bundle is left out. bnd starts every
  bundle, the product only the ones marked `true` in `bundles.info` (8 of 585), the rest activates lazily.
* `<name>.resolve.bndrun` requires all bundles with the machine capabilities (`eclipse.platform`
  win32/win32/x86_64, `JavaSE-21`) and lets bnd resolve; `-r` runs it. bnd only finds bndruns given
  with their folder, from a folder that has a `bnd.bnd`.

### Findings

The launch reaches `LauncherTracker`, but `org.eclipse.ui.ide.workbench` is not found in the registry and
no window appears. This is not a bnd or applaunch problem, the installation itself does not resolve:

* `bundles.info` contains **two versions of ASM** (9.9.1 and 9.10.1). `org.apache.aries.spifly.dynamic.bundle`
  needs `org.objectweb.asm.util` (only 9.10.1, which uses ASM 9.10.1) and `org.objectweb.asm.commons`
  (only 9.9.1, which uses ASM 9.9.1), so it can never get a consistent wiring: *uses constraint violation*.
  `org.jacoco.core` additionally needs ASM `[9.9,9.10)`.
* spifly provides the `osgi.serviceloader.processor` extender. Everything that needs it fails with it:
  `slf4j.api`, `ch.qos.logback.classic`, `com.github.weisj.jsvg`, then `org.eclipse.swt.svg`, and through the
  `eclipse.swt;image.format=svg` capability `jface`, `org.eclipse.ui`, `ui.ide`, `ui.ide.application`, ...
  bnd's resolver reports the same chain (44 bundles were excluded one by one before giving up).
* The native `eclipse.exe -clean` of the same installation shows the same *uses constraint violation*,
  prints 12 MB of unresolved-bundle reports and burns 1000+ s of CPU in the resolver. The log of the
  installation (`configuration/*.log`) has the violation too. The same happens in the bnd launch,
  where `Launcher.refresh` resolves all 585 bundles at once and needs several minutes before it gives up.
* Dropping the ASM 9.9.1 bundles and jacoco from the launch (`SKIP=...`) makes the refresh fast, but then
  spifly misses `asm.commons` and the chain above remains.

### Feature based resolve (epp.2026-09/java/java.win32.bndrun) against `bundles.info`

| | `bundles.info` (2026-06) | feature based (2026-09) |
|---|---:|---:|
| bundles / distinct names | 587 / 574 | 528 / 518 |
| names in both | 511 (70 with identical versions) | |
| only in this side | 63 | 7 |
| names with several versions | 13 | 10 |

* Only in the installation: Bndtools (`bndtools.*`, `org.bndtools.*`, `biz.aQute.*`) and PDE
  (`org.eclipse.pde.*`), added to the package after the fact; `org.eclipse.egit`, `org.eclipse.rcp`,
  `org.eclipse.nebula.*`, the JRE bundles, `org.osgi.annotation/namespace/service.*`. The
  `org.eclipse.osgi` framework and `org.eclipse.e4.ui.swt.win32` are in `bundles.info` but not in
  `-runbundles` (framework, fragment).
* Only in the feature based result: `jaxb-osgi` (installed as `com.sun.xml.bind`) and the
  `org.eclipse.cdt.core` fragments of other platforms (the all-platform system capability, see above).
* The feature based result has **one ASM (9.10.1)** for all five ASM bundles: the resolver picks one
  consistent wiring, so spifly and everything behind it resolves. The installation got two versions
  because p2 installs what each feature asks for and does not check the wiring against uses constraints.
* Versions differ for the other 441 common names, as expected between 2026-06 and 2026-09.

The next step is to resolve the installation's bundles with a consistent ASM, e.g. by the feature based
approach (here, with the Bndtools and PDE features added) instead of `bundles.info`.

### 2026-09: feature based launch with applaunch

`eclipse-java-2026-09-R` has one ASM (9.10.1), so the problem above is gone. Instead of generating a
bndrun from `bundles.info`, `epp.2026-09/java` launches like the installation with applaunch (see README,
"Launching like the installed packages"); afterwards all products were switched to it and the main-thread
bridge was removed. Compared with
`bundles.info` of the installation, the feature based `-runbundles` lacked `org.eclipse.pde.runtime`
(optional requirement in the `p2.inf` of `epp.package.common.feature`), `org.eclipse.cdt.core.win32`
(`p2.inf` of the terminal connectors), `org.eclipse.nebula.cwt`/`widgets.cdatetime` (optional
`Require-Bundle` of `emf.edit.ui`) and `org.eclipse.egit`/`org.eclipse.rcp` (bundles named like their
feature), and had the `org.eclipse.cdt.core` fragments of other platforms. After the change both sides
have the same bundles and versions, except the JRE bundles and the framework.

Findings while making the launch behave like `eclipse.exe`:

* `-include` lets the included file overwrite the properties of the including one, the product's
  `-runvm` was silently replaced by the shared one. `-include: ~<file>` keeps the including file's
  properties (`Processor.doIncludeFile` with `overwrite=false`, no namespaced copy), so every product
  includes `~eclipse.shared.bndrun`.
* `EclipseStarter` enables `osgi.compatibility.bootdelegation` and `osgi.framework.useSystemProperties`;
  started by bnd, Equinox enables neither, so p2 cannot load `org.xml.sax` and on macOS
  `org.eclipse.urischeme`'s `RegistrationMacOsX` throws a `NullPointerException` during workbench
  initialization because `System.getProperty("eclipse.home.location")` is `null`.
* Without `osgi.install.area` Equinox uses the folder of the framework jar in `.cache`, and Oomph writes
  a `configuration` folder relative to it into the product folder.
* `resolve -W` merges changed entries at the end of `-runbundles` while `resolve -x` compares the order;
  after a change of the `-runbundles+` decorator, empty `-runbundles` and write it again.
### eclipse.ini and config.ini of the other packages

There is no installation of the other packages on this machine; their `eclipse.ini` and `config.ini` come
from the p2 metadata. In `https://download.eclipse.org/technology/epp/packages/2026-09/202609031000/content.xml.xz`
the units `toolingepp.package.<id>.ini.<ws>.<os>.<arch>` (`addJvmArg`, `addProgramArg`) and
`...config...` (`setProgramProperty`) are the same for all packages except `-Dorg.slf4j.simpleLogger.defaultLogLevel=off`
(committers, cpp, embedcpp, modeling, php, scout) and the missing `eclipse.product` of embedcpp. The
tooling units `tooling<ws>.<os>.<arch><bundle>` carry the start levels (also for `slf4j.simple`). In the
SimRel `content.xml.xz` the units with launcher touchpoints are `org.eclipse.jdt.core` (`CompileCommand`,
all packages), `org.eclipse.linuxtools.docker.feature` (`--add-opens`, cpp and embedcpp),
`configure.logback.classic` (start level 2), `org.eclipse.mat.dtfj` and `org.eclipse.equinox.weaving.*`
(in no package).
### applaunch from Maven Central

`org.bndtools.applaunch` was first a jar built from bnd master and copied into `shared/applaunch`. It now comes from
Maven Central (`org.bndtools:org.bndtools.applaunch:7.5.0`, same classes as the snapshot) through a
`BndPomRepository` with `revision=<GAV>`. Findings:

* `-standalone` copies only `-plugin.*` keys raw into the synthetic workspace: macros such as `${.}` or a
  version property are evaluated there, not in the bndrun. The plugin therefore has the version written out and
  `location=.cache/pom-MavenCentral.xml`, which is relative to the folder bnd runs in (the release folder);
  without `location` the index lands in `<release>/cnf/cache`.
* The bundle version is `7.5.0.202611121014`; `version='[7.5.0,7.5.0]'` in `-runbundles` does not match it and
  the launcher silently starts without applaunch (no window). `[7.5.0,7.5.1)` matches.
* Several bnd processes started at the same time on a fresh checkout create `.cache/pom-MavenCentral.xml`
  concurrently; the first resolve of one of them may fail (`Failed to resolve`). A second run passes.

## Adding a release from the p2 metadata (2026-12)

`epp.2026-12` was created with the skill `.github/skills/add-eclipse-epp-release` instead of by hand.

* **EPP repository alone is not enough, an installed product is not needed.** The EPP repository
  (`technology/epp/packages/2026-12/202612031000`) has 92 artifacts: the `org.eclipse.epp.package.*`
  features and branding bundles and the native launchers. Its metadata has everything else an installation
  has: the product IUs `epp.package.<id>` (root features, `slf4j.simple`, `osgi.ee` JavaSE 25) and the
  tooling units with `eclipse.ini`/`config.ini` and start levels. The bundles come from SimRel; the SimRel
  composite `releases/<release>` lists the EPP repository as a child.
* **2026-12 compared with 2026-09:** the same ten packages with the same root features. New in every
  `eclipse.ini`: `--enable-native-access=ALL-UNNAMED`; `eclipse.buildId` 4.42.0.20261203-0334. Java stays 25.
  `org.apache.aries.spifly.dynamic.bundle` is no longer part of the packages.
* **VM arguments of other units.** p2 runs the touchpoints of every installed unit, also of bundles only
  pulled in by dependencies (`org.eclipse.jdt.core` in `php`). The generator therefore takes feature groups from
  the feature closure and bundles from the resolved launch files: it runs once before and once after the
  resolve (VM arguments do not change the resolve).
* **Regenerating 2026-09 with the generator** changed only comments, the order of the feature lists and the
  split of `vmargs.common`; all win32 launch files still pass `resolve -x`.
* **Index generation** takes about 2 minutes: the P2Repository plugin reads the p2 metadata, not the jars.
* **Flaky parallel resolves.** With three bnd processes resolving the same release at the same time,
  `committers` (linux) and `java` (win32) failed once each with a uses constraint violation; reruns passed
  (three in a row for `java`). The skill resolves one platform after the other.