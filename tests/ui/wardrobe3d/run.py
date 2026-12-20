# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The new Wardrobe's QA and performance harness (lane I; ui/wardrobe/CONTRACT.md sections 8 and 11).

    python3 -I tests/ui/wardrobe3d/run.py --lane a            # lane A's worktree (/home/helm/sandbox/wdx-a-157)
    python3 -I tests/ui/wardrobe3d/run.py --lane main         # save-garage main, as committed
    python3 -I tests/ui/wardrobe3d/run.py --root <tree>       # any checkout, with its uncommitted changes
    python3 -I tests/ui/wardrobe3d/run.py --ref <git ref>     # a branch or commit of save-garage
    python3 -I tests/ui/wardrobe3d/run.py --all               # main and every lane that exists, then the status table
    python3 -I tests/ui/wardrobe3d/run.py --status            # only rebuild the status table from the last results

What it does: copies the tree's engine/, ui/ and vendor/ to a temporary folder (nothing is written into the tree under
test), starts the real engine there (its real Content-Security-Policy, engine/models3d.page_csp) with the 3D assets
served from a local copy (tools/serve_assets3d.py), opens a decrypted test save in headless Chromium, turns on
"Try the new Wardrobe (preview)" and opens Wardrobe > Outfit editor. Then, at desktop 1280 x 800, phone 390 x 844 and
an Arabic desktop page:

- csp:    the page's CSP header, no CSP violation, no page error or console error, every ui/wardrobe/ file loaded (200)
          with the page's version query;
- static: the ui/wardrobe/ files (node --check, Node import with no DOM, no eval / new Function / workers /
          WebAssembly / static import, no data-act, .wdx selectors, logical CSS properties, no em dash in the
          wardrobe files or added translations, the clean-room word list);
- a11y:   axe-core (wcag2a, wcag2aa) on the editor, 44 px touch targets on the phone, a live region, untranslated
          English on the Arabic page, RTL mirroring, no sideways overflow;
- keys:   the Tab path through the editor (every stop with a visible focus ring, no positive tabindex, focus leaves
          again), roving tabindex in Browse, the stage keys (1 to 7, arrows, +/-, R), Ctrl+Z after a try-on, instant
          camera under reduced motion;
