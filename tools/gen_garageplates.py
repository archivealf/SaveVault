# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds engine/garageplatedesigns.py (every plate design the game has, as plate_front_rear part words, with a name,
a group and a picture) and the pictures, ui/art/plates/<design>.webp.

    python3 -I tools/gen_garageplates.py <packs meta json> <plate png dir> [--check]

<packs meta json> is SixNG's (GPL-3.0) JSON dump of the game's vehicle part and plate tables, read from the owner's
copy of the game: `sixng meta packs --id packs.rpf@8edf010 --dump --instances` writes it as meta/packs/8edf010.json.
<plate png dir> holds the plate pictures `sixng plates --all` writes (<plate definition>_albedo.png, 512 x 256). Both
stay on the development machine; only the hashes below, and each picture shrunk to a 192 x 96 WebP, come out of them.
Nothing in them is run.
--check  build and compare with engine/garageplatedesigns.py (and that every picture is there); exit 1 when they
         differ (nothing written)

WHAT A PLATE DESIGN IS IN THE GAME DATA
  * the game's plate definitions (struct af8b78f0): a background picture, a font and a text layout; 95 of them, one
    the fallback joaat('default');
  * its plate presets (struct 27118382): name -> plate definition (typeData), 94 of them;
  * its vehicle parts (struct 0caef606) in the slot joaat('plate_front_rear') (a239ac32): 189, each a part word with
    "features" naming one plate preset and one plate model, the car plate (e01c8c71) or the bike plate (aea7f28e). So
    each design is two words, one for a car and one for a bike (the Leonida Oranges are f6f10845 on a car, c56e03b4 on
    a bike). One part (6acced78) names no preset and is left out.
  * the game-written saves agree: of the plate words the owner's saves hold (SEEN below), every car holds a car word
    and every bike a bike word.
