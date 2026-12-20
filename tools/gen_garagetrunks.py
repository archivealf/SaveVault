# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds engine/garagetrunks.py: the trunk the game gives each car model, read from game-written saves and from the
game's own data, so a car Save Garage adds gets the trunk row a car the game made has (garage.py TRUNKS OF ADDED CARS;
1.57.0).

    python3 -I tools/gen_garagetrunks.py --catalog <catalog_sp.zmt> --vehicles <vehicles.json> <save or folder> ... [--check]

<save or folder>  decrypted saves (JSAV files), or folders searched for them; every distinct file (by content) is read
                  once, never written. They stay on the development machine: only the sizes and counts below come out.
--catalog         the game's single-player item database, story000.rpf/data/itemdatabase/catalog_sp.rpf/catalog_sp.zmt,
                  decoded as tools/gen_gamenames.py reads it (vicerpf cat ... > catalog_sp.zmt)
--vehicles        vehicles.json as SixNG (GPL-3.0) `sixng vehicles` writes it from the owner's copy of the game: per model
                  its model_info (the game's vehicle metadata)
--check           build and compare with engine/garagetrunks.py; exit 1 when they differ (nothing written)
The game files are read as data and never copied: only model names, sizes and hashes come out.

WHY (Discord, lurannh, PS5, since 1.50.0; GitHub #283, Datadelete10426): a heist bag can't be stowed in a car Save
Garage added; with several bags the trunk doesn't open, with one it goes back on the character, and with no trunk row
the trunk's limit climbs as items go in (2/8) and items past the second can't be taken out, while stock and bought cars
work. The add path wrote a trunk row only for the 13 models whose size garagedata.MODELS knew. With a trunk row (pull
request #227, the Trunks tab) an added Thrax kept its bags through a save and reload on a PS5 and they sold at a fence
(kingchenc).

WHAT THE GAME WRITES (every save read): one row under the vehicle row, in the main list: ItemId
vehicle_trunk_storage_<n>, SlotId slotid_trunk, Quantity 1, not equipped, the first GUID after the car's own (car + 1);
no other column, nothing under it until something is stowed (then slotid_trunk_slot_<i> rows, a stash bag each, with
their loot at 0xe2f17c38). An edition car's trunk is equipped and comes after its kit and registration rows (garagedata
EDITION_CARS), so it isn't read here.

WHERE A SIZE COMES FROM, first match wins (garage.py keeps garagedata's 13 before all of these):
SEEN (the saves): a trunk row in that shape (car + 1, not equipped, quantity 1, size 2, 4 or 6) under a vehicle row
  that also has at least one row of its own besides its trunk and its five wear rows (a part, an upgrade, a tracker:
  the game writes them for the cars it makes; a car Save Garage or another editor added has only wear and trunk rows,
  or its trunk elsewhere). vehicle_trunk_storage_10 is never counted: every size-10 row in the saves is on a car whose
  same row was smaller in another save (the Trunks tab or a test build resized it) or in an editor's save. A model
  counts only when every such row of it has one size (CONFLICTS lists any that don't, and they are left out).
GAME (the item database): each vehicle item (0622eda3) names its default contents (093520c7), a list in 5b78db8f; for
  most cars that list is one row, the trunk: vehicle_trunk_storage_<n> at slotid_trunk, quantity 1, not equipped, the
  row SEEN reads. 1.57.0 build: 150 vehicle items name one (sizes 2, 4, 6 and 10). Checked against SEEN: 52 of 53
  models agree; the Ganado's is 6 here and 4 in every save (147 saves, 16 cars, 14 players), so SEEN stays first and
  GAME_DIFFERS lists it.
TYPE (a rule): model_info 90fd77d1, a storage type hash (0 for bikes, boats, aircraft, trailers ...). Every model with a
  GAME size and a type has its type's one size: 5a35c197 2, effb6d24 4, a53b57a1 6, f8c87d86 10 (149 of 149; SEEN 53
  of 54, the Ganado again). A model with no GAME size takes its type's size when at least TYPE_MIN models of that type
  have a GAME size, all one size. TYPES lists each type with its size and the counts.
ESTIMATE (no data): a model none of the above sizes. Its game data has no storage type and no default contents, so
  nothing says what the game gives it (it may give it none). Save Garage gives it ESTIMATE_SIZE (2), the smallest
  trunk the game writes: an added car then always has a trunk row (without one the game's trunk count climbs and
  stowed items get stuck, #283), never more room than a game-made car has, and the Trunks tab can change it.
Only models of the car classes (garage.WEAR_CLASSES, four-wheeled road cars) get GAME, TYPE or ESTIMATE sizes.

The first 1.57.0 table's LAYOUT (a model takes the size of the seen models sharing its game layout) is replaced by GAME and TYPE: it
agreed with GAME on 64 of its 68 models and got 4 wrong (Akane, Cypher, Futo: 4, the game's 2; Chino: 2, the game's 4).
"""
import argparse
import collections
import hashlib
import json
import os
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'tools'))
import featurelib as fl  # noqa: E402
import garagedata as gd  # noqa: E402
import gen_gamenames as GG  # noqa: E402  (its PSO reader)
import money  # noqa: E402

J = money.joaat
M32, M64 = 0xffffffff, (1 << 64) - 1
OUT = ROOT / 'engine' / 'garagetrunks.py'
SIZES = {J('vehicle_trunk_storage_%d' % n): n for n in range(1, 21)}
KEPT = (2, 4, 6)                                 # the sizes SEEN counts (see the notes)
GAME_SIZES = (2, 4, 6, 10)                       # the sizes an added car may get from the game's data
ESTIMATE_SIZE = 2                                # the smallest the game writes (ESTIMATE in the notes)
S_TRUNK = J('slotid_trunk')
WEAR = ('bodywork', 'engine', 'interior', 'wheels', 'tires')
CAR_CLASSES = frozenset({'Coupes', 'Muscle Cars', 'Pickups', 'SUVs', 'Sedans', 'Sports', 'Supercars', 'Vans',
                         'Off-Road Vehicles'})    # garage.WEAR_CLASSES (tests/test_garage_trunks_add_157.py checks)
TYPE_MIN = 5
STORAGE_TYPE = '90fd77d1'                        # model_info: the storage type hash (TYPE in the notes)
G, P, I, S, Q, F = money.K_GUID, money.K_PARENT, money.K_ITEM, money.K_SLOT, money.K_QTY, money.K_FLAG
# the item database (catalog_sp): the items map and an item's default contents; the contents lists and their rows
ITEMS, ITEM_LIST, CONTENTS_OF = 0x0622eda3, 0xc53812ff, 0x093520c7
CONTENTS, ROWS = 0x5b78db8f, 0xc53812ff
R_ITEM, R_SLOT, R_EQ, R_QTY = 0xe9806307, 0xac2f285c, 0xeacc67fd, 0x9ea8b8f4


class Pso(GG.Pso):
    """gen_gamenames' reader, with the two column types a contents row has: a flag (0x01) and a 16-bit count (0x13)."""
    def value(self, members, m, p):
        if m['ty'] == 0x01:
            return bool(self.d[p])
        if m['ty'] == 0x13:
            return struct.unpack_from('<h', self.d, p)[0]
        return super().value(members, m, p)


def files(paths):
    """Every distinct JSAV file (by content) under the paths, in a stable order."""
    seen, out = set(), []
    for p in paths:
        cands = [p] if os.path.isfile(p) else sorted(str(x) for x in Path(p).rglob('*') if x.is_file())
        for f in cands:
            try:
                if os.path.getsize(f) < 100000:
                    continue
                b = open(f, 'rb').read()
            except OSError:
                continue
            if b[:4] != b'JSAV':
                continue
            h = hashlib.sha1(b).hexdigest()
            if h not in seen:
                seen.add(h)
                out.append(b)
    return out


def col(obj, k):
    x = obj.get(k)
    return (x.get('$data') if isinstance(x, dict) else x) or []


def rows(b):
    """Lucia's inventory rows {list, guid, parent, item, slot, qty, eq}, or None when the save can't be read."""
    try:
        inv = fl.payload(fl.Save(b).text(money.SEC_INV), money.SEC_INV)['$0x789bdd41'][0]
    except Exception:                            # noqa: BLE001 (a save this reader can't take is skipped)
        return None
    parents = col(inv, money.K_PARENTS)
    out = []
    for li, L in enumerate((money.K_MAIN,) + money.K_SUBLISTS, 1):
        o = inv.get(L) or {}
        g, p, it, sl, q, f = (col(o, k) for k in (G, P, I, S, Q, F))
        for i in range(len(g)):
            out.append({'list': li, 'guid': g[i] & M64, 'parent': parents[p[i]] & M64 if 0 <= p[i] < len(parents) else None,
                        'item': it[i] & M32, 'slot': sl[i] & M32, 'qty': q[i] if i < len(q) else None,
                        'eq': f[i] if i < len(f) else None})
    return out


def seen(saves):
    """{model name: {size: {'saves', 'cars', 'owners'}}} of the trunk rows the game wrote (WHAT COUNTS above)."""
    by_item = {m[2]: m[0] for m in gd.MODELS if m[0]}
    ev = collections.defaultdict(lambda: collections.defaultdict(lambda: {'saves': set(), 'cars': set(), 'owners': set()}))
    for n, b in enumerate(saves):
        rs = rows(b)
        if rs is None:
            continue
        kids = collections.defaultdict(list)
        for r in rs:
            kids[r['parent']].append(r)
        for car in (r for r in rs if r['list'] == 2):
            name = by_item.get(car['item'])
            if not name:
                continue
            under = kids.get(car['guid'], [])
            trunks = [k for k in under if k['slot'] == S_TRUNK]
            wear = {J('slotid_vmod_%s_base_wear_%s' % (name, w)) for w in WEAR}
            own = [k for k in under if k['slot'] != S_TRUNK and k['slot'] not in wear]
            if len(trunks) != 1 or not own:
                continue
            t = trunks[0]
            size = SIZES.get(t['item'])
            if (t['list'] != 1 or t['guid'] != (car['guid'] + 1) & M64 or t['eq'] is not False or t['qty'] != 1
                    or size not in KEPT):
                continue
            e = ev[name][size]
            e['saves'].add(n)
            e['cars'].add(car['guid'])
            e['owners'].add(car['guid'] >> 32)
    return ev


def game(catalog):
    """{item id: (size, contents id)} of the vehicle items whose default contents are one trunk row in the shape the
    game writes (GAME in the notes), from the decoded item database."""
    root = Pso(catalog).root_obj()
    trunk_of = {}
    for e in root[CONTENTS]:
        rs = e[GG.VALUE].get(ROWS) or []
        tr = [r for r in rs if r.get(R_SLOT) == S_TRUNK]
        if len(tr) == 1 and tr[0].get(R_EQ) is False and tr[0].get(R_QTY) == 1 and SIZES.get(tr[0].get(R_ITEM)) in GAME_SIZES:
            trunk_of[e[GG.KEY]] = SIZES[tr[0][R_ITEM]]
    out = {}
    for e in root[ITEMS][ITEM_LIST]:
        c = e[GG.VALUE].get(CONTENTS_OF)
        if c in trunk_of:
            out[e[GG.KEY]] = (trunk_of[c], c)
    return out


def build(saves, vehicles, catalog):
    ev = seen(saves)
    table, conflicts = {}, {}
    for name, sizes in sorted(ev.items()):
        if len(sizes) == 1:
            size, e = next(iter(sizes.items()))
            table[name] = (size, len(e['saves']), len(e['cars']), len(e['owners']))
        else:
            conflicts[name] = sorted(sizes)
    by_item = game(catalog)
    info = {v['model']: v.get('model_info') or {} for v in vehicles['vehicles'] if v.get('model')}
    stype = {n: (i.get(STORAGE_TYPE) or 0) & M32 for n, i in info.items()}
    cars = [m for m in gd.MODELS if m[0] and m[4] in CAR_CLASSES]
    # GAME: every model of the catalogue with default contents of one trunk row (car classes below)
    gm = {m[0]: by_item[m[2]] for m in gd.MODELS if m[0] and m[2] in by_item}
    differs = {n: (table[n][0], gm[n][0]) for n in sorted(table) if n in gm and gm[n][0] != table[n][0]}
    # TYPE: the storage types whose models with a GAME size all have one size
    tsizes = collections.defaultdict(collections.Counter)
    for n, (size, _c) in gm.items():
        if stype.get(n):
            tsizes[stype[n]][size] += 1
    types = {}
    for t, c in sorted(tsizes.items()):
        if len(c) == 1 and sum(c.values()) >= TYPE_MIN:
            size = next(iter(c))
            seen_ok = sum(1 for n, x in table.items() if stype.get(n) == t and x[0] == size)
            seen_no = sum(1 for n, x in table.items() if stype.get(n) == t and x[0] != size)
            types[t] = (size, sum(c.values()), seen_ok, seen_no)
    game_t, type_t, estimate = {}, {}, {}
    for m in cars:
        name = m[0]
        if name in table or name in conflicts:
            continue
        if name in gm:
            game_t[name] = gm[name]
        elif stype.get(name) in types:
            type_t[name] = (types[stype[name]][0], stype[name])
        elif m[8] is None:                       # garagedata's own size (garage.py's first) is never overridden
            estimate[name] = ESTIMATE_SIZE
    return {'seen': table, 'game': game_t, 'type': type_t, 'estimate': estimate, 'conflicts': conflicts,
            'differs': differs, 'types': types}


def render(t, n_saves):
    w = ['# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.',
         '"""The trunk the game gives each car model (garage.py TRUNKS OF ADDED CARS). GENERATED by tools/gen_garagetrunks.py',
         'from %d distinct decrypted saves and the game\'s item database and vehicle data; do not edit.' % n_saves,
         'tools/gen_garagetrunks.py says what counts and why. First match wins: SEEN, GAME, TYPE, ESTIMATE.',
         '',
         'SEEN: model -> (size, saves, cars, owners): the vehicle_trunk_storage_<size> row the game wrote under its own cars of',
         '  the model, in how many distinct saves, under how many distinct cars and in how many players\' saves (GUID',
         '  prefixes). Nothing else of any save is kept.',
         'GAME: model -> (size, contents id): the trunk row of the default contents the game\'s item database gives the',
         '  model\'s vehicle item.',
         'TYPE: model -> (size, storage type): a model with no GAME size, given the size every model of its storage type',
         '  (model_info 90fd77d1) has in GAME (TYPES: type -> (size, GAME models, SEEN models that agree, that don\'t)).',
         'ESTIMATE: model -> size: a car model nothing above sizes; ESTIMATE_SIZE, the smallest trunk the game writes.',
         'CONFLICTS: model -> the sizes seen, for a model whose game-written rows disagree (left out of all).',
         'GAME_DIFFERS: model -> (SEEN size, GAME size) where the two disagree (SEEN is kept).',
         '"""',
         'TYPE_MIN = %d' % TYPE_MIN,
         'ESTIMATE_SIZE = %d' % ESTIMATE_SIZE,
         'SEEN = {']
    for name, (size, s, c, o) in sorted(t['seen'].items()):
        w.append('    %r: (%d, %d, %d, %d),' % (name, size, s, c, o))
    w.append('}')
    w.append('GAME = {')
    for name, (size, c) in sorted(t['game'].items()):
        w.append('    %r: (%d, 0x%08x),' % (name, size, c))
    w.append('}')
    w.append('TYPES = {')
    for ty, x in sorted(t['types'].items()):
        w.append('    0x%08x: %r,' % (ty, x))
    w.append('}')
    w.append('TYPE = {')
    for name, (size, ty) in sorted(t['type'].items()):
        w.append('    %r: (%d, 0x%08x),' % (name, size, ty))
    w.append('}')
    w.append('ESTIMATE = {%s}' % ', '.join('%r: %d' % kv for kv in sorted(t['estimate'].items())))
    w.append('CONFLICTS = {%s}' % ', '.join('%r: %r' % (k, tuple(v)) for k, v in sorted(t['conflicts'].items())))
    w.append('GAME_DIFFERS = {%s}' % ', '.join('%r: %r' % kv for kv in sorted(t['differs'].items())))
    w += ['', '',
          'def size(model):',
          '    """The trunk size (2, 4, 6 or 10) of a model name, from SEEN, GAME, TYPE or ESTIMATE, or None."""',
          '    for table in (SEEN, GAME, TYPE):',
          '        if model in table:',
          '            return table[model][0]',
          '    return ESTIMATE.get(model)',
          '',
          '',
          'def source(model):',
          '    """\'saves\' (SEEN), \'game\' (GAME), \'type\' (TYPE), \'estimate\' (ESTIMATE) or None."""',
          '    return (\'saves\' if model in SEEN else \'game\' if model in GAME else \'type\' if model in TYPE',
          '            else \'estimate\' if model in ESTIMATE else None)',
          '']
    return '\n'.join(w)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--catalog', required=True, type=Path)
    ap.add_argument('--vehicles', required=True, type=Path)
    ap.add_argument('--check', action='store_true')
    ap.add_argument('paths', nargs='+')
    args = ap.parse_args()
    saves = files(args.paths)
    vehicles = json.loads(args.vehicles.read_text('utf-8'))
    t = build(saves, vehicles, args.catalog.read_bytes())
    text = render(t, len(saves))
    if args.check:
        same = OUT.read_text('utf-8') == text
        print('garagetrunks.py is %s' % ('up to date' if same else 'out of date'))
        sys.exit(0 if same else 1)
    OUT.write_text(text, 'utf-8')
    print('%d saves: %d models seen, %d from the game\'s item database, %d by storage type, %d estimated, %d conflicts %s, '
          'game differs %s' % (len(saves), len(t['seen']), len(t['game']), len(t['type']), len(t['estimate']),
                               len(t['conflicts']), sorted(t['conflicts']), t['differs']))


if __name__ == '__main__':
    main()
