# EXPCODES' FORK: not part of Save Garage by NotHGM. Import 3D models (the optional high-quality car files in ui/mm-hq).
"""Import 3D models (expcodes' fork): bring a folder or a zip of high-quality car files into <ui>/mm-hq and build its index.

THE FOLDER OR ZIP
  The player picks a folder or a .zip on this computer that holds the car files. Three layouts are read:
    named   the files under their own names: <car>.glb, <car>.opts.json, <car>_parts.opts.json, part_*.glb,
            rim_*.glb, tyre_*.glb, plate_*.glb, *.webp ... (the folder itself, or its cars/, data/cars/ or mm-hq/)
    cache   a download cache of <id>.meta + <id>.body pairs, where the meta is JSON whose "key" ends in the file's
            name (in the folder itself or one folder down)
    zip     a zip of the named files, at its top or in any one folder inside it (the one with the most cars)
  Only names of the form [a-z0-9_]+.glb|.webp|.png|.json|.opts.json are taken; nothing else is read or unpacked, and a
  name never carries a folder, so a zip can't write outside mm-hq.

WHAT IT DOES
  From a folder each file is hard-linked into <ui>/mm-hq (no second copy when both are on one drive), else copied;
  from a zip it is unpacked there. Files already there stay, so a second import adds to the first. Then
  mm-hq/index.json is written: the cars that have a body and both of their lists, every file name, the rims' paint
  zones, which paint zone a respray category colours, and for each fitment and handling kind the car with the longest
  list of it (so another car can borrow it). The factory paint and the named colours come from the vehicle table
  (gta6-table.json) when the folder, its parent or the zip has one; else from an index.json that came with the files
  (a copied or zipped mm-hq folder); else the ones of an earlier import are kept.

Local only: no network, and the picked folder or zip is only read.
"""
import json
import os
import re
import shutil
import string
import threading
import time
import zipfile

NAME = re.compile(r'[a-z0-9_]+(\.opts)?\.(glb|json|webp|png)')   # png: the game's print pictures (tyre decals, aircraft liveries)
MADE = ('index.json', 'search.json')      # written here from the car files: never taken as car files themselves
RIM_CAT = 1606258253                # the rims' category: an option's model is rim_<word>.glb
TABLE = 'gta6-table.json'
MAX_MEMBER = 1 << 30                # one file of a zip: far above the largest car body, a stop for a zip made to fill the disk
SUBDIRS = ('', 'cars', os.path.join('data', 'cars'), 'mm-hq')
HANDLING = {'Swap the handling ID': 'h_profile', 'Increases or Decreases max steering angle': 'h_steer', 'Engine': 'h_engine',
            'Torque + Weight Reduction': 'h_torque', 'Intakes': 'h_intake',
            'Slot for adding forced induction (turbo, supercharger)': 'h_induction',
            'Change the stats of the tyre handling': 'h_traction', 'Suspension': 'h_susp', 'Suspension Front': 'h_susp_f',
            'Suspension Rear': 'h_susp_r', 'Suspension Kits': 'h_suspkit', 'Brakes': 'h_brakes'}

LOCK = threading.Lock()
JOB = {'state': 'idle', 'stage': '', 'done': 0, 'total': 0, 'error': '', 'source': '', 'result': None}


class ImportError_(Exception):
    pass


def joaat(text):
    h = 0
    for ch in text.lower().encode():
        h = (h + ch) & 0xffffffff
        h = (h + (h << 10)) & 0xffffffff
        h ^= h >> 6
    h = (h + (h << 3)) & 0xffffffff
    h ^= h >> 11
    return (h + (h << 15)) & 0xffffffff


def _is_car_list(name):
    """<car>.opts.json, and not one of a car's other lists (<car>_parts / _tuning / _prints)."""
    m = re.fullmatch(r'([a-z0-9_]+)\.opts\.json', name)
    return m.group(1) if m and not re.search(r'_(parts|tuning|prints)$', m.group(1)) else None