NAMES: the game's own name where the shop sells the design (garagemods.NAME, the item's English text: 38 designs);
the others the game sells in no shop and names nowhere in its text (dealer, government, military, other states, the
novelty dealer stickers), so they are named here after what the plate itself says (U.S. GOVERNMENT, NORTH YANKTON,
GIORGIO GALLO), English only, as the game shows its plates in every language.
GROUPS: by what the plate is, for the page only.
SEEN: the plate words found in the records of the owner's 70 decrypted saves (9 Dec 2026, garage.read); the page says
when a design was never seen in a save.
"""
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import garagemods as gm  # noqa: E402
import money  # noqa: E402

J = money.joaat
OUT = ROOT / 'engine' / 'garageplatedesigns.py'
ART = ROOT / 'ui' / 'art' / 'plates'
SLOT = J('plate_front_rear')
CAR_PLATE, BIKE_PLATE = 0xe01c8c71, 0xaea7f28e
SIZE, QUALITY = (192, 96), 70
GROUPS = (('leonida', 'Leonida'), ('specialty', 'Leonida specialty'), ('schools', 'Schools and teams'),
          ('states', 'Other states'), ('military', 'Military and veterans'), ('service', 'Government and emergency'),
          ('dealer', 'Dealer and novelty'))
# plate definition -> (group, name): the name only where the game names none (the shop's designs keep the game's)
DESIGNS = {
    '333e05a7': ('leonida', None), '0f1064c2': ('leonida', None), 'f68e33be': ('leonida', None), '0c5c5f5a': ('leonida', None),
    '914141a8': ('specialty', None), '8313a54d': ('specialty', None), '0e100a67': ('specialty', None),
    '213f6ee0': ('specialty', None), '086a2bea': ('specialty', None), '392dadf9': ('specialty', None),
    '9e22fd41': ('specialty', None), 'c10861d4': ('specialty', None), '3cb0301a': ('specialty', None),
    'cc9ee455': ('specialty', None), 'dfe9315f': ('specialty', None), '72fb1d94': ('specialty', None),
    '33e06c9c': ('specialty', None), 'a00df464': ('specialty', None),
    '2104a921': ('specialty', 'Flock Climate Change'), '2296ea7d': ('specialty', 'You Flush They Wipe'),
    '28125021': ('specialty', 'American Rifle Membership'), '2c46da55': ('specialty', 'Never Yield'),
    '4d066586': ('specialty', 'Never Stop for the Mark of the Beast'), '4f8b4b6a': ('specialty', 'He Must Be Found'),
    '5d776b2f': ('specialty', 'We Are Not Alone'), '723fb6e5': ('specialty', 'Manifest Yourself'),
    '7b304e73': ('specialty', 'Donate Blood. Save Lives.'), '876a058f': ('specialty', 'Protect Our Parks'),
    '9938d714': ('specialty', 'Ring the Alarm'), '9a634e57': ('specialty', 'I Dig the Truth!'),
    'ac3d667a': ('specialty', 'We Bite Back'), 'b6660a8a': ('specialty', 'Allied Crystal'),
    'bcfc2885': ('specialty', 'Run the Red White & Blue'), 'c0a43b9e': ('specialty', 'Palus Dei'),
    'c0bc63ad': ('specialty', "Don't Crap, It's a Trap"), 'd87bcca7': ('specialty', 'Hollow Earther to the Core'),
    'dc48cc2b': ('specialty', "Fred's Pictures"), 'f62cb498': ('specialty', 'Do You Believe?'),
    '1548d06b': ('schools', None), 'cae93bad': ('schools', None), '49cb2f57': ('schools', None), '9b65d293': ('schools', None),
    '81201e08': ('schools', None), '9dffb91b': ('schools', None), 'f4ac0f32': ('schools', None), '2b568019': ('schools', None),
    '5eacf9c4': ('schools', None), 'f5ab075a': ('schools', None), 'd3f8aa0a': ('schools', None), 'd507ef20': ('schools', None),
    '6de7c5cd': ('schools', None), '658e643c': ('schools', None),
    '56b2c587': ('states', None), '2379df1a': ('states', None), '67f1e805': ('states', None), '8ea35a86': ('states', None),
    'f3e6a4ff': ('states', None), 'e3190364': ('states', None),
    '50158b27': ('states', 'San Andreas'), '6b4367f1': ('states', 'North Yankton'), '1aa6858e': ('states', 'Liberty City'),
    '3d2d4635': ('states', 'New Austin'), '9d38127b': ('states', 'Alderney'),
    'eed78b45': ('military', 'U.S. Army'), '6d1917c7': ('military', 'U.S. Navy'), 'b0030285': ('military', 'U.S. Air Force'),
    'b5b47242': ('military', 'U.S. Marine Corps'), 'd916d0dd': ('military', 'United States Space Corps'),
    '7bfe2d65': ('military', 'U.S. Army Marauders'), '5019d2b6': ('military', 'Navy Orca'),
    '3c9d03d4': ('military', 'Mile Zero Air Station'), 'c3383638': ('military', 'Veteran'),
    '10989b24': ('military', 'Female Veteran'), '940e94be': ('military', 'Support Our Troops'),
    'ea6fa7ae': ('service', 'U.S. Government'), '1679e42c': ('service', 'State Trooper'),
    '28abd926': ('service', 'City Government'), '562ee75d': ('service', 'County Government'),
    '7ed91886': ('service', 'State Government'), 'c8cf2512': ('service', "Supporting Our City's Heroes"),
    '09d139d5': ('service', 'Support Firefighters'),
    '2115fe8c': ('dealer', 'Giorgio Gallo Red'), 'd4c265e6': ('dealer', 'Giorgio Gallo Red Emblem'),
    '9b86f370': ('dealer', 'Giorgio Gallo Sunburst'), 'a84a0cf6': ('dealer', 'Giorgio Gallo Sunburst Emblem'),
    '8dac57bb': ('dealer', 'Giorgio Gallo Black'), 'eed51a0b': ('dealer', 'Giorgio Gallo Black Emblem'),
    '031e1559': ('dealer', 'Budget Friendly'), '048b4dfe': ('dealer', 'Super Value'), '0911c683': ('dealer', 'Xtra Low Mileage'),
    '4a0d71e3': ('dealer', 'Gas Saver'), '99d72abc': ('dealer', 'Well Equipped'), 'c94f2b75': ('dealer', 'Low Mileage'),
    'd74ee3b0': ('dealer', 'Xtra Clean'),
}
# the plate words the owner's 70 decrypted saves hold in plate_front_rear (module notes, SEEN)
SEEN = (0x03500964, 0x04d63cf1, 0x17be2b92, 0x189aeaf6, 0x19692de9, 0x252adda2, 0x2d08d0f8, 0x2e799837, 0x362a596f,
        0x422647bd, 0x51e510e0, 0x53053264, 0x618c954f, 0x646b0c56, 0x65bfe5e1, 0x6fc679ee, 0x78f898f6, 0x7a19eb1d,
        0x8b99f1d5, 0x91e1199e, 0x99064486, 0x9ca35c5d, 0xa89eca16, 0xb5873d43, 0xba939458, 0xc56e03b4, 0xc8035ee2,
        0xe8ae6e15, 0xeea5b9a6, 0xf37e8423, 0xf39396b1, 0xf6f10845)


def build(meta_path):
    inst = json.load(open(meta_path, encoding='utf-8'))['instances']
    presets = {p['name']: p['typeData'] for p in inst['27118382']}
    defs = {d['name'] for d in inst['af8b78f0']}
    by_def = {}
    for o in inst['0caef606']:
        if o.get('slot') != SLOT:
            continue
        fs = o.get('features') or []
        pre = [presets[f] for f in fs if f in presets]
        kind = 'car' if CAR_PLATE in fs else 'bike' if BIKE_PLATE in fs else None
        if len(pre) != 1 or not kind:
            continue                                     # 6acced78: no preset
        d = '%08x' % pre[0]
        if pre[0] not in defs:
            raise SystemExit('preset of %08x names no plate definition' % o['name'])
        slot = by_def.setdefault(d, {})
        if kind in slot and slot[kind] != o['name']:
            raise SystemExit('two %s words for plate %s' % (kind, d))
        slot[kind] = o['name']
    if set(by_def) != set(DESIGNS):
        raise SystemExit('designs differ: %s' % sorted(set(by_def) ^ set(DESIGNS)))
    out = []
    for d, (group, own) in DESIGNS.items():
        car, bike = by_def[d].get('car'), by_def[d].get('bike')
        if not car or not bike:
            raise SystemExit('plate %s lacks a car or a bike word' % d)
        game = {gm.NAME.get(car), gm.NAME.get(bike)} - {None}
        if len(game) > 1 or (game and own) or (not game and not own):
            raise SystemExit('plate %s: game names %r, own name %r' % (d, game, own))
        shop = bool(game)
        out.append((d, group, game.pop() if game else own, car, bike, shop))
    names = [x[2] for x in out]
    if len(set(names)) != len(names):
        raise SystemExit('two designs share a name')
    order = {g: i for i, (g, _) in enumerate(GROUPS)}
    return sorted(out, key=lambda x: (order[x[1]], x[2].lower()))


def render(designs):
    L = ['# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.',
         '# Generated by tools/gen_garageplates.py from the game\'s own vehicle part and plate tables; do not edit by hand.',
         '"""Every plate design the game has (the Mod shop\'s plate design slot, plate_front_rear; garage.py MODS, EXPERIMENTAL).',
         'Data only: where it comes from is in tools/gen_garageplates.py.',
         '',
         'DESIGNS: (plate definition hex, group, name, car word, bike word, shop): a design is one plate picture the game',
         'draws, held in a car\'s record as its car word (a car) or its bike word (a bike); shop: the game\'s mod shop',
         'sells it (its name is the game\'s own), else the name says what the plate shows. The picture is',
         'ui/art/plates/<plate definition hex>.webp.',
         'GROUPS: (key, label) in the page\'s order.',
         'SEEN: plate words a save was seen holding (the owner\'s saves); a design without one was never seen in a save.',
         '%d designs (%d sold in the shop), %d words."""' % (len(designs), sum(1 for x in designs if x[5]), 2 * len(designs)),
         '',
         'GROUPS = (']
    for g, lab in GROUPS:
        L.append('    (%r, %r),' % (g, lab))
    L.append(')')
    L.append('DESIGNS = (')
    for d, g, n, car, bike, shop in designs:
        L.append('    (%r, %r, %r, 0x%08x, 0x%08x, %s),' % (d, g, n, car, bike, shop))
    L.append(')')
    seen = ['0x%08x' % w for w in sorted(SEEN)]
    L.append('SEEN = frozenset((')
    for k in range(0, len(seen), 9):
        L.append('    ' + ', '.join(seen[k:k + 9]) + ',')
    L.append('))')
    L += ['',
          '# word -> (plate definition hex, \'car\' or \'bike\')',
          'WORD = {w: (d[0], kind) for d in DESIGNS for w, kind in ((d[3], \'car\'), (d[4], \'bike\'))}',
          'BY_DESIGN = {d[0]: d for d in DESIGNS}',
          '',
          '',
          'def words(kind):',
          '    """Every design\'s word for a car (\'car\') or a bike (\'bike\'), in DESIGNS order."""',
          '    return tuple(d[3] if kind == \'car\' else d[4] for d in DESIGNS)',
          '',
          '',
          'def kind_of(stock):',
          '    """\'car\' or \'bike\': the plate a model takes, by the plate words of its own configurations; None if they',
          '    name no design or both kinds."""',
          '    kinds = {WORD[w][1] for w in stock if w in WORD}',
          '    return kinds.pop() if len(kinds) == 1 else None',
          '']
    return '\n'.join(L)


def picture(png):
    from PIL import Image
    im = Image.open(png).convert('RGB').resize(SIZE, Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, 'WEBP', quality=QUALITY, method=6)
    return b.getvalue()


def main(argv):
    args = [a for a in argv if not a.startswith('--')]
    if len(args) != 2:
        raise SystemExit(__doc__)
    designs = build(args[0])
    text = render(designs)
    pics = {d[0]: Path(args[1]) / ('%s_albedo.png' % d[0]) for d in designs}
    missing = [d for d, p in pics.items() if not p.exists()]
    if missing:
        raise SystemExit('no picture for %s' % missing)
    if '--check' in argv:
        same = OUT.exists() and OUT.read_text(encoding='utf-8') == text and all((ART / ('%s.webp' % d)).exists() for d in pics)
        print('up to date' if same else 'differs')
        return 0 if same else 1
    OUT.write_text(text, encoding='utf-8')
    ART.mkdir(parents=True, exist_ok=True)
    total = 0
    for d, p in pics.items():
        data = picture(p)
        (ART / ('%s.webp' % d)).write_bytes(data)
        total += len(data)
    print('%d designs, %d pictures, %d bytes' % (len(designs), len(pics), total))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
