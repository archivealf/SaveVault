# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds ui/studio/studio-cars.json: the Car Editor Studio's data per car model, from Save Garage's own game
extraction (the same files the Mod shop's data, engine/garagemods.py, and the 3D assets are built from).

    python3 -I tools/gen_studiocars.py <vehicles.json> <manifest.json> <catalog_sp.json> <text dir> <handling pso.json> [--check]

INPUTS (all on the development machine, read only; nothing in them is run):
  vehicles.json     SixNG's `vehicles` export of the owner's copy of the game (data.rpf and packs.rpf): per model its
                    parts with models ("mods": part word, slot hash), its configurations and its part groups.
  manifest.json     Save Garage's own 3D assets manifest (web3d, "save-garage-web3d/1"): vehicles[model].mods[part]
                    gives the pieces each part is drawn with, mod_slots names the slot hashes.
  catalog_sp.json   the game's item catalogue (catalog_sp.zmt, converted to JSON), with
  <text dir>        the game's English text tables (data.rpf/data/lang/american_final.rpf, idb_*.json): an option's
                    name is the English text of its mod-shop item, read the way tools/gen_garagemods.py reads NAMES.
  handling pso.json the game's vehicle handling records (the PSO file data.rpf@1c35b000 as SixNG dumps it: records by
                    HandlingName, each a list of handling structs, inheriting from ParentName), joined to a model by
                    its handlingId (vehicles.json model_info). Checked: fSteeringLock read this way equals vehicles.json
                    steering_lock for every model that has both.
--check  build and compare with ui/studio/studio-cars.json; exit 1 when they differ (nothing written)

