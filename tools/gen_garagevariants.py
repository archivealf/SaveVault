# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds engine/garagevariants.py: the game's own vehicle variants Save Garage didn't offer before 1.54.0 (garage.py
GAME VARIANTS; EXPERIMENTAL, NOT TESTED ON A PS5 unless garage.py says otherwise).

    python3 -I tools/gen_garagevariants.py <vehicles.json> <standout recipes .json> [--check]

vehicles.json is the vehicle data SixNG (GPL-3.0) reads from the owner's copy of the game (data.rpf; the SixNG
`vehicles` command writes it): per model its configurations (the game's carvariations: a part list in the game's
order). The recipes are someasshole's research data (the TwistIt handoff's
gta-vi-standout-native-269-recipes-2026-11-24.json): per standout its model, variation (spec), preset and part list.
Both stay on the development machine and are read as data; only hashes, the game's names and configuration numbers
come out of them.
--check  build and compare with engine/garagevariants.py; exit 1 when they differ (nothing written)

WHAT COMES OUT (each checked as below)
  GAME_STOCK: a build of the game's configuration 0 (the first one without damaged parts) for each model of the
    catalogue that Save Garage had no record of at all (no garagestock build, no garagedata donor): the cars that went
    in without one before (CARS WITHOUT A RECORD in garage.py; the Jugular and twelve more seen in a garage) and the
    land vehicles of the police and emergency configurations (Granger, Police Riot, the second Ambulance, Blast) and of
    the Military and Aircraft classes that ScooterBrothers calls. A native stock build in garagestock is a
    configuration's list less the marker, part for part (checked by gen_policevariants.py for every model it can), so a
    configuration is what a record of the model holds. Left out: boats, trains, trailers, props (the wheelchair, whose
    call crashed a game), industrial machines (the CR5013 crashed a game when called), trucks and the DZY drones.
  LOOKS: game configuration looks, as gen_garagelooks.py makes them (the standout recipe's shape), by hand below: the
    Comet S2 hardtop (GitHub #137, nichtlegacy: configuration 4, which the game's row keeps as OriginalPresets
    25fd8a86, so that preset is its key and the value written) and two more body kit (widebody) configurations, the
    '90 Elegy's 18 and the Dubsta's 6 (the Dubsta's 5 is Dre'Quan's Widebody Dubsta, a standout already).
    1.57.0: the pig police '95 Impaler SZ (impaler5 configuration 8, a Discord request): the only configuration with
    the pig ears and light bar roof part (c8351e9e), the front plow (impaler5_scoop), cyan headlights and pink exhaust
    flames. It is no standout of the game (none of someasshole's 269 recipes is an impaler5) and no emergency
    configuration (no siren pattern), so it is a look like the others, keyed joaat('impaler5_config_8').
    1.57.0: the Anime Akane (akane configuration 5, a Discord request; dev_scratch/research/animeakane-157.md). Found
    through a car share code a player (dangar._.) took from their own save: its OriginalPresets is 06e1588a and its
    words are configuration 5's (155 of its 156) less five part group picks, plus one small sticker part. 06e1588a is
    configuration 5's own name in the game's vehicle data (struct 51019114, field at +8, packs.rpf@946a010; SixNG
    doesn't copy it to vehicles.json), so it is the key and the preset written, as for the Comet S2 hardtop. The anime
    wrap is its livery part 31c04842 (slot livery 805d8f10): four anime stickers that liveries.json doesn't list,
    because no variation brand of the Akane names it. Only configuration 5 has it (FEATURE checks).
  FROM_SAVE: the looks first found through a player's own save (the page says so on their card).
  STANDOUTS: the game's standouts no table offered yet (someasshole's 269 recipes less the ones standoutdata,
    garagelooks and garagepolicevariants have), keyed (model, preset) and written with that preset (the game keeps a
    standout's preset in its row, OriginalPresets). Only land vehicles a garage holds whose recipe is on the model's
    <model>_base_spec. Each recipe is one of the game's configurations of the model part for part (CONFIG gives which,
    for the 3D view), which the generator checks where it can.
  Every list loses the marker 0x41c9fac3 and the tracker words (garage.OMITTED_PARTS, standout.TRACKER_PARTS), as for
  every car Save Garage adds, and every look and standout gets the rows a plain add of the model gets
  (garage._vehicle_child_rows: the base wear rows and the model's trunk), with the standout checksum, and passes
  garage._standout_build.
  STREET BLAZER STANDOUTS (1.55.0): a recipe whose model the catalogue doesn't have but whose variation is a catalogue
    model's <model>_base_spec, and whose every part is in that model's own vehicle data (its configurations and mods),
    goes on that model, as a standout of it. So the Tormentor, Chrome and Azalea Street Blazers (model 01ae51fc, no
    vehicle data; variation 03127ce8 = joaat("blazer4_base_spec"); each is a configuration of blazer4, 21 to 23) are
    standouts of the Street Blazer, written with model e5ba6858. The Speedy Boomazoom (mobilityscooter_base_spec, but 11
    of its 55 parts are only in its mission model's data) stays out here; its mission version is a MISSION look below.
  CALLED: the aircraft standouts (1.55.0; EXPERIMENTAL, NOT TESTED ON A PS5): someasshole's recipes of a model the
    ScooterBrothers call takes (garage.CALLABLE: the aircraft and the Military class), on <model>_base_spec, the same
    shape as STANDOUTS but with saved_preset 0, so the row is the PS5-tested call's (the road car's ItemId, preset 0)
    and only the record (the recipe's parts, the aircraft's model at offset 20) differs. Added only called in a road
    car's slot (garage.py STANDOUT VEHICLES CALLED WITH SCOOTERBROTHERS).
  MISSION: the game's mission versions (1.55.0; EXPERIMENTAL, NOT TESTED ON A PS5): unnamed models in the vehicle data
    with configurations and no model info, each matched by hand to its base model (MISSION below; the generator checks
    the base is the named model sharing the most parts with each configuration). Each configuration without damaged
    parts is a look of the BASE model, as the Police Montagne's montagne_police lists are: its parts on
    <base>_base_spec, the base's item and rows, preset 0, keyed by Save Garage's own id
    joaat("<base>_mission_<variant>_config_<n>"). The variant's own model hash is never written (a record naming a
    variant under the base's item is the GTA+ Elegy's shape, and an added one stayed invisible, GitHub #85). A part is
    kept when the base's data has it, or when it is a shared part: in the data of two or more named models, or a shop
    wheel part by name (rim_, tyre_, brakedisc_, caliper_), as the shared shop rims are on every car. The rest (only the
    variant's own model has them, or one other model's) are left out; DROPPED counts them. A list the same as one of
    the base's configurations, another look or a recipe isn't offered twice. MODEL3D gives the variant for the 3D view
    (its configuration numbers are the variant's).
  POLICE_SPEC: the models with a <model>_police_spec (garagepolice.POLICE_MODELS) a garage holds, with the spec hash:
    the "police spec" option (GitHub #155, ALT-F4-sudo).
"""
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import garage  # noqa: E402
import garagedata  # noqa: E402
import garagelooks  # noqa: E402
import garagepolice as gp  # noqa: E402
import garagepolicevariants as gpv  # noqa: E402
import garagestock  # noqa: E402
import money  # noqa: E402
import standout  # noqa: E402
import standoutdata  # noqa: E402

J = money.joaat
OUT = ROOT / 'engine' / 'garagevariants.py'
MARKER = 0x41c9fac3
BASE = {**standoutdata.RECIPES, **garagelooks.LOOKS}      # the tables offered before 1.54.0
DROP = {MARKER} | set(garage.OMITTED_PARTS) | set(standout.TRACKER_PARTS)
NO_GARAGE = ('Aircraft', 'Watercraft', 'Trains', 'Trailers', 'Unclassified', 'Industrial', 'Trucks')
STOCK_CLASSES_UNSEEN = ('SUVs', 'Emergency', 'Military', 'Off-Road Vehicles', 'Utility', 'Aircraft')
STOCK_SKIP = ('dzy200', 'dzy80')            # the DZY drones: no garage or call has shown one
# (model, configuration, key name or preset, label, note): the looks offered, by hand
LOOKS = (
    ('comet7', 4, 0x25fd8a86, 'Comet S2 hardtop (configuration 4)',
     'the hard roof; the game keeps it as OriginalPresets 25fd8a86 (GitHub #137, nichtlegacy)'),
    ('elegy', 18, None, "'90 Elegy widebody (configuration 18)", 'the body kit with the wide arches'),
    ('dubsta', 6, None, 'Dubsta widebody (configuration 6)', 'the body kit with the wide arches'),
    ('impaler5', 8, None, "Pig Police '95 Impaler SZ (configuration 8)",
     'the pig ears and light bar on the roof (impaler5 roof c8351e9e), the front plow (impaler5_scoop), cyan headlights '
     'and pink exhaust flames: the car of the heist on the track (Discord request, 1.57.0)'),
    ('akane', 5, 0x06e1588a, 'Anime Akane',
     'the anime wrap (livery part 31c04842: four anime stickers), street rims (rim_street_020): the car parked at a '
     'house in the Keys; the game keeps it as OriginalPresets 06e1588a (a player\'s share code, Discord request, 1.57.0)'),
)
# looks that are not a body kit (no body_kit part to check): the Comet S2 hardtop's roof, the pig Impaler's roof and
# plow, the Anime Akane's livery
NOT_KIT = ('comet7', 'impaler5', 'akane')
# a look's own part that only its configuration of the model has: the Anime Akane's anime livery
FEATURE = {('akane', 5): 0x31c04842}
# looks first found through a player's own save: (model, configuration) -> where from
FROM_SAVE = {('akane', 5): "a car share code dangar._. (Discord) took from their own save, 10 Dec 2026"}
BODY_KIT = J('body_kit')
# MISSION (1.55.0): the game's mission versions offered as looks of their base model: (variant hash, base model, what it
# is or None). The variant's display name (the '70 Reclaimer Tow) or a standout recipe of the same parts (the Speedy
# Boomazoom) names the look; an unnamed one is named after its base with its hash.
MISSION = (
    (0x5b653ef6, 'sugoi', 'rally'),               # roll cage, race seats, roof scoop, race rims, tow hooks
    (0x0d84c659, 'bison3800', 'bull bar'),        # bull bar, tow bar
    (0x85e85c24, 'bison3800', 'off-road'),        # roof lights, skid plate, off-road tyres
    (0x6e7590fc, 'reclaimerclassic', None),       # the '70 Reclaimer Tow
    (0x74b7bc25, 'reclaimerclassic', None),
    (0xee6d0531, 'reclaimerclassic', None),
    (0x88790415, 'willard', None),
    (0x42bd8f69, 'mobilityscooter', None),        # configuration 0 is the Speedy Boomazoom's recipe
    (0xb0fa08f4, 'boxville', None),
    (0xdd9ae4f2, 'brigade', None),
)
MISSION_LEFT = (
    (0x9370b19f, 'box trucks on the MB2-10, Mule and Rubble: a garage holds no Trucks'),
    (0xb460ae42, 'a damaged Mule: a garage holds no Trucks'),
    (0x9260426b, 'a trailer'),
    (0x88093e1b, 'the GTA+ Elegy, the edition car Save Garage adds already'),
)
WHEEL_PARTS = ('rim_', 'tyre_', 'brakedisc_', 'caliper_')
# standouts that clip through a garage's door: Bret's Rebel (GitHub #170: owners report it clips and explodes when its
# garage door is opened), called with ScooterBrothers instead
OVERSIZED = {0xecb1223f: 'GitHub #170: clips and explodes when its garage door is opened; call it with ScooterBrothers'}


def part_hash(p):
    if len(p) == 8 and all(c in '0123456789abcdef' for c in p):
        return int(p, 16)
    return J(p)


def words_of(parts):
    return tuple(w for w in map(part_hash, parts) if w not in DROP)


def recipe_of(mh, key, name, source, parts, saved_preset):
    m = garage.MODELS[mh]
    r = {'name': name, 'source': source, 'spec': J(m['name'] + '_base_spec'), 'item': m['item'],
         'saved_preset': saved_preset, 'parts': tuple(parts),
         'children': tuple(garage._vehicle_child_rows(mh))}
    r['checksum'] = standout.checksum(mh, key, r)
    garage._standout_build(mh, key, r)
    return r


def has_record(mh):
    return mh in garagestock.STOCK or mh in garagedata.DONORS


def build_stock(V):
    out = []
    for mh, m in garage.MODELS.items():
        if has_record(mh) or not m['name'] or m['tag'] == 'edition' or mh in garage.HELD_BACK or m['name'] in STOCK_SKIP:
            continue
        if m['tag'] == 'garage_unseen' and m['class'] not in STOCK_CLASSES_UNSEEN:
            continue
        if m['tag'] == 'garage_seen' and m['class'] in NO_GARAGE or m['gameClass'] in ('VC_BOAT', 'VC_TRAIN'):
            continue
        v = V.get(m['name'])
        if v is None or '%08x' % mh != v['model_hash'] or not v['configurations']:
            continue
        n = next((i for i, c in enumerate(v['configurations']) if not any('_dmg_' in p for p in c['parts'])), None)
        if n is None:
            continue
        names = v['configurations'][n]['parts']
        raw = [part_hash(p) for p in names]
        if len(set(raw)) != len(raw):
            raise SystemExit('%s %d: repeated part' % (m['name'], n))
        words = words_of(names)
        spec = J(m['name'] + '_base_spec')
        out.append({'kind': 'stock', 'model': mh, 'spec': spec, 'config': 0, 'preset': 0, 'source': 'gamedata',
                    'words': len(words), 'bytes': 42 + 4 * len(words) + 12 + garage.PLATE_LEN + 12, 'upgrades': (),
                    'note': "the game's configuration %d of the model (vehicle data)" % n, 'configNumber': n,
                    'parts_hex': struct.pack('<%dI' % len(words), *words).hex()})
    return out


def build_looks(V):
    out = []
    for name, n, preset, label, note in LOOKS:
        mh = J(name)
        m = garage.MODELS.get(mh)
        src = garagestock.STOCK.get(mh) or garagedata.DONORS.get(mh)
        if not m or m['name'] != name or not src or src['spec'] & 0xffffffff != J(name + '_base_spec'):
            raise SystemExit('%s: no record under its base spec' % name)
        names = V[name]['configurations'][n]['parts']
        raw = [part_hash(p) for p in names]
        if len(set(raw)) != len(raw) or any('_dmg_' in p for p in names):
            raise SystemExit('%s %d: repeated or damaged parts' % (name, n))
        kit = {int(x['name'], 16) for x in V[name]['mods'] if int(x['slot'], 16) == BODY_KIT}
        if name not in NOT_KIT and not kit.intersection(raw):
            raise SystemExit('%s %d: no body_kit part' % (name, n))
        if (name, n) in FEATURE:
            w = FEATURE[name, n]
            if [i for i, c in enumerate(V[name]['configurations']) if w in map(part_hash, c['parts'])] != [n]:
                raise SystemExit('%s %d: part %08x is not its own' % (name, n, w))
        key = preset if preset is not None else J('%s_config_%d' % (name, n))
        parts = words_of(names)
        for (m2, p2), r2 in BASE.items():
            if m2 == mh and tuple(r2['parts']) == parts:
                raise SystemExit('%s %d: offered already as %s' % (name, n, r2['name']))
        r = recipe_of(mh, key, label, "The game's own vehicle data (%s configuration %d)" % (name, n), parts,
                      preset or 0)
        out.append({'model': mh, 'key': key, 'config': n, 'note': note, 'recipe': r, 'from_save': FROM_SAVE.get((name, n))})
    return out


def model_data(v):
    """The parts a model's own vehicle data has: every part of its configurations and of its mods."""
    out = {part_hash(p) for c in v['configurations'] for p in c['parts']}
    return out | {int(x['name'], 16) for x in v.get('mods') or ()}


def build_standouts(V, recipes_path):
    recipes = json.loads(Path(recipes_path).read_text(encoding='utf-8'))['recipes']
    have = {p for (_, p) in BASE} | set(gpv.BY_PRESET) | set(gpv.BY_KEY)
    by_spec = {J(m['name'] + '_base_spec'): mh for mh, m in garage.MODELS.items() if m['name']}
    out, called, left = [], [], []
    for r in recipes:
        mh, spec, preset = int(r['modelHash'], 16), int(r['variationHash'], 16), int(r['presetHash'], 16)
        m = garage.MODELS.get(mh)
        if preset in have:
            continue
        raw = [int(x, 16) & 0xffffffff for x in r['partIds']]
        if (m is None or not m['name']) and spec in by_spec:
            # STREET BLAZER STANDOUTS: the model of its variation, when every part is in that model's own data
            base = garage.MODELS[by_spec[spec]]
            if base['name'] in V and set(raw) <= model_data(V[base['name']]):
                mh, m = by_spec[spec], base
            else:
                left.append((r['name'], "not all its parts are in the %s's data: its mission version is a look" % base['label']))
                continue
        # CALLED: a standout of a model no garage holds that the ScooterBrothers call takes (the aircraft)
        call = bool(m and m['name'] and mh in garage.CALLABLE and m['class'] in NO_GARAGE and m['tag'] != 'edition')
        why = ('not in the catalogue' if m is None or not m['name'] else
               None if call and m['gameClass'] != 'VC_BOAT' else
               'a garage holds no %s' % m['class'] if m['class'] in NO_GARAGE or m['gameClass'] == 'VC_BOAT' else
               'held back' if mh in garage.HELD_BACK else 'an edition model' if m['tag'] == 'edition' else None)
        if why is None and spec != J(m['name'] + '_base_spec'):
            why = 'not on the base spec'
        if why is None and mh in garage.HELD_BACK:
            why = 'held back'
        if why:
            left.append((r['name'], why))
            continue
        if len(set(raw)) != len(raw):
            raise SystemExit('repeated part in %s' % r['name'])
        parts = tuple(w for w in raw if w not in DROP)
        v = V.get(m['name'])
        cfg = None
        if v is not None:
            hits = [i for i, c in enumerate(v['configurations']) if words_of(c['parts']) == parts]
            cfg = hits[0] if hits else None
        # a called standout's row is the PS5-tested call's: preset 0 (CALLED in the module notes)
        rec = recipe_of(mh, preset, r['name'], "The game's standout data (someasshole's research, %s)" % m['name'],
                        parts, 0 if call else preset)
        x = {'model': mh, 'key': preset, 'config': cfg, 'note': OVERSIZED.get(preset), 'recipe': rec}
        if call:
            x['note'] = 'called with ScooterBrothers in a road car\'s slot: a garage holds no %s' % m['class']
            called.append(x)
        else:
            out.append(x)
    for rows in (out, called):
        rows.sort(key=lambda x: (x['recipe']['name'].lstrip("'’ ").lower(), x['key']))
    return out, called, left


def build_mission(V, VALL, recipes_path, offered, stock):
    """MISSION (module notes): the looks of the game's mission versions on their base model."""
    recipes = json.loads(Path(recipes_path).read_text(encoding='utf-8'))['recipes']
    named = {n: v for n, v in V.items() if v.get('configurations')}
    data = {n: model_data(v) for n, v in named.items()}
    holders = {}
    for n, ps in data.items():
        for w in ps:
            holders[w] = holders.get(w, 0) + 1
    by_hash = {}
    for v in VALL:
        if not v.get('model'):
            by_hash[int(v['model_hash'], 16)] = v
    recipe_names = {tuple(int(x, 16) & 0xffffffff for x in r['partIds']): r['name'] for r in recipes}
    seen = {tuple(r['parts']) for r in offered}
    out = []
    for vh, base, what in MISSION:
        v = by_hash.get(vh)
        mh = J(base)
        m = garage.MODELS.get(mh)
        src = garagestock.STOCK.get(mh) or garagedata.DONORS.get(mh) or stock.get(mh)
        if v is None or v.get('model_info') is not None or not v['configurations']:
            raise SystemExit('%08x: not a mission version in the vehicle data' % vh)
        if not m or m['name'] != base or m['class'] in NO_GARAGE or m['tag'] == 'edition' or mh in garage.HELD_BACK:
            raise SystemExit('%08x: base %s is not a car a garage holds' % (vh, base))
        if not src or src['spec'] & 0xffffffff != J(base + '_base_spec'):
            raise SystemExit('%08x: no record of %s under its base spec' % (vh, base))
        base_cfgs = {words_of(c['parts']) for c in named[base]['configurations']}
        mine = []
        for n, c in enumerate(v['configurations']):
            names = c['parts']
            raw = [part_hash(p) for p in names]
            if len(set(raw)) != len(raw):
                raise SystemExit('%08x %d: repeated part' % (vh, n))
            best = max(data, key=lambda k: (len(data[k] & set(raw)), k == base))
            if best != base:
                raise SystemExit('%08x %d: shares the most parts with %s, not %s' % (vh, n, best, base))
            if any('_dmg_' in p for p in names):
                continue                                # a damaged look (the wrecks the story places)
            K = data[base]
            keep = [w for w, p in zip(raw, names) if w not in DROP and (
                w in K or holders.get(w, 0) >= 2 or p.startswith(WHEEL_PARTS))]
            dropped = sum(1 for w, p in zip(raw, names) if w not in DROP and w not in keep)
            if any(p.startswith(WHEEL_PARTS) and part_hash(p) not in keep for p in names):
                raise SystemExit('%08x %d: a wheel part left out' % (vh, n))
            parts = tuple(keep)
            if parts in base_cfgs or parts in seen:
                continue                                # the base's own configuration, or offered already
            seen.add(parts)
            mine.append((n, parts, dropped, recipe_names.get(tuple(raw))))
        for n, parts, dropped, rname in mine:
            title = v.get('display_name') or rname
            if title:
                label = '%s (%sconfig %d)' % (title, '' if v.get('display_name') else 'mission version, ', n) \
                    if len(mine) > 1 else '%s (mission version)' % title
            else:
                head = '%s %s' % (m['label'], what) if what else m['label']
                tag = 'mission version' if what else 'mission version %08x' % vh
                label = '%s (%s, config %d)' % (head, tag, n) if len(mine) > 1 else '%s (%s)' % (head, tag)
            key = J('%s_mission_%08x_config_%d' % (base, vh, n))
            r = recipe_of(mh, key, label, "The game's own vehicle data (mission version %08x, configuration %d, on the %s)"
                          % (vh, n, base), parts, 0)
            note = 'the game\'s mission version %08x (configuration %d) on the %s%s' % (
                vh, n, m['label'], ': %d parts only another model has are left out' % dropped if dropped else '')
            out.append({'model': mh, 'key': key, 'config': n, 'note': note, 'recipe': r, 'variant': vh,
                        'dropped': dropped})
    return out


def police_spec():
    out = []
    for name in gp.POLICE_MODELS:
        mh = J(name)
        m = garage.MODELS.get(mh)
        if m is None or m['class'] in NO_GARAGE or m['gameClass'] == 'VC_BOAT':
            continue
        out.append((mh, J(name + '_police_spec'), name))
    return out


def render(stock, looks, standouts, called, mission, left, pspec):
    L = ['# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.',
         '# Generated by tools/gen_garagevariants.py from the game\'s own vehicle data and someasshole\'s standout research',
         '# data; do not edit by hand.',
         '"""The game\'s vehicle variants added in 1.54.0 (garage.py GAME VARIANTS; EXPERIMENTAL). What is checked and left',
         'out is in tools/gen_garagevariants.py.',
         '',
         'GAME_STOCK: {model: build} (garagestock\'s shape, source \'gamedata\'): a configuration of the game for models with no',
         'record. LOOKS and STANDOUTS: {(model, key): recipe} in the standout recipes\' shape. CONFIG: {(model, key): the',
         'game\'s configuration number} for the 3D view (None: no configuration matched). NOTE: what a look has, or why a',
         'standout is called rather than driven out. POLICE_SPEC: {model: <model>_police_spec}.',
         'CALLED (1.55.0): the aircraft standouts, added only called with ScooterBrothers in a road car\'s slot (saved_preset',
         '0). MISSION (1.55.0): the game\'s mission versions as looks of their base model (never the variant\'s own model);',
         'MODEL3D: {(model, key): the mission version} for the 3D view, DROPPED: {(model, key): parts left out}.',
         'Mission versions left out: %s.' % '; '.join('%08x (%s)' % x for x in MISSION_LEFT),
         'Standouts left out: %s."""' % '; '.join('%s (%s)' % x for x in left),
         '', 'GAME_STOCK = {']
    for d in stock:
        L.append('    0x%08x: {' % d['model'])
        for k in ('kind',):
            L.append('        %r: %r,' % (k, d[k]))
        for k in ('model', 'spec'):
            L.append('        %r: 0x%08x,' % (k, d[k]))
        for k in ('config', 'preset', 'source', 'words', 'bytes', 'upgrades', 'note', 'configNumber'):
            L.append('        %r: %r,' % (k, d[k]))
        L.append("        'parts_hex': (")
        h = d['parts_hex']
        for i in range(0, len(h), 96):
            L.append('            %r' % h[i:i + 96])
        L.append('        ),')
        L.append('    },')
    L.append('}')
    L.append('for _d in GAME_STOCK.values():')
    L.append("    _d['parts_hex'] = ''.join(_d['parts_hex'])")
    for title, rows in (('LOOKS', looks), ('STANDOUTS', standouts), ('CALLED', called), ('MISSION', mission)):
        L.append('%s = {' % title)
        for x in rows:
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
            L.append("        'children': (%s)," % ''.join('(0x%08x, 0x%08x, %r), ' % c for c in r['children']).rstrip())
            L.append('    },')
        L.append('}')
    L.append('CONFIG = {')
    L.extend('    (0x%08x, 0x%08x): %r,' % (x['model'], x['key'], x['config']) for x in looks + standouts + called + mission)
    L.append('}')
    L.append('NOTE = {')
    L.extend('    (0x%08x, 0x%08x): %r,' % (x['model'], x['key'], x['note'])
             for x in looks + standouts + called + mission if x['note'])
    L.append('}')
    L.append('MODEL3D = {')
    L.extend('    (0x%08x, 0x%08x): 0x%08x,' % (x['model'], x['key'], x['variant']) for x in mission)
    L.append('}')
    L.append('DROPPED = {')
    L.extend('    (0x%08x, 0x%08x): %d,' % (x['model'], x['key'], x['dropped']) for x in mission)
    L.append('}')
    L.append('OVERSIZED = frozenset({%s})' % ', '.join('(0x%08x, 0x%08x)' % (x['model'], x['key'])
                                                    for x in standouts if x['key'] in OVERSIZED))
    L.append('FROM_SAVE = {')
    L.extend('    (0x%08x, 0x%08x): %r,' % (x['model'], x['key'], x['from_save']) for x in looks if x.get('from_save'))
    L.append('}')
    L.append('POLICE_SPEC = {')
    L.extend('    0x%08x: 0x%08x,   # %s' % x for x in pspec)
    L.append('}')
    return '\n'.join(L) + '\n'


def main(argv):
    args = [a for a in argv if not a.startswith('--')]
    if len(args) != 2:
        print(__doc__)
        return 2
    VALL = json.load(open(args[0], encoding='utf-8'))['vehicles']
    V = {v['model']: v for v in VALL if v.get('model')}
    stock = build_stock(V)
    looks = build_looks(V)
    standouts, called, left = build_standouts(V, args[1])
    offered = list(BASE.values()) + [x['recipe'] for x in looks + standouts + called]
    mission = build_mission(V, VALL, args[1], offered, {d['model']: d for d in stock})
    keys = [(x['model'], x['key']) for x in looks + standouts + called + mission]
    if len(set(k for _, k in keys) | {p for _, p in BASE} | set(gpv.BY_PRESET) | set(gpv.BY_KEY)) != \
            len(keys) + len(BASE) + len(set(gpv.BY_PRESET) | set(gpv.BY_KEY)):
        raise SystemExit('a key offered twice')
    text = render(stock, looks, standouts, called, mission, left, police_spec())
    if '--check' in argv:
        if not OUT.exists() or OUT.read_text(encoding='utf-8') != text:
            print('engine/garagevariants.py differs from what the generator gives')
            return 1
        print('engine/garagevariants.py is up to date')
        return 0
    OUT.write_text(text, encoding='utf-8', newline='\n')
    print('wrote %s: %d builds, %d looks, %d standouts (%d with a configuration), %d called, %d mission looks, %d left out' % (
        OUT, len(stock), len(looks), len(standouts), sum(1 for x in standouts if x['config'] is not None), len(called),
        len(mission), len(left)))
    for x in called + mission:
        print('  %-7s %-44s config %s, %d parts%s' % ('called' if x in called else 'mission', x['recipe']['name'], x['config'],
                                                    len(x['recipe']['parts']), ', %d left out' % x['dropped'] if x.get('dropped') else ''))
    for d in stock:
        print('  build %-18s config %d, %d parts' % (garage.MODELS[d['model']]['name'], d['configNumber'], d['words']))
    for x in left:
        print('  left out: %s (%s)' % x)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
