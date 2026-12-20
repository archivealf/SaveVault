# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Add the weapon camos the game has for any gun to the item catalogue (engine/itemcatalog.py), as Wardrobe and gear
entries (1.55.0, dev_scratch/findings/vehicles-weapons.md item 10). Idempotent: run it again after a regeneration of
the catalogue (dev_scratch/gen_itemcatalog.py) to put them back. Hashes, names and game text only.

WHERE THEY COME FROM
  The item database (story000.rpf/data/itemdatabase/catalog_sp.rpf/catalog_sp.zmt, read with gen_gamenames.read_catalog)
  has 1,786 weapon decorations (item type 2740fceb): camos, metal finishes and platings. A camo that fits any gun is one
  whose name label is the item itself, with no other relation (a metal finish or plating also names the gun it is made
  for, relation 00dca6e6, and its label is shared), and whose text is in idb_weapon_decoration: 129 of them. Before 1.55.0
  the catalogue had 7 (Pink Topo Map, Tropical, Transparent Tropical, The OG, Coniferous Forest, Midwestern Forest,
  Rugged Geometry); this adds the other 122. 120 of the 129 are on the gun shop's shelves (catalog_shop_sp, kind
  782d43db, each at two price groups); Multitarn Camo, Duck Hunter Camo, Summer Woodland Camo, Desert Camo, Dusk Camo
  and Jungle Camo (and Tropical, Transparent Tropical and The OG) aren't, so the game hands them out some other way.

HOW THE GAME HOLDS ONE (the saves on this machine, read only)
  One main-list row under the gun's base kit, in the camo slot 06ff21b4, holding 1: the game-written 20261206-175125
  holds Desert Camo under the Laird 350 and Urban Zebra under the Super400 that way, equipped (19 camo rows in
  game-written saves, every one equipped: one camo in use per gun). items.py writes a camo the same way, not equipped
  (the camo in use stays as it is), as it does for every part.

WHAT EACH ENTRY IS
  {"id", "k": "camo", "l": 1, "c": "LJ", "s": "06ff21b4", "cat": "gear", "tg": [evidence, "anycamo"], "t": the game's
  text, "g": the guns it fits}. g is The OG's (60b03d92): every gun in the catalogue with a base kit except the melee
  weapons and the speargun, which is where the game itself put that camo in the saves. evidence is game (GAME: seen in
  a game-written save) or edited (SEEN: seen only in other saves), and left out for a camo no save holds (not itemdb:
  tools/gen_itemdbwardrobe.py owns that tag and rebuilds its rows). The tag anycamo (TAGS) says they
  are new and not tested on a PS5, and the page leaves them out of Add everything (122 camos for each gun would be
  thousands of rows): they are added one at a time.

