#!/usr/bin/env python3
"""Creates the release folder epp.<release> with one launch folder per EPP package.

usage: add_epp_release.py <release> [--repo <dir>] [--from <epp.previous>] [--force]

Reads only p2 metadata, no installed product:
  technology/epp/packages/<release>   product IUs epp.package.<id> (root features, bundle
                                      requirements, Java version) and the tooling units
                                      toolingepp.package.<id>.ini|config.<ws>.<os>.<arch>
                                      (eclipse.ini, config.ini)
  releases/<release>                  SimRel: feature groups (for the feature closure of each
                                      package) and units whose touchpoints add VM arguments

Writes:
  epp.<release>/shared/*.bndrun           copied from the previous release with the release name
                                          replaced; common.features, -runee, vmargs.common recomputed
  epp.<release>/<id>/<id>.common.bndrun   root features, eclipse.ini, config.ini of the package
  epp.<release>/<id>/<id>.<os>.bndrun     launch files with an empty -runbundles (resolve them)
  epp.<release>/metadata.json             what was read, used by gen_product_readme.py
"""
import argparse
import io
import json
import lzma
import re
import shutil
import sys
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

DOWNLOAD = 'https://download.eclipse.org/'
OSES = {'win32': 'win32.x86_64', 'linux': 'linux.x86_64', 'macosx': 'macosx.aarch64'}
# eclipse.ini of this platform goes to <id>.common.bndrun; the platform additions (macOS
# -XstartOnFirstThread ...) live in shared/platform.<os>.<arch>.bndrun
BASE_PLATFORM = 'win32.x86_64'
# the bundled JRE is not in the p2 repositories, bnd runs on the local JVM
SKIP_FEATURES = {'org.eclipse.justj.epp'}
# root features p2 installs but bnd cannot resolve; extend when a resolve fails
EXCLUDED_FEATURES = {
    'jee': {
        'org.eclipse.jpt.jpa.feature': 'Dali JPA tools: the feature.xml imports org.eclipse.datatools.*.feature '
                                       'version 2, SimRel only has 1.15.x. p2 tolerates this, bnd treats it as mandatory',
        'org.eclipse.jpt.jpa.eclipselink.feature': 'see org.eclipse.jpt.jpa.feature',
    },
}
CONFIG_KEYS = ['eclipse.application', 'eclipse.buildId', 'eclipse.product', 'osgi.bundles.defaultStartLevel']
TOUCH = re.compile(r'(addJvmArg|addProgramArg|setProgramProperty)\(([^)]*)\)')


def fetch(url):
    with urllib.request.urlopen(url, timeout=300) as r:
        return r.read()


def composite_children(url):
    for name in ('compositeContent.xml', 'compositeContent.jar'):
        try:
            data = fetch(f'{url}/{name}')
        except Exception:
            continue
        if name.endswith('.jar'):
            data = zipfile.ZipFile(io.BytesIO(data)).read('compositeContent.xml')
        return [c.strip('/') for c in re.findall(r"child location=['\"]([^'\"]+)['\"]", data.decode())]
    sys.exit(f'no composite repository at {url}')


def content(url):
    try:
        return lzma.decompress(fetch(f'{url}/content.xml.xz'))
    except Exception:
        return zipfile.ZipFile(io.BytesIO(fetch(f'{url}/content.jar'))).read('content.xml')


def decode(v):
    return re.sub(r'\$\{#(\d+)\}', lambda m: chr(int(m.group(1))), v).strip()


def touchpoints(unit):
    out = []
    for ins in unit.iter('instruction'):
        if ins.get('key') in ('configure', 'install'):
            out += TOUCH.findall(ins.text or '')
    return out


def vmargs_of(unit):
    return [decode(b.split(':', 1)[1]) for k, b in touchpoints(unit) if k == 'addJvmArg']


def iu_requirements(unit):
    return [r.get('name') for r in unit.iter('required') if r.get('namespace') == 'org.eclipse.equinox.p2.iu']