def _cars_of(names):
    """The cars a set of file names can draw: a body and both of its lists."""
    out = []
    for f in names:
        a = _is_car_list(f)
        if a and a + '.glb' in names and a + '_parts.opts.json' in names:
            out.append(a)
    return sorted(out)


def _kinds(names):
    """How many of each kind a set of file names holds: part, rim, tyre and plate models, and textures."""
    k = {'parts': 0, 'rims': 0, 'tyres': 0, 'plates': 0, 'textures': 0}
    for f in names:
        if f.endswith(('.webp', '.png')):
            k['textures'] += 1
        elif f.endswith('.glb'):
            for pre, key in (('part_', 'parts'), ('rim_', 'rims'), ('tyre_', 'tyres'), ('plate_', 'plates')):
                if f.startswith(pre):
                    k[key] += 1
                    break
    return k


def _named(folder):
    """{file name: path} of the car files lying in folder under their own names."""
    out = {}
    try:
        with os.scandir(folder) as it:
            for e in it:
                if e.name not in MADE and NAME.fullmatch(e.name) and e.is_file():
                    out[e.name] = e.path
    except OSError:
        pass
    return out


def _cached(folder, deep=True):
    """{file name: path of its .body} for a download cache: <id>.meta (JSON, "key" ends in the name) + <id>.body."""
    out = {}
    try:
        entries = list(os.scandir(folder))
    except OSError:
        return out
    for e in entries:
        if e.name.endswith('.meta') and e.is_file():
            body = e.path[:-5] + '.body'
            if not os.path.isfile(body):
                continue
            try:
                with open(e.path, encoding='utf-8') as fh:
                    key = json.load(fh).get('key') or ''
            except (OSError, ValueError, AttributeError):
                continue
            name = str(key).replace('\\', '/').rsplit('/', 1)[-1]
            if name not in MADE and NAME.fullmatch(name):
                out[name] = body
        elif deep and e.is_dir():
            for k, v in _cached(e.path, deep=False).items():
                out.setdefault(k, v)
    return out


def is_zip(path):
    return path.lower().endswith('.zip') and os.path.isfile(path)


def _find_zip(path):
    """A zip of car files: the folder inside it (or its top) with the most of them. 'files' maps a name to its member."""
    best = {'layout': 'zip', 'files': {}, 'cars': [], 'table': '', 'index': '', 'folder': path, 'zip': path}
    try:
        with zipfile.ZipFile(path) as z:
            by_dir, table, index = {}, '', {}
            for info in z.infolist():
                if info.is_dir() or info.file_size > MAX_MEMBER:
                    continue
                d, _, name = info.filename.replace('\\', '/').rpartition('/')
                if name == TABLE:
                    table = table or info.filename
                elif name == 'index.json':
                    index[d] = info.filename
                elif name not in MADE and NAME.fullmatch(name):
                    by_dir.setdefault(d, {})[name] = info.filename
    except (OSError, zipfile.BadZipFile, RuntimeError, ValueError):
        raise ImportError_('bad_zip')
    for d, files in by_dir.items():
        cars = _cars_of(set(files))
        if (len(cars), len(files)) > (len(best['cars']), len(best['files'])):
            best.update(files=files, cars=cars, index=index.get(d, ''))
    best['table'] = table
    return best


def find(path):
    """What a picked folder or zip holds: {'layout', 'files': {name: where}, 'cars': [asset], 'table', 'index', 'zip'}.
    table: the vehicle table, when there is one. index: an index.json lying with the files (an mm-hq folder that was
    copied or zipped), whose paint and colours are used when there is no table."""
    path = os.path.abspath(path)
    if is_zip(path):
        return _find_zip(path)
    folder = path
    best = {'layout': '', 'files': {}, 'cars': [], 'table': '', 'index': '', 'folder': folder, 'zip': ''}
    for sub in SUBDIRS:
        d = os.path.join(folder, sub) if sub else folder
        files = _named(d) if os.path.isdir(d) else {}
        if len(files) > len(best['files']):
            best.update(layout='named', files=files, cars=_cars_of(set(files)), folder=d)
    if not best['cars']:
        files = _cached(folder)
        if len(files) > len(best['files']):
            best.update(layout='cache', files=files, cars=_cars_of(set(files)), folder=folder)
    for d in (best['folder'], os.path.dirname(best['folder']), folder, os.path.dirname(folder)):
        t = os.path.join(d, TABLE)
        if os.path.isfile(t):
            best['table'] = t
            break
    i = os.path.join(best['folder'], 'index.json')
    best['index'] = i if os.path.isfile(i) else ''
    return best


