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
