# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds engine/garagelooks.py: game configuration looks, the game's own configurations of a car that carry a part the
Mod shop can't fit (garage.py GAME CONFIGURATION LOOKS; 1.52.0, EXPERIMENTAL, NOT TESTED ON A PS5).

    python3 -I tools/gen_garagelooks.py <vehicles.json> [--check]

vehicles.json is the vehicle data SixNG (GPL-3.0) reads from the owner's copy of the game (data.rpf; the SixNG
`vehicles` command writes it): per model its configurations (the game's carvariations: a part list, rim and tyre, a
colour) and its parts with their slots. It stays on the development machine; only the hashes below come out of it.
--check  build and compare with engine/garagelooks.py; exit 1 when they differ (nothing written)

WHY (Discord, beeb.o, 1.51.0): the Mod shop fits the '88 Comet's whale-tail wing (its spoiler slot) but not the wide
fenders of the street racer's Comet. The fenders are one part, cometretro_body_kit_widearch_01 (6840fec1: the wide
arches, both front wings and the bumper and skirt pieces that go with them), in the slot body_kit (9bbfb64c), which
garagemods.SLOTS leaves out. No game-written save on the development machine holds a body_kit part in a car's record as
a bought mod (64 decrypted saves read again for 1.52.0: 47 rows at slotid_vmod_<model>_base_body_kit under 16 models,
each an item whose part word is no modelled part of the car and is never in the car's record; the only body_kit words
in records are configuration parts: the GTA+ Elegy's, a Buzzard's, an Airgator's), so the slot stays out of the Mod
shop. The game does build three configurations of the '88 Comet with it: these are offered whole, as the standouts are.

WHAT IS CHECKED, PER LOOK (LOOKS below names each one by hand: model, configuration number, label)
  * the model is in garagedata.MODELS and Save Garage has its stock build under joaat(<model>_base_spec)
    (garagestock), which gives the spec and item the look is written under;
  * the configuration holds the body_kit part it is offered for (a part of the model in slot body_kit);
  * the stock build is the model's configuration 0 less the marker and the tracker words, part for part (so a
    configuration's list is what a record of the model holds, as for the police configurations);
  * no repeated part, no '_dmg_' part.
WHAT IS WRITTEN: the configuration's parts in the game's order (a named part as joaat(<name>), an unnamed one its hash)
less the marker 0x41c9fac3 and the tracker words; no rows (the model's stock build has none); preset 0 in the row (no
game preset names a configuration). Each look is keyed by Save Garage's own id, joaat("<model>_config_<n>"), and has the
standout recipe's shape and checksum, so garage._standout_build checks it the same way.
"""
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import garage  # noqa: E402
import garagestock  # noqa: E402
import money  # noqa: E402
import standout  # noqa: E402

J = money.joaat
OUT = ROOT / 'engine' / 'garagelooks.py'
MARKER = 0x41c9fac3
DROP = {MARKER} | set(garage.OMITTED_PARTS) | set(standout.TRACKER_PARTS)
BODY_KIT = J('body_kit')
# (model, configuration, label, note): the looks offered, by hand
LOOKS = (
    ('cometretro', 7, "'88 Comet Widebody, blue (configuration 7)",
     'wide arches and the whale-tail wing; the blue one, closest to the street racer\'s Comet'),
    ('cometretro', 6, "'88 Comet Widebody, black (configuration 6)", 'wide arches and the whale-tail wing'),
    ('cometretro', 5, "'88 Comet Widebody, plum (configuration 5)",
     'wide arches, the whale-tail wing with its hood and intake'),
)


def part_hash(p):
    if len(p) == 8 and all(c in '0123456789abcdef' for c in p):
        return int(p, 16)
    return J(p)


def build(vehicles_path):
    V = {v['model']: v for v in json.load(open(vehicles_path, encoding='utf-8'))['vehicles'] if v.get('model')}
    out = []
    for name, n, label, note in LOOKS:
        mh = J(name)
        m = garage.MODELS.get(mh)
        stock = garagestock.STOCK.get(mh)
        if not m or m['name'] != name or not stock or stock['spec'] != J(name + '_base_spec'):
            raise SystemExit('%s: no stock build under its base spec' % name)
        v = V[name]
        cfgs = v['configurations']
        stock_words = tuple(w for w, in struct.iter_unpack('<I', bytes.fromhex(stock['parts_hex'])))
        if tuple(w for w in map(part_hash, cfgs[0]['parts']) if w not in DROP) != stock_words:
            raise SystemExit('%s: the stock build is not configuration 0' % name)
        kit = {int(x['name'], 16) for x in v['mods'] if int(x['slot'], 16) == BODY_KIT}
        names = cfgs[n]['parts']
        words = [part_hash(p) for p in names]
        if not kit.intersection(words):
            raise SystemExit('%s %d: no body_kit part' % (name, n))
        if len(set(words)) != len(words) or any('_dmg_' in p for p in names):
            raise SystemExit('%s %d: repeated or damaged parts' % (name, n))
        parts = tuple(w for w in words if w not in DROP)
        key = J('%s_config_%d' % (name, n))
        recipe = {'name': label, 'source': "The game's own vehicle data (%s configuration %d)" % (name, n),
                  'spec': stock['spec'], 'item': m['item'], 'saved_preset': 0, 'parts': parts, 'children': ()}
        recipe['checksum'] = standout.checksum(mh, key, recipe)
        garage._standout_build(mh, key, recipe)
        out.append({'model': mh, 'key': key, 'config': n, 'note': note,
                    'body_kit': tuple(sorted(kit.intersection(words))),
                    'stripped': tuple(sorted({w for w in words if w in DROP})), 'recipe': recipe})
    return out


def render(looks):
    L = ['# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.',
         '# Generated by tools/gen_garagelooks.py from the game\'s own vehicle data; do not edit by hand.',
         '"""Game configuration looks (garage.py GAME CONFIGURATION LOOKS; 1.52.0, EXPERIMENTAL, NOT TESTED ON A PS5): the',
         'game\'s own configurations of a car that carry a part the Mod shop can\'t fit, added whole the way the standouts are.',
         'What is checked and left out is in tools/gen_garagelooks.py.',
         '',
         'LOOKS: {(model, key): recipe}, in the standout recipes\' shape (standoutdata.RECIPES) and checked the same way;',
         'key = joaat("<model>_config_<n>"), Save Garage\'s own id. CONFIG: {(model, key): the game\'s configuration number},',
         'what the 3D view shows. NOTE: what the look has. BODY_KIT: its part in the body_kit slot."""',
         '', 'LOOKS = {']
    for x in looks:
        r = x['recipe']
        L.append('    (0x%08x, 0x%08x): {' % (x['model'], x['key']))
        for k in ('name', 'source'):
            L.append('        %r: %r,' % (k, r[k]))
        for k in ('spec', 'item', 'saved_preset', 'checksum'):
            L.append("        %r: 0x%08x," % (k, r[k]))
        L.append("        'parts': (")
        for i in range(0, len(r['parts']), 8):
            L.append('            ' + ', '.join('0x%08x' % w for w in r['parts'][i:i + 8]) + ',')
        L.append('        ),')
        L.append("        'children': (),")
        L.append('    },')
    L.append('}')
    L.append('CONFIG = {')
    L.extend('    (0x%08x, 0x%08x): %d,' % (x['model'], x['key'], x['config']) for x in looks)
    L.append('}')
    L.append('NOTE = {')
    L.extend('    (0x%08x, 0x%08x): %r,' % (x['model'], x['key'], x['note']) for x in looks)
    L.append('}')
    L.append('BODY_KIT = {')
    L.extend('    (0x%08x, 0x%08x): (%s),' % (x['model'], x['key'], ''.join('0x%08x, ' % w for w in x['body_kit']).rstrip())
             for x in looks)
    L.append('}')
    return '\n'.join(L) + '\n'


def main(argv):
    args = [a for a in argv if not a.startswith('--')]
    if len(args) != 1:
        print(__doc__)
        return 2
    looks = build(args[0])
    text = render(looks)
    if '--check' in argv:
        if OUT.read_text(encoding='utf-8') != text:
            print('engine/garagelooks.py differs from what the generator gives')
            return 1
        print('engine/garagelooks.py is up to date')
        return 0
    OUT.write_text(text, encoding='utf-8', newline='\n')
    print('wrote %s: %d looks' % (OUT, len(looks)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