WHAT IS IN IT ("save-garage-studio-cars/1"; field names are our own):
  slots   the slot names, by their joaat hash in the game's data (the 3D manifest's mod_slots, the Mod shop's
          garagemods.SLOTS and MORE_SLOT_NAMES below): {hash: name}. A slot nothing names keeps its hash.
  cars    {model hash: {"o": {slot: [part words]}, "n": [part words], "h": {...}}}
            o  every option list of the model: per slot, the part words of its parts with models and of its part
               groups (vehicles.json "mods" and "part_groups"; joaat('null') and the tracker and marker words left out),
               sorted by word. The Mod shop's own lists (engine/garagemods.py) are what the app writes; these are
               the full lists to show next to them.
            n  the part words of o the 3D view can't draw: the 3D manifest has no piece for them on this model (or
               no 3D model of the model at all: then "n3d": true instead).
            h  handling in plain names (see HANDLING), where the model has a handling record.
  names   {part word: the game's English name}: the names of the options of o (and of the Mod shop's shared lists
          that garagemods.NAMES doesn't name), for the page only. Carbon names are shortened on the page.
  fit     {part word: [model hash, ...]}: a part word listed by two or more models (fitment from other cars: the same
          part in the same slot on another car). Only words of o.

HANDLING (h, rounded; a field is left out where the record has none):
  mass kg (ChassisHandlingData fMass), drag (fInitialDragCoeff x 10000), steer degrees (WheelsHandlingData
  fSteeringLock, radians in the data), brake and handbrake (fBrakeForce, fHandBrakeForce), brakeFront per cent
  (fBrakeBias x 100), gripFront per cent (fTractionBias x 100), gears (forward gear ratios in DrivetrainHandlingData
  fGearRatios, the negative one is reverse), electric (bElectric), tank litres (FuelHandlingData fPetrolTankVolume),
  rpm (the last rpm of EngineHandlingData fTorqueCurve), peakRpm (the rpm where its torque factor is highest), and the
  damage multipliers dmgCollision, dmgDeform, dmgEngine, dmgWeapon (VehicleDamageHandlingData).
  1.57.0, for the estimated stat bars (ui/app.js VEHICLE STATS): torque, the engine's peak torque in Nm (EngineHandlingData
  field 81b322e1, a field the data doesn't name: read as torque by its values, 30 to 100 on the motorbikes, 200 to 600 on
  the cars, 1,200 and more on the trucks, 600 to 970 on the electric and the fastest cars); drive, the front wheels'
  share of the drive (WheelsHandlingData fDriveBias: 0 rear-wheel drive, 1 front-wheel drive, between them all four;
  -1, no driven wheels, left out); tractionLoss (fLowSpeedTractionLossMult: how easily the driven wheels spin at low
  speed, 1 the game's middle).
"""
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'tools'))
import garage  # noqa: E402
import garagemods as gm  # noqa: E402
import gen_garagemods as ggm  # noqa: E402

J = ggm.J
M32 = 0xffffffff
OUT = ROOT / 'ui' / 'studio' / 'studio-cars.json'
FORMAT = 'save-garage-studio-cars/1'
DROP = {ggm.MARKER, ggm.NULL_PART, 0} | set(garage.TRACKER_WORDS)
# slot names the data doesn't give, found by hashing candidate names built from the known ones (each is kept only
# because its joaat is a slot hash of vehicles.json; two chance matches of nonsense names were dropped)
MORE_SLOT_NAMES = (
    'aero',
    'badges_sticker',
    'bike_handlebars',
    'bonnet_accessories',
    'boot_accessories',
    'boot_catches',
    'bumper_f_accessories',
    'bumper_r_accessories',
    'calipers_sticker',
    'chassis_damage',
    'engine_wear',
    'horn',
    'interior_accessories',
    'lights_rims_rear',
    'livery_roof',
    'main_trim',
    'mudflaps_stickers',
    'paint_window_mounts',
    'respray_eng_cage',
    'respray_ext_arch_covers',
    'respray_ext_boot',
    'respray_ext_bullbars',
    'respray_ext_bumper_f_detail',
    'respray_ext_bumper_r_detail',
    'respray_ext_diffuser',
    'respray_ext_doors',
    'respray_ext_grill',
    'respray_ext_grill_detail',
    'respray_ext_mirror_detail',
    'respray_ext_roof_colour',
    'respray_ext_roof_vinyl',
    'respray_ext_skirt_detail',
    'respray_ext_skirt_splitter',
    'respray_ext_skirts',
    'respray_ext_splitter_f',
    'respray_ext_spoiler_tips',
    'respray_ext_trim2',
    'respray_ext_wings',
    'respray_int_carpet',
    'respray_int_trim1',
    'respray_truckbed_body',
    'respray_truckbed_doors',
    'respray_truckbed_frame',
    'respray_wheel_rim_lip',
    'sirens_ext_bumper_f',
    'sirens_ext_grill',
    'suspension',
    'suspension_front',
    'suspension_rear',
    'wear',
    'wear_engine',
    'wear_interior',
    'wear_truckbed',
    'wear_wheels',
    'wheel_camber',
    'wheel_camber_front',
    'wheel_camber_rear',
    'wheel_rim_offset',
    'wheel_rim_size_front',
    'wheel_rim_size_rear',
    'wheel_size',
    'wheel_size_rear',
    'wheel_spacing',
    'wheel_spacing_front',
    'wheel_spacing_rear',
    'wheel_width',
    'wheel_width_front',
    'wheel_width_rear',
)
TORQUE_POINTS, TORQUE_RPM, TORQUE_FACTOR = 'b96faa79', '4aa61533', '38cf7186'   # fTorqueCurve's points (unnamed fields)
PEAK_TORQUE = '81b322e1'                                 # EngineHandlingData: the peak torque in Nm (unnamed; see HANDLING)


def hx(w):
    return '%08x' % (w & M32)


def handling_index(pso):
    recs = {e['HandlingName'] & M32: e for e in pso['root']['d7d2768d']}

    def resolve(h, depth=0):
        e = recs.get(h & M32)
        if not e or depth > 12:
            return {}
        out = dict(resolve(e['ParentName'], depth + 1)) if e.get('ParentName') else {}
        for s in e['HandlingData']:
            out[s.get('_struct_name') or s.get('_struct')] = s
        return out
    return resolve


def _r(x, n=2):
    return round(float(x), n)


def handling(structs):
    ch, wh, dt = structs.get('ChassisHandlingData'), structs.get('WheelsHandlingData'), structs.get('DrivetrainHandlingData')
    fu, en, dm = structs.get('FuelHandlingData'), structs.get('EngineHandlingData'), structs.get('VehicleDamageHandlingData')
    h = {}
    if ch:
        if ch['fMass'] >= 1:
            h['mass'] = _r(ch['fMass'], 0)
        h['drag'] = _r(ch['fInitialDragCoeff'] * 10000, 2)
    if wh:
        h['steer'] = _r(math.degrees(wh['fSteeringLock']), 1)
        h['brake'] = _r(wh['fBrakeForce'], 3)
        h['handbrake'] = _r(wh['fHandBrakeForce'], 3)
        h['brakeFront'] = _r(wh['fBrakeBias'] * 100, 1)
        h['gripFront'] = _r(wh['fTractionBias'] * 100, 1)
        if 0 <= wh.get('fDriveBias', -1) <= 1:
            h['drive'] = _r(wh['fDriveBias'], 2)
        if wh.get('fLowSpeedTractionLossMult', 0) > 0:
            h['tractionLoss'] = _r(wh['fLowSpeedTractionLossMult'], 2)
    if dt:
        h['gears'] = sum(1 for g in dt.get('fGearRatios') or () if g > 0)
        h['electric'] = bool(dt.get('bElectric'))
    if fu and fu.get('fPetrolTankVolume', 0) > 0:
        h['tank'] = _r(fu['fPetrolTankVolume'], 1)
    pts = []
    for v in ((en or {}).get('fTorqueCurve') or {}).values():
        if isinstance(v, dict) and isinstance(v.get(TORQUE_POINTS), list):
            pts = [(p.get(TORQUE_RPM, 0), p.get(TORQUE_FACTOR, 0)) for p in v[TORQUE_POINTS]]
    if en and en.get(PEAK_TORQUE, 0) > 0:
        h['torque'] = _r(en[PEAK_TORQUE], 0)
    if pts and max(r for r, _ in pts) > 0:
        h['rpm'] = int(max(r for r, _ in pts))
        top = max(f for _, f in pts)
        h['peakRpm'] = int(min(r for r, f in pts if f == top))
    if dm:
        h['dmgCollision'] = _r(dm['fCollisionDamageMult'])
        h['dmgDeform'] = _r(dm['fDeformationDamageMult'])
        h['dmgEngine'] = _r(dm['fEngineDamageMult'])
        h['dmgWeapon'] = _r(dm['fWeaponDamageMult'])
    return h


def build(vehicles_path, manifest_path, catalogue_path, text_dir, pso_path):
    V = json.load(open(vehicles_path, encoding='utf-8'))['vehicles']
    M = json.load(open(manifest_path, encoding='utf-8'))
    ents = ggm.load_catalogue(catalogue_path, text_dir)
    resolve = handling_index(json.load(open(pso_path, encoding='utf-8')))
    slot_names = {int(k, 16): v for k, v in M['mod_slots'].items()}
    for s, _ in gm.SLOTS:
        slot_names.setdefault(J(s), s)
    for s in MORE_SLOT_NAMES + ggm.NEW_SLOTS:
        slot_names.setdefault(J(s), s)
    word_name = {}
    for e in ents.values():
        if e['word'] and e['name'] and e['word'] not in DROP:
            word_name.setdefault(e['word'], e['name'])
    gm_named = set(gm.NAME)
    shop_words = set()
    for mh in gm.MODS:
        for d in gm.slots(mh).values():
            shop_words |= set(d['options'])
    cars, seen_slots, used = {}, {}, set()
    by_word = defaultdict(set)
    n_hand = 0
    for v in V:
        mh = v.get('model_hash')
        if not mh or mh == '00000000' or not v.get('model'):
            continue
        opts = defaultdict(set)
        for m in v.get('mods') or ():
            w, sl = ggm._h(m['name']), int(m['slot'], 16)
            if w not in DROP:
                opts[sl].add(w)
        for grp in v.get('part_groups') or ():
            for g in grp:
                sl = int(g['slot'], 16)
                for c in g.get('choices') or ():
                    w = ggm._h(c['part'])
                    if w not in DROP:
                        opts[sl].add(w)
        o = {}
        for sl, ws in opts.items():
            name = slot_names.get(sl, hx(sl))
            seen_slots[hx(sl)] = name
            o[name] = sorted(hx(w) for w in ws)
            for w in ws:
                by_word[w].add(mh)
                used.add(w)
        car = {'o': dict(sorted(o.items()))}
        mv = M['vehicles'].get(mh) or M['vehicles'].get(M.get('vehicle_aliases', {}).get(mh, ''))
        if mv is None:
            car['n3d'] = True
        else:
            mm = mv.get('mods') or {}
            drawn = {w for w, x in mm.items() if x.get('pieces') or x.get('body') or x.get('pieces_with')}
            drawn |= set((mv.get('decals') or {}).keys())
            car['n'] = sorted({w for ws in o.values() for w in ws if w not in drawn})
        hid = (v.get('model_info') or {}).get('handlingId')
        h = handling(resolve(hid)) if hid else {}
        if h:
            car['h'] = h
            n_hand += 1
        cars[mh] = car
    names = {}
    for w in sorted(used | shop_words):
        if w in word_name and (w in used or w not in gm_named):
            names[hx(w)] = word_name[w]
    fit = {hx(w): sorted(ms) for w, ms in sorted(by_word.items()) if len(ms) > 1}
    n_opts = sum(len(ws) for c in cars.values() for ws in c['o'].values())
    n_lab = sum(1 for c in cars.values() for ws in c['o'].values() for w in ws if w in names)
    n_no3d = sum(len(c.get('n', ())) + (sum(len(ws) for ws in c['o'].values()) if c.get('n3d') else 0) for c in cars.values())
    stats = {'cars': len(cars), 'options': n_opts, 'labelled': n_lab, 'notShown3d': n_no3d, 'fitWords': len(fit),
             'fitLinks': sum(len(ms) for ms in fit.values()), 'handling': n_hand, 'names': len(names)}
    return {'format': FORMAT,
            'about': "Built by tools/gen_studiocars.py from Save Garage's own game extraction (vehicle data, 3D assets "
                     "manifest, item catalogue, English text and handling records). Field names are Save Garage's own.",
            'stats': stats, 'slots': dict(sorted(seen_slots.items())), 'cars': dict(sorted(cars.items())),
            'names': names, 'fit': fit}


def dumps(d):
    return json.dumps(d, ensure_ascii=False, separators=(',', ':'), sort_keys=False) + '\n'


def main(argv):
    check = '--check' in argv
    args = [a for a in argv if a != '--check']
    if len(args) != 5:
        raise SystemExit(__doc__)
    text = dumps(build(*args))
    if check:
        same = OUT.exists() and OUT.read_text(encoding='utf-8') == text
        print('same' if same else 'differs')
        raise SystemExit(0 if same else 1)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding='utf-8')
    print(json.loads(text)['stats'])


if __name__ == '__main__':
    main(sys.argv[1:])
