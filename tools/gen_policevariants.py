# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds engine/garagepolicevariants.py: the game's own police standouts (the "Law & Order" set), from someasshole's
research data, and the game's police and emergency configurations (1.50.0), from the game's own vehicle data, as
police looks the Garage can add.

    python3 -I tools/gen_policevariants.py <standout recipes .json> <vehicle catalogue .json> <vehicles.json> [--check]

The two files are the TwistIt research handoff's gta-vi-standout-native-269-recipes-2026-11-24.json and
game-vehicle-catalog.json (someasshole). They are read as data, nothing in them is run, and only these values come out
of them, each checked here: the preset names of the game's PROG_VEHICLES_UNIQUE_LAW collection, and per car its model,
variation, preset and ordered part list. Nothing else is copied (no paths, names of people, ids or saves).
The third file is the vehicle data SixNG (GPL-3.0) reads from the owner's copy of the game (data.rpf; the SixNG
`vehicles` command writes it as vehicles.json): per model its display name and its configurations (the game's
carvariations: a part list, rim and tyre, a colour and light patterns). It stays on the development machine; only the
values below come out of it.
--check  build and compare with engine/garagepolicevariants.py; exit 1 when they differ (nothing written)

WHAT IS CHECKED, PER CAR
  * the preset name is in the game's LAW collection, joaat(<name less "vehiclepreset_">) is the recipe's preset hash,
    and Save Garage's own game text table (gamelabels.QUALIFIER_LABELS) gives the car's English name for joaat(<full name>);
  * the model is the preset name's first word, joaat(model) is the recipe's model and it is in garagedata.MODELS;
  * only land cars a garage holds are kept: the Lacewing Maverick (helicopter) and the Cold Case L35P (boat) are left
    out, as the Garage places no aircraft or boats (garage.py);
  * the recipe's variation is joaat(<model>_police_spec) (the game builds these cars on the police spec);
  * the part list has no repeats and holds the recipe's own standout part.
WHAT IS LEFT OUT OF THE PARTS: the marker 0x41c9fac3 and the tracker words advanced_tracker (0xbcd8a25f) and
integrated_tracker (0x3a402c7e), and the vehiclemod_*_tracker items should one ever appear as a word. Which ones a
car lost is kept in its entry ('stripped').

