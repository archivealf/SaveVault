# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds engine/tattoodata.py: the tattoos the game's tattoo parlours sell to Lucia and to Jason (1.55.0), from the
game's item database and its shop catalogue.

    python3 -I tools/gen_tattoodata.py --catalog <catalog_sp.zmt> --shop <catalog_shop_sp.zmt> --text <text dir> [--check]

--catalog  the single-player item database (story000.rpf/data/itemdatabase/catalog_sp.rpf/catalog_sp.zmt), decoded
           by vicerpf (MIT) as tools/gen_gamenames.py takes it
--shop     the shop catalogue beside it (catalog_shop_sp.rpf/catalog_shop_sp.zmt), decoded the same way
--text     the folder of the game's English text tables as JSON, as tools/gen_gamenames.py takes it
--check    build and compare with engine/tattoodata.py; exit 1 when they differ (nothing written)
The game files are read as data at run time and never copied: only ids, the English names and the links below come out.

WHAT THE FILES SAY
  A tattoo is a cosmetic (item type b9b40a57) whose wardrobe slot (bb4d7354 / ac2f285c) is slotid_tattoo 1e13e02c: 828
  in the item database. The item database gives none of them a character; the shop catalogue does. Its root member
  e85aa04f lists 27 pools {id e9806307, items a8a86a60 [{item d3b360c4, design group c4fe8af4}]}; pool 3c360116 is the
  tattoo parlours' stock for Lucia and pool 5552f91c for Jason (they share no item), and they also hold the parlours'
  piercings and grillz, which are left out here (their slot isn't slotid_tattoo). Root member 1c51e604 lists 453
  shelves {id, pool 3165b05d, items}: 13 name Lucia's tattoo pool and 13 Jason's (the parlours' own lists), and they
  add items the pool itself doesn't list (177 of Lucia's 411, 179 of Jason's 410): a character's tattoos are the pool
  and its shelves together ('shelf' below: True for one only a parlour's own list holds). Nothing in either file places a tattoo on the body: no body zone
  is stored with the items (their f964bfb7 tags are unnamed hashes, none of which is a zone name), so the page can't
  group them by zone.
  Each tattoo's relations (50b297c8) name it: 1e32a1bb the design's name ("Significant Other"), and for a design sold
  in several styles, 00dca6e6 the style ("Colored", "Shaded", "Outline"). The three styles of a design share its
  name and its design group.
  A pool tattoo whose name label is in none of the game's English text tables (42 of Lucia's, 43 of Jason's) is on no
  parlour's own list, but players own them all the same (Jason's 0274b368, owned and worn in a game-written save), so
  it is kept, with no name (None; UNNAMED counts them).

THE TABLE
  TATTOOS: item id -> (character, name or None, style index into STYLES or None, design group, only on a parlour's own
  list), in id order. POOLS: character -> pool id. UNNAMED: character -> how many of them have no name.
"""
import argparse
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
spec = importlib.util.spec_from_file_location('gen_gamenames', ROOT / 'tools' / 'gen_gamenames.py')
GG = importlib.util.module_from_spec(spec)
spec.loader.exec_module(GG)

OUT = ROOT / 'engine' / 'tattoodata.py'
COSMETIC, SLOTS_F, SLOT, TATTOO_SLOT = 0xb9b40a57, 0xbb4d7354, 0xac2f285c, 0x1e13e02c
STYLE_REL = 0x00dca6e6                                    # relation kind: the style of a design ("Colored")
POOLS_ROOT, POOL_ID, POOL_ITEMS, POOL_ITEM, POOL_GROUP = 0xe85aa04f, 0xe9806307, 0xa8a86a60, 0xd3b360c4, 0xc4fe8af4
SHELVES_ROOT, SHELF_POOL = 0x1c51e604, 0x3165b05d
POOLS = {'lucia': 0x3c360116, 'jason': 0x5552f91c}
STYLES = ('Colored', 'Shaded', 'Outline')


def build(catalog, shop, text):
    root = GG.Pso(Path(catalog).read_bytes()).root_obj()
    words = GG.read_text(text)
    tattoos = set()
    for e in root[GG.ITEMS_MAP][GG.ITEM_MAP_FIELD]:
        v = e[GG.VALUE]
        if v[GG.TYPE] == COSMETIC and any(d.get(SLOT) == TATTOO_SLOT for d in v.get(SLOTS_F) or []):
            tattoos.add(e[GG.KEY])
    rel = {e[GG.KEY]: {r[GG.REL_KIND]: r[GG.REL_TARGETS] for r in e[GG.VALUE][GG.REL_LIST]} for e in root[GG.RELATIONS_MAP]}

    def text_of(i, kind):
        return next((GG.clean(words[x]) for x in (rel.get(i) or {}).get(kind, []) if words.get(x)), None)
    sroot = GG.Pso(Path(shop).read_bytes()).root_obj()
    pools = {p[POOL_ID]: [(x[POOL_ITEM], x.get(POOL_GROUP) or 0, False) for x in p.get(POOL_ITEMS) or []] for p in sroot[POOLS_ROOT]}
    for s in sroot[SHELVES_ROOT]:                         # each parlour's own list adds to the pool it names
        if s.get(SHELF_POOL) in POOLS.values():
            pools[s[SHELF_POOL]] += [(x[POOL_ITEM], x.get(POOL_GROUP) or 0, True) for x in s.get(POOL_ITEMS) or []]
    out, unnamed, seen = {}, {}, {}
    for who, pid in POOLS.items():
        unnamed[who] = set()
        for i, g, shelf in pools[pid]:
            if i not in tattoos:
                continue                                  # the parlour's piercings and grillz
            if seen.setdefault(i, who) != who:
                raise SystemExit('tattoo %08x is sold to both characters' % i)
            name = text_of(i, GG.NAME)
            if not name:
                unnamed[who].add(i)                       # its name label is in none of the English tables
            style = text_of(i, STYLE_REL)
            if style is not None and style not in STYLES:
                raise SystemExit('tattoo %08x has an unknown style %r' % (i, style))
            k = '%08x' % i
            if k in out:
                if out[k][3] != '%08x' % g:
                    raise SystemExit('tattoo %s is in two design groups' % k)
                out[k] = out[k][:4] + (out[k][4] or shelf,)
                continue
            out[k] = (who, name, None if style is None else STYLES.index(style), '%08x' % g, shelf)
    unnamed = {w: len(v) for w, v in unnamed.items()}
    return dict(sorted(out.items())), unnamed


def render(tattoos, unnamed):
    n = {w: sum(1 for t in tattoos.values() if t[0] == w) for w in POOLS}
    head = '''# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The tattoos the game's tattoo parlours sell, per character. Generated by tools/gen_tattoodata.py from the game's item
database and shop catalogue (the owner's game files, read at run time); do not edit. See that tool for what the files
say. Lucia: %d tattoos (pool 3c360116), Jason: %d (pool 5552f91c); with no name in the game's English text: Lucia %d,
Jason %d. No body zone is stored with them.

TATTOOS: item id -> (character, name or None, style index into STYLES or None, design group, only on a parlour's own
  list).
"""
POOLS = {'lucia': 0x3c360116, 'jason': 0x5552f91c}
STYLES = ('Colored', 'Shaded', 'Outline')
UNNAMED = %r
TATTOOS = {
''' % (n['lucia'], n['jason'], unnamed['lucia'], unnamed['jason'], unnamed)
    rows = ''.join('    %r: (%r, %r, %r, %r, %r),\n' % (k, *v) for k, v in tattoos.items())
    return head + rows + '}\n'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--catalog', required=True)
    ap.add_argument('--shop', required=True)
    ap.add_argument('--text', required=True)
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    src = render(*build(a.catalog, a.shop, a.text))
    if a.check:
        same = OUT.read_text('utf-8') == src
        print('engine/tattoodata.py is up to date' if same else 'engine/tattoodata.py differs')
        sys.exit(0 if same else 1)
    OUT.write_text(src, 'utf-8')
    print('wrote', OUT)


if __name__ == '__main__':
    main()
