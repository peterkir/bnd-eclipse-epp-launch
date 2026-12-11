#!/usr/bin/env bash
# Adds the release folder epp.<release> with bnd launch files for every EPP package.
#
#   add-epp-release.sh [-f] [-s step] <release>     e.g. add-epp-release.sh 2026-12
#
#   -f       regenerate an existing release folder (keeps the resolved -runbundles)
#   -s step  start at a step: generate | index | resolve | vmargs | docs
#
# Steps (each needs the previous ones):
#   generate  epp.<release>/ from the p2 metadata of EPP and SimRel (add_epp_release.py)
#   index     shared/index/*.xml.gz from the p2 repositories (bnd P2Repository, ~2 min)
#   resolve   -runbundles of every <product>.<os>.bndrun, written fresh (resolve.sh -w)
#   vmargs    rerun generate: VM arguments of bundles that only the resolve shows (e.g. jdt.core)
#   docs      <product>/README.md (gen_product_readme.py), CI matrix entry
#
# Needs JAVA_HOME (Java of the release) and BND_JAR (bnd 7.6.0-SNAPSHOT or newer), see README.md.
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
repo=$(cd "$here/../../../.." && pwd)
force=; step=generate
while getopts "fs:" opt; do
	case $opt in
		f) force=--force ;;
		s) step=$OPTARG ;;
		*) exit 2 ;;
	esac
done
shift $((OPTIND - 1))
release=${1:?usage: add-epp-release.sh [-f] [-s step] <release>}
rel=epp.$release
oses=(win32 linux macosx)

# python3 in Git Bash may be the Windows Store stub
py=python3
"$py" -c '' 2> /dev/null || py=python

steps=(generate index resolve vmargs docs)
run=0
for s in "${steps[@]}"; do
	[[ $s == "$step" ]] && run=1
	[[ $run -eq 0 ]] && continue
	echo "== $s"
	case $s in
		generate)
			"$py" "$here/add_epp_release.py" "$release" --repo "$repo" $force
			;;
		index)
			(cd "$repo/$rel" && "$repo/bnd.sh" repo -w shared/regenerate-indexes.bndrun list > "$repo/$rel/regenerate-indexes.log" 2>&1)
			ls -l "$repo/$rel/shared/index"
			;;
		resolve)
			# fresh -runbundles: resolve -W keeps the order of existing entries, resolve -x compares it
			for f in "$repo/$rel"/*/*.bndrun; do
				[[ $f == *.common.bndrun ]] && continue
				sed -i '/^-runbundles:/,$d' "$f"
				printf -- '-runbundles:\n' >> "$f"
			done
			# one bnd at a time: parallel resolves of the same release failed now and then with uses
			# constraint violations that a rerun did not show
			status=0
			for os in "${oses[@]}"; do
				"$repo/resolve.sh" -w -r "$rel" "$os" || status=1
			done
			[[ $status -eq 0 ]] || { echo "resolve failed, see $rel/<product>/resolve-<os>.log; rerun once with -s resolve before changing anything" >&2; exit 1; }
			;;
		vmargs)
			"$py" "$here/add_epp_release.py" "$release" --repo "$repo" --force
			;;
		docs)
			"$py" "$here/gen_product_readme.py" "$repo/$rel"
			ci=$repo/.github/workflows/ci.yml
			if ! grep -q "release: \[.*$rel" "$ci"; then
				sed -i "s/^\(\s*release: \[.*\)\]/\1, $rel]/" "$ci"
			fi
			grep -n 'release: \[' "$ci"
			;;
	esac
done