- perf:   the budgets of index.BUDGETS (frame time while dragging, draw calls, triangles, GPU memory estimate, pixel
          ratio, 0 frames while idle, first lit frame cold and warm, try-on time, long tasks, Browse tiles in the DOM,
          the wardrobe manifest's gzipped size), judged by tools/w3bench.mjs;
- shots:  screenshots of the editor, the 7 camera presets and the 6 lighting moods, each checked to differ from the
          others and diffed against the previous run's pictures (the baselines).

Timing budgets are WARN only: this machine renders WebGL with SwiftShader (no GPU) under a heavy load, so a frame
time here is not a frame time on a player's PC. Draw calls, triangles, memory, pixel ratio, idle frames and DOM
counts are exact and FAIL when over budget. A check whose part isn't built yet (a stub) is SKIP.

Output: <out>/<lane>/results.json, report.md and shots/*.png (default out:
/home/helm/projects/gta-6-save/dev_scratch/research/wardrobe3d/qa), and the status table 05-qa-status.md beside it.
Exit status 1 when any check FAILs.

Environment overrides: SG_QA_ASSETS (the local 3D assets folder), SG_QA_SAVE (a decrypted save slot file),
SG_QA_SPLIT (folders holding wardrobe/<who>.json, for the manifest size),
SG_QA_AXE (axe.min.js), SG_QA_CHROME (a Chromium to use instead of Playwright's).
"""
import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = HERE.parents[2]                                     # the save-garage tree this harness lives in
OUTER = Path('/home/helm/projects/gta-6-save')
REPO = OUTER / 'save-garage'                              # where the lane branches are
SANDBOX = Path('/home/helm/sandbox')
OUT = OUTER / 'dev_scratch/research/wardrobe3d/qa'
STATUS = OUTER / 'dev_scratch/research/wardrobe3d/05-qa-status.md'
ASSETS = Path(os.environ.get('SG_QA_ASSETS') or '/home/helm/srv/assets3d')
# where lane C's per-character manifests may be: the assets, or a folder its tool wrote to (SG_QA_SPLIT)
SPLITS = [ASSETS] + [Path(x) for x in os.environ.get('SG_QA_SPLIT', '').split(os.pathsep) if x]
SAVE = Path(os.environ.get('SG_QA_SAVE') or OUTER / 'saves/SARC0005')
AXE = [Path(p) for p in ([os.environ['SG_QA_AXE']] if os.environ.get('SG_QA_AXE') else []) + [
    '/home/helm/projects/savegarage-site-perf/node_modules/axe-core/axe.min.js',
    '/home/helm/projects/hgmservers-launcher/node_modules/axe-core/axe.min.js']]
LANES = ['main'] + list('abcdefgh') + ['all']
HARNESS_VERSION = '2'
COPY = ('engine', 'ui', 'vendor')
VIEWS = {
    'desktop': {'viewport': {'width': 1280, 'height': 800}, 'device_scale_factor': 1, 'lang': 'en', 'mobile': False},
    'phone': {'viewport': {'width': 390, 'height': 844}, 'device_scale_factor': 2, 'lang': 'en', 'mobile': True},
    'ar': {'viewport': {'width': 1280, 'height': 800}, 'device_scale_factor': 1, 'lang': 'ar', 'mobile': False},
}
CHECKS = ('static', 'csp', 'a11y', 'keys', 'perf', 'shots')
MOODS = [('neutral', 'Neutral'), ('daylight', 'Daylight'), ('sunset', 'Sunset'), ('neon', 'Neon night'),
         ('spotlight', 'Spotlight'), ('mono', 'Monochrome')]
CAMERAS = ['full', 'upper', 'face', 'hands', 'feet', 'back', 'three-quarter']
# the page's shared classes a module may use as they are (CONTRACT.md section 8)
SHARED_CLASSES = {'btn', 'small', 'quiet', 'primary', 'toggle', 'icon', 'vh', 'track', 'note', 'callout', 'warn',
                  'danger', 'ok', 'info', 'link', 'row', 'tag', 'chip'}
# the clean-room list, as SHA-256 of lower-case words, so this file never names what it looks for
CLEAN_ROOM = {'222d3f3168775cbb676f0daece041c70cd62e6a9fe9c029bd86f2418a69e2248'}
CHROMES = ['/usr/bin/chromium', '/usr/bin/google-chrome']     # Playwright's own when neither is there
SWIFTSHADER = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist',
               '--enable-precise-memory-info']


# ---------------------------------------------------------------------------------------------------------- results
class Results:
    def __init__(self):
        self.items = []
        self.metrics = []

    def add(self, check, view, name, status, detail='', **extra):
        self.items.append(dict(check=check, view=view, name=name, status=status, detail=str(detail)[:600], **extra))

    def metric(self, view, name, value, budget, kind='hard', unit='', note=''):
        """A number to judge against index.BUDGETS (budget: a dotted path into BUDGETS); tools/w3bench.mjs decides."""
        self.metrics.append(dict(view=view, name=name, value=value, budget=budget, kind=kind, unit=unit, note=note))


def log(*a):
    print('[wdx-qa]', *a, flush=True)


# ------------------------------------------------------------------------------------------------- the tree to test
def git(*args, cwd=REPO, check=True, text=True, **kw):
    return subprocess.run(['git', '-C', str(cwd), *args], check=check, capture_output=True, text=text, **kw)


def resolve(lane=None, root=None, ref=None):
    """{label, kind: 'tree'|'ref'|'combo', path|ref|parts, commit, dirty} for what to test, or None when it doesn't
    exist. lane 'all' is every lane's work laid over the lanes' base (an integration preview before lane H merges)."""
    if lane == 'all':
        base = 'main'                   # main, with the lanes' work that isn't in it yet laid over it
        merged = lambda x: git('merge-base', '--is-ancestor', 'wdx-%s-157' % x, 'main', check=False).returncode == 0
        parts = [s for s in (resolve(lane=x) for x in 'abcdefgh') if s and (s['dirty'] or not merged(s['label']))]
        return {'label': 'all', 'kind': 'combo', 'ref': base, 'parts': parts, 'dirty': sum(x['dirty'] for x in parts),
                'commit': git('rev-parse', '--short=8', base).stdout.strip(), 'path': 'lanes %s over %s' % (','.join('%s:%s%s' % (x['label'], x['commit'], '+%d' % x['dirty'] if x['dirty'] else '') for x in parts), base[:8])}
    if root:
        p = Path(root).resolve()
        head = git('rev-parse', 'HEAD', cwd=p, check=False).stdout.strip()[:8]
        dirty = len([x for x in git('status', '--porcelain', cwd=p, check=False).stdout.splitlines() if x.strip()])
        return {'label': lane or p.name, 'kind': 'tree', 'path': str(p), 'commit': head, 'dirty': dirty}
    if ref or lane == 'main':
        r = ref or 'main'
        c = git('rev-parse', '--verify', '--quiet', r + '^{commit}', check=False).stdout.strip()
        return {'label': lane or r, 'kind': 'ref', 'ref': r, 'commit': c[:8], 'dirty': 0} if c else None
    wt = SANDBOX / ('wdx-%s-157' % lane)
    if (wt / '.git').exists():
        return resolve(lane=lane, root=wt)
    return resolve(lane=lane, ref='wdx-%s-157' % lane) if git('rev-parse', '--verify', '--quiet', 'wdx-%s-157' % lane,
                                                              check=False).stdout.strip() else None


def fingerprint(src):
    """Changes whenever the tree under test does: the commit, plus the uncommitted diff and new files of a worktree."""
    h = hashlib.sha256(src['commit'].encode())
    for part in src.get('parts', []):
        h.update(fingerprint(part).encode())
    if src['kind'] == 'tree':
        p = src['path']
        h.update(git('diff', 'HEAD', '--', *COPY, cwd=p, check=False, text=False).stdout)
        for f in git('ls-files', '-o', '--exclude-standard', '--', *COPY, cwd=p, check=False).stdout.split():
            try:
                h.update(f.encode() + (Path(p) / f).read_bytes())
            except OSError:
                pass
    h.update(HARNESS_VERSION.encode())
    return h.hexdigest()[:16]


def stage(src, dst):
    """Copies the tree's engine/, ui/ and vendor/ into dst (a worktree with its uncommitted files; a ref as committed)."""
    if src['kind'] in ('ref', 'combo'):
        a = subprocess.run(['git', '-C', str(REPO), 'archive', src['ref'], *COPY], check=True, capture_output=True)
        subprocess.run(['tar', '-x', '-C', str(dst)], input=a.stdout, check=True)
        for part in src.get('parts', []):          # each lane's changed files over the base, lane H last
            for f in changed_files(part):
                if not f.startswith(tuple(c + '/' for c in COPY)) or f.startswith('ui/i18n/'):
                    continue
                d = dst / f
                d.parent.mkdir(parents=True, exist_ok=True)
                if part['kind'] == 'tree':
                    if (Path(part['path']) / f).is_file():
                        shutil.copy2(Path(part['path']) / f, d)
                    elif d.exists():
                        d.unlink()
                else:
                    r = git('show', '%s:%s' % (part['ref'], f), check=False, text=False)
                    if r.returncode == 0:
                        d.write_bytes(r.stdout)
        if src.get('parts'):
            merge_i18n(src['parts'], dst)
        return
    p = Path(src['path'])
    files = git('ls-files', '-z', '-co', '--exclude-standard', '--', *COPY, cwd=p).stdout.split('\0')
    for f in filter(None, files):
        s, d = p / f, dst / f
        if s.is_file():
            d.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(s, d)


def merge_i18n(parts, dst):
    """The translations of every lane together: each lane's added or changed keys over the base's ui/i18n/*.json."""
    for f in sorted((dst / 'ui/i18n').glob('*.json')):
        rel = 'ui/i18n/' + f.name
        try:
            merged = json.loads(f.read_text('utf-8'))
        except ValueError:
            continue
        base = dict(merged)
        for part in parts:
            if rel not in changed_files(part):
                continue
            try:
                if part['kind'] == 'tree':
                    theirs = json.loads((Path(part['path']) / rel).read_text('utf-8'))
                else:
                    theirs = json.loads(git('show', '%s:%s' % (part['ref'], rel), check=False).stdout)
            except (OSError, ValueError):
                continue
            merged.update({k: v for k, v in theirs.items() if base.get(k) != v})
        f.write_text(json.dumps(merged, ensure_ascii=False, indent=1), 'utf-8')


def changed_files(src):
    """The files the lane changed against main (committed and, for a worktree, uncommitted): [path]."""
    if src.get('label') == 'main':
        return []
    if src['kind'] == 'combo':
        return sorted({f for p in src['parts'] for f in changed_files(p)})
    if src['kind'] == 'ref':
        out = git('diff', '--name-only', 'main...' + src['ref'], check=False).stdout
    else:
        p = src['path']
        base = git('merge-base', 'HEAD', 'main', cwd=p, check=False).stdout.strip()
        out = git('diff', '--name-only', base, cwd=p, check=False).stdout if base else ''
        out += git('ls-files', '-o', '--exclude-standard', cwd=p, check=False).stdout
    return sorted({x.strip() for x in out.splitlines() if x.strip()})


def added_lines(src, path):
    """The lines a lane added to one file against main."""
    if src['kind'] == 'combo':
        return [x for p in src['parts'] for x in added_lines(p, path)]
    if src['kind'] == 'ref':
        d = git('diff', '-U0', 'main...' + src['ref'], '--', path, check=False).stdout
    else:
        base = git('merge-base', 'HEAD', 'main', cwd=src['path'], check=False).stdout.strip()
        d = git('diff', '-U0', base, '--', path, cwd=src['path'], check=False).stdout if base else ''
        full = Path(src['path']) / path
        if not d and full.is_file() and not git('ls-files', path, cwd=src['path'], check=False).stdout.strip():
            return full.read_text('utf-8', 'replace').splitlines()            # a new, untracked file
    return [x[1:] for x in d.splitlines() if x.startswith('+') and not x.startswith('+++')]


# ------------------------------------------------------------------------------------------------------- servers
def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def wait_port(port, proc, timeout=180):
    end = time.time() + timeout
    while time.time() < end:
        if proc.poll() is not None:
            raise RuntimeError('server exited early (%s)' % proc.returncode)
        try:
            with socket.create_connection(('127.0.0.1', port), timeout=1):
                return
        except OSError:
            time.sleep(0.5)
    raise RuntimeError('server on port %d did not start' % port)


class Servers:
    """The engine (from the staged tree) and the local 3D assets, both on 127.0.0.1, stopped on exit."""

    def __init__(self, work):
        self.work, self.procs, self.logs = work, [], []

    def start(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith(('PYTHON', 'SAVEGARAGE_'))}
        self.assets_port = None
        if (ASSETS / 'manifest.json').is_file():
            self.assets_port = free_port()
            lg = open(self.work / 'assets.log', 'w')
            self.logs.append(lg)
            p = subprocess.Popen([sys.executable, '-I', str(TREE / 'tools/serve_assets3d.py'), str(ASSETS), '--port',
                                  str(self.assets_port)], stdout=lg, stderr=subprocess.STDOUT, env=env)
            self.procs.append(p)
            wait_port(self.assets_port, p)
        data = self.work / 'data'
        data.mkdir(exist_ok=True)
        cfg = {'models3d': {'assetsBase': 'http://127.0.0.1:%d/' % self.assets_port}} if self.assets_port else {}
        (data / 'config.json').write_text(json.dumps(cfg), 'utf-8')
        self.port = free_port()
        env.update(SAVEGARAGE_PORT=str(self.port), SAVEGARAGE_HOST='127.0.0.1', SAVEGARAGE_NO_BROWSER='1',
                   SAVEGARAGE_UPDATE_SERVER='http://127.0.0.1:9')
        lg = open(self.work / 'engine.log', 'w')
        self.logs.append(lg)
        p = subprocess.Popen([sys.executable, 'engine/app.py'], cwd=str(self.work), stdout=lg, stderr=subprocess.STDOUT,
                             env=env)
        self.procs.append(p)
        wait_port(self.port, p)
        self.url = 'http://127.0.0.1:%d/' % self.port
        return self

    def stop(self):
        for p in self.procs:
            if p.poll() is None:
                p.terminate()
        for p in self.procs:
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                p.kill()
        for lg in self.logs:
            lg.close()


# ------------------------------------------------------------------------------------------------------- static
JS_BANNED = [
    (re.compile(r'(?<![\w.$])eval\s*\('), 'eval('),
    (re.compile(r'\bnew\s+Function\b'), 'new Function'),
    (re.compile(r'\bnew\s+(?:Shared)?Worker\s*\('), 'a Web Worker'),
    (re.compile(r'\bimportScripts\s*\('), 'importScripts'),
    (re.compile(r'\bWebAssembly\s*\.'), 'WebAssembly'),
    (re.compile(r'\bserviceWorker\b'), 'a service worker'),
    (re.compile(r'^\s*import\s+[\w{*\'"]', re.M), 'a static import'),
    (re.compile(r'data-act\b'), 'data-act (the page listens to it)'),
    (re.compile(r'set(?:Timeout|Interval)\s*\(\s*[\'"`]'), 'a timer with a string'),
]
CSS_PHYSICAL = re.compile(r'(?<![\w-])(?:(?:margin|padding|border)-(?:left|right)(?:-[a-z]+)?|left|right|float|'
                          r'text-align|border-(?:top|bottom)-(?:left|right)-radius)\s*:\s*([^;}]*)', re.I)


def strip_js_comments(s):
    s = re.sub(r'/\*.*?\*/', lambda m: '\n' * m.group(0).count('\n'), s, flags=re.S)
    return re.sub(r'(^|[^:\\\'"`])//[^\n]*', r'\1', s)


def css_rules(text):
    """(selector, body, line) of each plain rule, @media and @supports looked into."""
    text = re.sub(r'/\*.*?\*/', lambda m: '\n' * m.group(0).count('\n'), text, flags=re.S)
    out, depth, start, sel = [], 0, 0, []
    i = 0
    while i < len(text):
        c = text[i]
        if c == '{':
            head = text[start:i].strip()
            sel.append(head)
            start = i + 1
            depth += 1
        elif c == '}':
            body = text[start:i]
            head = sel.pop() if sel else ''
            if head and not head.startswith('@') and not re.match(r'^(from|to|\d+%)', head):
                out.append((head, body, text.count('\n', 0, i) + 1))
            start = i + 1
            depth -= 1
        i += 1
    return out


def check_static(res, src, tree):
    wd = tree / 'ui/wardrobe'
    js = sorted(wd.glob('*.js'))
    css = sorted(wd.glob('*.css'))
    bad = []
    for f in js:
        r = subprocess.run(['node', '--check', str(f)], capture_output=True, text=True)
        if r.returncode:
            bad.append('%s: %s' % (f.name, r.stderr.strip().splitlines()[-1] if r.stderr.strip() else 'error'))
    res.add('static', '-', 'node --check ui/wardrobe/*.js', 'FAIL' if bad else 'PASS', '; '.join(bad) or '%d files' % len(js))
    # every module loads in Node with no DOM and exports NAME, LANE and create (private files: just load)
    probe = ("const fs=await import('node:fs');const out={};for(const f of process.argv.slice(1)){try{const m=await import"
             "('file://'+f);out[f]={ok:true,keys:Object.keys(m)}}catch(e){out[f]={ok:false,err:String(e&&e.message||e)}}}"
             "console.log(JSON.stringify(out))")
    r = subprocess.run(['node', '--input-type=module', '-e', probe, *map(str, js)], capture_output=True, text=True,
                       timeout=120, cwd=str(tree))
    try:
        loaded = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        loaded = {}
        res.add('static', '-', 'modules load in Node', 'FAIL', r.stderr.strip()[-300:])
    if loaded:
        modules = ['bus', 'store', 'data', 'viewer', 'lighting', 'builder', 'browse', 'looks', 'share']
        miss = []
        for f in js:
            o = loaded.get(str(f), {})
            if not o.get('ok'):
                miss.append('%s: %s' % (f.name, o.get('err', 'not loaded')))
            elif f.stem in modules and not {'NAME', 'LANE', 'create'} <= set(o['keys']):
                miss.append('%s: lacks %s' % (f.name, ', '.join(sorted({'NAME', 'LANE', 'create'} - set(o['keys'])))))
        res.add('static', '-', 'modules load in Node, no DOM', 'FAIL' if miss else 'PASS', '; '.join(miss) or '%d files' % len(js))
    found = []
    for f in js:
        body = strip_js_comments(f.read_text('utf-8', 'replace'))
        for rx, what in JS_BANNED:
            m = rx.search(body)
            if m:
                found.append('%s:%d %s' % (f.name, body.count('\n', 0, m.start()) + 1, what))
    res.add('static', '-', 'CSP-safe JS (no eval, Function, workers, WebAssembly, static import, data-act)',
            'FAIL' if found else 'PASS', '; '.join(found) or 'clean')
    sel_bad, phys = [], []
    for f in css:
        for sel, body, line in css_rules(f.read_text('utf-8', 'replace')):
            for s in sel.split(','):
                s = s.strip()
                if s and not re.match(r'^(:root\s+)?(html\[dir=["\']?rtl["\']?\]\s+|\[dir=["\']?rtl["\']?\]\s+)?\.wdx\b', s):
                    sel_bad.append('%s:%d %s' % (f.name, line, s[:50]))
            for m in CSS_PHYSICAL.finditer(body):
                v = m.group(1).strip().lower()
                if m.group(0).split(':')[0].strip().lower() in ('text-align', 'float') and v not in ('left', 'right'):
                    continue
                if m.group(0).split(':')[0].strip().lower() in ('left', 'right') and v in ('auto', ''):
                    continue
                phys.append('%s:%d %s' % (f.name, line, m.group(0).strip()[:40]))
    res.add('static', '-', 'CSS selectors start with .wdx', 'FAIL' if sel_bad else 'PASS',
            '; '.join(sel_bad[:12]) + (' (+%d)' % (len(sel_bad) - 12) if len(sel_bad) > 12 else '') or '%d files' % len(css))
    res.add('static', '-', 'logical CSS properties (RTL)', 'WARN' if phys else 'PASS',
            '; '.join(phys[:12]) + (' (+%d)' % (len(phys) - 12) if len(phys) > 12 else '') or 'clean')
    # em dashes: in the wardrobe files, and in what the lane added to the translations
    dash = ['%s' % f.name for f in js + css if '\u2014' in f.read_text('utf-8', 'replace')]
    changed = changed_files(src)
    for p in changed:
        if p.startswith('ui/i18n/') and p.endswith('.json'):
            n = sum('\u2014' in x for x in added_lines(src, p))
            if n:
                dash.append('%s (+%d lines)' % (p, n))
    res.add('static', '-', 'no em dash (wardrobe files, added translations)', 'FAIL' if dash else 'PASS',
            ', '.join(dash) or 'clean')
    # the clean-room list, over every file the lane changed (words compared by hash)
    hits = []
    for part in (src.get('parts') or [src]):
        hits += clean_room_hits(part, changed_files(part) if part is not src else changed)
    res.add('static', '-', 'clean room (no reference names in changed files)', 'FAIL' if hits else 'PASS',
            ', '.join(hits) or '%d changed files' % len(changed))
    # outside the lane's files: a list for the reviewer (CONTRACT.md section 2 decides who owns what)
    res.add('static', '-', 'files changed against main', 'INFO', ', '.join(changed[:40]) + (' (+%d)' % (len(changed) - 40)
                                                                                             if len(changed) > 40 else ''))
    manifest_size(res)


def clean_room_hits(src, changed):
    hits = []
    for p in changed:
        full = (Path(src['path']) / p) if src['kind'] == 'tree' else None
        try:
            text = full.read_text('utf-8', 'replace') if full and full.is_file() else (
                git('show', '%s:%s' % (src['ref'], p), check=False).stdout if src['kind'] == 'ref' else '')
        except (OSError, UnicodeDecodeError):
            continue
        words = set(re.findall(r'[a-z0-9]+', text.lower()))
        if any(hashlib.sha256(w.encode()).hexdigest() in CLEAN_ROOM for w in words):
            hits.append(p)
    return hits


def manifest_size(res):
    # the per-character wardrobe manifest, gzipped (lane C), when it exists in the assets
    for who in ('lucia', 'jason'):
        f = next((d / 'wardrobe' / ('%s.json' % who) for d in SPLITS if (d / 'wardrobe' / ('%s.json' % who)).is_file()), None)
        if f:
            res.metric('-', 'wardrobe/%s.json gzipped' % who, len(gzip.compress(f.read_bytes(), 9)), 'manifestGzipBytes', unit='B')
        else:
            res.add('perf', '-', 'wardrobe/%s.json gzipped' % who, 'SKIP', 'no split manifest in the assets yet (lane C)')


# ---------------------------------------------------------------------------------------------------- the browser
INIT = """(() => { try {
  if (localStorage.getItem('sg-wdx-preview') === null) localStorage.setItem('sg-wdx-preview', '1');
  // the idle animation (1.62.0) off unless a check turns it on: the budgets measure a view that holds still when idle
  const p = JSON.parse(localStorage.getItem('sg-wdx-prefs') || '{}');
  if (!('idle' in p)) { p.idle = false; localStorage.setItem('sg-wdx-prefs', JSON.stringify(p)); }
  localStorage.setItem('save-garage-language', %s);
  localStorage.setItem('save-garage-platform', 'playstation');
} catch (e) {} })();"""


def axe_source():
    for p in AXE:
        if p.is_file():
            return p.read_text('utf-8')
    return None


class Page:
    """One browser context for a view, with the probe, the console and the network recorded."""

    def __init__(self, browser, base, view, reduced=False):
        v = VIEWS[view]
        self.view, self.base = view, base
        self.ctx = browser.new_context(viewport=v['viewport'], device_scale_factor=v['device_scale_factor'],
                                       is_mobile=v['mobile'], has_touch=v['mobile'], locale='ar' if v['lang'] == 'ar' else 'en-GB',
                                       reduced_motion='reduce' if reduced else 'no-preference')
        self.ctx.add_init_script(INIT % json.dumps(v['lang']))
        self.ctx.add_init_script(path=str(HERE / 'probe.js'))
        self.p = self.ctx.new_page()
        self.console, self.requests, self.failed, self.csp_header = [], [], [], None
        self.p.on('console', lambda m: self.console.append((m.type, m.text[:400])) if m.type in ('error', 'warning') else None)
        self.p.on('pageerror', lambda e: self.console.append(('pageerror', str(e)[:400])))
        self.p.on('requestfailed', lambda r: self.failed.append((r.url, r.failure)))
        self.p.on('response', self._resp)

    def _resp(self, r):
        u = r.url
        if u.rstrip('/') == self.base.rstrip('/') and self.csp_header is None:
            self.csp_header = r.headers.get('content-security-policy')
        if '/wardrobe/' in u and u.startswith(self.base):
            self.requests.append((u, r.status))

    def ev(self, js, arg=None):
        return self.p.evaluate(js, arg)

    def snap(self):
        return self.ev('() => window.__wdxQA ? window.__wdxQA.snapshot() : null')

    def now(self):
        return self.ev('() => performance.now()')

    def close(self):
        try:
            self.ctx.close()
        except Exception:
            pass


def open_save(pg):
    """Opens the test save as the page's "Choose a file" does (POST /api/local-open), then reloads the page."""
    for _ in range(30):                  # 'busy' while the engine finishes something else: wait and ask again
        r = pg.ctx.request.post(pg.base + 'api/local-open?name=' + SAVE.name.replace(' ', '%20'), data=SAVE.read_bytes(),
                                headers={'Content-Type': 'application/octet-stream', 'Origin': pg.base.rstrip('/')}, timeout=180000)
        if r.status != 409:
            break
        pg.p.wait_for_timeout(2000)
    if not r.ok:
        log('opening the save failed: %s %s' % (r.status, r.text()[:200]))
        return False
    pg.p.reload(wait_until='domcontentloaded', timeout=120000)
    try:
        pg.p.wait_for_selector('[data-act="tab"][data-tab="wardrobe"]', timeout=180000)
    except Exception:
        return False
    return True


def open_editor(pg, timeout=120000):
    """Wardrobe > Outfit editor with the preview on; answers whether the editor's shell is drawn."""
    p = pg.p
    p.goto(pg.base, wait_until='domcontentloaded', timeout=120000)
    try:
        p.wait_for_selector('#app, main, body', timeout=120000)
        p.wait_for_function("() => document.querySelector('[data-act]') || document.body.innerText.length > 200", timeout=120000)
    except Exception:
        return False
    tab = p.locator('[data-act="tab"][data-tab="wardrobe"]')
    try:                                 # the save may be open already (another view opened it): its tabs come
        tab.first.wait_for(state='attached', timeout=20000)
    except Exception:
        st = pg.ev("() => fetch('/api/state').then(r => r.json()).catch(() => ({}))") or {}
        if st.get('localEdit'):
            p.reload(wait_until='domcontentloaded', timeout=120000)
            tab.first.wait_for(state='attached', timeout=180000)
        elif not open_save(pg):
            return False
    p.locator('[data-act="tab"][data-tab="wardrobe"]').first.click()
    p.wait_for_selector('[data-act="wd-sub"][data-sub="editor"]', timeout=timeout)
    p.locator('[data-act="wd-sub"][data-sub="editor"]').first.click()
    sw = p.locator('input[data-wdx-preview]')
    sw.first.wait_for(state='attached', timeout=timeout)
    if not sw.first.is_checked():
        sw.first.evaluate('el => el.click()')
    try:
        p.wait_for_selector('.wdx-root [data-wdx-shell]', timeout=timeout)
    except Exception:
        return False
    return True


def settle(pg, quiet_ms=600, max_ms=20000, need_draw=False):
    """Waits until the editor's canvases stopped drawing for quiet_ms (render on demand), at most max_ms."""
    end = time.time() + max_ms / 1000
    drew = False
    while time.time() < end:
        r = pg.ev("""([q]) => { const Q = window.__wdxQA, t = performance.now(), f = Q.framesSince(t - q);
            return {quiet: f.length > 2 && f.every(x => !x.draws), any: Q.frames.some(x => x.draws > 0)}; }""", [quiet_ms])
        drew = drew or r['any']
        if r['quiet'] and (drew or not need_draw):
            return True
        pg.p.wait_for_timeout(250)
    return False


def has_canvas(pg):
    return pg.ev("() => window.__wdxQA.editorCanvases().length") > 0


def stage_el(pg):
    """The stage's focusable element (the canvas or its box), or None."""
    loc = pg.p.locator('[data-wdx-region="stage"] canvas[tabindex], [data-wdx-region="stage"] [tabindex="0"]')
    return loc.first if loc.count() else None


def stage_shot(pg, path):
    """A picture of the stage region (the 3D view), scrolled to the middle of the window (clear of the page's sticky
    head); None when it can't be taken."""
    loc = pg.p.locator('[data-wdx-region="stage"]')
    if not loc.count():
        return None
    for attempt in range(2):
        try:
            loc.first.evaluate("el => el.scrollIntoView({block: 'center', inline: 'nearest'})")
            loc.first.screenshot(path=str(path), timeout=120000, animations='disabled')
            return path
        except Exception as e:
            log('stage picture %s failed (%s): %s' % (Path(path).name, attempt + 1, str(e).splitlines()[0][:120]))
    return None


def editor_shot(pg, path):
    """The whole editor: the element on a desktop, the window on a phone (the editor fills the screen there)."""
    if not VIEWS[pg.view]['mobile']:
        try:
            pg.p.locator('.wdx-root').first.screenshot(path=str(path), timeout=60000)
            return path
        except Exception as e:
            log('editor picture as an element failed, taking the window: %s' % str(e).splitlines()[0][:100])
    pg.p.screenshot(path=str(path), timeout=120000)
    return path


def img_diff(a, b):
    """Share of pixels (0..1) that differ by more than 24 levels in any channel; 1.0 when sizes differ."""
    from PIL import Image, ImageChops
    with Image.open(a) as x, Image.open(b) as y:
        if x.size != y.size:
            return 1.0
        d = ImageChops.difference(x.convert('RGB'), y.convert('RGB')).convert('L').point(lambda v: 255 if v > 24 else 0)
        return d.histogram()[255] / float(x.size[0] * x.size[1])


def distinct(res, view, name, shots, min_share=0.002):
    """Every picture differs from every other (each preset or mood really changes the view)."""
    same = []
    keys = [k for k in shots if shots[k]]
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            if img_diff(shots[a], shots[b]) < min_share:
                same.append('%s = %s' % (a, b))
    res.add('shots', view, name, 'FAIL' if same else 'PASS', ', '.join(same) or '%d pictures, all different' % len(keys))


def baseline(res, view, shots, lane_out):
    """Diffs each picture against the previous run's (lane_out/baselines), then keeps this run's as the new ones."""
    bdir = lane_out / 'baselines'
    bdir.mkdir(parents=True, exist_ok=True)
    changed, new = [], 0
    for key, path in shots.items():
        if not path:
            continue
        b = bdir / Path(path).name
        if b.is_file():
            d = img_diff(path, b)
            if d > 0.01:
                changed.append('%s %.1f%%' % (key, d * 100))
        else:
            new += 1
        shutil.copy2(path, b)
    res.add('shots', view, 'pictures against the last run', 'INFO' if not changed else 'WARN',
            ('changed: ' + ', '.join(changed)) if changed else ('%d new baselines' % new if new else 'no change'))


# --------------------------------------------------------------------------------------------------- the checks
def check_csp(res, pg, tree):
    view = pg.view
    h = pg.csp_header or ''
    need = ["worker-src 'none'", "object-src 'none'", "base-uri 'none'"]
    miss = [x for x in need if x not in h]
    bad = [x for x in ("'unsafe-eval'", "'wasm-unsafe-eval'") if x in h]
    res.add('csp', view, "page sent the app's CSP", 'FAIL' if (not h or miss or bad) else 'PASS',
            ('missing: %s' % ', '.join(miss) if miss else '') + (' allows %s' % ', '.join(bad) if bad else '') or h[:160])
    s = pg.snap() or {}
    v = s.get('csp') or []
    res.add('csp', view, 'no CSP violations', 'FAIL' if v else 'PASS',
            '; '.join('%s %s (%s:%s)' % (x['directive'], x['blocked'], Path(x['source']).name, x['line']) for x in v[:6]) or 'none')
    errs = [m for m in pg.console if m[0] in ('error', 'pageerror')] + [('error', e) for e in (s.get('errors') or [])]
    errs = [e for e in errs if 'favicon' not in e[1]]
    res.add('csp', view, 'no page or console errors', 'FAIL' if errs else 'PASS',
            '; '.join('%s: %s' % e for e in errs[:6]) or 'none')
    reqs = pg.requests
    failed = [u for u, st in reqs if st >= 400] + [u for u, _ in pg.failed if '/wardrobe/' in u]
    vers = {re.sub(r'^[^?]*', '', u) for u, _ in reqs}
    names = sorted({Path(u.split('?')[0]).name for u, _ in reqs})
    res.add('csp', view, 'ui/wardrobe/ files load (200)', 'FAIL' if (failed or not reqs) else 'PASS',
            ('failed: ' + ', '.join(Path(u.split('?')[0]).name for u in failed)) if failed else
            (', '.join(names) if reqs else 'no ui/wardrobe/ request seen'))
    res.add('csp', view, 'one version query on every ui/wardrobe/ file', 'PASS' if len(vers) == 1 and '' not in vers else 'WARN',
            ', '.join(sorted(vers))[:200])
    assets_failed = [u for u, f in pg.failed if '/wardrobe/' not in u and 'favicon' not in u and 'ABORTED' not in str(f)]
    if assets_failed:
        res.add('csp', view, 'other failed requests', 'WARN', '; '.join(u[:100] for u in assets_failed[:5]))


def check_a11y(res, pg, axe):
    view, p = pg.view, pg.p
    if axe:
        pg.ev(axe)   # evaluated through the DevTools protocol, so the page's CSP doesn't apply to it
        r = pg.ev("""async () => {
            const r = await axe.run(document.querySelector('.wdx-root'), {runOnly: {type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']},
              resultTypes: ['violations']});
            return r.violations.map(v => ({id: v.id, impact: v.impact, n: v.nodes.length,
              where: v.nodes.slice(0, 2).map(n => n.target.join(' ')).join(' | ')}));
        }""")
        serious = [v for v in r if v['impact'] in ('critical', 'serious')]
        other = [v for v in r if v not in serious]
        res.add('a11y', view, 'axe wcag2a/aa: critical and serious', 'FAIL' if serious else 'PASS',
                '; '.join('%s x%d (%s)' % (v['id'], v['n'], v['where'][:80]) for v in serious) or 'none')
        if other:
            res.add('a11y', view, 'axe wcag2a/aa: moderate and minor', 'WARN',
                    '; '.join('%s x%d (%s)' % (v['id'], v['n'], v['where'][:80]) for v in other))
    else:
        res.add('a11y', view, 'axe-core', 'SKIP', 'axe.min.js not found (SG_QA_AXE)')
    o = pg.ev("""() => {
        const root = document.querySelector('.wdx-root'), out = {small: [], noname: [], live: 0, overflow: 0};
        if (!root) return out;
        const live = root.querySelector('[aria-live]'); out.live = live ? 1 : 0;
        out.overflow = Math.max(0, root.scrollWidth - root.clientWidth);
        out.docOverflow = Math.max(0, document.documentElement.scrollWidth - window.innerWidth);
        const rb = root.getBoundingClientRect(); out.wide = [];
        for (const el of root.querySelectorAll('*')) {
          const r = el.getBoundingClientRect();
          if (r.width && (r.right > rb.right + 1 || r.left < rb.left - 1)) out.wide.push((el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\s+/).join('.') : el.tagName.toLowerCase()) + ' ' + Math.round(Math.max(r.right - rb.right, rb.left - r.left)) + 'px');
          if (out.wide.length >= 4) break;
        }
        for (const el of root.querySelectorAll('button, a[href], input:not([type=hidden]), select, textarea, [role=button], [role=tab], [role=option], [role=gridcell][tabindex], [tabindex="0"]')) {
          const r = el.getBoundingClientRect();
          if (!r.width || !r.height || getComputedStyle(el).visibility === 'hidden') continue;
          if (el.closest('.vh')) continue;
          const lbl = el.closest('label'), box = lbl ? lbl.getBoundingClientRect() : r;
          if (Math.min(box.width, box.height) < 43.5) out.small.push((el.getAttribute('aria-label') || el.textContent || el.className || el.tagName).trim().slice(0, 30) + ' ' + Math.round(box.width) + 'x' + Math.round(box.height));
        }
        return out;
    }""")
    res.add('a11y', view, 'a live region in the editor', 'PASS' if o.get('live') else 'FAIL', '')
    if VIEWS[view]['mobile']:
        res.add('a11y', view, '44 px touch targets', 'FAIL' if o['small'] else 'PASS',
                '; '.join(o['small'][:10]) + (' (+%d)' % (len(o['small']) - 10) if len(o['small']) > 10 else '') or 'all >= 44 px')
    res.add('a11y', view, 'no sideways overflow', 'FAIL' if (o.get('docOverflow', 0) > 1 or (o.get('overflow', 0) > 4 and o.get('wide'))) else 'PASS',
            'editor %spx, page %spx past the edge%s' % (o.get('overflow'), o.get('docOverflow'),
                                                         ('; ' + ', '.join(o['wide'])) if o.get('wide') else ''))
    if VIEWS[view]['lang'] == 'ar':
        t = pg.ev("""() => {
            const root = document.querySelector('.wdx-root'), out = [];
            const LATIN_OK = /\\b(Lucia|Jason|HD\\+?|3D|SG1|PNG|JSON|WebP|Ctrl|Shift|Esc|Enter|Tab)\\b/g;   // names and key words stay in Latin letters
            const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
            for (let n = w.nextNode(); n; n = w.nextNode()) {
              const s = n.nodeValue.trim(), el = n.parentElement;
              if (!s || !/[A-Za-z]{3,}/.test(s.replace(LATIN_OK, '')) || el.closest('[data-no-i18n], script, style, code, kbd')) continue;
              const r = el.getBoundingClientRect(); if (!r.width && !el.closest('.vh')) continue;
              out.push(s.slice(0, 50));
            }
            for (const el of root.querySelectorAll('[aria-label], [title], [placeholder]')) {
              if (el.closest('[data-no-i18n]')) continue;
              for (const a of ['aria-label', 'title', 'placeholder']) { const v = el.getAttribute(a); if (v && /[A-Za-z]{3,}/.test(v.replace(LATIN_OK, '')) && !/[\\u0600-\\u06ff]/.test(v)) out.push(a + '=' + v.slice(0, 40)); }
            }
            const R = n => { const e = root.querySelector('[data-wdx-region="' + n + '"]'); if (!e) return null; const b = e.getBoundingClientRect(); return b.width ? b.left + b.width / 2 : null; };
            return {dir: document.documentElement.dir, untranslated: [...new Set(out)], looks: R('looks'), browse: R('browse')};
        }""")
        res.add('a11y', view, 'Arabic: page is right to left', 'PASS' if t['dir'] == 'rtl' else 'FAIL', 'dir=%s' % t['dir'])
        u = t['untranslated']
        res.add('a11y', view, 'Arabic: no English left in the editor', 'WARN' if u else 'PASS',
                '; '.join(u[:12]) + (' (+%d)' % (len(u) - 12) if len(u) > 12 else '') or 'none')
        if t['looks'] is not None and t['browse'] is not None:
            res.add('a11y', view, 'Arabic: columns mirror (Looks on the right)', 'PASS' if t['looks'] > t['browse'] else 'FAIL',
                    'looks x=%d, browse x=%d' % (t['looks'], t['browse']))


def tab_walk(pg, limit=90):
    """Tabs from the preview switch through the editor: the stops inside it, and whether focus left it again."""
    p = pg.p
    sw = p.locator('input[data-wdx-preview]').first
    sw.focus()
    stops, left = [], False
    for _ in range(limit):
        p.keyboard.press('Tab')
        d = pg.ev("""() => {
            const el = document.activeElement, root = document.querySelector('.wdx-root');
            if (!el || !root) return {inside: false};
            const inside = root.contains(el);
            const cs = getComputedStyle(el);
            const ring = (cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) > 0) || (cs.boxShadow && cs.boxShadow !== 'none');
            const name = (el.getAttribute('aria-label') || el.labels?.[0]?.textContent || el.textContent || el.getAttribute('title') || '').trim().replace(/\\s+/g, ' ').slice(0, 30);
            const region = el.closest('[data-wdx-region]')?.dataset.wdxRegion || '';
            return {inside, ring, name, region, tag: el.tagName.toLowerCase(), tabindex: el.getAttribute('tabindex')};
        }""")
        if d['inside']:
            stops.append(d)
        elif stops:
            left = True
            break
    return stops, left


def check_keys(res, pg, out, shots):
    view, p = pg.view, pg.p
    stops, left = tab_walk(pg)
    if not stops:
        res.add('keys', view, 'Tab reaches the editor', 'FAIL', 'no stop inside .wdx-root')
        return
    noring = ['%s "%s" (%s)' % (s['tag'], s['name'], s['region'] or 'shell') for s in stops if not s['ring']]
    pos = ['%s "%s"' % (s['tag'], s['name']) for s in stops if (s['tabindex'] or '0').lstrip('-').isdigit() and int(s['tabindex'] or 0) > 0]
    regions = []
    for s in stops:
        if s['region'] and s['region'] not in regions:
            regions.append(s['region'])
    res.add('keys', view, 'Tab path through the editor', 'PASS' if left else 'WARN',
            '%d stops, regions in order: %s%s' % (len(stops), ' > '.join(regions), '' if left else '; focus never left the editor in 90 tabs'))
    res.add('keys', view, 'visible focus on every stop', 'FAIL' if noring else 'PASS', '; '.join(noring[:8]) or 'all')
    res.add('keys', view, 'no positive tabindex', 'FAIL' if pos else 'PASS', '; '.join(pos[:8]) or 'none')
    who = [s for s in stops if s['name'] in ('Lucia', 'Jason')]
    res.add('keys', view, 'Lucia and Jason reachable', 'PASS' if len(who) >= 2 else 'FAIL', '%d of 2' % len(who))
    # Browse: roving tabindex (one tile in the tab order), arrows move
    n = tile_locator(pg).count()
    if n > 1:
        t0 = pg.ev(TABBABLE_TILES + '.length')
        res.add('keys', view, 'Browse: roving tabindex (one tile in the Tab order)', 'PASS' if t0 == 1 else 'FAIL', '%d of %d tiles tabbable' % (t0, n))
        if pg.ev('(() => { const t = ' + TABBABLE_TILES + '[0]; if (!t) return false; t.focus(); return true; })()'):
            keep = '() => { window.__wdxQAel = document.activeElement; }'
            moved = '() => document.activeElement !== window.__wdxQAel'
            pg.ev(keep)
            p.keyboard.press('ArrowRight' if VIEWS[view]['lang'] != 'ar' else 'ArrowLeft')
            p.wait_for_timeout(150)
            a = pg.ev(moved)
            pg.ev(keep)
            p.keyboard.press('ArrowDown')
            p.wait_for_timeout(150)
            b = pg.ev(moved)
            res.add('keys', view, 'Browse: arrow keys move between tiles', 'PASS' if a and b else 'FAIL',
                    'right %s, down %s' % ('moved' if a else 'stayed', 'moved' if b else 'stayed'))
    else:
        res.add('keys', view, 'Browse: roving tabindex', 'SKIP', 'no tiles yet (lane D)')
    # the stage keys
    st = stage_el(pg)
    if not st or not has_canvas(pg):
        res.add('keys', view, 'stage keys (1 to 7, arrows, +/-, R)', 'SKIP', 'no 3D stage yet (lane A)')
        return
    st.focus()
    settle(pg)
    base = stage_shot(pg, out / ('%s-key-base.png' % view))
    moved = {}
    for key, name in (('ArrowLeft', 'turn'), ('+', 'zoom'), ('r', 'reset')):
        st.focus()
        p.keyboard.press(key)
        settle(pg)
        moved[name] = stage_shot(pg, out / ('%s-key-%s.png' % (view, name)))
    turned = base and moved['turn'] and img_diff(base, moved['turn']) > 0.002
    zoomed = moved['turn'] and moved['zoom'] and img_diff(moved['turn'], moved['zoom']) > 0.002
    res.add('keys', view, 'stage: arrow turns, + zooms', 'PASS' if (turned and zoomed) else 'FAIL',
            'turn %s, zoom %s' % ('ok' if turned else 'no change', 'ok' if zoomed else 'no change'))
    # presets 1 to 7 (the pictures go to the shots check)
    for i, name in enumerate(CAMERAS, 1):
        st.focus()
        p.keyboard.press(str(i))
        settle(pg)
        shots['cam-%d-%s' % (i, name)] = stage_shot(pg, out / ('%s-cam-%d-%s.png' % (view, i, name)))


TILE_SEL = ('[data-wdx-region="browse"] [data-wdx-tile], [data-wdx-region="browse"] [role=gridcell], '
            '[data-wdx-region="browse"] [role=option]')
# the focusable things of the Browse tiles that are in the Tab order (a roving tabindex leaves one)
TABBABLE_TILES = ("[...new Set([...document.querySelectorAll('%s')].flatMap(t => [t, ...t.querySelectorAll('button, a[href], "
                  "input, select, [tabindex]')]))].filter(e => e.tabIndex >= 0 && !e.disabled && e.getClientRects().length)" % TILE_SEL)


def tile_locator(pg):
    return pg.p.locator(TILE_SEL)


def check_reduced_motion(res, browser, base):
    """Under prefers-reduced-motion a camera preset is instant: at most 3 frames drawn after the key."""
    pg = Page(browser, base, 'desktop', reduced=True)
    try:
        if not open_editor(pg):
            res.add('keys', 'desktop', 'reduced motion: instant camera', 'SKIP', 'editor did not open')
            return
        settle(pg, need_draw=True, max_ms=60000)
        st = stage_el(pg)
        if not st or not has_canvas(pg):
            res.add('keys', 'desktop', 'reduced motion: instant camera', 'SKIP', 'no 3D stage yet (lane A)')
            return
        work = Path(tempfile.mkdtemp())
        a = stage_shot(pg, work / 'a.png')
        st.focus()
        t = pg.now()
        pg.p.keyboard.press('3')
        settle(pg)
        n = pg.ev('([t]) => window.__wdxQA.framesSince(t).filter(f => f.draws > 0).length', [t])
        b = stage_shot(pg, work / 'b.png')
        moved = bool(a and b and img_diff(a, b) > 0.002)
        shutil.rmtree(work, ignore_errors=True)
        res.add('keys', 'desktop', 'reduced motion: instant camera', 'PASS' if (moved and n <= 3) else 'FAIL',
                '%d frames drawn after the key, the view %s' % (n, 'changed' if moved else 'did not change'))
    finally:
        pg.close()


def check_perf(res, pg, first_open_at):
    view, p = pg.view, pg.p
    s = pg.snap()
    cs = s['canvases']
    if not cs:
        res.add('perf', view, '3D budgets', 'SKIP', 'no 3D canvas in the editor yet (lane A)')
        res.metric(view, 'editor DOM elements', s['wdxDom'], None, kind='info')
        tiles(res, pg)
        return
    c = cs[0]
    q = pg.ev("() => localStorage.getItem('sg-3d-quality') || ''") or 'web'
    q = q if q in ('simple', 'web', 'hd') else 'web'
    cold = pg.ev('([t]) => window.__wdxQA.firstBody(t)', [s['shellAt']]) if s['shellAt'] is not None else None
    if cold is not None:
        res.metric(view, 'first lit frame (cold)', cold, 'firstFrameMs.cold', kind='timing', unit='ms')
    else:
        res.add('perf', view, 'first lit frame (cold)', 'FAIL', 'no frame with the character (>= 5000 triangles) was drawn')
    res.metric(view, 'pixel ratio (canvas px / CSS px)', c['ratio'], 'pixelRatio.' + q, unit='x',
               note='device %sx' % VIEWS[view]['device_scale_factor'])
    # steady frames: draw calls and triangles of a full outfit (the largest frame seen)
    fr = pg.ev('() => window.__wdxQA.frames.filter(f => f.draws > 0)')
    if fr:
        res.metric(view, 'draw calls per frame (max)', max(f['draws'] for f in fr), 'drawCalls')
        res.metric(view, 'triangles per frame (max)', max(f['tris'] for f in fr), 'triangles.' + ('hd' if q == 'hd' else 'web'))
    # idle: nothing drawn while nobody touches it
    settle(pg, max_ms=8000)
    t = pg.now()
    p.wait_for_timeout(2000)
    idle = pg.ev('([t]) => window.__wdxQA.framesSince(t).filter(f => f.draws > 0).length', [t])
    res.metric(view, 'frames drawn while idle (2 s)', idle, None, kind='zero')
    # interacting: drag across the stage
    box = p.locator('[data-wdx-region="stage"] canvas').first.bounding_box()
    if box:
        x, y = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2
        t0 = pg.now()
        p.mouse.move(x, y)
        p.mouse.down()
        for i in range(40):
            p.mouse.move(x + (i % 20 - 10) * 8, y, steps=1)
            p.wait_for_timeout(16)
        p.mouse.up()
        t1 = pg.now()
        f = [x for x in pg.ev('([a, b]) => window.__wdxQA.framesSince(a, b)', [t0, t1]) if x['draws'] > 0]
        js = sorted(x.get('js', 0) for x in f)
        if js:
            res.metric(view, 'script time per frame while dragging (p95)', js[int(0.95 * (len(js) - 1))],
                       'frameMs.' + ('phone' if VIEWS[view]['mobile'] else 'desktop'), kind='timing', unit='ms',
                       note='the page\'s animation-frame callbacks, median %s ms' % js[len(js) // 2])
        dts = sorted(x['dt'] for x in f[1:])
        if dts:
            res.metric(view, 'frame time while dragging (p95)', dts[int(0.95 * (len(dts) - 1))],
                       'frameMs.' + ('phone' if VIEWS[view]['mobile'] else 'desktop'), kind='timing', unit='ms',
                       note='%d frames, median %s ms (SwiftShader)' % (len(dts), dts[len(dts) // 2]))
        else:
            res.add('perf', view, 'frame time while dragging', 'FAIL', 'dragging the stage drew nothing')
    s = pg.snap()
    res.metric(view, 'GPU memory estimate', int(s['gpu']['total']), 'gpuBytes.' + q, unit='B',
               note='textures %d MB, buffers %d MB' % (s['gpu']['textures'] / 2 ** 20, s['gpu']['buffers'] / 2 ** 20))
    res.metric(view, 'JS heap', s['heap'], None, kind='info', unit='B')
    res.metric(view, 'editor DOM elements', s['wdxDom'], None, kind='info')
    tiles(res, pg)
    tryon(res, pg)
    # warm: the preview off and on again in the same page (cached files)
    flip = "el => el.click()"          # the switch's own input (its track covers it for a pointer)
    try:
        p.locator('input[data-wdx-preview]').first.evaluate(flip)
        p.wait_for_selector('.wdx-root [data-wdx-shell]', state='detached', timeout=30000)
        p.locator('input[data-wdx-preview]').first.wait_for(state='attached', timeout=30000)
        p.locator('input[data-wdx-preview]').first.evaluate(flip)
        p.wait_for_selector('.wdx-root [data-wdx-shell]', timeout=60000)
        end = time.time() + 90
        while time.time() < end:
            s = pg.snap()
            warm = pg.ev('([t]) => window.__wdxQA.firstBody(t)', [s['shellAt']]) if s['shellAt'] is not None else None
            if warm is not None:
                res.metric(view, 'first lit frame (warm)', warm, 'firstFrameMs.warm', kind='timing', unit='ms')
                break
            p.wait_for_timeout(250)
        else:
            res.add('perf', view, 'first lit frame (warm)', 'FAIL', 'no frame with the character within 90 s of turning the preview on again')
    except Exception as e:
        res.add('perf', view, 'first lit frame (warm)', 'FAIL', 'could not turn the preview off and on: %s' % e)


def tiles(res, pg):
    n = tile_locator(pg).count()
    if n:
        res.metric(pg.view, 'Browse tiles in the DOM', n, 'domTiles')
    else:
        res.add('perf', pg.view, 'Browse tiles in the DOM', 'SKIP', 'no tiles yet (lane D)')


def tryon(res, pg):
    """Enter on the first tile: the time until the 3D view draws a different outfit, then Ctrl+Z."""
    if not tile_locator(pg).count() or not has_canvas(pg):
        res.add('perf', pg.view, 'try-on time', 'SKIP', 'no tiles or no 3D stage yet (lanes A and D)')
        return
    settle(pg)
    before = pg.ev('() => { const f = window.__wdxQA.frames.filter(x => x.draws > 0); return f.length ? f[f.length - 1].tris : 0; }')
    if not pg.ev('(() => { const t = ' + TABBABLE_TILES + '[0]; if (!t) return false; t.focus(); return true; })()'):
        res.add('perf', pg.view, 'try-on time', 'FAIL', 'no tile can take the focus')
        return
    m = pg.now()
    pg.p.keyboard.press('Enter')
    end = time.time() + 20
    done = None
    while time.time() < end and done is None:
        pg.p.wait_for_timeout(100)
        done = pg.ev("""([m, b]) => { const f = window.__wdxQA.framesSince(m).find(x => x.draws > 0 && x.tris !== b); return f ? f.t - m : null; }""", [m, before])
    if done is None:
        res.add('perf', pg.view, 'try-on time', 'WARN', 'Enter on the first tile changed no triangle count in the 3D view within '
                '20 s (a piece with no 3D model, or one drawn with the same count)')
    else:
        res.metric(pg.view, 'try-on time (Enter to new frame)', round(done), 'tryOnMs.cold', kind='timing', unit='ms')
    lt = pg.ev('([m]) => window.__wdxQA.longtasks.filter(x => x.at >= m).map(x => x.ms)', [m])
    res.metric(pg.view, 'longest main-thread task in a try-on', max(lt) if lt else 0, 'longTaskMs', kind='timing', unit='ms')
    undo = pg.p.locator('[data-wdx-undo]').first
    can = undo.count() and not undo.is_disabled()
    pg.p.keyboard.press('Control+z')
    pg.p.wait_for_timeout(500)
    res.add('keys', pg.view, 'Ctrl+Z undoes a try-on', 'PASS' if can and undo.is_disabled() else 'FAIL',
            'Undo was %s after the try-on, %s after Ctrl+Z' % ('on' if can else 'off', 'off' if undo.is_disabled() else 'on'))
    # memory over repeated try-ons: what the GPU and the JS heap hold after 4 more wear and undo rounds
    settle(pg)
    g0 = pg.snap()
    for _ in range(4):
        if not pg.ev('(() => { const t = ' + TABBABLE_TILES + '[0]; if (!t) return false; t.focus(); return true; })()'):
            break
        pg.p.keyboard.press('Enter')
        settle(pg, max_ms=8000)
        pg.p.keyboard.press('Control+z')
        settle(pg, max_ms=8000)
    g1 = pg.snap()
    res.metric(pg.view, 'GPU memory growth over 4 try-on rounds', int(g1['gpu']['total'] - g0['gpu']['total']), None,
               kind='info', unit='B', note='JS heap %+d KB' % ((g1['heap'] - g0['heap']) // 1024))


def press(loc):
    """A click, or the element's own click() when something lies over it (a phone sheet, the footer)."""
    try:
        loc.click(timeout=8000)
    except Exception:
        loc.evaluate('el => el.click()')


def check_moods(res, pg, out, shots):
    """Each lighting mood by its name (CONTRACT.md MOODS labels), its popover closed again before the picture."""
    view, p = pg.view, pg.p
    stage_r = p.locator('[data-wdx-region="stage"]')

    def control(label):
        for role in ('button', 'radio', 'menuitemradio', 'option'):
            loc = stage_r.get_by_role(role, name=label, exact=True)
            if loc.count():
                return loc.first
        return None

    found = 0
    for key, label in MOODS:
        c = control(label)
        if c is None:                    # the moods may sit behind a "Lighting mood" button
            opener = stage_r.get_by_role('button', name=re.compile(r'mood|lighting', re.I))
            if opener.count():
                press(opener.first)
                p.wait_for_timeout(200)
                c = control(label)
        if c is None:
            sel = p.locator('[data-wdx-region="stage"] select:has(option:text-is("%s"))' % label)
            if not sel.count():
                continue
            sel.first.select_option(label=label)
        else:
            press(c)
        found += 1
        p.keyboard.press('Escape')
        settle(pg)
        shots['mood-' + key] = stage_shot(pg, out / ('%s-mood-%s.png' % (view, key)))
    if not found:
        res.add('shots', view, 'lighting moods', 'SKIP', 'no mood controls in the stage yet (lane B)')
    elif found < len(MOODS):
        res.add('shots', view, 'lighting moods', 'FAIL', 'found %d of %d mood controls by name' % (found, len(MOODS)))


def phone_layout(res, pg):
    """Phone: the stage stays in view (about 55% of the height) when the page scrolls."""
    r = pg.ev("""async () => {
        const st = document.querySelector('[data-wdx-region="stage"]');
        if (!st) return null;
        st.scrollIntoView({block: 'start'});
        await new Promise(r => setTimeout(r, 200));
        const a = st.getBoundingClientRect();
        window.scrollBy(0, 600);
        await new Promise(r => setTimeout(r, 300));
        const b = st.getBoundingClientRect();
        return {h: a.height, vh: innerHeight, topAfter: b.top, bottomAfter: b.bottom};
    }""")
    if not r:
        res.add('a11y', pg.view, 'phone: stage stays in view', 'SKIP', 'no stage region drawn')
        return
    share = r['h'] / r['vh']
    if share < 0.25:
        res.add('a11y', pg.view, 'phone: stage stays in view while scrolling', 'FAIL',
                'the stage is %dpx high (%d%% of the window; the spec asks about 55%%)' % (r['h'], share * 100))
        pg.ev('() => window.scrollTo(0, 0)')
        return
    stays = r['bottomAfter'] > 0.3 * r['h'] and r['topAfter'] < r['vh']
    res.add('a11y', pg.view, 'phone: stage stays in view while scrolling', 'PASS' if stays else 'FAIL',
            'stage %d%% of the height, top after scrolling %dpx' % (share * 100, r['topAfter']))
    pg.ev('() => window.scrollTo(0, 0)')


# --------------------------------------------------------------------------------------------------- the judge
def judge(res, tree):
    """tools/w3bench.mjs reads index.BUDGETS from the tree under test and judges every metric."""
    bench = TREE / 'tools/w3bench.mjs'
    f = Path(tempfile.mkstemp(suffix='.json')[1])
    f.write_text(json.dumps(res.metrics), 'utf-8')
    try:
        r = subprocess.run(['node', str(bench), '--root', str(tree), '--metrics', str(f)], capture_output=True, text=True, timeout=120)
        out = json.loads(r.stdout)
    except (ValueError, subprocess.SubprocessError) as e:
        res.add('perf', '-', 'w3bench', 'FAIL', 'could not judge the budgets: %s %s' % (e, (r.stderr if 'r' in dir() else '')[-200:]))
        return
    finally:
        f.unlink(missing_ok=True)
    for m in out:
        res.add('perf', m['view'], m['name'], m['status'], m['detail'], value=m['value'], budget=m.get('limit'))


# --------------------------------------------------------------------------------------------------- one run
def run_one(src, out_root, views, checks, keep=False, chrome=None):
    lane_out = out_root / src['label']
    shots_dir = lane_out / 'shots'
    if shots_dir.exists():
        shutil.rmtree(shots_dir)
    shots_dir.mkdir(parents=True, exist_ok=True)
    res = Results()
    work = Path(tempfile.mkdtemp(prefix='wdxqa-%s-' % src['label']))
    t_start = time.time()
    log('testing %s (%s %s, %s)' % (src['label'], src['kind'], src.get('path') or src.get('ref'), src['commit']))
    stage(src, work)
    srv = None
    try:
        if 'static' in checks:
            check_static(res, src, work)
        if set(checks) - {'static'}:
            srv = Servers(work).start()
            log('engine on', srv.url, 'assets on', srv.assets_port)
            run_browser(res, srv, src, views, checks, lane_out, shots_dir, chrome)
        judge(res, work)
    finally:
        if srv:
            srv.stop()
        if keep:
            log('kept', work)
        else:
            shutil.rmtree(work, ignore_errors=True)
    summary = {'lane': src['label'], 'fingerprint': fingerprint(src), 'source': src.get('path') or src.get('ref'), 'commit': src['commit'],
               'dirty': src['dirty'], 'when': time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime()),
               'seconds': round(time.time() - t_start), 'views': views, 'checks': list(checks),
               'items': res.items, 'metrics': res.metrics}
    (lane_out / 'results.json').write_text(json.dumps(summary, indent=1), 'utf-8')
    (lane_out / 'report.md').write_text(report_md(summary), 'utf-8')
    counts = tally(res.items)
    log('%s: %s (%ds) -> %s' % (src['label'], ', '.join('%s %d' % kv for kv in counts.items()), summary['seconds'], lane_out / 'report.md'))
    return summary


def run_browser(res, srv, src, views, checks, lane_out, shots_dir, chrome):
    from playwright.sync_api import sync_playwright
    axe = axe_source() if 'a11y' in checks else None
    with sync_playwright() as pw:
        exe = chrome or os.environ.get('SG_QA_CHROME') or next((c for c in CHROMES if Path(c).is_file()), None)
        b = pw.chromium.launch(headless=True, args=SWIFTSHADER, executable_path=exe)
        try:
            for view in views:
                pg = Page(b, srv.url, view)
                try:
                    t = time.time()
                    if not open_editor(pg):
                        res.add('csp', view, 'editor opens (Wardrobe > Outfit editor, preview on)', 'FAIL',
                                'the shell never appeared; console: %s' % '; '.join(m[1] for m in pg.console[:3]))
                        pg.p.screenshot(path=str(shots_dir / ('%s-failed.png' % view)))
                        continue
                    res.add('csp', view, 'editor opens (Wardrobe > Outfit editor, preview on)', 'PASS', '%.1f s' % (time.time() - t))
                    settle(pg, need_draw=has_canvas(pg), max_ms=60000)
                    editor_shot(pg, shots_dir / ('%s-editor.png' % view))
                    if 'csp' in checks:
                        check_csp(res, pg, srv.work)
                    if 'a11y' in checks:
                        check_a11y(res, pg, axe)
                        if VIEWS[view]['mobile']:
                            phone_layout(res, pg)
                    shots = {}
                    if 'keys' in checks and view != 'ar':
                        check_keys(res, pg, shots_dir, shots)
                    if 'shots' in checks and view != 'ar':
                        check_moods(res, pg, shots_dir, shots)
                        cams = {k: v for k, v in shots.items() if k.startswith('cam-')}
                        moods = {k: v for k, v in shots.items() if k.startswith('mood-')}
                        if cams:
                            distinct(res, view, 'camera presets look different', cams)
                        elif 'keys' in checks:
                            res.add('shots', view, 'camera presets', 'SKIP', 'no 3D stage yet (lane A)')
                        if moods and has_canvas(pg):
                            distinct(res, view, 'lighting moods look different', moods)
                        elif moods:
                            res.add('shots', view, 'lighting moods look different', 'SKIP', 'no 3D stage to light (lane A)')
                        baseline(res, view, {**shots, 'editor': shots_dir / ('%s-editor.png' % view)}, lane_out)
                    if 'perf' in checks and view != 'ar':
                        check_perf(res, pg, t)
                    if 'csp' in checks:          # anything that went wrong while the checks drove the page
                        s = pg.snap() or {}
                        late = (s.get('csp') or []) + [e for e in (s.get('errors') or [])]
                        late_console = [m for m in pg.console if m[0] in ('error', 'pageerror')]
                        if late or late_console:
                            res.add('csp', view, 'no errors while driving the editor', 'FAIL',
                                    '; '.join(str(x)[:120] for x in (late + late_console)[:5]))
                        else:
                            res.add('csp', view, 'no errors while driving the editor', 'PASS', 'none')
                except Exception as e:
                    res.add('csp', view, 'harness', 'FAIL', 'the run stopped: %s: %s' % (type(e).__name__, str(e)[:300]))
                    try:
                        pg.p.screenshot(path=str(shots_dir / ('%s-error.png' % view)))
                    except Exception:
                        pass
                finally:
                    pg.close()
            if 'keys' in checks and 'desktop' in views:
                check_reduced_motion(res, b, srv.url)
        finally:
            b.close()


# --------------------------------------------------------------------------------------------------- reports
ORDER = ['FAIL', 'WARN', 'PASS', 'SKIP', 'INFO']


def tally(items):
    c = {k: 0 for k in ORDER}
    for i in items:
        c[i['status']] = c.get(i['status'], 0) + 1
    return {k: v for k, v in c.items() if v}


def report_md(s):
    lines = ['# Wardrobe 3D QA: %s' % s['lane'], '',
             '%s, commit %s%s, %s, %d s. Views: %s.' % (s['source'], s['commit'], ' + %d uncommitted' % s['dirty'] if s['dirty'] else '',
                                                        s['when'], s['seconds'], ', '.join(s['views'])), '',
             '| Check | View | What | Status | Detail |', '|---|---|---|---|---|']
    for i in sorted(s['items'], key=lambda i: (ORDER.index(i['status']) if i['status'] in ORDER else 9, i['check'], i['view'])):
        lines.append('| %s | %s | %s | %s | %s |' % (i['check'], i['view'], i['name'], i['status'], i['detail'].replace('|', '/')))
    return '\n'.join(lines) + '\n'


def status_md(out_root, status_file):
    rows = []
    for lane in LANES:
        f = out_root / lane / 'results.json'
        if not f.is_file():
            src = resolve(lane=lane)
            merged = lane in 'abcdefgh' and git('merge-base', '--is-ancestor', 'wdx-%s-157' % lane, 'main', check=False).returncode == 0
            rows.append('| %s | %s | %s | | | | | |' % (lane, 'no branch yet' if not src else src['commit'],
                                                       'merged into main, tested there' if merged else 'not run'))
            continue
        s = json.loads(f.read_text('utf-8'))
        c = tally(s['items'])
        per = {}                         # each check's worst status (INFO doesn't count)
        for i in s['items']:
            k, st = i['check'], i['status']
            if st != 'INFO' and (k not in per or ORDER.index(st) < ORDER.index(per[k])):
                per[k] = st
        fails = [i for i in s['items'] if i['status'] == 'FAIL']
        top = '; '.join('%s/%s: %s' % (i['view'], i['name'], i['detail'][:70]) for i in fails[:3]).replace('|', '/')
        rows.append('| %s | %s%s | %s | %s | %s | %s | %s | %s |' % (
            lane, s['commit'], ' +%d' % s['dirty'] if s['dirty'] else '', s['when'][5:],
            ' '.join('%s %d' % (k, v) for k, v in c.items()),
            ' '.join('%s:%s' % (k, per.get(k, '-')) for k in CHECKS if k in per),
            next((i['detail'][:40] for i in s['items'] if i['name'].startswith('draw calls')), '-'),
            next((('%s ms' % i['value']) for i in s['items'] if i['name'].startswith('first lit frame (cold)')), '-'),
            top or 'none'))
    text = ['# Wardrobe 3D: QA status (05)', '',
            'Lane I harness: `python3 -I tests/ui/wardrobe3d/run.py --lane <main|a..h>` from the wdx-i-157 worktree '
            '(/home/helm/sandbox/wdx-i-157), or `--all`. Each lane\'s full report: dev_scratch/research/wardrobe3d/qa/'
            '<lane>/report.md, screenshots beside it. Timing budgets are WARN only (SwiftShader, no GPU, load about 45).', '',
            '| Lane | Commit | Run (UTC) | Totals | Per check | Draw calls | First lit frame | First FAILs |',
            '|---|---|---|---|---|---|---|---|'] + rows
    notes = ''
    if status_file.is_file():                    # a hand-written "## Notes" section below the table is kept
        old = status_file.read_text('utf-8')
        if '\n## Notes' in old:
            notes = '\n' + old[old.index('\n## Notes') + 1:]
    status_file.write_text('\n'.join(text) + '\n' + notes, 'utf-8')
    return status_file


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    g = a.add_mutually_exclusive_group()
    g.add_argument('--lane', help="main, a lane letter a..h (its worktree in /home/helm/sandbox, else its branch), or all "
                                  "(every lane's files over the lanes' base: the editor as it will be once merged)")
    g.add_argument('--root', help='a save-garage checkout to test as it is on disk')
    g.add_argument('--ref', help='a save-garage branch or commit')
    g.add_argument('--all', action='store_true', help='main and every lane that exists')
    g.add_argument('--status', action='store_true', help='only rebuild the status table')
    a.add_argument('--views', default='desktop,phone,ar', help='desktop, phone, ar (comma separated)')
    a.add_argument('--checks', default=','.join(CHECKS), help=', '.join(CHECKS))
    a.add_argument('--out', default=str(OUT), help='where results and screenshots go')
    a.add_argument('--status-file', help='the status table (default: 05-qa-status.md, or <out>/05-qa-status.md with --out)')
    a.add_argument('--keep', action='store_true', help='keep the temporary engine folder')
    a.add_argument('--changed', action='store_true', help='with --all: only lanes that changed since their last run')
    a.add_argument('--chrome', help='a Chromium executable')
    o = a.parse_args(argv)
    out_root = Path(o.out)
    out_root.mkdir(parents=True, exist_ok=True)
    o.status_file = o.status_file or (STATUS if out_root == OUT else out_root / '05-qa-status.md')
    if o.status:
        log('status:', status_md(out_root, Path(o.status_file)))
        return 0
    views = [v for v in o.views.split(',') if v in VIEWS]
    checks = [c for c in o.checks.split(',') if c in CHECKS]
    if not SAVE.is_file() and set(checks) - {'static'}:
        log('no test save at %s (SG_QA_SAVE)' % SAVE)
        return 2
    srcs = []
    if o.all:
        srcs = [s for s in (resolve(lane=x) for x in LANES) if s]
    else:
        s = resolve(lane=o.lane, root=o.root, ref=o.ref) if (o.lane or o.root or o.ref) else resolve(root=str(TREE))
        if not s:
            log('nothing to test for', o.lane or o.ref)
            return 2
        srcs = [s]
    worst = 0
    for s in srcs:
        last = out_root / s['label'] / 'results.json'
        if o.changed and last.is_file() and json.loads(last.read_text('utf-8')).get('fingerprint') == fingerprint(s):
            log('%s: unchanged since its last run, skipped' % s['label'])
            continue
        r = run_one(s, out_root, views, checks, keep=o.keep, chrome=o.chrome)
        worst = max(worst, 1 if any(i['status'] == 'FAIL' for i in r['items']) else 0)
    if o.all or o.lane:
        log('status:', status_md(out_root, Path(o.status_file)))
    return worst


if __name__ == '__main__':
    sys.exit(main())
