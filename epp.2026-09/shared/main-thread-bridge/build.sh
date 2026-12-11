#!/usr/bin/env bash
# Builds main-thread-bridge.jar (the Embedded-Activator for bnd's launcher) with javac.
# Needs a JDK 17+ and the org.eclipse.osgi jar (in ../../.cache after a resolve or launch,
# or set OSGI_JAR).
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
OSGI_JAR=${OSGI_JAR:-$(ls "$here"/../../.cache/*/org.eclipse.osgi-3.*.jar | tail -n 1)}
out=$(mktemp -d)
javac --release 17 -cp "$OSGI_JAR" -d "$out" "$here"/src/epp/launcher/MainThreadBridge.java
printf 'Manifest-Version: 1.0\nEmbedded-Activator: epp.launcher.MainThreadBridge\n' > "$out/MANIFEST.MF"
jar --create --file "$here/main-thread-bridge.jar" --manifest "$out/MANIFEST.MF" -C "$out" epp
rm -rf "$out"
echo "built $here/main-thread-bridge.jar"