Usage: python3 -I tools/gen_weaponcamos.py [--check] [--catalog catalog_sp.zmt] [--text american_final.rpf folder]
"""
import argparse
import importlib.util
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
CATALOG_PY = ROOT / 'engine' / 'itemcatalog.py'
GAMEFILES = pathlib.Path('/home/helm/sandbox/gamefiles')
ITEMDB = GAMEFILES / 'work/itemdb/catalog_sp.zmt'
TEXT = GAMEFILES / 'out/text/data.rpf/data/lang/american_final.rpf'
DECORATION = 0x2740fceb
SLOT = '06ff21b4'
OG = '60b03d92'
TAG = 'anycamo'
TAG_TEXT = ("a camo for any gun from the game's item database (1.55.0): not tested on a PS5; left out of the bulk adds, "
            "so it is added one at a time")
# seen under a gun in a game-written save (20261206-175125)
GAME = {'8a32e454', '9d42c684'}
# seen only in other saves (editors' saves, or saves of unknown origin)
SEEN = {'03d9110c', '0c83c7a5', '0f72b7f9', '1578b627', '18004190', '21168e37', '487a6752', '4d070e24', '62bc7807',
        '8118ff86', '86d41f9a', '870d5079', '89b9ebed', 'a4dc89f1', 'aa5bfa2d', 'afe7220a', 'b4750076', 'd310a2da',
        'de512f86', 'f3c67773', 'f859edee', 'fc63052b', 'feb456f6'}
MARK = 'ANY-GUN CAMOS:'
BEFORE = ('ITEM DATABASE ITEMS:', 'GAME DATA ITEMS:', 'STORY GARMENTS:')
PARA = [MARK + ' 122 camos (1.55.0, tag anycamo, tools/gen_weaponcamos.py; put them back after a regeneration): the',
        '  item database\'s weapon decorations that fit any gun, beside the 7 the saves gave. g is The OG\'s list of guns; one',
        '  main-list row under the gun\'s base kit at 06ff21b4, as the game holds a camo. Not tested on a PS5.']
LINE = re.compile(r'^    (\{"id":"([0-9a-f]{8})","k":"([a-z_]+)".*\}),$')


def _gamenames():
    spec = importlib.util.spec_from_file_location('gen_gamenames', ROOT / 'tools' / 'gen_gamenames.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def camos(catalog, text):
    """{item id (8 hex digits): the game's text} of every decoration that fits any gun."""
    gg = _gamenames()
    types, rel = gg.read_catalog(catalog)
    words = {int(k, 16): v for k, v in json.loads((pathlib.Path(text) / 'idb_weapon_decoration.json').read_text('utf-8')).items()}
    out = {}
    for h, t in types.items():
        r = rel.get(h) or {}
        if t == DECORATION and set(r) <= {gg.NAME, gg.VARIANT} and r.get(gg.NAME) == [h] and h in words:
            out['%08x' % h] = gg.clean(words[h])
    return out


def build(src, found):
    lines = src.split('\n')
    items = [(i, m.group(2), m.group(3), json.loads(m.group(1))) for i, ln in enumerate(lines) for m in [LINE.match(ln)] if m]
    old = {iid: e for _, iid, _, e in items if TAG in e.get('tg', [])}
    have = {iid for _, iid, _, e in items if TAG not in e.get('tg', [])}
    og = next(e for _, iid, _, e in items if iid == OG)
    add = []
    for iid in sorted(set(found) - have):
        ev = ['game'] if iid in GAME else ['edited'] if iid in SEEN else []
        add.append({'id': iid, 'k': 'camo', 'l': 1, 'c': 'LJ', 's': SLOT, 'cat': 'gear', 'tg': ev + [TAG], 't': found[iid],
                    'g': list(og['g'])})
    keep = [(i, iid, k) for i, iid, k, _ in items if iid not in old]
    camo_rows = [i for i, _, k in keep if k == 'camo']
    if not camo_rows:
        raise SystemExit('no camo block in the catalogue')
    drop = {i for i, iid, _, _ in items if iid in old}
    # the camo block, with the new entries in id order among the old ones
    block = [(iid, lines[i]) for i, iid, k in keep if k == 'camo'] + \
            [(e['id'], '    %s,' % json.dumps(e, ensure_ascii=False, separators=(',', ':'))) for e in add]
    block.sort()
    first, last = camo_rows[0], camo_rows[-1]
    out = []
    for i, ln in enumerate(lines):
        if i in drop or (first <= i <= last and i in camo_rows):
            if i == first:
                out += [b for _, b in block]
            continue
        out.append(ln)
    text = '\n'.join(out)
    # the TAGS line and the docstring paragraph
    m = re.search(r'^TAGS = (\{.*\})$', text, re.M)
    tags = json.loads(m.group(1))
    tags[TAG] = TAG_TEXT
    text = text[:m.start(1)] + json.dumps(tags, ensure_ascii=False, separators=(',', ':')) + text[m.end(1):]
    if MARK in text:                                    # the old paragraph: dropped, put back below
        a = text.index(MARK)
        b = text.index('\n', text.index('Not tested on a PS5.', a)) + 1
        text = text[:a] + text[b:]
    # before the paragraphs of the other generators (gen_itemdbwardrobe, gen_gamewardrobe, gen_storyitems), which each
    # put theirs before the next one's, so every tool's --check holds whichever of them runs last
    end = next((text.index(m) for m in BEFORE if m in text), text.index('"""\nTAGS = '))
    text = text[:end] + '\n'.join(PARA) + '\n' + text[end:]
    return text, len(add)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--catalog', default=str(ITEMDB))
    ap.add_argument('--text', default=str(TEXT))
    a = ap.parse_args()
    found = camos(a.catalog, a.text)
    old = CATALOG_PY.read_text(encoding='utf-8')
    new, n = build(old, found)
    if a.check:
        if new != old:
            print('engine/itemcatalog.py differs from what tools/gen_weaponcamos.py builds')
            sys.exit(1)
        print('engine/itemcatalog.py is up to date (%d camos for any gun, %d added here)' % (len(found), n))
        return
    CATALOG_PY.write_text(new, encoding='utf-8')
    print('%d camos for any gun, %d added to %s' % (len(found), n, CATALOG_PY))


if __name__ == '__main__':
    main()