def ls(path):
    """One step of the picker: the folders and zip files in path (the Downloads, Desktop and home folders and the
    drives when path is empty), and what find() sees in it. A zip's own path gives what the zip holds."""
    if not path:
        home = os.path.expanduser('~')
        roots = [{'name': n, 'path': os.path.join(home, n)} for n in ('Downloads', 'Desktop') if os.path.isdir(os.path.join(home, n))]
        roots.append({'name': home, 'path': home})
        if os.name == 'nt':
            roots += [{'name': d + ':\\', 'path': d + ':\\'} for d in string.ascii_uppercase if os.path.isdir(d + ':\\')]
        else:
            roots.append({'name': '/', 'path': '/'})
        return {'path': '', 'parent': None, 'folders': roots, 'zips': [], 'found': None, 'zip': False}
    path = os.path.abspath(os.path.expanduser(path.strip().strip('"')))
    folders, zips = [], []
    if is_zip(path):
        parent = os.path.dirname(path)
    elif not os.path.isdir(path):
        raise ImportError_('no_folder')
    else:
        try:
            with os.scandir(path) as it:
                for e in it:
                    try:
                        if e.is_dir():
                            folders.append({'name': e.name, 'path': e.path})
                        elif e.name.lower().endswith('.zip'):
                            zips.append({'name': e.name, 'path': e.path, 'size': e.stat().st_size})
                    except OSError:
                        continue
        except OSError:
            raise ImportError_('cant_read')
        folders.sort(key=lambda x: x['name'].lower())
        zips.sort(key=lambda x: x['name'].lower())
        parent = os.path.dirname(path)
    got = find(path)
    return {'path': path, 'parent': parent if parent != path else '', 'folders': folders[:2000], 'zips': zips[:500], 'zip': bool(got['zip']),
            'found': dict(_kinds(got['files']), layout=got['layout'], files=len(got['files']), cars=len(got['cars']), table=bool(got['table'] or got['index']))}


def _put(src, out):
    """src at out: nothing when it is that file already, a hard link when the drive allows, else a copy."""
    if os.path.exists(out):
        try:
            if os.path.samefile(src, out):
                return 'same'
        except OSError:
            pass
        os.remove(out)
    try:
        os.link(src, out)
        return 'link'
    except OSError:
        tmp = out + '.part'
        shutil.copyfile(src, tmp)
        os.replace(tmp, out)
        return 'copy'


