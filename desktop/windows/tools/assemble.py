#!/usr/bin/env python3
"""Lays out the Windows desktop app's folder:

  <out>/Save Garage.exe        the desktop app (dotnet publish output)
  <out>/WebView2Loader.dll
  <out>/app/                   the engine, exactly the Windows release zip's app folder (python, engine, ui, vendor,
                               docs, build.json, ...), which the engine's in-app updater keeps up to date

  assemble.py --shell <publish dir> --out <folder> --zip <SaveGarage-x.y.z-windows-x64.zip>
  assemble.py --shell <publish dir> --out <folder> --source <save-garage folder> [--cache <folder>] [--patch <file>]

--zip takes app/ from a release zip as it is (its signed build.json included). --source builds app/ from a source
folder the way scripts/package_release.sh builds the Windows zip (the same files, the embeddable Python with
Lib\\site-packages added to its ._pth, the wheels, build.json with the runtime fingerprint), offline, from the cached
python-<v>-embed-amd64.zip and wheels-win-<v> in --cache (default: <source>/build_out/cache). --patch applies an engine
patch (engine-desktop-shell.patch) to that copy only. The source folder is only read."""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, zipfile
from pathlib import Path

APP_FILES = ['engine', 'vendor', 'ui', 'docs', 'LICENSE', 'NOTICE', 'CREDITS.md', 'README.md', 'requirements.txt']
SHELL_FILES = ['Save Garage.exe', 'WebView2Loader.dll']
TOP = ['Start Save Garage.bat', 'README.txt']        # the zip's top-level items, as its build.json lists them


def runtime_id(folder):
    """scripts/package_release.sh's fingerprint of app/python (engine/updater.runtime_id)."""
    lines = []
    for d, _, fs in os.walk(folder):
        for n in fs:
            p = os.path.join(d, n)
            with open(p, 'rb') as f:
                lines.append((os.path.relpath(p, folder).replace(os.sep, '/'), hashlib.sha256(f.read()).hexdigest()))
    return hashlib.sha256(''.join('%s  %s\n' % (h, p) for p, h in sorted(lines)).encode()).hexdigest()


def from_zip(archive, app):
    with zipfile.ZipFile(archive) as z:
        n = 0
        for info in z.infolist():
            name = info.filename
            if not name.startswith('SaveGarage/app/') or name.endswith('/'):
                continue
            rel = name[len('SaveGarage/app/'):]
            if rel.startswith('/') or '..' in rel.split('/'):
                raise SystemExit('unsafe name in the zip: ' + name)
            dest = app / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(dest, 'wb') as out:
                shutil.copyfileobj(src, out)
            n += 1
    print('app/ from %s: %d files' % (archive.name, n))


def from_source(source, cache, app, patch):
    for f in APP_FILES:
        src = source / f
        if src.is_dir():
            shutil.copytree(src, app / f, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        else:
            shutil.copy2(src, app / f)
    if patch:
        r = subprocess.run(['patch', '-p1', '--no-backup-if-mismatch', '-d', str(app), '-i', str(patch)], capture_output=True, text=True)
        print(r.stdout.strip())
        if r.returncode != 0:
            raise SystemExit('the patch did not apply:\n' + r.stderr)
    embeds = sorted(cache.glob('python-*-embed-amd64.zip'))
    if not embeds:
        raise SystemExit('no python-<version>-embed-amd64.zip in %s (scripts/package_release.sh downloads it there)' % cache)
    embed = embeds[-1]
    pyver = re.search(r'python-([0-9.]+)-embed', embed.name).group(1)
    wheels = cache / ('wheels-win-' + pyver)
    if not wheels.is_dir():
        raise SystemExit('no %s (scripts/package_release.sh downloads the wheels there)' % wheels)
    py = app / 'python'
    with zipfile.ZipFile(embed) as z:
        z.extractall(py)
    pth = next(py.glob('python3*._pth'))
    with open(pth, 'ab') as f:
        f.write(b'Lib\\site-packages\r\n')
    site = py / 'Lib' / 'site-packages'
    site.mkdir(parents=True, exist_ok=True)
    for w in sorted(wheels.glob('*.whl')):
        with zipfile.ZipFile(w) as z:
            z.extractall(site)
    version = re.search(r"^VERSION = '([^']+)'", (app / 'engine' / 'app.py').read_text('utf-8'), re.M).group(1)
    build = {'flavour': 'windows', 'version': version, 'runtime': runtime_id(py), 'files': APP_FILES, 'top': TOP}
    with open(app / 'build.json', 'w') as f:
        json.dump(build, f, indent=1)
        f.write('\n')
    print('app/ from %s (%s, Python %s, %d wheels%s)' % (source, version, pyver, len(list(wheels.glob('*.whl'))),
                                                          ', patched' if patch else ''))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--shell', required=True, type=Path)
    ap.add_argument('--out', required=True, type=Path)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--zip', type=Path)
    g.add_argument('--source', type=Path)
    ap.add_argument('--cache', type=Path)
    ap.add_argument('--patch', type=Path)
    a = ap.parse_args()
    out = a.out.resolve()
    if out.exists():
        shutil.rmtree(out)
    app = out / 'app'
    app.mkdir(parents=True)
    if a.zip:
        if a.patch:
            raise SystemExit('--patch needs --source')
        from_zip(a.zip.resolve(), app)
    else:
        source = a.source.resolve()
        from_source(source, (a.cache or source / 'build_out' / 'cache').resolve(), app, a.patch and a.patch.resolve())
    for f in SHELL_FILES:
        shutil.copy2(a.shell / f, out / f)
    build = json.loads((app / 'build.json').read_text())
    for need in ('python/python.exe', 'engine/main.py', 'ui/index.html'):
        if not (app / need).is_file():
            raise SystemExit('app/%s is missing' % need)
    print('assembled %s: engine %s (%s), runtime %s...' % (out, build['version'], build['flavour'], build['runtime'][:12]))


if __name__ == '__main__':
    main()
