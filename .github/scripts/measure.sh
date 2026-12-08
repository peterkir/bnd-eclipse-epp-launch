#!/usr/bin/env bash
# Measures one launch file: cold verify (downloads), warm verify, headless launch.
# usage: measure.sh <package> <macosx|win32|linux> <result.json>
# Run in eclipse.products/<os> with JAVA_HOME and BND_JAR set. Fails on verify/launch errors.
set -uo pipefail

pkg=$1; os=$2; out=$3
f=$pkg.$os.bndrun
PY=$(command -v python3 || command -v python)
now() { date +%s%N; }
secs() { awk -v a="$1" -v b="$2" 'BEGIN { printf "%.1f", (b - a) / 1e9 }'; }

t0=$(now); ../../bnd.sh resolve resolve -x "$f" > "verify-cold.log" 2>&1; rc_cold=$?; t1=$(now)
../../bnd.sh resolve resolve -x "$f" > "verify-warm.log" 2>&1; rc_warm=$?; t2=$(now)

port=5601
probe=_probe.$pkg.$os.bndrun
printf -- '-include: ${.}/%s\n-runproperties.probe: eclipse.ignoreApp=true,osgi.console=127.0.0.1:%s,eclipse.consoleLog=true\n' "$f" "$port" > "$probe"
t3=$(now)
../../bnd.sh run "$probe" < /dev/null > launch.log 2>&1 &
bp=$!
launch=$("$PY" ../../.github/scripts/wait_port.py "$port" 300)
rc_launch=$?
t4=$(now)

kill "$bp" 2>/dev/null
case "$(uname -s)" in
	MINGW*|MSYS*|CYGWIN*) taskkill //F //IM java.exe //T > /dev/null 2>&1 ;;
	*) pkill -f launcher.properties 2>/dev/null ;;
esac
rm -f "$probe"

exceptions=$(grep -c 'BundleException' launch.log)
bundles=$(grep -c "version='\[" "$f")

cat > "$out" <<EOF
{"package":"$pkg","os":"$os","verify_rc":$rc_cold,"verify_cold_s":$(secs "$t0" "$t1"),"verify_warm_rc":$rc_warm,"verify_warm_s":$(secs "$t1" "$t2"),"launch_rc":$rc_launch,"launch_s":${launch:--1},"bundle_exceptions":$exceptions,"runbundles":$bundles}
EOF
cat "$out"

[ "$rc_cold" -eq 0 ] && [ "$rc_warm" -eq 0 ] && [ "$rc_launch" -eq 0 ] && [ "$exceptions" -eq 0 ]
