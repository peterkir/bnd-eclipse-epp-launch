#!/usr/bin/env bash
# Generates bndruns that launch an installed Eclipse product through bnd and
# org.bndtools.applaunch the way the Equinox launcher (eclipse.exe) would.
#
#   ./install2bndrun.sh [-r] <eclipse-dir> [name]
#
#   eclipse-dir  directory with eclipse.ini, plugins/ and configuration/
#                (its parent is accepted too when it contains an eclipse/ folder)
#   name         base name of the files (default: name of the parent folder)
#   -r           also resolve <name>.resolve.bndrun with bnd (takes minutes)
#
# Writes next to this script:
#   <name>/<name>.bndrun   launch file: all bundles of the installation as -runbundles with
#                          start levels, applaunch first, program and VM arguments of eclipse.ini
#   <name>/<name>.resolve.bndrun  same plus -runrequires of all bundles and the machine capabilities;
#                          `bnd resolve resolve -W` writes the resolved -runbundles into it
#   <name>/generated/      indexes of the plugins and of the directory shaped bundles (jarred)
#
# Launch (from this folder, with the JRE of the installation as JAVA_HOME; bnd only finds the`n# bndrun when it is given with its folder):`n#   JAVA_HOME=<install>/plugins/org.eclipse.justj.openjdk.hotspot.jre.full.*/jre ../bnd.sh run <name>/<name>.bndrun
#
# Start levels: bundles.info level + $LEVEL_OFFSET (default 1), org.bndtools.applaunch gets 1, so
# it starts before everything else. bnd starts every -runbundles entry, while the installed
# product only starts the bundles marked true in bundles.info (the others activate lazily).
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
resolve=0
if [[ "${1:-}" == "-r" ]]; then resolve=1; shift; fi
src=${1:?usage: install2bndrun.sh [-r] <eclipse-dir> [name]}
if [[ ! -f "$src/eclipse.ini" && -f "$src/eclipse/eclipse.ini" ]]; then src=$src/eclipse; fi
[[ -f "$src/eclipse.ini" ]] || { echo "no eclipse.ini in $src" >&2; exit 2; }
install=$(cd "$src" && { cygpath -m "$PWD" 2>/dev/null || pwd; })
name=${2:-$(basename "$(dirname "$install")")}
offset=${LEVEL_OFFSET:-1}

config=$install/configuration
bundles_info=$config/org.eclipse.equinox.simpleconfigurator/bundles.info
[[ -f "$config/config.ini" && -f "$bundles_info" ]] || { echo "no configuration/config.ini or simpleconfigurator/bundles.info in $install" >&2; exit 2; }

out=$here/$name
gen=$out/generated
rm -rf "$out"; mkdir -p "$gen/dirs"

