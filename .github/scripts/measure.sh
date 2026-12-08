#!/usr/bin/env bash
# Measures one launch file: resolve (with drift check, via resolve.sh), verify, headless launch.
# usage: measure.sh <package> <macosx|win32|linux> <result.json>
# Run in eclipse.products (bnd only resolves reliably from there) with JAVA_HOME and BND_JAR set. Fails on verify/launch errors.
set -uo pipefail

pkg=$1; os=$2; out=$3
f=$pkg.$os.bndrun
PY=$(command -v python3 || command -v python)
now() { date +%s%N; }
secs() { awk -v a="$1" -v b="$2" 'BEGIN { printf "%.1f", (b - a) / 1e9 }'; }

rm -f resolve-result.tsv
RESOLVE_RESULT_FILE=resolve-result.tsv ../resolve.sh "$os" "$pkg"; true
IFS=$'\t' read -r _ _ rc_resolve resolve_s drift < resolve-result.tsv
rc_resolve=${rc_resolve:-1}; resolve_s=${resolve_s:--1}; drift=${drift:-0}
t1=$(now)
../bnd.sh resolve resolve -x "$os/$f" > "verify.log" 2>&1; rc_verify=$?; t2=$(now)

port=5601
probe=$os/_probe.$pkg.bndrun
printf -- '-include: ${.}/%s\n-runproperties.probe: eclipse.ignoreApp=true,osgi.console=127.0.0.1:%s,eclipse.consoleLog=true\n' "$f" "$port" > "$probe"
t3=$(now)
../bnd.sh run "$probe" < /dev/null > launch.log 2>&1 &
bp=$!
launch=$("$PY" ../.github/scripts/wait_port.py "$port" 300)
rc_launch=$?
t4=$(now)

kill "$bp" 2>/dev/null
case "$(uname -s)" in
	MINGW*|MSYS*|CYGWIN*) taskkill //F //IM java.exe //T > /dev/null 2>&1 ;;
	*) pkill -f launcher.properties 2>/dev/null ;;
esac
rm -f "$probe"

exceptions=$(grep -c 'BundleException' launch.log)
bundles=$(grep -c "version='\[" "$os/$f")

cat > "$out" <<EOF
{"package":"$pkg","os":"$os","resolve_rc":$rc_resolve,"resolve_s":$resolve_s,"drift":$drift,"verify_rc":$rc_verify,"verify_s":$(secs "$t1" "$t2"),"launch_rc":$rc_launch,"launch_s":${launch:--1},"bundle_exceptions":$exceptions,"runbundles":$bundles}
EOF
cat "$out"

[ "$rc_resolve" -eq 0 ] && [ "$drift" -eq 0 ] && [ "$rc_verify" -eq 0 ] && [ "$rc_launch" -eq 0 ] && [ "$exceptions" -eq 0 ]
