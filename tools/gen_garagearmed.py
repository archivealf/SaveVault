# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds engine/garagearmed.py: an armed build of each callable vehicle whose record Save Garage writes carries fewer
weapon mounts than one of the game's configurations of it (garage.py ARMED BUILDS; EXPERIMENTAL, NOT TESTED ON A PS5).

    python3 -I tools/gen_garagearmed.py <vehicles.json> [--check]

vehicles.json is the vehicle data SixNG (GPL-3.0) reads from the owner's copy of the game (data.rpf; the SixNG
`vehicles` command writes it): per model its configurations (the game's carvariations: a part list in the game's
order) and its mods (the parts with a model, each in a slot). It stays on the development machine and is read as
data; only hashes and configuration numbers come out of it.
--check  build and compare with engine/garagearmed.py; exit 1 when they differ (nothing written)

WHAT A WEAPON MOUNT IS: a part with a model in one of WEAPON_SLOTS. The game's archive names of those models say what
they are: the Buzzard's 9a9019bc parts are buzzard_weap_lf1/rf1/lf2/rf2 (the gun and rocket pods), buzzard_wing_lf1/rf1
and buzzard_weap_ammo1; the Valkyrie's valkyrie_weapon_f and valkyrie_weap_* (9a9019bc, ae14c0c5, c057654a); the Sea
Sparrow's seasparrow_weapon_base and seasparrow_weap_*; joaat('turret') f77d2a3e holds <model>_turret_*mod (APC,
'92 Patriot, Rhino Tank, Ridgway, Brigade). The P-996 LAZER has none: its only parts with a model are its callsign
stickers (joaat('sticker')), lazer_chassis and the aircraft tyres, in all three of its configurations, so it gets no
armed build (its weapons don't come from its record).

WHAT COMES OUT: for each CALLABLE model (garage.CALLABLE) with a record whose build (garage._donor_source) has fewer
weapon-mount models than one of the game's configurations, the configuration with the most of them (one with a
damaged part is never taken), ties going to the one closest to that build (fewest parts in one and not the other), then to the lower number.
Its parts in the game's order less garage.OMITTED_PARTS (the non-spawnable marker and the advanced and integrated
tracker words), on the model's base spec, preset 0, in garagestock's shape (source 'gamedata-armed'). A called
aircraft's own tracker words (garage.CALLED_TRACKER_WORDS) stay, as in every build a call writes (REMOVE TRACKER:
CALLED AIRCRAFT takes them out on request). 'weapons' lists the weapon-mount parts it has.
"""
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import garage  # noqa: E402
import money  # noqa: E402

J = money.joaat
OUT = ROOT / 'engine' / 'garagearmed.py'
# the mod slots whose models are weapons (names from the game's archive tables, see above)
WEAPON_SLOTS = (0x9a9019bc, 0xae14c0c5, 0xc057654a, J('turret'))
DROP = set(garage.OMITTED_PARTS)


def part_hash(p):
    if len(p) == 8 and all(c in '0123456789abcdef' for c in p):
        return int(p, 16)
    return J(p)


def build_words(d):
    if d.get('kind') == 'stock':
        b = bytes.fromhex(d['parts_hex'])
        return struct.unpack('<%dI' % (len(b) // 4), b)
    return tuple(garage.record_words(bytes.fromhex(d['hex'])))


def build(V):
    out = []
    for mh in sorted(garage.CALLABLE):
        m = garage.MODELS[mh]
        src = garage._donor_source(mh, False)
        v = V.get(m['name'])
        if src is None or v is None or v.get('model_hash') != '%08x' % mh or not v.get('configurations'):
            continue
        mounts = {part_hash(x['name']): len(x.get('elements') or ()) for x in v.get('mods', ())
                  if int(x['slot'], 16) in WEAPON_SLOTS}
        have = set(build_words(src))
        if not mounts:
            continue                                    # no weapon mount in the game's data (the P-996 LAZER)
        own = sum(mounts.get(w, 0) for w in have)
        best = None
        for n, c in enumerate(v['configurations']):
            if any('_dmg_' in p for p in c['parts']):
                continue
            raw = [part_hash(p) for p in c['parts']]
            if len(set(raw)) != len(raw):
                raise SystemExit('%s %d: repeated part' % (m['name'], n))
            score = sum(mounts.get(w, 0) for w in raw)
            if not score:
                continue
            rank = (-score, len(set(raw) ^ have), n)
            if best is None or rank < best[0]:
                best = (rank, n, raw)
        if best is None or -best[0][0] <= own:
            continue                                    # the build is as armed as any configuration
        _, n, raw = best
        words = tuple(w for w in raw if w not in DROP)
        if src['spec'] & garage.M32 != J(m['name'] + '_base_spec'):
            raise SystemExit('%s: the build is not on the base spec' % m['name'])
        out.append({'kind': 'stock', 'model': mh, 'spec': J(m['name'] + '_base_spec'), 'config': 0, 'preset': 0,
                    'source': 'gamedata-armed', 'words': len(words),
                    'bytes': 42 + 4 * len(words) + 12 + garage.PLATE_LEN + 12, 'upgrades': (),
                    'note': "the game's configuration %d of the model, with its weapon mounts (vehicle data)" % n,
                    'configNumber': n, 'weapons': tuple(w for w in words if w in mounts),
                    'parts_hex': struct.pack('<%dI' % len(words), *words).hex()})
    return out


def render(rows):
    L = ['# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.',
         '# Generated by tools/gen_garagearmed.py from the game\'s own vehicle data; do not edit by hand.',
         '"""Armed builds of the callable vehicles whose record carries no weapon mount (garage.py ARMED BUILDS; EXPERIMENTAL,',
         'NOT TESTED ON A PS5). What is checked and left out is in tools/gen_garagearmed.py.',
         '',
         'ARMED: {model: build} in garagestock\'s shape (source \'gamedata-armed\'): the game\'s configuration of the model with',
         'the most weapon-mount models, less the marker and the advanced and integrated tracker words; \'weapons\' are its',
         'weapon-mount parts."""',
         '', 'ARMED = {']
    for d in rows:
        L.append('    0x%08x: {   # %s' % (d['model'], garage.MODELS[d['model']]['name']))
        L.append("        'kind': 'stock',")
        for k in ('model', 'spec'):
            L.append('        %r: 0x%08x,' % (k, d[k]))
        for k in ('config', 'preset', 'source', 'words', 'bytes', 'upgrades', 'note', 'configNumber'):
            L.append('        %r: %r,' % (k, d[k]))
        L.append("        'weapons': (%s)," % ''.join('0x%08x, ' % w for w in d['weapons']).rstrip())
        L.append("        'parts_hex': (")
        h = d['parts_hex']
        for i in range(0, len(h), 96):
            L.append('            %r' % h[i:i + 96])
        L.append('        ),')
        L.append('    },')
    L.append('}')
    L.append('for _d in ARMED.values():')
    L.append("    _d['parts_hex'] = ''.join(_d['parts_hex'])")
    return '\n'.join(L) + '\n'


def main(argv):
    args = [a for a in argv if not a.startswith('--')]
    if len(args) != 1:
        print(__doc__)
        return 2
    V = {v['model']: v for v in json.load(open(args[0], encoding='utf-8'))['vehicles'] if v.get('model')}
    rows = build(V)
    text = render(rows)
    if '--check' in argv:
        if not OUT.exists() or OUT.read_text(encoding='utf-8') != text:
            print('engine/garagearmed.py differs from what the generator gives')
            return 1
        print('engine/garagearmed.py is up to date')
        return 0
    OUT.write_text(text, encoding='utf-8', newline='\n')
    print('wrote %s: %d armed builds' % (OUT, len(rows)))
    for d in rows:
        print('  %-12s configuration %d, %d parts, weapon mounts %s' % (
            garage.MODELS[d['model']]['name'], d['configNumber'], d['words'], ' '.join('%08x' % w for w in d['weapons'])))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
