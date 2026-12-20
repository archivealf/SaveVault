# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds engine/weaponawards.py: the award the game writes for each standout weapon (the reward and ex-con finishes),
read from the game's award catalogue. Hashes only.

    python3 -I tools/gen_weaponawards.py --awards <catalog_awards_sp.zmt> [--check]

--awards  the game's single-player award catalogue, story000.rpf/data/itemdatabase/catalog_awards_sp.rpf/
          catalog_awards_sp.zmt, decoded (a PSO file, "PSIN"), as vicerpf (MIT) writes it:
            vicerpf cat pack/story000/story000.rpf/data/itemdatabase/catalog_awards_sp.rpf/catalog_awards_sp.zmt > x.zmt
--check   build and compare with engine/weaponawards.py; exit 1 when they differ (nothing written)
The game file is read as data at run time and never copied: only the hashes below come out of it.

THE CATALOGUE (root 94f14fc3, member 43b7248b: a map award id -> award)
  Each award has its id (e9806307) and what it gives (f64f10f4), a tree (c53812ff) of nodes {item e9806307, ad8a7ab5,
  quantity bf743bf6, c53812ff children}. A child of a weapon node is a kit, with its slot (ac2f285c).
  Every standout weapon's award has the same shape: two weapon nodes (ad8a7ab5 7e3e0ee9 and 8072136e, one for each
  character, the way a pickup is written to both) holding the gun with the kit under it in the kit's slot, and two
  nodes of the kit alone. Nothing else (no money, no garment).
  The award id is the id the game appends to each character's AwardIds ($0x767f4a33 / $0x1234eb01) when the weapon is
  picked up: vyriith's Xbox saves from just before and just after picking up Lyle's H&L .38 (save-garage #156) show
  0x4d6ecbbf appended for both characters, and 0x4d6ecbbf is that weapon's award here.

WHICH WEAPONS: the item catalogue's reward and ex-con kits (weaponkit_*_reward_*, weaponkit_*_excon_*), every one of
which has exactly one award of the shape above, and the story kits in STORY_KITS. A kit without one, or with two, stops
the run.

STORY KITS (1.56.0, GitHub #194: "in the scene, Lucia picks up the Gil's Kalinga .50 pistol, but after finishing, I
  don't have it in my inventory"). Gil's Kalinga .50 (weaponkit_pistol_fiftycal_character_gil_01, 0x64572c77), the
  pistol of the Chapter 3 safe-cracking training, has its own award, 0xf02040be, of exactly the standout shape: the
  Fairview Kalinga .50 with the kit under it in its kit slot (0xe21f83c8) for each character, and the kit alone twice.
  The saves agree (39 distinct saves on the development machine, read with python3 -I, nothing copied): each of the
  26 that hold the kit has it under the Kalinga .50 of BOTH characters, and 25 of them have 0xf02040be in both
  characters' AwardIds (the other holds the kit without the award); none of the 13 without the kit has the award.
  So the game gives it the way it gives a standout weapon, and it is written the same way.
  Other story kits have awards of this shape too (Francisco's LMG 6, Tyrone's W-10, ...): they are left out until a
  player asks, as the story gives them all.
"""
import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'tools'))
import itemcatalog as IC  # noqa: E402
from gen_gamenames import KEY, VALUE, Pso  # noqa: E402

OUT = ROOT / 'engine' / 'weaponawards.py'
CATALOGUE, AWARDS_MAP = 0x94f14fc3, 0x43b7248b
ID, GIVES, TREE, NODE_KIND, QTY, SLOT = 0xe9806307, 0xf64f10f4, 0xc53812ff, 0xad8a7ab5, 0xbf743bf6, 0xac2f285c
WEAPON_NODES = {0x7e3e0ee9, 0x8072136e}
STANDOUT = re.compile(r'_(?:reward|excon)_')
STORY_KITS = ('weaponkit_pistol_fiftycal_character_gil_01',)          # STORY KITS above (#194)


def build(path):
    """{kit: (award id, gun, kit slot)} for the standout weapons, and the kits' names."""
    root = Pso(Path(path).read_bytes()).root_obj()
    kits = {int(e['id'], 16): e for e in IC.ITEMS if e.get('k') == 'weapon_kit'
            and (STANDOUT.search(e.get('n') or '') or e.get('n') in STORY_KITS)}
    found = {}
    for entry in root[CATALOGUE][AWARDS_MAP]:
        award, a = entry[KEY], entry[VALUE]
        if a[ID] != award:
            raise SystemExit('award %08x: id differs from its key' % award)
        tree = (a.get(GIVES) or {}).get(TREE) or []
        for k in {kid[ID] for node in tree for kid in node.get(TREE) or []} & set(kits):
            found.setdefault(k, []).append((award, tree))
    out = {}
    for k in sorted(kits):
        hits = found.get(k, [])
        if len(hits) != 1:
            raise SystemExit('kit %08x (%s): %d awards' % (k, kits[k]['n'], len(hits)))
        award, tree = hits[0]
        weapons = [n for n in tree if n.get(TREE)]
        alone = [n for n in tree if not n.get(TREE)]
        if ({n[NODE_KIND] for n in weapons} != WEAPON_NODES or len(weapons) != 2 or len(alone) != 2
                or any(n[ID] != k or n[QTY] != 1 for n in alone) or any(n[QTY] != 1 for n in weapons)):
            raise SystemExit('award %08x (%s): not the standout shape' % (award, kits[k]['n']))
        given = {(n[ID], c[ID], c[SLOT]) for n in weapons for c in n[TREE]}
        if len(given) != 1 or next(iter(given))[1] != k:
            raise SystemExit('award %08x (%s): the two characters get different things' % (award, kits[k]['n']))
        _, _, slot = next(iter(given))
        out[k] = (award, weapons[0][ID], slot)
    return out, {k: kits[k]['n'] for k in out}


def render(table, names):
    head = '''# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The award the game writes for each standout weapon (the reward and ex-con finishes, and the story kits of
tools/gen_weaponawards.py STORY_KITS: Gil's Kalinga .50). Generated by tools/gen_weaponawards.py from the game's award
catalogue (the owner's game files, read at run time); do not edit.

AWARDS: kit hash -> (award id, gun hash, kit slot). The award id is what a pickup appends to both characters' AwardIds
  ($0x767f4a33 / $0x1234eb01, with 1 in $0x1085b437); the kit goes under the gun in that slot (guns.py STANDOUT WEAPONS).
"""
AWARDS = {
'''
    body = ''.join('    0x%08x: (0x%08x, 0x%08x, 0x%08x),   # %s\n' % ((k,) + table[k] + (names[k],)) for k in sorted(table))
    return head + body + '}\n'


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--awards', required=True, type=Path)
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    table, names = build(a.awards)
    print('standout weapons', len(table))
    text = render(table, names)
    if a.check:
        same = OUT.exists() and OUT.read_text('utf-8') == text
        print('up to date' if same else 'engine/weaponawards.py differs')
        sys.exit(0 if same else 1)
    OUT.write_text(text, 'utf-8')
    print('wrote', OUT, len(text), 'bytes')


if __name__ == '__main__':
    main()
