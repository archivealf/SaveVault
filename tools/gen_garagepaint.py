# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds engine/garagepaint.py: the game's paint finishes (the mod shop's Paint Type) for the Garage's paint finish
edit (garage.py PAINT FINISH, 1.57.0; EXPERIMENTAL, not tested on a PS5).

    python3 -I tools/gen_garagepaint.py <library .json> <catalog_sp.json> <text dir> <vehicles.json> [--check]

INPUTS (all on the development machine, read only; nothing in them is run):
  library .json   the game's vehicle paint library, the meta resource data.rpf@1c396010 as SixNG's `meta` dump writes
                  it (instances by struct; SixNG's vehcolour.rs reads the same resource: "A configuration's part list
                  names records in the library (0caef606), each with a list of modifier records").
  catalog_sp.json the game's item catalogue (catalog_sp.zmt as JSON), read the way tools/gen_garagemods.py reads it.
  <text dir>      the game's English text tables (idb_*.json): a finish's name is its item's English text.
  vehicles.json   SixNG's `vehicles` export: which of the game's own configurations wear a finish (SEEN, for the page).
--check  build and compare with engine/garagepaint.py; exit 1 when they differ (nothing written)

WHAT A PAINT FINISH IS (read 10 Dec 2026 for holopaint-157; dev_scratch/research/holopaint-157.md):
  * A car's paint is three layers (paint1, paint2, paint3: body, second colour, third colour). Each layer has a colour
    word, a specular word and a TYPE word in its record (library records 0caef606 in the slots joaat('paint1_type'),
    joaat('paint2_type'), joaat('paint3_type'): c22b0bd3, 1fd596cb, dd9e4400). A type word's modifier (1f6c6730)
    gives its layer a coat record (2b84f07e: clear coat, flakes, thin film, sheen) and a specular tag.
  * The shop's Paint Type items (catalogue category ed7efce5, 40 items, row slot
    slotid_vmod_<model>_base_manufacturer_paint_type) each name an option list (f5e9d7df) of exactly three type
    words, one per layer. The record holds those three words, not the item's own word: in the owner's game-written
    saves 309 of 309 paint type rows of cars without a Pay 'n' Spray row name an item whose three words the record
    holds, and 2,384 of 2,390 records hold exactly one word in each of the three slots.
  * A COLOUR SHIFT finish is a coat with a thin film (filmThickness > 0, film IOR in 5f4aa231): the shop's Flip, its
    three Glitter Flips and Pearlescent, and 9 finishes the shop doesn't sell (no name in the game's text; the game's
    own configurations and standouts wear some of them). The Flip types also pick the colour's second specular colour
    (specular tag 2d3673fc), so the shift runs between the car's colour and its partner colour. The Chameleon Elegy is
    the '90 Elegy's configuration 22: dark blue with the Flip finish.

WHAT IS IN IT:
  LAYERS     the three layer slots, paint1_type to paint3_type.
  FINISHES   {item: {...}} for every Paint Type item with three type words: name (the game's, or None), word (the
             item's own word), parts (the three type words, paint1 to paint3), film (thin film thickness, 0 none),
             ior (film IOR), flakes (bool), flakeSize, shift (a colour shift: film > 0), shop (the game names it, so
             its shop sells it).
  PART_ITEM  {type word: item}: which finish a record's type word belongs to (a named finish first where two items
             name the same three words: Flip and an unnamed twin).
  OFFER      the finishes the page offers, in its order: the colour shift ones (named first, then the unnamed ones by
             film thickness), then the shop's other named finishes. Left out: unnamed finishes without a thin film
             (the Pay 'n' Spray's and the game's own plain coats) and an unnamed twin of a named finish.
  SEEN       {item: [game names]} for an unnamed colour shift finish: the game's standouts and configurations that
             wear it, so the page can say where it comes from.