def _load(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def build_index(dst, table=None, seed=None, tick=None):
    """Write <dst>/index.json from the files in dst. table: the vehicle table (parsed), when the source had one. seed:
    an index.json that came with the files (parsed), for its paint and colours when there is no table. Returns a summary."""
    files = sorted(_named(dst))
    names = set(files)
    cars = {'%08x' % joaat(a): a for a in _cars_of(names)}
    old = {}
    try:
        old = _load(os.path.join(dst, 'index.json'))
    except (OSError, ValueError):
        pass
    # the factory paint of every vehicle (P/S/T as sRGB hex) and the named colours, from the vehicle table
    paint, colours = {}, []
    if table:
        try:
            T = table['screens'][0]
            pal = {x['i']: x['srgb'] for x in T.get('palette', [])}
            for m in T.get('models', []):
                fp = (m.get('factory') or {}).get('paint') or {}
                d = {k: pal.get(v.get('palette'), '') for k, v in fp.items() if isinstance(v, dict)}
                if any(d.values()):
                    paint[m['asset']] = d
            colours = [{'id': c['id'], 'name': c['name'], 'srgb': c['srgb']} for c in T.get('colours', [])]
        except (KeyError, IndexError, TypeError, AttributeError):
            paint, colours = {}, []
    if not paint and not colours and isinstance(seed, dict):         # no table: the index that came with the files
        paint, colours = seed.get('paint') or {}, seed.get('colours') or []
    if not paint and not colours and isinstance(old, dict):          # neither this time: an earlier import's stay
        paint, colours = old.get('paint') or {}, old.get('colours') or []
    # the rims' paint zones: each wheel_<id>_parts file names its rim meshes (zone per vertex), by mesh name
    rimZones = {}
    for f in files:
        if f.startswith('wheel_') and f.endswith('_parts.opts.json'):
            try:
                m = _load(os.path.join(dst, f)).get('meshes') or {}
            except Exception:
                continue
            for k in m:
                rimZones[k] = f
    # labelRegions: which paint zone a respray category colours, by its name (on some cars a category's options don't
    # say, on others the same category does). fitment / handling: for each kind, the car with the most options of it,
    # so a car without that list can borrow it through Merge. fitWords: every such option word -> [a car that has it
    # (the kind's donor when it does), its category, its kind, its name]
    labelRegions, fitment, handling, fitOwners, kitRide = {}, {}, {}, {}, {}
    sx = _search_new()
    hashOf = {a: h for h, a in cars.items()}
    order = sorted(cars.values())
    for i, a in enumerate(order):
        if tick:
            tick(i, len(order))
        try:
            P = _load(os.path.join(dst, a + '_parts.opts.json'))
        except Exception:
            continue
        G = P.get('partGeometry') or {}
        cat_names = P.get('categoryNames') or {}
        for cid, opts in G.items():
            lab = cat_names.get(cid)
            if not lab:
                continue
            for e in opts.values():
                fx = (e or {}).get('effects') or {}
                for k in ('cabinPaint', 'wheelPaint'):
                    for r in ((fx.get(k) or {}).get('regions') or {}):
                        labelRegions.setdefault(lab, {}).setdefault(r, set()).add(a)
        try:
            O = _load(os.path.join(dst, a + '.opts.json'))
        except Exception:
            continue
        labels = P.get('labels') or {}
        _search_car(sx, hashOf[a], O, P, names)
        # kitRide: the ride height a suspension setup stands for. A kit's entry names the ride height option it sets on
        # the cars that list ride heights; a car without those lists ('85 Sentinel) has the same kit with none named.
        # Gathered over every car, so a kit merged from any car brings its ride height (and air suspension) along
        kind_of = {str(c['id']): HANDLING.get(str(c.get('label') or '')) for c in O.get('categories') or []}
        for cid, hk in kind_of.items():
            if hk != 'h_suspkit':
                continue
            for w, e in (G.get(cid) or {}).items():
                for lc, lw in ((e or {}).get('parts') or {}).items():
                    if kind_of.get(str(lc)) in ('h_susp', 'h_susp_f', 'h_susp_r'):
                        kitRide.setdefault(str(w), {})[kind_of[str(lc)]] = int(lw)
        for c in O.get('categories') or []:
            g = str(c.get('group') or '')
            hk = HANDLING.get(str(c.get('label') or ''))
            if hk:   # a handling list (steering lock, torque, grip profile, ride height...): the car with the longest one
                n = len(c.get('options') or [])
                if n > handling.get(hk, {}).get('n', 0):
                    handling[hk] = {'m': hashOf[a], 'cat': c['id'], 'n': n}
                for w in c.get('options') or []:
                    fitOwners.setdefault(str(w), []).append((hashOf[a], c['id'], hk, labels.get(str(w), '')))
                continue
            if not g.startswith('wheels.fitment.'):
                continue
            n = sum(1 for w in c.get('options') or [] if ((G.get(str(c['id'])) or {}).get(str(w)) or {}).get('effects', {}).get('wheels'))
            k = g.split('.', 2)[2]
            if n and n > fitment.get(k, {}).get('n', 0):
                fitment[k] = {'m': hashOf[a], 'cat': c['id'], 'n': n}
            for w in c.get('options') or []:
                fitOwners.setdefault(str(w), []).append((hashOf[a], c['id'], k, labels.get(str(w), '')))
    labelRegions = {lab: [r for r, cs in sorted(rs.items(), key=lambda x: -len(x[1])) if len(cs) >= 3] for lab, rs in labelRegions.items()}
    labelRegions = {k: v for k, v in labelRegions.items() if v}
    fitWords = {w: list(next((o for o in os_ if o[0] == (fitment.get(o[2]) or handling.get(o[2]) or {}).get('m')), os_[0]))
                for w, os_ in fitOwners.items()}
    index = {'cars': cars, 'files': files, 'paint': paint, 'colours': colours, 'rimZones': rimZones, 'labelRegions': labelRegions,
             'fitment': fitment, 'handling': handling, 'fitWords': fitWords,
             'kitRide': {w: [by[k] for k in ('h_susp', 'h_susp_f', 'h_susp_r') if k in by] for w, by in kitRide.items()}}
    tmp = os.path.join(dst, 'index.json.part')
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(index, fh, separators=(',', ':'))
    os.replace(tmp, os.path.join(dst, 'index.json'))
    _search_write(dst, sx)
    return {'cars': len(cars), 'files': len(files), 'colours': len(colours)}


# EXPCODES' FORK: SEARCH EVERY VEHICLE. mm-hq/search.json: every option of every list of every car, for the studio's search
# box that looks through all vehicles at once ("skull" -> the one car that has it). Kept small by sharing: a word (an
# option) is stored once however many cars list it, and a list (a category's options on one car) once however many
# cars have the very same one.
#   {"v": 1, "cars": [model hash], "cats": [[category id, its name, its group]],
#    "words": [[option word, index into cats, its name, look]], "lists": [[index into words]],
#    "has": [for each car, its lists as indexes into lists]}
# look: 1 when the option has a 3D model, hides a part or changes the wheels on any car that lists it, else 0.
# Hidden and internal lists are left out, as in the studio.
# LIVERY PICTURES ("liv", "livz"): a livery is a picture laid over the paint zones it lists, and many cars share one
# picture. Each picture that is on this PC is listed once, so the studio can measure how much of it shows on the car
# on screen (the lists themselves are 200 MB of car files, too much for a page to read):
#   "liv": [[picture file, [sx, sy, ox, oy], index into livz, [index into cars, category id, option word, its name] of
#           the first car that has it, [index into cars] of every car that has it]], "livz": [[zone]]
def _fix(text):
    """A name as the studio shows it: the lists' stray 'Â' (a '·' read in the wrong encoding) put right."""
    return str(text or '').replace('Â·', '·').replace('Â', '')


def _search_new():
    return {'cars': [], 'cats': {}, 'words': {}, 'lists': {}, 'has': [], 'liv': {}, 'livz': {}}


def _num(x, d):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return d
    return x if x == x and abs(x) < 1e6 else d


def _search_livery(sx, group, cid, w, t, e, names):
    """A livery option's picture into the search data: the first of its pictures that is on this PC, as the 3D view
    draws it. Repeating patterns are not liveries of their own."""
    if group == 'livery.liveries.patterns':
        return
    for d in (e.get('effects') or {}).get('decals') or []:
        L = d.get('layout') if isinstance(d, dict) else None
        if not isinstance(L, list) or len(L) < 7 or not isinstance(d.get('asset'), str) or d['asset'] not in names:
            continue
        zs = tuple(sorted({int(z) for z in L[6] or [] if isinstance(z, int) and 0 <= z < 256}))
        key = (d['asset'], _num(L[1], 1) or 1, _num(L[2], 1) or 1, _num(L[3], 0), _num(L[4], 0), sx['livz'].setdefault(zs, len(sx['livz'])))
        ci = len(sx['cars'])
        at = sx['liv'].setdefault(key, {'first': [ci, cid, int(w), t], 'cars': []})
        if not at['cars'] or at['cars'][-1] != ci:
            at['cars'].append(ci)
        return


def _search_car(sx, model, O, P, names):
    """One car's lists into the search data. O: its <car>.opts.json, P: its <car>_parts.opts.json, names: every file."""
    labels = P.get('labels') or {}
    G = P.get('partGeometry') or {}
    mine = []
    for c in O.get('categories') or []:
        opts = c.get('options') or []
        group = str(c.get('group') or '')
        if group == 'hidden' or c.get('facet') == 'internal' or not opts:
            continue
        try:
            cid = int(c['id'])
        except (KeyError, TypeError, ValueError):
            continue
        clab = _fix(c.get('label'))
        ci = sx['cats'].setdefault((cid, clab, group), len(sx['cats']))
        geo = G.get(str(cid)) or {}
        fit = group.startswith('wheels.fitment.')
        ws = []
        for w in opts:
            t = _fix(labels.get(str(w)))
            if t.startswith(clab + ' · '):
                t = t[len(clab) + 3:]
            e = geo.get(str(w)) or {}
            # a kit (Suspension Kits: Dropped Stance) draws nothing itself but sets other lists: tyres, rim size, camber
            look = bool(e.get('pieces') or e.get('hide') or e.get('parts') or any((e.get('effects') or {}).values())
                        or (cid == RIM_CAT and 'rim_%s.glb' % w in names)
                        or (fit and any(float(n) for n in re.findall(r'[-+]?\d+(?:\.\d+)?', t)[:1])))
            key = (int(w), ci, t)
            at = sx['words'].get(key)
            if at is None:
                at = sx['words'][key] = [len(sx['words']), 0]
            if look:
                at[1] = 1
            ws.append(at[0])
            _search_livery(sx, group, cid, w, t, e, names)
        mine.append(sx['lists'].setdefault(tuple(ws), len(sx['lists'])))
    sx['cars'].append(model)
    sx['has'].append(mine)


def _search_write(dst, sx):
    cats, words, lists = [None] * len(sx['cats']), [None] * len(sx['words']), [None] * len(sx['lists'])
    for (cid, lab, group), i in sx['cats'].items():
        cats[i] = [cid, lab, group]
    for (w, ci, t), (i, look) in sx['words'].items():
        words[i] = [w, ci, t, look]
    for ws, i in sx['lists'].items():
        lists[i] = list(ws)
    tmp = os.path.join(dst, 'search.json.part')
    with open(tmp, 'w', encoding='utf-8') as fh:
        livz = [None] * len(sx.get('livz') or {})
        for zs, i in (sx.get('livz') or {}).items():
            livz[i] = list(zs)
        liv = [[k[0], [k[1], k[2], k[3], k[4]], k[5], v['first'], v['cars']] for k, v in (sx.get('liv') or {}).items()]
        json.dump({'v': 1, 'cars': sx['cars'], 'cats': cats, 'words': words, 'lists': lists, 'has': sx['has'],
                   'liv': liv, 'livz': livz}, fh, separators=(',', ':'), ensure_ascii=False)
    os.replace(tmp, os.path.join(dst, 'search.json'))
    return {'cars': len(sx['cars']), 'words': len(words), 'lists': len(lists)}


def build_search(dst):
    """Write <dst>/search.json alone, from the files in dst (build_index writes it too). Returns a summary."""
    names = set(_named(dst))
    sx = _search_new()
    for a in _cars_of(names):
        try:
            O, P = _load(os.path.join(dst, a + '.opts.json')), _load(os.path.join(dst, a + '_parts.opts.json'))
        except Exception:
            continue
        _search_car(sx, '%08x' % joaat(a), O, P, names)
    return _search_write(dst, sx)


def _unzip(z, member, out):
    """One member of the zip at out (through a .part file, so a stopped import leaves no half file)."""
    tmp = out + '.part'
    with z.open(member) as src, open(tmp, 'wb') as fh:
        shutil.copyfileobj(src, fh, 1 << 20)
    os.replace(tmp, out)
    return 'copy'


def _json_of(z, where):
    """The JSON at where (a path, or a member of the zip z), or None."""
    if not where:
        return None
    try:
        if z:
            with z.open(where) as fh:
                return json.loads(fh.read().decode('utf-8'))
        return _load(where)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, RuntimeError):
        return None