THE GAME'S POLICE AND EMERGENCY CONFIGURATIONS (1.50.0, from the game's vehicle data)
  A police or emergency car on the street is a configuration of the civilian model: the same model, one of its
  configurations (carvariations), whose light patterns use the emergency waveform (EMERGENCY_CLOCK, the siren and strobe
  patterns; the gamefiles survey's derived/vehicle_emergency_configs.tsv lists 119 of them on 30 models). Kept here:
  * the police and emergency models (POLICE_MODELS of garagepolice, the models with a <model>_police_spec, and the
    ambulances and fire trucks, EMERGENCY_MODELS), not the work vehicles whose every configuration has an amber beacon
    (tow trucks, forklifts, airport tugs, cranes and the like: those configurations are the model's normal ones);
  * only models the Garage can build a police look for: a garage holds them (not Aircraft or Watercraft) and Save
    Garage has a record of the model under its <model>_base_spec (garagestock or garagedata, the donor records), which
    gives the spec, item and rows the police look writes. The rest are listed as left out, with why;
  * one entry per part list: a configuration with the same parts as one before it, as the model's stock build (the
    plain car the Garage already adds), or as a standout above (the three Law & Order cars are configurations too: the
    Valiant Tempesta is the Tempesta's configuration 3, the Enforcer Coquette the Coquette D10's 1, the Alpha Bison the
    Bison 1800's 31; checked here, part for part) is not offered twice.
  The parts are the configuration's, in the game's order: a named part is joaat(<name>), an unnamed one its hash. That is
  how a save holds them: the stock builds in garagestock (native stock configurations read from game-written saves)
  are a configuration's list less the marker, part for part, which the check below asserts for every model it can.
  Left out as for the standouts: the marker and the tracker words (some configurations list advanced_tracker or
  integrated_tracker, as the Enforcer Coquette's and the Alpha Bison's recipes do; 'stripped' says which), and no
  tracker row goes under them. A SLICKTOP is a configuration with no roof light bar part (ROOF_BARS:
  cmn_siren_roofbar<n>_<nn>, joaat-matched, named or not); its lights are elsewhere (grille, dash, bumpers). Only a
  police car is called one: an ambulance or fire truck has its lights built into the body. The Tempesta's configuration
  22 keeps the roof mount part a54c4888 its configuration 3 carries the bar on, with no bar on it. A configuration with
  damaged body parts (named *_dmg_*: three of the Ambulance's, the wrecks the story places) is left out.
  Each is keyed by Save Garage's own id, joaat("<model>_emergency_config_<n>"), as no preset names it; the standouts
  keep their preset hash. Its label is the game's display name of the model ("Police " before it for a police model),
  "slicktop" after it for one, and the game's configuration number ("Police '19 Buffalo slicktop (config 7)"). Only
  the '19 Buffalo slicktop (config 7) is tested on a PS5 (PS5 below), and none is the PS5-tested Police Tempesta or
  Police '19 Buffalo (garagepolice: those are part lists
  a patrol car had in a save, not a configuration; the Tempesta's shares 122 parts with configuration 3).
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import gamelabels  # noqa: E402
import garage  # noqa: E402
import garagedata  # noqa: E402
import garagepolice as gp  # noqa: E402
import garagestock  # noqa: E402
import garagevariants  # noqa: E402
import money  # noqa: E402

J = money.joaat
M32 = 0xffffffff
OUT = ROOT / 'engine' / 'garagepolicevariants.py'
LAW = 'PROG_VEHICLES_UNIQUE_LAW'
MARKER = 0x41c9fac3
TRACKER_WORDS = {J('advanced_tracker'): 'advanced_tracker', J('integrated_tracker'): 'integrated_tracker',
                 J('vehiclemod_advanced_tracker'): 'vehiclemod_advanced_tracker',
                 J('vehiclemod_integrated_tracker'): 'vehiclemod_integrated_tracker'}
TRACKER_ITEMS = (J('vehiclemod_advanced_tracker'), J('vehiclemod_integrated_tracker'))
ROOF_BARS = {J('cmn_siren_roofbar%d_%02d%s' % (a, b, c)): 'cmn_siren_roofbar%d_%02d%s' % (a, b, c)
             for a in range(1, 4) for b in range(1, 13) for c in ('', '_tinted', '_tinted_rb')}
EMERGENCY_CLOCK = '0268c00593b5fc21'     # the waveform atlas only the siren and strobe light patterns use
EMERGENCY_MODELS = {'ambulance': 'ambulance', 'ambulance2': 'ambulance', 'firetruk2': 'fire'}
CONFIG_KEY = '%s_emergency_config_%d'   # Save Garage's own key of a configuration: joaat of this
POLICE_LIST_KEY = '%s_police_emergency_config_%d'   # the same for a configuration of <model>_police (1.54.0)
NO_GARAGE = ('Aircraft', 'Watercraft', 'Trains', 'Trailers')
# What a PS5 showed of each car, by preset name (a standout) or by CONFIG_KEY's name (a configuration). 'savegarage':
# added by Save Garage itself and tested on the owner's PS5 (5 Dec 2026, the 1.50.0 build): the Enforcer Coquette, the
# Valiant Tempesta and the '19 Buffalo slicktop (config 7) were delivered and worked. Before that, someasshole's handoff
# listed the Enforcer Coquette among ten standouts confirmed on a PS5 (HANDOFF.md, "Standout variants"), built TwistIt's
# way (a standout record listed under a borrowed inventory id with a nickname). The others have no PS5 report.
PS5 = {'coquette4_excon_police_capri_preset1': 'savegarage', 'tempesta_excon_police_oceanbeach_preset1': 'savegarage',
       'buffalo6_emergency_config_7': 'savegarage'}
SIGNATURE_SHARE = 0.8          # read-back: this share of a car's own parts makes a record that car (garage.py)


def words_of(mh):
    """The civilian build's parts of a model Save Garage adds (its stock build or donor record), as a set."""
    s = garagestock.STOCK.get(mh)
    if s:
        b = bytes.fromhex(s['parts_hex'])
        return {int.from_bytes(b[i:i + 4], 'little') for i in range(0, len(b), 4)}
    g = garagevariants.GAME_STOCK.get(mh)
    if g:
        b = bytes.fromhex(g['parts_hex'])
        return {int.from_bytes(b[i:i + 4], 'little') for i in range(0, len(b), 4)}
    d = garagedata.DONORS.get(mh)
    if d:
        raw = bytes.fromhex(''.join(d['hex']) if isinstance(d['hex'], tuple) else d['hex'])
        return set(garage.record_words(raw) or ())
    return set()


def build(recipes_path, catalogue_path):
    recipes = json.loads(Path(recipes_path).read_text(encoding='utf-8'))['recipes']
    catalogue = json.loads(Path(catalogue_path).read_text(encoding='utf-8'))
    law = [c for c in catalogue['collections'] if c.get('category') == LAW]
    if len(law) != 1:
        raise SystemExit('no %s collection' % LAW)
    by_preset = {int(r['presetHash'], 16): r for r in recipes}
    labels = gamelabels.QUALIFIER_LABELS        # the game's text, keyed by joaat(<full preset name>)
    out, skipped = [], []
    for full, _ in law[0]['items']:
        if not full.startswith('vehiclepreset_'):
            raise SystemExit('not a preset: %r' % full)
        name = full[len('vehiclepreset_'):]
        preset = J(name)
        r = by_preset.get(preset)
        if r is None:
            raise SystemExit('no recipe for %s' % name)
        label = labels.get(J(full))
        if not label:
            raise SystemExit('no game text for %s' % full)
        model_name = name.split('_')[0]
        mh = J(model_name)
        if int(r['modelHash'], 16) != mh or mh not in garage.MODELS:
            raise SystemExit('model mismatch for %s' % name)
        m = garage.MODELS[mh]
        if m['class'] in NO_GARAGE:
            skipped.append((name, label, m['class']))
            continue
        if int(r['variationHash'], 16) != J(model_name + '_police_spec'):
            raise SystemExit('%s is not on the police spec' % name)
        parts = [int(x, 16) & M32 for x in r['partIds']]
        special = [int(x, 16) & M32 for x in r['linkedStandoutPartIds']]
        if len(set(parts)) != len(parts) or not special or not all(x in parts for x in special):
            raise SystemExit('bad part list for %s' % name)
        drop = [MARKER] + list(TRACKER_WORDS)
        kept = [p for p in parts if p not in drop]
        stripped = tuple(('marker' if p == MARKER else TRACKER_WORDS[p], p) for p in parts if p in drop)
        roof = [ROOF_BARS[p] for p in kept if p in ROOF_BARS]
        out.append({'key': preset, 'preset': preset, 'config': None, 'kind': 'police', 'slicktop': not roof,
                    'preset_name': name, 'label': label, 'model': mh, 'model_name': model_name,
                    'police_spec': J(model_name + '_police_spec'), 'standout_part': special[0], 'source_parts': len(parts),
                    'list': None, 'unmarked': False, 'experimental': False,
                    'stripped': stripped, 'roof_bar': roof, 'ps5': PS5.get(name), 'parts': kept})
    return out, skipped


def part_hash(p):
    """A configuration's part as a save holds it: an unnamed part is its hash, a named one joaat(<name>)."""
    if len(p) == 8:
        try:
            return int(p, 16)
        except ValueError:
            pass
    return J(p)


def stock_words(mh):
    """The model's native stock build (garagestock, read from game-written saves) as a list, or None."""
    s = garagestock.STOCK.get(mh)
    if not s or s.get('source') != 'native':
        return None
    b = bytes.fromhex(s['parts_hex'])
    return [int.from_bytes(b[i:i + 4], 'little') for i in range(0, len(b), 4)]


def base_source(name):
    """The record a police look of the model is written over (garage._police_build): its stock build or donor record
    under <model>_base_spec, a game data build (garagevariants.GAME_STOCK, 1.54.0), or a street donor under its
    <model>_police_spec when the model's row item is its base spec item (the Lowline's). None without one."""
    mh = J(name)
    m = garage.MODELS.get(mh)
    src = garagestock.STOCK.get(mh) or garagedata.DONORS.get(mh) or garagevariants.GAME_STOCK.get(mh)
    if m is None or src is None:
        return None
    if src['spec'] & M32 == J(name + '_base_spec'):
        return src
    if src['spec'] & M32 == J(name + '_police_spec') and m['item'] == J('vehiclespec_%s_base_spec_item' % name):
        return src
    return None


def is_unmarked(name, parts):
    """A configuration of a police model with the police kit (the police wheels, a police partition or interior part)
    and no taxi part: an unmarked car, when its light patterns aren't the siren ones (1.54.0)."""
    if name not in gp.POLICE_MODELS or any('taxi' in p for p in parts):
        return False
    return any(p.startswith('rim_serv911') for p in parts) and any('_pol_' in p for p in parts)


def build_configs(vehicles_path, standouts):
    """The game's police and emergency configurations Save Garage can add (module notes), and the ones left out."""
    data = json.loads(Path(vehicles_path).read_text(encoding='utf-8'))
    out, left = [], []
    # 1.54.0: a police model whose police configurations sit under their own carvariation name, <model>_police (the
    # Police Montagne: 9d45fc69 = joaat("montagne_police"), three configurations of Montagne parts, no model data of
    # its own), is read as the model's: its configurations go on the model, keyed apart (POLICE_LIST_KEY)
    alias = {'%08x' % J(n + '_police'): n for n in gp.POLICE_MODELS}
    for v in data['vehicles']:
        own = v.get('model') or ''
        name = own or alias.get(v.get('model_hash') or '', '')
        listed = not own and bool(name)                 # the configurations of <model>_police
        kind = 'police' if name in gp.POLICE_MODELS else EMERGENCY_MODELS.get(name)
        if not kind:
            continue
        mh = J(name)
        if '%08x' % (J(name + '_police') if listed else mh) != v.get('model_hash'):
            raise SystemExit('model hash mismatch for %s' % name)
        pats = (v.get('lights') or {}).get('patterns', {})
        em = {k for k, r in pats.items() if r.get('clock') == EMERGENCY_CLOCK and r.get('lamps')}
        cfgs = [(i, c) for i, c in enumerate(v.get('configurations', [])) if set(c.get('light_patterns', [])) & em
                or (not listed and is_unmarked(name, c['parts']))]
        if not cfgs:
            continue
        display = v.get('display_name') or ''
        m = garage.MODELS.get(mh)
        src = base_source(name)
        why = ('not in the Garage\'s models' if m is None else 'a garage holds no %s' % ('boats' if m['gameClass'] == 'VC_BOAT' else m['class'])
               if m['class'] in NO_GARAGE or m['gameClass'] == 'VC_BOAT'
               else 'no record of the model under its base spec' if src is None
               else None)
        if why:
            left.append(('%s (%s)' % (display, name) if display else name, [i for i, _ in cfgs], why))
            continue
        # the encoding check: the native stock build is one of the model's configurations, less the marker
        sw = stock_words(mh) if not listed else None
        if sw is not None and not any([part_hash(p) for p in c['parts'] if part_hash(p) != MARKER] == sw
                                      for c in v['configurations']):
            raise SystemExit('the stock build of %s is none of its configurations' % name)
        seen = {tuple(p for p in sw if p not in TRACKER_WORDS)} if sw else set()
        gst = garagevariants.GAME_STOCK.get(mh)
        if gst and not listed:                          # a game data build is the plain car (its configuration)
            b = bytes.fromhex(gst['parts_hex'])
            seen.add(tuple(int.from_bytes(b[i:i + 4], 'little') for i in range(0, len(b), 4)))
        mine = []
        for i, c in cfgs:
            parts = [part_hash(p) for p in c['parts']]
            if len(set(parts)) != len(parts):
                raise SystemExit('repeated part in %s configuration %d' % (name, i))
            drop = [MARKER] + list(TRACKER_WORDS)
            kept = [p for p in parts if p not in drop]
            stripped = tuple(('marker' if p == MARKER else TRACKER_WORDS[p], p) for p in parts if p in drop)
            st = [x for x in standouts if x['model'] == mh and x['parts'] == kept and x['stripped'] == stripped]
            if st:                                      # a Law & Order standout: keep its entry, note its configuration
                st[0]['config'] = i
                seen.add(tuple(kept))
                continue
            if gst and not listed and i == gst['configNumber']:
                left.append(('%s (%s)' % (display, name), [i], 'the plain car Add a car adds (its game data build)'))
                continue
            if any('_dmg_' in p for p in c['parts']):
                left.append(('%s (%s)' % (display, name), [i], 'a damaged look (its parts include _dmg_ body parts)'))
                continue
            if tuple(kept) in seen:
                left.append(('%s (%s)' % (display, name), [i], 'same parts as another configuration or the stock build'))
                continue
            seen.add(tuple(kept))
            roof = [ROOF_BARS[p] for p in kept if p in ROOF_BARS]
            unmarked = not (set(c.get('light_patterns', [])) & em)
            # 1.54.0: a configuration new in 1.54.0 (of a <model>_police list, an unmarked one, or over a record that
            # isn't a stock build or donor under the base spec) is added only with Experimental, untested on a PS5
            newer = listed or unmarked or src is not (garagestock.STOCK.get(mh) or garagedata.DONORS.get(mh)) or \
                src['spec'] & M32 != J(name + '_base_spec')
            mine.append({'key': J((POLICE_LIST_KEY if listed else CONFIG_KEY) % (name, i)), 'preset': None, 'config': i,
                         'list': name + '_police' if listed else None, 'unmarked': unmarked, 'experimental': bool(newer),
                         'kind': kind, 'slicktop': kind == 'police' and not roof,
                         'preset_name': None, 'model': mh, 'model_name': name, 'display': display,
                         'police_spec': J(name + '_police_spec') if kind == 'police' else None, 'standout_part': None,
                         'source_parts': len(parts), 'stripped': stripped, 'roof_bar': roof, 'ps5': PS5.get(CONFIG_KEY % (name, i)),
                         'parts': kept})
        # labels: the game's name of the model, "Police" before it on a police model, "slicktop" on a police one with no
        # roof bar, and the game's configuration number, which tells the looks of one model apart
        for x in mine:
            if x['unmarked']:
                x['label'] = 'Unmarked %s (config %d)' % (x['display'], x['config'])
                continue
            x['label'] = '%s%s%s (%sconfig %d)' % ('Police ' if x['kind'] == 'police' and not x['display'].startswith('Police') else '',
                                                  x['display'], ' slicktop' if x['slicktop'] else '',
                                                  'police ' if x['list'] else '', x['config'])
        out += mine
    if any(x['config'] is None for x in standouts):
        raise SystemExit('a standout is none of the game\'s configurations: %s' %
                         [x['label'] for x in standouts if x['config'] is None])
    return out, left


def signatures(cars):
    """read-back: each car's own parts, the ones neither the model's civilian build nor its plain police look has."""
    for v in cars:
        others = words_of(v['model']) | set(gp.police_parts(v['model']) or ())
        v['signature'] = [p for p in v['parts'] if p not in others]
        if len(v['signature']) < 4:
            raise SystemExit('too few parts of its own to name %s' % v['label'])
    keys = [v['key'] for v in cars]
    if len(set(keys)) != len(keys):
        raise SystemExit('two cars with one key')


def render(cars, skipped, left=()):
    L = []
    w = L.append
    hx = lambda x: 'None' if x is None else '0x%08x' % x
    w('# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.')
    w('# Generated by tools/gen_policevariants.py from research data by someasshole (the TwistIt handoff) and the game\'s own')
    w('# vehicle data; do not edit by hand.')
    w('"""Police looks for the Garage (garage.py POLICE VARIANTS): the game\'s own police standouts (its "Law & Order" set)')
    w('and its police and emergency configurations (1.50.0). Data only: the checks, the sources and what is left out are in')
    w('tools/gen_policevariants.py.')
    w('')
    w('Each car is keyed by \'key\': a standout by its preset hash, joaat(<preset name>), the value the game writes in a')
    w('standout\'s vehicle row (V_PRESET) and the key any standout picker would share (BY_PRESET); a configuration by Save')
    w('Garage\'s own id, joaat("<model>_emergency_config_<n>"), \'config\' being the game\'s configuration number. Parts: the')
    w('game\'s, in its order, less the marker and the tracker words (\'stripped\' says which). \'slicktop\': no roof light bar')
    w('part (\'roof_bar\' lists it). \'kind\': police, ambulance or fire. \'signature\': the parts of its own read() names it by.')
    w('Left out of the standouts (no garage holds them): %s.' % ', '.join('%s (%s)' % (lab, cls) for _, lab, cls in skipped))
    w('Left out of the configurations:')
    for lab, idx, why in left:
        w('  %s %s: %s.' % (lab, ', '.join(map(str, idx)), why))
    w('"""')
    w('')
    w('TRACKER_ITEMS = (%s)   # vehiclemod_advanced_tracker, vehiclemod_integrated_tracker: never a row under a variant' %
      ', '.join('0x%08x' % x for x in TRACKER_ITEMS))
    w('SIGNATURE_SHARE = %r' % SIGNATURE_SHARE)
    w('')
    w('VARIANTS = (')
    for v in cars:
        w('    {')
        for k in ('key', 'preset', 'model', 'police_spec', 'standout_part'):
            w('        %r: %s,' % (k, hx(v[k])))
        for k in ('config', 'list', 'unmarked', 'experimental', 'kind', 'slicktop', 'preset_name', 'label', 'model_name', 'source_parts', 'roof_bar', 'ps5'):
            val = tuple(v[k]) if isinstance(v[k], list) else v[k]
            w('        %r: %r,' % (k, val))
        w('        %r: (%s),' % ('stripped', ', '.join("('%s', 0x%08x)" % s for s in v['stripped']) + (',' if len(v['stripped']) == 1 else '')))
        for k in ('parts', 'signature'):
            w('        %r: (' % k)
            xs = v[k]
            for i in range(0, len(xs), 8):
                w('            ' + ' '.join('0x%08x,' % x for x in xs[i:i + 8]))
            w('        ),')
        w('    },')
    w(')')
    w('BY_KEY = {v[\'key\']: v for v in VARIANTS}')
    w('BY_PRESET = {v[\'preset\']: v for v in VARIANTS if v[\'preset\'] is not None}')
    w('')
    w('')
    w('def of_model(model_hash):')
    w('    """The variants of a model, in the order above."""')
    w('    return [v for v in VARIANTS if v[\'model\'] == model_hash]')
    w('')
    w('')
    w('def named(model_hash, words):')
    w('    """The variant a record of the model is, by its own parts, or None: of the model\'s variants that have')
    w('    SIGNATURE_SHARE of their signature in the record, the one with the most of it there, then the largest share."""')
    w('    have = set(words)')
    w('    best, score = None, None')
    w('    for v in of_model(model_hash):')
    w('        sig = v[\'signature\']')
    w('        n = sum(1 for p in sig if p in have)')
    w('        if n >= SIGNATURE_SHARE * len(sig) and (score is None or (n, n / len(sig)) > score):')
    w('            best, score = v, (n, n / len(sig))')
    w('    return best')
    return '\n'.join(L) + '\n'


def main(argv):
    args = [a for a in argv if not a.startswith('--')]
    if len(args) != 3:
        raise SystemExit(__doc__)
    cars, skipped = build(args[0], args[1])
    configs, left = build_configs(args[2], cars)
    cars += configs
    signatures(cars)
    text = render(cars, skipped, left)
    if '--check' in argv:
        same = OUT.exists() and OUT.read_text(encoding='utf-8') == text
        print('up to date' if same else 'differs')
        return 0 if same else 1
    OUT.write_text(text, encoding='utf-8')
    for v in cars:
        print('%-28s %08x cfg %-4s %3d parts (from %d, stripped %s) signature %d slicktop %s ps5 %s' % (
            v['label'], v['key'], v['config'], len(v['parts']), v['source_parts'], [s[0] for s in v['stripped']],
            len(v['signature']), v['slicktop'], v['ps5']))
    for name, lab, cls in skipped:
        print('left out: %s (%s)' % (lab, cls))
    for lab, idx, why in left:
        print('left out: %s %s: %s' % (lab, idx, why))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
