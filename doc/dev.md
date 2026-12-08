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