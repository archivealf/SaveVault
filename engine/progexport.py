# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Export progress (1.60.0, Discord threads 1580970637080657981 and 1579992373004603393): what a story save has done and
not done, as JSON or CSV, for online map and checklist trackers. READ ONLY: nothing here writes to a save.

WHERE IT COMES FROM
  Nothing is decoded here. Every value is one the Completion tab already reads (app.completion_readers, the parts of
  GET /api/completion), and the places are the Teleport map's own (ui/map/places.json, GTAVIMap's data by jeanropke).
  A position is given only where the app already links a place to the very key the save uses (tools/gen_places.py
  TRACK: the stunt jumps, the under-the-bridge and knife flights, the basketball hoops and the gold doubloons), the
  same link the map's "Read found from my save" ticks. No place is matched by its name.
  The story missions are the titled records of ScriptGameCompletion (tasks.records, tasks' titles), the ones the
  story percentage is counted from, plus the story missions tasks.read lists as never passed.

WHAT IS LEFT OUT
  Anything personal: no file names, paths, account names, console or network ids, save times. The export says which
  game and when it was made, and what the save has done.

THE SCHEMA (format "save-garage-progress", version 1; docs/API.md, GET /api/progress-export)
  {format, version, game, app, exportedAt, overall, checklist[], categories[], items[]}
  categories[]: {id, name, section, done, total, listed}; listed false means the save only gives a count for it.
  items[]: {id, name, category, done} and, where known, group, x, y, z and mapId (GTAVIMap's id of the place).
  An item id is '<category>:<key>', the key the save itself uses, so it stays the same from one export to the next.
"""
import csv
import io
import json
import re
import time

import featurelib as fl

FORMAT = 'save-garage-progress'
VERSION = 1
GAME = 'Grand Theft Auto VI'
MODE = 'story'

SECTIONS = ('stunts', 'collectibles', 'activities', 'crime', 'missions', 'other')
CSV_COLUMNS = ('category', 'category_name', 'section', 'id', 'name', 'group', 'done', 'x', 'y', 'z', 'map_id')
DRONE_ROUTE = {'routea': 'A', 'routeb': 'B', 'routec': 'C'}


def load_places(path):
    """ui/map/places.json, or None when it can't be read (the export goes on without positions)."""
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _place_index(places, cat, conv=str):
    """{save key: {x, y, z, mapId, title}} of one places.json category whose places carry the save's key (k)."""
    P = ((places or {}).get('pts') or {}).get(cat) or {}
    p, ids, keys, titles = P.get('p') or [], P.get('id') or [], P.get('k') or {}, P.get('t') or {}
    out = {}
    for i, k in keys.items():
        try:
            n = int(i)
            x, y, z = p[3 * n:3 * n + 3]
        except (ValueError, TypeError):
            continue
        out.setdefault(conv(k), {'x': x, 'y': y, 'z': z, 'mapId': ids[n] if n < len(ids) else None, 'title': titles.get(i)})
    return out


def _slug(s):
    return re.sub(r'[^a-z0-9]+', '-', str(s).lower()).strip('-') or 'x'


class _Doc:
    def __init__(self):
        self.categories, self.items = [], []

    def cat(self, cid, name, section, done, total, listed):
        self.categories.append({'id': cid, 'name': name, 'section': section, 'done': done, 'total': total, 'listed': listed})

    def item(self, cid, key, name, done, group=None, where=None):
        it = {'id': '%s:%s' % (cid, key), 'name': name, 'category': cid, 'done': bool(done)}
        if group:
            it['group'] = group
        if where:
            it.update(x=where['x'], y=where['y'], z=where['z'])
            if where.get('mapId'):
                it['mapId'] = where['mapId']
        self.items.append(it)
        return it

    def listed(self, cid, name, section, rows):
        """rows: (key, name, done, group, where); the category with its items."""
        rows = list(rows)
        for key, nm, done, group, where in rows:
            self.item(cid, key, nm, done, group, where)
        self.cat(cid, name, section, sum(1 for r in rows if r[2]), len(rows), True)


# ---------------------------------------------------------------------------------------------- the parts
def _stunts(doc, part, places):
    import completiondata
    groups = {g['id']: g for g in part.get('groups') or []}
    done = {k for g in groups.values() for k in g.get('doneKeys') or []}
    kinds = (('stunt-jumps', 'Stunt jumps', 'Stunt jump', completiondata.STUNT_JUMPS),
             ('base-jumps', 'Base jumps', 'Base jump', completiondata.BASE_JUMPS),
             ('under-bridges', 'Under the bridge flights', 'Under the bridge', completiondata.UNDER_BRIDGES),
             ('knife-flights', 'Knife flights', 'Knife flight', completiondata.KNIFE_FLIGHTS))
    for cid, name, one, hashes in kinds:
        at = _place_index(places, cid)                  # base jumps carry no key in the map data: no position
        rows = []
        for n, h in enumerate(hashes, 1):
            k = '%08x' % h
            w = at.get(k)
            rows.append((k, (w or {}).get('title') or '%s %d' % (one, n), k in done, None, w))
        doc.listed(cid, name, 'stunts', rows)


def _hoops(doc, part, places):
    at = _place_index(places, 'hoops', conv=int)
    doc.listed('hoops', 'Basketball hoops', 'collectibles',
               (('basketballhoop%d' % h['n'], 'Basketball hoop %d' % (h['n'] + 1), h.get('scored'), h.get('county'), at.get(h['n']))
                for h in part.get('hoops') or []))


def _collectibles(doc, part, places):
    other = part.get('other') or {}
    gd = other.get('goldDoubloons') or {}
    if gd.get('foundNumbers') is not None:
        at, found = _place_index(places, 'doubloons', conv=int), set(gd['foundNumbers'])
        doc.listed('doubloons', 'Gold doubloons', 'collectibles',
                   (('golddoubloonlocation%03d' % n, 'Gold doubloon %d' % n, n in found, None, at.get(n))
                    for n in range(1, (gd.get('entries') or 0) + 1)))
    cats = {c['key']: c for c in part.get('categories') or []}
    # the rest only as counts: the save holds them as tables the Completion tab reads in bulk. The cocaine flamingos are
    # left out: how the game records a destroyed one hasn't been checked (collectibles2, the Completion tab's note)
    counts = (('magazines', 'Magazines, books and comics'), ('bookswaps', 'Book swaps'), ('cards', 'Collectible cards'),
              ('watches', 'Luxury watches'), ('magazinestyles', 'Magazine styles'), ('underwater', 'Underwater discoveries'),
              ('waink', 'WAiNK locations'), ('playlists', 'Unique playlist posters'), ('kenton', "Kenton's treasures"))
    for key, name in counts:
        c = cats.get(key)
        if c and c.get('entries') is not None:
            doc.cat(key, name, 'collectibles', c.get('found') or 0, c['entries'], False)
    for key, cid, name in (('aholStreetArt', 'street-art', 'Geographies of Trash street art'), ('infinite303', 'meteorites', 'Meteorites')):
        c = other.get(key)
        if c and c.get('entries') is not None:
            doc.cat(cid, name, 'collectibles', c.get('found') or 0, c['entries'], False)


def _meditation(doc, part, places):
    m = part.get('meditation') or {}
    doc.listed('meditations', 'Meditation spots', 'collectibles',
               ((x['id'], x.get('label') or 'Meditation spot %d' % x['n'], x.get('done'), None, None) for x in m.get('spots') or []))


def _challenges(doc, part, places):
    doc.listed('challenges', 'Challenges', 'activities',
               ((c['id'], c.get('title') or c['id'], c.get('done'), cat.get('label'), None)
                for cat in part.get('categories') or [] for c in cat.get('challenges') or []))


def _activities2(doc, part, places):
    lines = {x['key']: x for x in part.get('lines') or []}

    def rows(key):
        return (lines.get(key) or {}).get('items') or []
    if 'videogames' in lines:
        doc.listed('arcade-games', 'Video games played', 'activities',
                   ((x['id'], x.get('label') or x['id'], x.get('started'), None, None) for x in rows('videogames')))
    if 'races' in lines:
        doc.listed('races', 'Races won', 'activities',
                   ((x['id'], 'Race %s' % x['id'], x.get('won'), x.get('group'), None) for x in rows('races')))
    if 'racechallenges' in lines:
        doc.listed('race-challenges', 'Race challenge gold medals', 'activities',
                   ((_slug(x['id']), x.get('label') or 'Race challenge %s' % x['id'], x.get('gold'), None, None) for x in rows('racechallenges')))
    if 'shootingranges' in lines:
        doc.listed('shooting-ranges', 'Shooting range gold medals', 'activities',
                   ((x['id'], '%s, %s' % (x.get('rangeLabel') or x['range'], x['tier']), (x.get('medal') or 0) >= 4, x.get('venue'), None)
                    for x in rows('shootingranges')))
    if 'pool' in lines:
        doc.listed('pool', 'Pool opponents defeated', 'activities',
                   ((x['id'], x['id'], x.get('flag'), None, None) for x in rows('pool')))
    if 'minigolf' in lines:
        doc.listed('mini-golf', 'Mini golf locations played', 'activities',
                   ((x['id'], x.get('label') or x['id'], x.get('completed'), None, None) for x in rows('minigolf')))
    if 'drones' in lines:
        doc.listed('drone-routes', 'Drone time trial routes', 'activities',
                   (('%s/%s' % (v['id'], r['route']), '%s, route %s' % (v['id'], DRONE_ROUTE.get(r['route'], r['route'])), r.get('state'), v['id'], None)
                    for v in rows('drones') for r in v.get('routes') or []))
    bret = lines.get('bret')
    if bret and bret.get('done') is not None:
        doc.cat('bret-decks', "Bret's target decks", 'activities', bret['done'], bret.get('itemsTotal') or 15, False)


def _gyms(doc, part, places):
    doc.listed('gyms', 'Gym memberships', 'activities',
               ((g['id'], g.get('label') or g['id'], g.get('owned'), g.get('area'), None) for g in part.get('gyms') or []))


def _gangs(doc, part, places):
    gangs = {g['key']: g.get('name') for g in part.get('gangs') or []}
    doc.listed('gang-operations', 'Gang operations cleared', 'crime',
               ((x['id'], x.get('label') or x.get('mapName') or x['id'], x.get('cleared'), gangs.get(x.get('gang')) or x.get('gang'), None)
                for x in part.get('locations') or []))


def _robberies(doc, part, places):
    types = {t['type']: t.get('label') for t in part.get('types') or []}
    doc.listed('robberies', 'Robbery locations fully hit', 'crime',
               ((x['id'], x.get('label') or x['id'], x.get('fullyHit'), types.get(x.get('type')) or x.get('type'), None)
                for x in part.get('locations') or []))


def _cheats(doc, part, places):
    doc.listed('cheats', 'Cheats unlocked', 'other',
               ((c['id'], c.get('name') or c['id'], c.get('unlocked'), None, None) for c in part.get('cheats') or []))


def _story(doc, b, tasks_part):
    """Story missions: each title with a story record (type 1, or 3 for both), then the story missions tasks.read lists as
    never passed. A mission recorded in several parts (several ids, one title) is one item."""
    import tasks
    titles = tasks._titles()
    rows, seen = [], set()
    for h, t in tasks.records(fl.Save(b)):
        title = titles.get(h)
        if t in (1, 3) and title and title not in seen:
            seen.add(title)
            rows.append((_slug(title), title, True, None, None))
    for x in (tasks_part or {}).get('notPassed') or []:
        if x.get('countsAs') == 'story mission' and x.get('title') and x['title'] not in seen:
            seen.add(x['title'])
            rows.append((_slug(x['title']), x['title'], False, None, None))
    doc.listed('story-missions', 'Story missions', 'missions', rows)


def _side(doc, sm, tasks_part):
    """Side missions and optional tasks: sidemissions.read's list where the app reads it (PS5 saves), else what
    tasks.read knows (the side missions it expects, the tasks done, the tasks another save of this console did)."""
    rows = {}
    if sm and sm.get('tasks'):
        for x in sm['tasks']:
            rows[x['id']] = (x['id'], x.get('title') or 'Optional task %s' % x['id'], x.get('state') == 'done', x.get('kind'), None)
    elif tasks_part:
        for x in tasks_part.get('done') or []:
            rows[x['id']] = (x['id'], x.get('title') or 'Optional task %s' % x['id'], True, 'optional task', None)
        for x in tasks_part.get('sideMissions') or []:
            st = x.get('state') or ''
            if x['id'] not in rows:
                rows[x['id']] = (x['id'], x.get('title') or x['id'], st.startswith(('done', 'passed')), 'side mission', None)
        for x in tasks_part.get('knownMissing') or []:
            rows.setdefault(x['id'], (x['id'], x.get('title') or 'Optional task %s' % x['id'], False, 'optional task', None))
    if rows:
        doc.listed('side-missions', 'Side missions and optional tasks', 'missions', sorted(rows.values(), key=lambda r: r[0]))


PARTS = (('stunts', _stunts), ('hoops', _hoops), ('collectibles', _collectibles), ('activities', _meditation),
         ('challenges', _challenges), ('activities2', _activities2), ('gyms', _gyms), ('gangs', _gangs),
         ('robberies', _robberies), ('cheats', _cheats))


def build(b, parts, places=None, app_version=None, now=None):
    """The export of one save: b its bytes, parts the Completion tab's parts ({part: result or None}, as
    GET /api/completion builds them), places ui/map/places.json (None: no positions). A part that is None or can't be
    read is left out; 'missing' names it."""
    doc, missing = _Doc(), []
    for key, fn in PARTS:
        p = parts.get(key)
        if not isinstance(p, dict):
            missing.append(key)
            continue
        try:
            fn(doc, p, places)
        except (KeyError, TypeError, ValueError, IndexError):
            missing.append(key)
    try:
        _story(doc, b, parts.get('tasks'))
    except Exception:                                   # an early save without the records: the rest still goes
        missing.append('story')
    try:
        _side(doc, parts.get('sidemissions'), parts.get('tasks'))
    except (KeyError, TypeError, ValueError):
        missing.append('sidemissions')
    ck = parts.get('checklist') if isinstance(parts.get('checklist'), dict) else None
    checklist = [{'id': ln['key'], 'name': ln['label'], 'section': ln['section'], 'value': ln.get('shown', ln.get('value')),
                  'of': ln.get('of'), 'percent': ln.get('percent'), 'done': bool(ln.get('done'))} for ln in (ck or {}).get('lines') or []]
    ov = (ck or {}).get('overall') or {}
    overall = ov.get('stored') if ov.get('stored') is not None else ov.get('computed')
    t = time.gmtime(time.time() if now is None else now)
    return {'format': FORMAT, 'version': VERSION, 'game': GAME, 'mode': MODE,
            'app': {'name': 'Save Garage', 'version': app_version},
            'exportedAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', t),
            'overall': None if overall is None else {'name': '100% COMPLETION', 'percent': round(overall, 2)},
            'checklist': checklist,
            'categories': doc.categories,
            'items': doc.items,
            'missing': missing}


def _cell(v):
    """A text cell a spreadsheet won't run as a formula (names from the game never start with these, but be safe)."""
    s = '' if v is None else str(v)
    return "'" + s if s[:1] in ('=', '+', '-', '@', '\t', '\r') else s


def to_csv(doc):
    """The items as CSV, one row each (CSV_COLUMNS), done as 1 or 0. The counts-only categories have no rows."""
    names = {c['id']: (c['name'], c['section']) for c in doc['categories']}
    out = io.StringIO()
    w = csv.writer(out, lineterminator='\r\n')
    w.writerow(CSV_COLUMNS)
    for it in doc['items']:
        cname, section = names.get(it['category'], ('', ''))
        w.writerow([it['category'], _cell(cname), section, _cell(it['id']), _cell(it['name']), _cell(it.get('group')),
                    1 if it['done'] else 0, it.get('x', ''), it.get('y', ''), it.get('z', ''), _cell(it.get('mapId'))])
    return out.getvalue()


def file_name(doc, fmt):
    """save-garage-progress-<UTC date and time>.json or .csv: nothing from the save or the computer in it."""
    stamp = re.sub(r'[^0-9T]', '', doc['exportedAt'])[:15]
    return 'save-garage-progress-%s.%s' % (stamp, 'csv' if fmt == 'csv' else 'json')