def read_epp(release):
    base = f'{DOWNLOAD}technology/epp/packages/{release}'
    url = f'{base}/{sorted(composite_children(base))[-1]}'
    units = {u.get('id'): u for u in ET.parse(io.BytesIO(content(url))).getroot().iter('unit')}
    pkgs = {}
    for uid, u in units.items():
        m = re.match(r'epp\.package\.(\w+)$', uid)
        if not m:
            continue
        name = m.group(1)
        props = {p.get('name'): p.get('value') for p in u.iter('property')}
        features, bundles, java = set(), set(), None
        for r in u.iter('required'):
            ns, n = r.get('namespace'), r.get('name') or ''
            if ns == 'org.eclipse.equinox.p2.iu' and n.endswith('.feature.group'):
                features.add(n[:-len('.feature.group')])
            elif ns == 'org.eclipse.equinox.p2.iu' and not n.startswith('tooling'):
                bundles.add(n)
            elif ns == 'osgi.ee' and n == 'JavaSE':
                java = re.match(r'\[(\d+)', r.get('range')).group(1)
        pkg = dict(name=name, label=props.get('org.eclipse.equinox.p2.name', name), features=sorted(features),
                   bundles=sorted(bundles), java=java, platforms={})
        for tid, tu in units.items():
            t = re.match(rf'toolingepp\.package\.{name}\.(ini|config)\.(\w+)\.(\w+)\.(\w+)$', tid)
            if not t:
                continue
            _, ws, os_, arch = t.groups()
            plat = pkg['platforms'].setdefault(f'{os_}.{arch}', dict(ws=ws, vmargs=[], progargs=[], properties={}))
            for kind, body in touchpoints(tu):
                if kind == 'addJvmArg':
                    plat['vmargs'].append(decode(body.split(':', 1)[1]))
                elif kind == 'addProgramArg':
                    plat['progargs'].append(decode(body.split(':', 1)[1]))
                else:
                    k, v = re.match(r'propName:([^,]*),propValue:(.*)', body).groups()
                    plat['properties'][decode(k)] = decode(v)
        pa = pkg['platforms'][BASE_PLATFORM]['progargs']
        pkg['product'] = pa[pa.index('-product') + 1]
        pkgs[name] = pkg
    groups = {uid: iu_requirements(u) for uid, u in units.items() if uid.endswith('.feature.group')}
    vmargs = {uid: vmargs_of(u) for uid, u in units.items() if not uid.startswith('tooling') and vmargs_of(u)}
    return url, pkgs, groups, vmargs


def read_simrel(release):
    base = f'{DOWNLOAD}releases/{release}'
    url = f'{base}/{sorted(c for c in composite_children(base) if "technology/epp" not in c)[-1]}'
    groups, vmargs = {}, {}
    for _, u in ET.iterparse(io.BytesIO(content(url))):
        if u.tag != 'unit':
            continue
        uid = u.get('id')
        if uid.endswith('.feature.group'):
            groups[uid] = iu_requirements(u)
        if not uid.startswith('tooling') and vmargs_of(u):
            vmargs[uid] = vmargs_of(u)
        u.clear()
    return url, groups, vmargs


def runbundles(folder, name):
    """Bundle names of the resolved launch files of a package (empty before the first resolve)."""
    names = set()
    for launch in folder.glob(f'{name}.*.bndrun'):
        names.update(re.findall(r"^\t([^;\s]+);version=", launch.read_text(), re.M))
    return names


def closure(roots, groups):
    """All units reachable from the root features through feature membership."""
    seen, todo = set(), [f'{r}.feature.group' for r in roots]
    while todo:
        g = todo.pop()
        if g in seen:
            continue
        seen.add(g)
        for n in groups.get(g, []):
            (todo.append if n.endswith('.feature.group') else seen.add)(n)
    return seen


def cont(items):
    return ',\\\n'.join('\t' + i for i in items)


def quote(arg):
    return f"'{arg}'" if (' ' in arg or ',' in arg) else arg


def replace_property(text, key, value):
    pat = re.compile(rf'^{re.escape(key)}( ?[:=] ?)(?:.*\\\n)*.*$', re.M)
    if not pat.search(text):
        sys.exit(f'{key} not found in eclipse.shared.bndrun')
    return pat.sub(lambda m: f'{key}{m.group(1)}{value}', text, count=1)


