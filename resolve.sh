#!/usr/bin/env bash
# Re-resolves the launch files of one platform and reports time and drift.
#
#   ./resolve.sh [-w] [os] [package...]
#
#   os       macosx | win32 | linux (default: the platform of this machine)
#   package  java jee committers cpp dsl rcp modeling php embedcpp scout (default: all)
#   -w       keep the new -runbundles in the files (default: resolve, report, restore)
#
# Needs JAVA_HOME (optional) and BND_JAR as described in README.md. Exit status is 1 if a
# resolve failed or, without -w, if the stored -runbundles differ from the resolution
# (drift). With RESOLVE_RESULT_FILE set, one line per launch file is appended:
# <package>\t<os>\t<rc>\t<seconds>\t<changed 0|1>
set -uo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
keep=0
if [[ "${1:-}" == "-w" ]]; then keep=1; shift; fi

case "$(uname -s)" in
	Darwin) default_os=macosx ;;
	MINGW*|MSYS*|CYGWIN*) default_os=win32 ;;
	*) default_os=linux ;;
esac
os=${1:-$default_os}
[[ $# -gt 0 ]] && shift
packages=("$@")
[[ ${#packages[@]} -eq 0 ]] && packages=(java jee committers cpp dsl rcp modeling php embedcpp scout)

dir=$root/eclipse.products/$os
[[ -d "$dir" ]] || { echo "unknown platform folder: $dir" >&2; exit 2; }
now() { date +%s%N; }

status=0
printf '%-12s %-8s %8s  %s\n' package os seconds result
for p in "${packages[@]}"; do
	f=$p.$os.bndrun
	cp "$dir/$f" "$dir/$f.orig"
	t0=$(now)
	(cd "$root/eclipse.products" && "$root/bnd.sh" resolve resolve -W "$os/$f") > "$dir/resolve-$p.log" 2>&1
	rc=$?
	secs=$(awk -v a="$t0" -v b="$(now)" 'BEGIN { printf "%.1f", (b - a) / 1e9 }')
	changed=0
	cmp -s <(tr -d '\r' < "$dir/$f") <(tr -d '\r' < "$dir/$f.orig") || changed=1
	result=ok
	[[ $rc -ne 0 ]] && result="FAILED (rc=$rc, see resolve-$p.log)"
	if [[ $rc -eq 0 && $changed -eq 1 ]]; then
		result="changed"
		[[ $keep -eq 0 ]] && result="DRIFT (stored -runbundles differ)"
	fi
	if [[ $keep -eq 0 && $changed -eq 1 ]]; then
		diff <(tr -d '\r' < "$dir/$f.orig") <(tr -d '\r' < "$dir/$f") > "$dir/resolve-$p.drift"
	fi
	if [[ $keep -eq 0 || $rc -ne 0 ]]; then mv -f "$dir/$f.orig" "$dir/$f"; else rm -f "$dir/$f.orig"; fi
	printf '%-12s %-8s %8s  %s\n' "$p" "$os" "$secs" "$result"
	[[ -n "${RESOLVE_RESULT_FILE:-}" ]] && printf '%s\t%s\t%s\t%s\t%s\n' "$p" "$os" "$rc" "$secs" "$changed" >> "$RESOLVE_RESULT_FILE"
	[[ $rc -ne 0 || ( $keep -eq 0 && $changed -eq 1 ) ]] && status=1
done
exit $status