def _run(folder, ui):
    z = None
    try:
        got = find(folder)
        if not got['files']:                    # a zip in parts: one without a whole car still adds its files
            raise ImportError_('no_cars')
        dst = os.path.join(str(ui), 'mm-hq')
        os.makedirs(dst, exist_ok=True)
        z = zipfile.ZipFile(got['zip']) if got['zip'] else None
        todo = sorted(got['files'].items())
        with LOCK:
            JOB.update(stage='files', done=0, total=len(todo))
        how = {'same': 0, 'link': 0, 'copy': 0}
        for i, (name, src) in enumerate(todo):
            out = os.path.join(dst, name)
            how[_unzip(z, src, out) if z else _put(src, out)] += 1
            if i % 16 == 0:
                with LOCK:
                    JOB['done'] = i
        table, seed = _json_of(z, got['table']), _json_of(z, got['index'])
        with LOCK:
            JOB.update(stage='index', done=0, total=len(got['cars']))

        def tick(i, n):
            with LOCK:
                JOB.update(done=i, total=n)
        out = build_index(dst, table, seed, tick)
        # imported: what this folder or zip brought (cars, files, and each kind of part); cars and files: all of mm-hq now
        out.update(layout=got['layout'], linked=how['link'], copied=how['copy'], kept=how['same'], table=bool(out['colours']),
                   imported=dict(_kinds(got['files']), cars=len(got['cars']), files=len(got['files'])))
        with LOCK:
            JOB.update(state='done', stage='', result=out, error='')
    except (zipfile.BadZipFile, RuntimeError):      # a damaged or password-protected zip
        with LOCK:
            JOB.update(state='error', error='bad_zip')
    except ImportError_ as e:
        with LOCK:
            JOB.update(state='error', error=str(e))
    except Exception as e:                      # a full disk, a file in use, a folder that went away
        with LOCK:
            JOB.update(state='error', error='failed', detail=repr(e)[:300])
    finally:
        if z:
            z.close()