# bnd runs on the JRE of the installation, like the product does
shopt -s nullglob
jres=("$install"/plugins/org.eclipse.justj.openjdk.hotspot.jre.full.*/jre)
if [[ ${#jres[@]} -eq 1 ]]; then export JAVA_HOME=${jres[0]}; fi
ee=$(sed -n 's#.*jre\.full\.[^_]*_\([0-9][0-9]*\)\..*#\1#p' <<< "${jres[0]:-}")
ee=JavaSE-${ee:-21}

# name, version, path, level, autostart of the bundles that are launched
entries=$gen/entries.tsv
tr -d '\r' < "$bundles_info" | awk -F, -v skip="${SKIP:-^$}" '
	/^#/ || !NF { next }
	$4 == -1 { print "fw\t" $1 "\t" $2; next }
	$1 ~ /^org\.eclipse\.justj\.openjdk\.hotspot\.jre\.full\./ { next }
	($1 ";" $2) ~ skip { next }
	{ print "b\t" $1 "\t" $2 "\t" $3 "\t" $4 "\t" $5 }
' > "$entries"
fw_version=$(awk -F'\t' '$1 == "fw" { print $3 }' "$entries")

# directory shaped bundles cannot be indexed, jar them (the manifest stays in META-INF)
awk -F'\t' '$1 == "b" && $4 ~ /\/$/ { print $2 "\t" $3 "\t" $4 }' "$entries" | while IFS=$'\t' read -r bsn ver path; do
	jar --create --no-manifest --file "$gen/dirs/${bsn}_${ver}.jar" -C "$install/${path%/}" .
done

# indexes; bnd index takes file names relative to the working directory and the command line of
# a Windows process is limited, so the plugins are indexed in chunks of 120 into plugins-N.xml
(cd "$install/plugins" && { echo "org.eclipse.osgi_$fw_version.jar"; awk -F'\t' '$1 == "b" && $4 !~ /\/$/ { sub(".*/", "", $4); print $4 }' "$entries"; } \
	| xargs -n 120 bash -c 'n=$(ls "$0"/plugins-*.xml 2>/dev/null | wc -l); "$1"/../bnd.sh index -r "$0/plugins-$((n + 1)).xml" -n Plugins "${@:2}" > /dev/null' "$gen" "$here")
(cd "$gen/dirs" && "$here/../bnd.sh" index -r "$gen/dirs.xml" -n Dirs *.jar > /dev/null)
(cd "$here/applaunch" && "$here/../bnd.sh" index -r "$gen/applaunch.xml" -n Applaunch org.bndtools.applaunch.jar > /dev/null)

# os/ws/arch from the SWT fragment of the installation
platform=$(awk -F'\t' '$1 == "b" && $2 ~ /^org\.eclipse\.swt\.[a-z0-9]+\.[a-z0-9]+\.[a-z0-9_]+$/ { print substr($2, 17) }' "$entries" | head -n 1)
IFS=. read -r ws os arch <<< "$platform"

tab=$'\t'
dedupe=${DEDUPE:-^$}
exclude=${EXCLUDE:-^$}
ini=$(tr -d '\r' < "$install/eclipse.ini")
# program arguments as the Equinox launcher passes them on: without the options only the native
# launcher uses; everything before -vmargs, then -vmargs with the VM arguments
progargs=$(awk '
	skip { skip = 0; next }
	/^(-startup|--launcher\.library|--launcher\.defaultAction)$/ { skip = 1; next }
	/^--launcher\.(appendVmargs|overrideVmargs)$/ { next }
	NF { print }
' <<< "$ini")
vmargs=$(awk 'found && NF { print } /^-vmargs$/ { found = 1 }' <<< "$ini")

# config.ini minus what is set up differently here (bundles, framework, p2, splash, start level)
props=$(tr -d '\r' < "$config/config.ini" | awk '
	/^#/ || !NF { next }
	{
		key = $0; sub(/=.*/, "", key)
		val = $0; sub(/^[^=]*=/, "", val)
		if (key ~ /^(osgi\.bundles|osgi\.bundles\.defaultStartLevel|osgi\.framework|osgi\.framework\.extensions|osgi\.splashPath|osgi\.install\.area|osgi\.configuration\.area|eclipse\.p2\..*|org\.eclipse\.equinox\.simpleconfigurator\.configUrl)$/) next
		gsub(/\\:/, ":", val); gsub(/\\=/, "=", val)
		print key "=" val
	}
')

# prints the stdin lines as continuation lines, quoted when they contain a space; no comma after the last
list() { awk 'NF { if (n++) print prev ",\\"; prev = "\t" ($0 ~ /[ \t]/ ? "'\''" $0 "'\''" : $0) } END { if (n) print prev }'; }

emit_repos() {
	echo "-standalone: \\"
	for x in "$gen"/plugins-*.xml; do
		echo "	\${.}/generated/$(basename "$x");name=$(basename "$x" .xml),\\"
	done
	echo "	\${.}/generated/dirs.xml;name=Dirs,\\"
	echo "	\${.}/generated/applaunch.xml;name=Applaunch"
}

{
	echo "# Generated by install2bndrun.sh from $install"
	echo "# Launches the installed product with bnd and org.bndtools.applaunch."
	echo "# Run from the installed folder: JAVA_HOME=${JAVA_HOME:-<jre>} ../bnd.sh run $name/$name.bndrun"
	echo
	emit_repos
	echo
	echo "-runfw: org.eclipse.osgi;version='[$fw_version,$fw_version]'"
	echo "-runee: $ee"
	echo
	echo "# applaunch starts first, all others use the level of bundles.info + $offset"
	echo "-runbundles: \\"
	{
		echo "org.bndtools.applaunch;startlevel=1"
		awk -F'\t' -v o="$offset" '$1 == "b" { printf "%s;version='\''[%s,%s]'\'';startlevel=%d\n", $2, $3, $3, $5 + o }' "$entries"
	} | awk 'NF { if (n++) print prev ",\\"; prev = "\t" $0 } END { if (n) print prev }'
	echo
	echo "# bnd uses the framework storage as configuration area"
	echo "-runstorage: \${.}/generated/configuration"
	echo
	echo "-runproperties: \\"
	{
		echo "osgi.install.area=file:$install/"
		echo "osgi.os=$os"
		echo "osgi.ws=$ws"
		echo "osgi.arch=$arch"
		echo "$props"
	} | list
	echo
	echo "-runvm: \\"
	list <<< "$vmargs"
	echo
	echo "-runprogramargs: \\"
	{
		echo "-os"; echo "$os"; echo "-ws"; echo "$ws"; echo "-arch"; echo "$arch"
		echo "$progargs"
	} | list
} > "$out/$name.bndrun"

write_resolve() {
	echo "# Generated by install2bndrun.sh: resolves the bundles of the installation with bnd."
	echo "# bnd resolve resolve -W $name.resolve.bndrun writes -runbundles below."
	echo
	echo "-include: \${.}/$name.bndrun"
	echo
	echo "-runsystemcapabilities: \\"
	echo "	eclipse.platform;osgi.os=$os;osgi.ws=$ws;osgi.arch=$arch"
	echo
	echo "# applaunch uses internal Equinox packages, which the framework exports to it at runtime"
	echo "-runsystempackages: org.eclipse.osgi.internal.framework"
	echo
	echo "# Equinox resolves each bundle on its own and leaves some unresolved, which one resolve of everything"
	echo "# cannot express. Bundles matching EXCLUDE ('$exclude') are not required and blacklisted, of the"
	echo "# bundles matching DEDUPE ('$dedupe') only the highest version is required."
	echo "-runrequires: \\"
	{
		echo "osgi.identity;filter:='(osgi.identity=org.bndtools.applaunch)'"
		awk -F'\t' '$1 == "b" { print $2 "\t" $3 }' "$entries" | sort -t"$tab" -k1,1 -k2,2V \
			| awk -F'\t' -v d="$dedupe" -v x="$exclude" '$1 ~ x { next } { if ($1 ~ d) { last[$1] = $2 } else { printf "osgi.identity;filter:='\''(&(osgi.identity=%s)(version=%s))'\''\n", $1, $2 } } END { for (k in last) printf "osgi.identity;filter:='\''(&(osgi.identity=%s)(version=%s))'\''\n", k, last[k] }' | sort
	} | awk 'NF { if (n++) print prev ",\\"; prev = "\t" $0 } END { if (n) print prev }'
	echo
	echo "-runblacklist: \\"
	awk -F'\t' '$1 == "b" { print $2 "\t" $3 }' "$entries" | sort -t"$tab" -k1,1 -k2,2V \
		| awk -F'\t' -v d="$dedupe" -v x="$exclude" '$1 ~ x { printf "osgi.identity;filter:='\''(&(osgi.identity=%s)(version=%s))'\''\n", $1, $2; next } { if ($1 == prevname && $1 ~ d) printf "osgi.identity;filter:='\''(&(osgi.identity=%s)(version=%s))'\''\n", $1, prevver; prevname = $1; prevver = $2 }' \
		| awk 'NF { if (n++) print prev ",\\"; prev = "\t" $0 } END { if (n) print prev }'
	echo
	echo "-runbundles:"
}

# Bundles that cannot be resolved with the rest are excluded one by one (the resolver reports one at
# a time); they are listed in generated/excluded.txt with the reason.
excluded=$gen/excluded.txt
: > "$excluded"
write_resolve > "$out/$name.resolve.bndrun"

echo "wrote $out/$name.bndrun and $name.resolve.bndrun ($(awk -F'\t' '$1 == "b"' "$entries" | wc -l) bundles, $os/$ws/$arch, $ee)"

if [[ $resolve -eq 1 ]]; then
	cd "$here"
	for ((i = 1; i <= ${MAX_ROUNDS:-1}; i++)); do
		if "$here/../bnd.sh" resolve resolve -W "$name/$name.resolve.bndrun" > "$gen/resolve.log" 2>&1 && grep -q '^	' "$out/$name.resolve.bndrun" && sed -n '/^-runbundles:/,$p' "$out/$name.resolve.bndrun" | grep -q "version="; then
			echo "resolved after $((i - 1)) exclusions, see $name.resolve.bndrun and generated/excluded.txt"
			exit 0
		fi
		if [[ $i -ge ${MAX_ROUNDS:-1} ]]; then echo "resolve failed, see $gen/resolve.log (MAX_ROUNDS=n excludes unresolvable bundles one by one)" >&2; exit 1; fi
		# first bundle the resolver reports as unresolvable
		bsn=$(sed -n 's/^ *? ID: \([^;]*\); version=\([^ ]*\) cannot be resolved.*/\1/p' "$gen/resolve.log" | head -n 1)
		if [[ -z "$bsn" ]]; then
			echo "resolve failed for another reason, see $gen/resolve.log" >&2
			exit 1
		fi
		reason=$(sed -n '/? ID: /{n;p;}' "$gen/resolve.log" | head -n 1 | sed 's/^ *? //')
		printf '%s\t%s\n' "$bsn" "$reason" >> "$excluded"
		echo "round $i: excluding $bsn ($reason)"
		exclude="$exclude|^$(awk -F'\t' '{ gsub(/[.]/, "[.]", $1); print $1 }' <<< "$bsn")\$"
		write_resolve > "$out/$name.resolve.bndrun"
	done
	echo "gave up after ${MAX_ROUNDS:-1} rounds" >&2
	exit 1
fi
