# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds engine/weapontypes.py: each weapon's type (pistol, revolver, SMG, ...) and the game's own words for each
weapon and weapon variant, so the page can tag a weapon with its type and find it by type ("revolver" finds Donnie's
H&L .38). Read from the game's item database and its English text; only hashes and the game's short texts come out.

    python3 -I tools/gen_weapontypes.py --catalog <catalog_sp.zmt> --text <american_final.rpf folder> [--check]

--catalog  the item database, story000.rpf/data/itemdatabase/catalog_sp.rpf/catalog_sp.zmt, decoded (a PSO file), as
           tools/gen_gamenames.py reads it (read_catalog)
--text     the folder of the game's American English text tables (idb_*.json, as tools/gen_gamenames.py reads them)
--check    build and compare with engine/weapontypes.py; exit 1 when they differ (nothing written)

WHERE THE TYPE COMES FROM (the item database's relations of a weapon, item type e68a4a98)
  * 52024954, the weapon's class: a label whose text is the class the game shows (Pistol, Revolver, SMG, Assault
    Rifle, Tactical Rifle, Small Game Rifle, Sniper Rifle, Shotgun, Machine Gun, Launcher). Every gun the shops sell
    has one (59 of the database's 131 weapons): the Hawk & Little .38 is a Revolver.
  * A weapon without a class but with a fire mode (b1359fd7: Single Shot) is a special weapon: the Arras Bullhead
    speargun and the Coil Shocker stun gun.
  * Without either, the weapon's own name says it: weaponspec_thrown_* is a throwable (grenades, sticky bombs,
    Molotovs), weaponspec_special_* a special weapon (the flare gun, which has no fire mode there); every other one
    is a melee weapon (knives, bats, golf clubs, wrenches, hammers: their names in the database,
    00dca6e6, say Knife, Baseball Bat, Driver, Wrench, Hammer, and none has a class or a fire mode).
  A weapon variant (a kit: an edition, character, reward or shop finish) has the type of the gun it goes under
  (itemcatalog's g). WEAPONS covers every weapon the item catalogue (engine/itemcatalog.py) or guns.py offers.
THE GAME'S WORDS: a weapon's kind (6226c767: "Double Action Revolver", "Micro SMG", "Rocket Launcher") and its long
  name (00dca6e6: "H&L .38 Revolver", "Bullhead Speargun", "Baseball Bat"), and a kit's long name ("Donnie's H&L .38
  Revolver"), in English. The page searches them; it shows the game's short names as before.
"""
import argparse
import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import gundata  # noqa: E402
import itemcatalog as IC  # noqa: E402
import itemnames  # noqa: E402
import money  # noqa: E402

OUT = ROOT / 'engine' / 'weapontypes.py'
WEAPON = 0xe68a4a98                                       # the item database's item type of a weapon
CLASS, FIRE_MODE, KIND, LONG_NAME = 0x52024954, 0xb1359fd7, 0x6226c767, 0x00dca6e6
# type key: (the class's English text in the game, or None, the page's label, more English words a search finds it by)
TYPES = (
    ('pistol', 'Pistol', 'Pistol', 'handgun sidearm'),
    ('revolver', 'Revolver', 'Revolver', 'handgun sidearm wheelgun'),
    ('smg', 'SMG', 'SMG', 'submachine gun machine pistol'),
    ('assault_rifle', 'Assault Rifle', 'Assault rifle', 'rifle automatic'),
    ('tactical_rifle', 'Tactical Rifle', 'Tactical rifle', 'rifle marksman'),
    ('small_game_rifle', 'Small Game Rifle', 'Small game rifle', 'rifle hunting'),
    ('sniper_rifle', 'Sniper Rifle', 'Sniper rifle', 'sniper rifle'),
    ('shotgun', 'Shotgun', 'Shotgun', 'scattergun'),
    ('machine_gun', 'Machine Gun', 'Machine gun', 'LMG MG heavy'),
    ('launcher', 'Launcher', 'Launcher', 'RPG rocket explosive heavy'),
    ('special', None, 'Special weapon', 'other'),
    ('thrown', None, 'Throwable', 'thrown throw explosive'),
    ('melee', None, 'Melee', 'close combat hand'),
)
BY_CLASS = {t[1]: t[0] for t in TYPES if t[1]}
BY_GROUP = {'thrown': 'thrown', 'special': 'special', 'melee': 'melee'}


def _gamenames():
    spec = importlib.util.spec_from_file_location('gen_gamenames', ROOT / 'tools' / 'gen_gamenames.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _names():
    """{weapon hash: weaponspec name} for every weapon whose name Save Garage knows."""
    out = {money.joaat(n): n for n in itemnames.ITEM_NAMES if n.startswith('weaponspec_')}
    for who in ('lucia', 'jason'):
        for spec in (*gundata.LUCIA, *gundata.JASON, *gundata.EXPERIMENTAL[who], *gundata.NOT_OFFERED[who]):
            out[money.joaat(spec)] = spec
    import gunvariants
    out.update({money.joaat(spec): spec for spec in gunvariants.RECIPES})
    for e in IC.ITEMS:
        if e['k'] == 'weapon' and (e.get('n') or '').startswith('weaponspec_'):
            out[int(e['id'], 16)] = e['n']
    return out


def _weapons():
    """The weapons to type: the catalogue's, and every spec guns.py offers (gundata)."""
    out = {int(e['id'], 16) for e in IC.ITEMS if e['k'] == 'weapon'}
    for who in ('lucia', 'jason'):
        for spec in (*gundata.LUCIA, *gundata.JASON, *gundata.EXPERIMENTAL[who], *gundata.NOT_OFFERED[who]):
            out.add(money.joaat(spec))
    import gunvariants
    out |= {money.joaat(s) for s in gunvariants.RECIPES}
    return out


def build(catalog, text):
    """({weapon: (type, kind text, long name)}, {kit: long name}, {weapon or kit: name for the comment})."""
    gg = _gamenames()
    types, rel = gg.read_catalog(catalog)
    words = gg.read_text(text)
    names = _names()

    def txt(h, kind):
        t = [words.get(x) for x in (rel.get(h) or {}).get(kind, ())]
        return gg.clean(t[0]) if t and t[0] else ''
    weapons = {}
    for h in sorted(_weapons()):
        r = rel.get(h) or {}
        name = names.get(h, '')
        if h in types and types[h] != WEAPON:
            raise SystemExit('%08x (%s) is not a weapon in the item database' % (h, name))
        cls = txt(h, CLASS)
        if cls:
            if cls not in BY_CLASS:
                raise SystemExit('%08x (%s): class %r not in TYPES' % (h, name, cls))
            t = BY_CLASS[cls]
        elif r.get(FIRE_MODE):
            t = 'special'
        else:
            m = re.match(r'weaponspec_([a-z]+)_', name)
            t = BY_GROUP.get(m.group(1)) if m else 'melee'
            if t is None:
                raise SystemExit('%08x (%s): no class, no fire mode, and a group TYPES has no type for' % (h, name))
        weapons[h] = (t, txt(h, KIND), txt(h, LONG_NAME))
    kits = {}
    for e in IC.ITEMS:
        if e['k'] != 'weapon_kit':
            continue
        h = int(e['id'], 16)
        if not all(int(g, 16) in weapons for g in e.get('g') or ()):
            raise SystemExit('kit %s: a gun it fits has no type' % e['id'])
        if not e.get('b'):                                     # a gun's base kit is its standard kit: no words of its own
            kits[h] = txt(h, LONG_NAME)
    label = {h: names.get(h) or IC_TEXT.get(h) or '' for h in weapons}
    label.update({int(e['id'], 16): e.get('n') or e.get('t') or e['id'] for e in IC.ITEMS if int(e['id'], 16) in kits})
    return weapons, kits, label


IC_TEXT = {int(e['id'], 16): e.get('t') or '' for e in IC.ITEMS}


def _q(s):
    return repr(s) if "'" not in s else '"%s"' % s.replace('"', '\\"')


def render(weapons, kits, label):
    head = '''# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Each weapon's type and the game's own words for each weapon and weapon variant (1.57.0, Discord: a player looking for
"Donnie's revolver" didn't find Donnie's H&L .38). Generated by tools/gen_weapontypes.py from the game's item database
and its English text (the owner's game files, read at run time); do not edit. DISPLAY AND SEARCH ONLY: nothing that
checks or writes a save reads it.

TYPES: type key -> (the page's label, more English words a search finds the type by), in the order the page lists them.
  The labels are the page's words (translated by ui/i18n like any other); for the ten gun classes they are the game's
  own class names (Pistol, Revolver, SMG, Assault Rifle, ...), which the item database gives each gun it sells.
WEAPONS: weapon hash -> (type, the game's kind of weapon, the game's long name); '' where the database has none.
KITS: weapon variant (a kit that isn't a gun's base kit) -> the game's long name ("Donnie's H&L .38 Revolver"), or ''.
  A variant's type is its gun's (type_of).
tools/gen_weapontypes.py says where each type comes from.
"""
'''
    types = 'TYPES = {\n' + ''.join('    %r: (%r, %r),\n' % (k, lab, w) for k, _, lab, w in TYPES) + '}\n'
    wp = 'WEAPONS = {\n' + ''.join('    0x%08x: (%r, %s, %s),   # %s\n' % (h, t, _q(kd), _q(ln), label[h])
                                   for h, (t, kd, ln) in sorted(weapons.items())) + '}\n'
    kt = 'KITS = {\n' + ''.join('    0x%08x: %s,   # %s\n' % (h, _q(kits[h]), label[h]) for h in sorted(kits)) + '}\n'
    tail = '''

def type_of(h, guns=()):
    """The type key of a weapon hash, or of a kit whose guns (hashes) are given; None when it isn't known."""
    if h in WEAPONS:
        return WEAPONS[h][0]
    return next((WEAPONS[g][0] for g in guns if g in WEAPONS), None)


def words(h):
    """The game's English words for a weapon or a kit (its kind and long name), for search; '' when none."""
    if h in WEAPONS:
        return ' '.join(x for x in WEAPONS[h][1:] if x)
    return KITS.get(h, '')
'''
    return head + types + wp + kt + tail


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--catalog', required=True, type=Path)
    ap.add_argument('--text', required=True, type=Path)
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    weapons, kits, label = build(a.catalog, a.text)
    print('weapons', len(weapons), 'variants', len(kits))
    text = render(weapons, kits, label)
    if a.check:
        same = OUT.exists() and OUT.read_text('utf-8') == text
        print('up to date' if same else 'engine/weapontypes.py differs')
        sys.exit(0 if same else 1)
    OUT.write_text(text, 'utf-8')
    print('wrote', OUT, len(text), 'bytes')


if __name__ == '__main__':
    main()
