#!/usr/bin/env bash
# Re-resolves the launch files of one platform and reports time and drift.
#
#   ./resolve.sh [-w] [-r release] [os] [product...]
#
#   -r release  release folder, e.g. epp.2026-09 (default: the newest epp.* folder)
#   os          macosx | win32 | linux (default: the platform of this machine)
#   product     product folders of the release (default: all)
#   -w          keep the new -runbundles in the files (default: resolve, report, restore)
#
# Needs JAVA_HOME (optional) and BND_JAR as described in README.md. Exit status is 1 if a
# resolve failed or, without -w, if the stored -runbundles differ from the resolution
# (drift). With RESOLVE_RESULT_FILE set, one line per launch file is appended:
# <product>\t<os>\t<rc>\t<seconds>\t<changed 0|1>
set -uo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
keep=0
release=
while getopts "wr:" opt; do
	case $opt in
		w) keep=1 ;;
		r) release=$OPTARG ;;
		*) exit 2 ;;
	esac
done
shift $((OPTIND - 1))

if [[ -z "$release" ]]; then
	release=$(cd "$root" && ls -d epp.* 2>/dev/null | sort | tail -n 1)
fi
rdir=$root/$release
[[ -d "$rdir" ]] || { echo "unknown release folder: $rdir" >&2; exit 2; }

case "$(uname -s)" in
	Darwin) default_os=macosx ;;
	MINGW*|MSYS*|CYGWIN*) default_os=win32 ;;
	*) default_os=linux ;;
esac
os=${1:-$default_os}
[[ $# -gt 0 ]] && shift
products=("$@")
if [[ ${#products[@]} -eq 0 ]]; then
	for c in "$rdir"/*/*.common.bndrun; do
		d=$(basename "$(dirname "$c")")
		products+=("$d")
	done
fi

now() { date +%s%N; }

status=0
printf '%-12s %-8s %8s  %s\n' product os seconds result
for p in "${products[@]}"; do
	dir=$rdir/$p
	f=$p.$os.bndrun
	[[ -f "$dir/$f" ]] || { echo "missing $dir/$f" >&2; status=1; continue; }
	cp "$dir/$f" "$dir/$f.orig"
	t0=$(now)
	# bnd only does work when started in the release folder
	(cd "$rdir" && "$root/bnd.sh" resolve resolve -W "$p/$f") > "$dir/resolve-$os.log" 2>&1
	rc=$?
	secs=$(awk -v a="$t0" -v b="$(now)" 'BEGIN { printf "%.1f", (b - a) / 1e9 }')
	changed=0
	cmp -s <(tr -d '\r' < "$dir/$f") <(tr -d '\r' < "$dir/$f.orig") || changed=1
	result=ok
	[[ $rc -ne 0 ]] && result="FAILED (rc=$rc, see $p/resolve-$os.log)"
	if [[ $rc -eq 0 && $changed -eq 1 ]]; then
		result="changed"
		[[ $keep -eq 0 ]] && result="DRIFT (stored -runbundles differ)"
	fi
	if [[ $keep -eq 0 && $changed -eq 1 ]]; then
		diff <(tr -d '\r' < "$dir/$f.orig") <(tr -d '\r' < "$dir/$f") > "$dir/resolve-$os.drift"
	fi
	if [[ $keep -eq 0 || $rc -ne 0 ]]; then mv -f "$dir/$f.orig" "$dir/$f"; else rm -f "$dir/$f.orig"; fi
	printf '%-12s %-8s %8s  %s\n' "$p" "$os" "$secs" "$result"
	[[ -n "${RESOLVE_RESULT_FILE:-}" ]] && printf '%s\t%s\t%s\t%s\t%s\n' "$p" "$os" "$rc" "$secs" "$changed" >> "$RESOLVE_RESULT_FILE"
	[[ $rc -ne 0 || ( $keep -eq 0 && $changed -eq 1 ) ]] && status=1
done
exit $status