def write_shared(prev, new, release, prev_release, common, java, vmargs_units, vmargs_common):
    new.mkdir(parents=True, exist_ok=True)
    for f in prev.glob('*.bndrun'):
        (new / f.name).write_text(f.read_text().replace(prev_release, release), newline='\n')
    s = new / 'eclipse.shared.bndrun'
    text = s.read_text()
    text = replace_property(text, 'common.features', '\\\n' + cont(common))
    text = replace_property(text, '-runee', f'JavaSE-{java}')
    text = replace_property(text, 'vmargs.common', '\\\n' + cont([quote(a) for a in vmargs_common]))
    text = re.sub(r'(# VM arguments that p2 adds to the eclipse.ini of every package)[^\n]*\n(#[^\n]*\n)*(?=vmargs.common)',
                  lambda m: f'{m.group(1)}: {", ".join(vmargs_units)}\n', text)
    text = text.rstrip('\n') + '\n'
    s.write_text(text, newline='\n')


def write_product(folder, release, pkg, common, extra_units, extra_vmargs):
    p = pkg['name']
    folder.mkdir(parents=True, exist_ok=True)
    excluded = EXCLUDED_FEATURES.get(p, {})
    features = [f for f in pkg['features'] if f not in common and f not in SKIP_FEATURES and f not in excluded]
    requires = [f'${{map;feature;${{{p}.features}}}}'] + [f'bnd.identity;id={b}' for b in pkg['bundles']]
    ini = pkg['platforms'][BASE_PLATFORM]
    vm = ['${vmargs.common}'] + [quote(a) for a in extra_vmargs + ini['vmargs']]
    props = ini['properties']
    runprops = [f'{k}={props[k]}' for k in CONFIG_KEYS if k in props] + [
        'osgi.install.area=${.}/generated', 'osgi.instance.area=${.}/workspace']
    notes = ''
    if excluded:
        notes += '# Root features of the package that are left out:\n' + ''.join(
            f'# - {f}: {why}\n' for f, why in excluded.items())
    vm_note = f'# then the VM arguments of {", ".join(extra_units)}\n' if extra_units else ''
    product_note = '' if 'eclipse.product' in props else \
        '\n# The config.ini of this package does not set eclipse.product; -product in -runprogramargs selects it.'
    text = f'''# {pkg['label']} (EPP {release})
# Recreates the installed package eclipse-{p}-{release}-R: same bundles, start levels, eclipse.ini and
# config.ini; bnd's launcher and org.bndtools.applaunch stand in for the Equinox launcher.
# Generated from the p2 metadata of the EPP and SimRel repositories (skill add-eclipse-epp-release).
# ~ keeps the values of this file over the ones of eclipse.shared.bndrun.
-include: ~${{.}}/../shared/eclipse.shared.bndrun

{notes}{p}.features = \\
{cont(features)}

-runrequires.product: \\
{cont(requires)}

# eclipse.ini: the VM arguments after -vmargs (vmargs.common: added by units of every package).
{vm_note}-runvm: \\
{cont(vm)}

# eclipse.ini: the arguments the Equinox launcher hands to Java. Left out is what only the
# native launcher reads (-startup, --launcher.library, --launcher.defaultAction) and -vm,
# the product runs on the JVM bnd is started with.
-runprogramargs: \\
	${{launcher.args}},\\
	-product, {pkg['product']},\\
	-showsplash, org.eclipse.epp.package.common,\\
	--launcher.appendVmargs,\\
	-vmargs, ${{-runvm}}${{if;${{def;-runvm.platform}};,${{-runvm.platform}}}}

# config.ini. Left out: osgi.bundles, osgi.framework, osgi.framework.extensions and the
# simpleconfigurator url (bnd installs the bundles), eclipse.p2.* (there is no p2 profile) and
# osgi.splashPath (no splash screen). osgi.install.area is set by the native launcher to the
# installation folder. osgi.instance.area is the workspace of this launch (as -data would set it):
# <product>/workspace, ignored by git, so no workspace dialog appears.{product_note}
-runproperties: \\
{cont(runprops)}

# The configuration area of the installation (bnd's framework storage) below the install area,
# kept between launches like the configuration folder of the installation. One per platform, so a
# Windows and a WSL launch from the same checkout do not share it.
-runstorage: ${{.}}/generated/configuration-${{platform.os}}
-runkeep: true
'''
    (folder / f'{p}.common.bndrun').write_text(text, newline='\n')
    for os_, plat in OSES.items():
        launch = folder / f'{p}.{os_}.bndrun'
        if not launch.exists():
            launch.write_text(f'-include: ${{.}}/{p}.common.bndrun, ${{.}}/../shared/platform.{plat}.bndrun\n\n'
                              '-runbundles:\n', newline='\n')
    return features


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('release', help='EPP/SimRel release, e.g. 2026-12')
    ap.add_argument('--repo', default='.', help='repository root (has bnd.sh)')
    ap.add_argument('--from', dest='prev', help='release folder to copy shared/ from (default: newest epp.*)')
    ap.add_argument('--force', action='store_true', help='regenerate an existing release folder')
    a = ap.parse_args()
    repo = Path(a.repo).resolve()
    if not (repo / 'bnd.sh').is_file():
        sys.exit(f'{repo} is not the bnd-eclipse-epp-launch repository (no bnd.sh)')
    target = repo / f'epp.{a.release}'
    if target.exists() and not a.force:
        sys.exit(f'{target} exists, use --force to regenerate it')
    prev = repo / (a.prev or sorted(d.name for d in repo.glob('epp.*') if d.is_dir() and d != target)[-1])
    prev_release = prev.name[len('epp.'):]

    epp_url, pkgs, epp_groups, epp_vmargs = read_epp(a.release)
    simrel_url, groups, simrel_vmargs = read_simrel(a.release)
    groups.update(epp_groups)
    unit_vmargs = {**simrel_vmargs, **epp_vmargs}
    print(f'EPP {epp_url}: {sorted(pkgs)}\nSimRel {simrel_url}: VM arguments of {sorted(unit_vmargs)}',
          file=sys.stderr)

    common = sorted(set.intersection(*(set(p['features']) for p in pkgs.values())) - SKIP_FEATURES)
    java = {p['java'] for p in pkgs.values()}
    if len(java) != 1:
        sys.exit(f'packages require different Java versions: {java}')
    java = java.pop()

    # p2 runs the touchpoints of every installed unit: feature groups of the feature closure and
    # bundles, also the ones only pulled in by dependencies, which the resolved launch files show
    reach = {n: [u for u in sorted(unit_vmargs)
                 if u in closure(p['features'], groups) or u in runbundles(target / n, n)] for n, p in pkgs.items()}
    # p2 writes plugin units before feature groups into eclipse.ini
    in_all = sorted((u for u in unit_vmargs if all(u in r for r in reach.values())),
                    key=lambda u: (u.endswith('.feature.group'), u))
    write_shared(prev / 'shared', target / 'shared', a.release, prev_release, common, java, in_all,
                 [x for u in in_all for x in unit_vmargs[u]])
    # bnd only finds the bndruns from a folder with a bnd.bnd
    if (prev / 'bnd.bnd').is_file() and prev != target:
        shutil.copyfile(prev / 'bnd.bnd', target / 'bnd.bnd')

    meta = dict(release=a.release, previous=prev.name, epp=epp_url, simrel=simrel_url, java=java,
                common_features=common, vmargs_common={u: unit_vmargs[u] for u in in_all},
                unit_vmargs=unit_vmargs, packages={})
    for name, pkg in sorted(pkgs.items()):
        extra_units = [u for u in reach[name] if u not in in_all]
        features = write_product(target / name, a.release, pkg, common, extra_units,
                                 [x for u in extra_units for x in unit_vmargs[u]])
        meta['packages'][name] = dict(label=pkg['label'], product=pkg['product'], features=features,
                                      bundles=pkg['bundles'], excluded=EXCLUDED_FEATURES.get(name, {}),
                                      vmargs_units=extra_units, ini=pkg['platforms'][BASE_PLATFORM])
        print(f'  {name:11} {len(features):3} + {len(common)} common features, bundles {pkg["bundles"]}, '
              f'VM args of {extra_units}', file=sys.stderr)
    (target / 'metadata.json').write_text(json.dumps(meta, indent=1) + '\n', newline='\n')
    print(target)


main()
