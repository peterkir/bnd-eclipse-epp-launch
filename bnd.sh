#!/usr/bin/env bash
# Runs bnd with the JDK XML entity limits lifted. The p2 indexes are single XML documents with
# hundreds of thousands of lines and exceed the default jdk.xml.maxGeneralEntitySizeLimit.
#
# BND_JAR  bnd jar to use. It needs Eclipse feature support in -runrequires (bnd master after
#          PR #7543); the released 7.3.0 does not have it. Defaults to `bnd` on the PATH.
set -euo pipefail

JAVA_BIN="java"
if [[ -n "${JAVA_HOME:-}" && -x "$JAVA_HOME/bin/java" ]]; then
	JAVA_BIN="$JAVA_HOME/bin/java"
fi

# Work around JDK installations whose lib/jspawnhelper lacks execute permission (posix_spawn fails).
JAVA_PATH="$(command -v "$JAVA_BIN" || true)"
if [[ -n "$JAVA_PATH" ]]; then
	JDK_HOME="$(cd "$(dirname "$JAVA_PATH")/.." 2>/dev/null && pwd || true)"
	if [[ -n "$JDK_HOME" && -f "$JDK_HOME/lib/jspawnhelper" && ! -x "$JDK_HOME/lib/jspawnhelper" ]]; then
		JAVA_TOOL_OPTIONS="${JAVA_TOOL_OPTIONS:-} -Djdk.lang.Process.launchMechanism=FORK"
	fi
fi

export JAVA_TOOL_OPTIONS="${JAVA_TOOL_OPTIONS:-} -Djdk.xml.maxGeneralEntitySizeLimit=0 -Djdk.xml.totalEntitySizeLimit=0"

if [[ -n "${BND_JAR:-}" ]]; then
	exec "$JAVA_BIN" -jar "$BND_JAR" "$@"
fi
exec bnd "$@"