"""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'tools'))
import gamenames  # noqa: E402
import gen_garagemods as ggm  # noqa: E402
import money  # noqa: E402
import standoutdata  # noqa: E402
import garagevariants  # noqa: E402

J = money.joaat
M32 = 0xffffffff
OUT = ROOT / 'engine' / 'garagepaint.py'
CATEGORY = 0xed7efce5                       # the catalogue's Paint Type items
PART, OPTIONS, PAINT_TYPE, COAT = '0caef606', 'f5e9d7df', '1f6c6730', '2b84f07e'
FILM_IOR = '5f4aa231'
LAYERS = (J('paint1_type'), J('paint2_type'), J('paint3_type'))
assert LAYERS == (0xc22b0bd3, 0x1fd596cb, 0xdd9e4400)
# the shop's colour shift finishes first, Flip (the Chameleon Elegy's) at the top
SHIFT_ORDER = ('Flip', 'Fine Flake Glitter Flip', 'Medium Flake Glitter Flip', 'Large Flake Glitter Flip', 'Pearlescent')
# the shop's plain finishes after the colour shift ones, in the shop's own sense of order (gloss, metallic, matte,
# satin, glitter, then the metal looks)
PLAIN_ORDER = ('Gloss', 'Smooth Gloss', 'Premium Metallic', 'Solid Metallic', 'Satin Metallic', 'Matte Metallic',
               'Solid Matte', 'Solid Satin', 'Fine Flake Glitter', 'Medium Flake Glitter', 'Large Flake Glitter',
               'Chrome', 'Brushed Metal')


def _u(v):
    return v & M32 if isinstance(v, int) and not isinstance(v, bool) else None


def _h(name):
    return int(name, 16) if len(name) == 8 and all(c in '0123456789abcdef' for c in name) else J(name)


def build(library, catalogue, text_dir, vehicles):
    inst = json.load(open(library, encoding='utf-8'))['instances']
    by = defaultdict(list)
    for st, objs in inst.items():
        for o in objs:
            if _u(o.get('name')) is not None:
                by[_u(o['name'])].append(o)
    coats = {_u(o['name']): o for o in inst[COAT]}

    def mods(word):
        out = []
        for o in by.get(word, ()):
            if o['_struct'] == PART:
                for f in o.get('features') or ():
                    out += by.get(_u(f), [])
        return out

    def slot(word):
        s = [_u(o.get('slot')) for o in by.get(word, ()) if o['_struct'] == PART]
        return s[0] if s else None

    ents = ggm.load_catalogue(catalogue, text_dir)
    fin = {}
    for it, e in ents.items():
        if e['cat'] != CATEGORY or not e['word']:
            continue
        lists = [m for m in mods(e['word']) if m['_struct'] == OPTIONS]
        if len(lists) != 1:
            continue
        parts = tuple(_u(x) for x in lists[0].get('bf340aab') or ())
        if len(parts) != 3 or tuple(slot(p) for p in parts) != LAYERS:
            raise SystemExit('paint type %08x: its option list is not one type word per layer' % it)
        types = [m for m in mods(parts[0]) if m['_struct'] == PAINT_TYPE]
        coat = coats.get(_u(types[0]['paintType'])) if types else None
        film = round(float(coat.get('filmThickness', 0.0)), 4) if coat else 0.0
        fin[it] = {'name': e['name'], 'word': e['word'], 'parts': parts, 'film': film,
                   'ior': round(float(coat.get(FILM_IOR, 1.0)), 4) if coat else 1.0,
                   'flakes': bool(coat and coat.get('useFlakes')),
                   'flakeSize': round(float(coat.get('flakeSize', 0.0)), 4) if coat else 0.0,
                   'shift': film > 0, 'shop': bool(e['name'])}
    # one item per three words: a named finish first
    part_item = {}
    for it in sorted(fin, key=lambda i: (not fin[i]['shop'], i)):
        for p in fin[it]['parts']:
            part_item.setdefault(p, it)
    twins = {it for it in fin if any(part_item[p] != it for p in fin[it]['parts'])}
    # where the game itself puts each unnamed colour shift finish: its standouts, then its configurations
    holder = {}
    for it, f in fin.items():
        for w in f['parts'] + (f['word'],):
            holder[w] = it
    for o in inst[OPTIONS]:                  # a configuration part offering a finish (a random pick of the game's)
        for x in o.get('bf340aab') or ():
            if _u(x) in holder:
                for p in inst[PART]:
                    if _u(o['name']) in {_u(f) for f in p.get('features') or ()}:
                        holder.setdefault(_u(p['name']), holder[_u(x)])
    seen = defaultdict(list)
    for tbl in (standoutdata.RECIPES, garagevariants.STANDOUTS):
        for r in tbl.values():
            its = {holder[w] for w in r.get('parts', ()) if w in holder}
            for it in its:
                if r['name'] not in seen[it]:
                    seen[it].append(r['name'])
    for x in json.load(open(vehicles, encoding='utf-8'))['vehicles']:
        if not x:
            continue
        name = gamenames.vehicle(_h(x['model_hash'])) or x.get('display_name')
        if not name:
            continue
        for c in x['configurations']:
            for it in {holder[_h(p)] for p in c['parts'] if _h(p) in holder}:
                if name not in seen[it]:
                    seen[it].append(name)
    shift_named = sorted((it for it in fin if fin[it]['shift'] and fin[it]['shop']),
                         key=lambda i: (SHIFT_ORDER.index(fin[i]['name']) if fin[i]['name'] in SHIFT_ORDER else 99, fin[i]['name']))
    shift_unnamed = sorted((it for it in fin if fin[it]['shift'] and not fin[it]['shop'] and it not in twins),
                           key=lambda i: (fin[i]['film'], i))
    plain = sorted((it for it in fin if not fin[it]['shift'] and fin[it]['shop']),
                   key=lambda i: (PLAIN_ORDER.index(fin[i]['name']) if fin[i]['name'] in PLAIN_ORDER else 99, fin[i]['name']))
    offer = tuple(shift_named + shift_unnamed + plain)
    seen = {it: tuple(seen[it][:4]) for it in shift_unnamed if seen.get(it)}
    return fin, part_item, offer, seen


def render(fin, part_item, offer, seen):
    L = []
    w = L.append
    w('# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.')
    w("# Generated by tools/gen_garagepaint.py from the game's own paint library and item catalogue; do not edit by hand.")
    w('"""The game\'s paint finishes, the mod shop\'s Paint Type (garage.py PAINT FINISH, 1.57.0; EXPERIMENTAL, not tested on')
    w('a PS5). What each table holds and where it comes from is in tools/gen_garagepaint.py.')
    w('')
    w('%d finishes, %d colour shift (%d the shop sells), %d offered."""' % (
        len(fin), sum(1 for f in fin.values() if f['shift']), sum(1 for f in fin.values() if f['shift'] and f['shop']),
        len(offer)))
    w('')
    w('LAYERS = (%s)' % ', '.join('0x%08x' % x for x in LAYERS))
    w('FINISHES = {')
    for it in sorted(fin):
        f = fin[it]
        w('    0x%08x: {%r: %r, %r: 0x%08x, %r: (%s), %r: %r, %r: %r, %r: %r, %r: %r, %r: %r, %r: %r},' % (
            it, 'name', f['name'], 'word', f['word'], 'parts', ', '.join('0x%08x' % p for p in f['parts']),
            'film', f['film'], 'ior', f['ior'], 'flakes', f['flakes'], 'flakeSize', f['flakeSize'], 'shift', f['shift'],
            'shop', f['shop']))
    w('}')
    w('PART_ITEM = {')
    for p in sorted(part_item):
        w('    0x%08x: 0x%08x,' % (p, part_item[p]))
    w('}')
    w('OFFER = (')
    for it in offer:
        w('    0x%08x,   # %s' % (it, fin[it]['name'] or 'colour shift, film %s' % fin[it]['film']))
    w(')')
    w('SEEN = {')
    for it in sorted(seen):
        w('    0x%08x: %r,' % (it, seen[it]))
    w('}')
    return '\n'.join(L) + '\n'


def main(argv):
    args = [a for a in argv if not a.startswith('--')]
    if len(args) != 4:
        raise SystemExit(__doc__)
    text = render(*build(*args))
    if '--check' in argv:
        same = OUT.exists() and OUT.read_text(encoding='utf-8') == text
        print('up to date' if same else 'differs')
        return 0 if same else 1
    OUT.write_text(text, encoding='utf-8')
    print('%d bytes' % len(text))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