def start(folder, ui):
    """Start importing a folder or a zip into <ui>/mm-hq on a thread; status() follows it."""
    folder = os.path.abspath(os.path.expanduser(str(folder or '').strip().strip('"')))
    if not os.path.isdir(folder) and not is_zip(folder):
        raise ImportError_('no_folder')
    if not os.path.isfile(os.path.join(str(ui), 'app.js')):
        raise ImportError_('no_ui')
    with LOCK:
        if JOB['state'] == 'running':
            raise ImportError_('busy')
        JOB.update(state='running', stage='scan', done=0, total=0, error='', source=folder, result=None, started=time.time())
        JOB.pop('detail', None)
    threading.Thread(target=_run, args=(folder, ui), name='mmhq-import', daemon=True).start()
    return status(ui)


def status(ui):
    """The import now (state idle / running / done / error) and what <ui>/mm-hq holds."""
    with LOCK:
        out = {k: JOB.get(k) for k in ('state', 'stage', 'done', 'total', 'error', 'detail', 'source', 'result')}
    have = {'cars': 0, 'files': 0}
    if out['state'] != 'running':
        try:
            idx = _load(os.path.join(str(ui), 'mm-hq', 'index.json'))
            have = {'cars': len(idx.get('cars') or {}), 'files': len(idx.get('files') or [])}
        except (OSError, ValueError, AttributeError):
            pass
    out['have'] = have
    return out
