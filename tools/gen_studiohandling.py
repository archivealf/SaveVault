# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds ui/studio/studio-handling.json: the Car Editor Studio's "Handling from other cars" lists and its two
ready-made presets, from Save Garage's own extraction of the game. The idea (hidden handling lists put on through
Merge, each option under a plain name; a steering and a carbon preset read from the game's special Elegy) is from
expcodes' fork (https://github.com/expcodes/save-garage, my-mods 2740dc0, GPL-3.0,
credited in CREDITS.md). His data came from a separate car pack Save Garage never uses; everything here is read again
from the game files, and two of his readings are corrected (see PRESETS).

    python3 -I tools/gen_studiohandling.py <library.json> <packs dir> <handling pso.json> <vehicles.json> \
        <catalog_sp.json> <text dir> [--check]

INPUTS (all on the development machine, read only; nothing in them is run):
  library.json   the game's shared vehicle parts library, data.rpf@1c396010, as `sixng meta data.rpf --id
                 data.rpf@1c396010 --dump --instances` writes it: mod records (struct 0caef606: name = the part word,
                 slot = its list, features = its modifiers, itemId), handling modifiers (b8a87455: field 3e818018 =
                 a HandlingName), option lists (63368d27: bf340aab = the words) and part sets (f5e9d7df).
  packs dir      the 327 vehicle pack resources of packs.rpf, the same dump: vehicle specs (78814510: gameName, modSets
                 = the option lists the model offers) and configurations (51019114: 7204a391 = the spec, defaultMods =
                 the parts it fits by default).
  handling pso   data.rpf@1c35b000 as SixNG dumps it: records 90779a14 by HandlingName, each a list of field changes
                 (1f11073a: name = the field's case-sensitive joaat, 98b0f52d = how: 0 Override, 1 Additive, 2 a third
                 way the data doesn't name, value float / int / string).
  vehicles.json  SixNG's `vehicles` export: the model names.
  catalog_sp.json, text dir   the item catalogue and its English text (an option's name where the game gives one),
                 read as tools/gen_garagemods.py reads them.
--check  build and compare with ui/studio/studio-handling.json; exit 1 when they differ (nothing written)

WHAT IS IN IT ("save-garage-studio-handling/1"; field names are our own):
  kinds    {kind: {"cat": the list's slot hash, "words": [part words, in the order shown]}}. The kinds: steer
           (slot 4c41a65e, the game's text "Increases or Decreases max steering angle"), profile (fb1f80ff, "Swap the
           handling ID": grip, drag and damping together), traction (40665bb5, the tyres' grip type), engine
           (1324c9da), intake (ba5dedee), induction (da2aa669, turbo and supercharger), brakes (3a25339a), susp, suspFront,
           suspRear (e6de018f, 5dabd1fe, d2ba6a19: ride height). Only options that change something and that a car
           offers or fits by default are listed; a list left empty is left out (the brakes: every option of theirs
           sets a value of 0). "also": the list's other words (a car may carry one: the page takes it out when an
           option of the list is put on).
  words    {part word: [kind, donor model, plain English name]}: the donor is a model whose option lists offer it
           (else one whose configuration fits it by default). The name is built here from what the option changes
           (NAMING); the game's own item name where it has one, as for the engine stages.
  presets  elegyFinishes: the carbon part finishes the game fits on its special '90 Elegy (the configuration 51019114
           of the Elegy pack whose defaultMods, with the parts of the part sets its kit parts fit, include the
           steering option below): the words whose mod record has a paint finish (b94308f5) with the default albedo
           of the finishes the catalogue names carbon, each with its list (slot); cats: every word of those lists.
           The page puts a finish on through the car's Mod shop list where it has it, else in place of the car's own
           finish of that list (Merge), on a car whose record carries one.
           tightTurning: the steering option that configuration fits (ae9699a7, fSteeringLock set to 1.31 radians),
           with a model that offers it.

PRESETS: the fork's "Tight turning" stored [category, word] the other way round (word 2929105319 is the category
4c41a65e's option ae9699a7), and its 1004eda4 is the '72 Tulip (tulip2), which offers the list; the Elegy carries it
only through that configuration. Its 21 "carbon" words mixed the special Elegy's finishes with three found on no Elegy
configuration; here the configuration itself is read.

LEFT OUT from the fork's lists: "Extra torque" (the game's slot 6d5207fa "Torque": its three options change nothing)
and "Suspension setup" (lift kits, lowered, drift, drag, donk: no slot of the game's data matches it), and the brakes
(above). Each option's numbers are the game's; how the third, unnamed way applies them is not known.

NAMING (English; the page shows these names as it shows the game's part names): steer "Steering angle 75°" (the
radians in degrees); traction the tyre profile ("Track 1A", "All-terrain 3A", "Road bike"; "front" / "rear" when only
one axle); susp "Raise 0.12" / "Lower 0.28" (fSuspensionRaise); profile the fields it changes that have names (drag,
grip to the front, damping, low-speed wheelspin, brakes, steering), signed; engine, intake and induction the item's
name, else "Torque +40" (fEngineTorqueMultiplier); brakes "Brake force", "Brake balance". A value given the third,
unnamed way is shown signed as the data has it.
"""
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'tools'))
import gen_garagemods as ggm  # noqa: E402

M = 0xffffffff
OUT = ROOT / 'ui' / 'studio' / 'studio-handling.json'
FORMAT = 'save-garage-studio-handling/1'
KINDS = [('steer', 0x4c41a65e), ('profile', 0xfb1f80ff), ('traction', 0x40665bb5), ('engine', 0x1324c9da),
         ('intake', 0xba5dedee), ('induction', 0xda2aa669), ('brakes', 0x3a25339a), ('susp', 0xe6de018f),
         ('suspFront', 0x5dabd1fe), ('suspRear', 0xd2ba6a19)]
STEER_WORD = 0xae9699a7
ELEGY = '0bba2261'
PAINT_FINISH = 'b94308f5'
OPS = {0: '=', 1: '+', 2: '~'}
AXLES = {1: 'front', 4: 'rear'}


def joaat_cs(s):
    """joaat of the name as written (the handling field names are hashed with their case)."""
    h = 0
    for c in s.encode():
        h = (h + c) & M
        h = (h + (h << 10)) & M
        h ^= h >> 6
    h = (h + (h << 3)) & M
    h ^= h >> 11
    return (h + (h << 15)) & M


FIELD = {joaat_cs(n): n for n in ('fSteeringLock', 'fInitialDragCoeff', 'fTractionBias', 'fSuspensionCompDamp',
                                  'fSuspensionReboundDamp', 'fBrakeForce', 'fBrakeBias', 'fSuspensionRaise',
                                  'fSuspensionUpperLimit', 'fSuspensionLowerLimit', 'fEngineTorqueMultiplier',
                                  'fLowSpeedTractionLossMult', 'TyreName', 'fDriveBias')}
TYRES = {ggm.J(n): n for n in ('averagea', 'roadbike', 'allterrain1a', 'allterrain2a', 'allterrain3a', 'track1a',
                               'track2a', 'track3a', 'superbike', 'motocrossbike')}
TYRE_NAMES = {'averagea': 'Average', 'roadbike': 'Road bike', 'superbike': 'Superbike', 'motocrossbike': 'Motocross bike'}


def hx(v):
    return '%08x' % (v & M)


def load_meta(path):
    ins = json.load(open(path, encoding='utf-8'))['instances']
    by = defaultdict(list)
    for xs in ins.values():
        for x in xs:
            if isinstance(x, dict) and isinstance(x.get('name'), int):
                by[x['name'] & M].append(x)
    return ins, by


def handling_records(path):
    recs = {}

    def walk(x):
        if isinstance(x, dict):
            if x.get('_struct') == '90779a14' and 'HandlingName' in x:
                recs[x['HandlingName'] & M] = x
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(json.load(open(path, encoding='utf-8'))['root'])
    return recs


def changes(rec):
    """[(field name or hex, op '=' '+' '~', value, axle '' / 'front' / 'rear')] a handling modifier record makes."""
    out = []

    def put(g, axles):
        for e in g.get('1f11073a') or []:
            v = e.get('float')
            if e.get('int') and not v:
                v = e['int']
            if e.get('string'):
                v = TYRES.get(e['string'] & M, hx(e['string']))
            name = e['name'] & M
            out.append((FIELD.get(name, hx(name)), OPS.get(e.get('98b0f52d'), '?'), v, AXLES.get(axles or 0, '')))
    for hd in rec.get('HandlingData') or []:
        if hd.get('_struct') == 'e6ce26ea':
            for g in hd.get('d3ae52cd') or []:
                put(g, None)
        else:
            for v in hd.values():
                if isinstance(v, list):
                    for g in v:
                        if isinstance(g, dict):
                            put(g, g.get('Axles'))
    return out


def num(v, sign=True):
    v = round(float(v), 3)
    t = ('%+g' if sign else '%g') % v
    return '0' if t in ('+0', '-0') else t


def name_of(kind, ch, item):
    """The option's plain English name, or None when it changes nothing."""
    real = [c for c in ch if not (isinstance(c[2], (int, float)) and abs(c[2]) < 1e-9)]
    if not real:
        return None
    f = {c[0]: c for c in real}
    ax = lambda c: f' ({c[3]})' if c[3] else ''
    if kind == 'steer' and 'fSteeringLock' in f:
        c = f['fSteeringLock']
        return f"Steering angle {round(math.degrees(c[2]))}°" if c[1] == '=' else f"Steering angle {num(c[2])}"
    if kind == 'traction' and 'TyreName' in f:
        tyres = [c for c in real if c[0] == 'TyreName']
        out = []
        for c in tyres:
            t = c[2]
            if t in TYRE_NAMES:
                n = TYRE_NAMES[t]
            elif t.startswith('allterrain'):
                n = 'All-terrain ' + t[10:].upper()
            elif t.startswith('track'):
                n = 'Track ' + t[5:].upper()
            else:
                n = 'Tyre type ' + t
            out.append(n + ax(c))
        return ' · '.join(out)
    if kind in ('susp', 'suspFront', 'suspRear') and 'fSuspensionRaise' in f:
        v = round(f['fSuspensionRaise'][2], 3)
        return f"{'Raise' if v > 0 else 'Lower'} {abs(v):g}"
    if kind in ('engine', 'intake', 'induction') and item:
        return item
    parts = []
    for field, label in (('fInitialDragCoeff', 'Drag'), ('fTractionBias', 'Grip to the front'), ('fSuspensionCompDamp', 'Damping'),
                         ('fLowSpeedTractionLossMult', 'Low-speed wheelspin'), ('fEngineTorqueMultiplier', 'Torque'),
                         ('fBrakeForce', 'Brake force'), ('fBrakeBias', 'Brake balance'), ('fSteeringLock', 'Steering'),
                         ('fDriveBias', 'Drive to the front')):
        if field in f:
            c = f[field]
            parts.append(f"{label} {num(c[2]) if c[1] != '=' else '= ' + num(c[2], False)}")
    return ' · '.join(parts) if parts else None


def build(lib_path, packs_dir, pso_path, vehicles_path, catalogue_path, text_dir):
    I, by = load_meta(lib_path)
    R = handling_records(pso_path)
    ents = ggm.load_catalogue(catalogue_path, text_dir)
    mods = {m['name'] & M: m for m in I['0caef606']}
    lists = {x['name'] & M: {y & M for y in x.get('bf340aab') or []} for x in I['63368d27']}
    sets_of = defaultdict(list)                     # a word: the part sets it is in
    for x in I['f5e9d7df']:
        for y in x.get('bf340aab') or []:
            sets_of[y & M].append(x['name'] & M)
    set_words = defaultdict(set)                    # a part set: the words in it
    for x in I['f5e9d7df']:
        set_words[x['name'] & M] = {y & M for y in x.get('bf340aab') or []}
    kits_of = defaultdict(list)                     # a part set: the kit parts (mod records) that fit it
    for m in I['0caef606']:
        for f in m.get('features') or []:
            kits_of[f & M].append(m['name'] & M)
    vnames = {v['model_hash'] for v in json.load(open(vehicles_path, encoding='utf-8'))['vehicles'] if v.get('model')}
    # the packs: which model a spec is, the lists it offers, the parts its configurations fit by default
    spec_model, offers, fits, cfgs = {}, defaultdict(set), defaultdict(set), []
    packs = [json.load(open(f, encoding='utf-8'))['instances'] for f in sorted(Path(packs_dir).glob('*.json'))]
    for ins in packs:
        mi = ins.get('e59aa857') or []
        for s in ins.get('78814510') or []:
            gm = s.get('gameName', 0) & M or (mi[0].get('gameName', 0) & M if len(mi) == 1 else 0)
            if gm:
                spec_model[s['name'] & M] = hx(gm)
    for ins in packs:
        for s in ins.get('78814510') or []:
            mo = spec_model.get(s['name'] & M)
            if mo:
                for l in s.get('modSets') or []:
                    for w in lists.get(l & M, ()):
                        offers[w].add(mo)
        for c in ins.get('51019114') or []:
            mo = spec_model.get(c.get('7204a391', 0) & M)
            dm = {w & M for w in c.get('defaultMods') or []}
            # a kit part fitted by default brings the parts of the sets it fits (its features)
            full = set(dm)
            for w in dm:
                for f in (mods.get(w) or {}).get('features') or []:
                    full |= set_words.get(f & M, set())
            cfgs.append((mo, dm, full))
            if mo:
                for w in full:
                    fits[w].add(mo)
    item_name = {it: e['name'] for it, e in ents.items() if e.get('name')}

    def hmods(m):
        return [x['3e818018'] & M for f in m.get('features') or [] for x in by.get(f & M, []) if x.get('_struct') == 'b8a87455']

    kinds, words = {}, {}
    for kind, cat in KINDS:
        rows, every = [], []
        for w, m in mods.items():
            if m.get('slot', 0) & M != cat:
                continue
            every.append(hx(w))
            hs = hmods(m)
            if not hs or any(h not in R for h in hs):
                continue
            ch = [c for h in hs for c in changes(R[h])]
            name = name_of(kind, ch, item_name.get(m.get('itemId', 0) & M))
            donors = sorted(mo for mo in offers.get(w, ()) if mo in vnames) or sorted(mo for mo in fits.get(w, ()) if mo in vnames)
            if not name or not donors:
                continue
            raise_v = next((c[2] for c in ch if c[0] == 'fSuspensionRaise'), None)
            torque = next((c[2] for c in ch if c[0] == 'fEngineTorqueMultiplier'), 0)
            rows.append((raise_v if raise_v is not None else torque, name, hx(w), donors[0]))
        if not rows:
            continue
        rows.sort(key=lambda r: (r[0] if isinstance(r[0], (int, float)) else 0, r[1], r[2]))
        # the same name twice: told apart by a number, in list order
        seen = defaultdict(int)
        for _v, name, w, donor in rows:
            seen[name] += 1
        count = defaultdict(int)
        for _v, name, w, donor in rows:
            count[name] += 1
            words[w] = [kind, donor, f'{name} ({count[name]})' if seen[name] > 1 else name]
        shown = {r[2] for r in rows}
        kinds[kind] = {'cat': hx(cat), 'words': [r[2] for r in rows], 'also': sorted(w for w in every if w not in shown)}
    # PRESETS: the special '90 Elegy's configuration (the one fitting the steering option)
    special = [(dm, full) for mo, dm, full in cfgs if mo == ELEGY and STEER_WORD in full]
    if not special or any(full != special[0][1] for _dm, full in special):
        raise SystemExit('the special Elegy configuration was not found, or differs between its copies: %d' % len(special))
    special = [special[0][1]]
    # its carbon finishes: the paint finishes (b94308f5) whose default albedo is the one of the finishes the
    # catalogue names carbon ("Twill Weave Gloss Carbon")
    def albedos(w):
        return {x.get('defaultAlbedo', 0) & M for f in mods[w].get('features') or [] for x in by.get(f & M, []) if x.get('_struct') == PAINT_FINISH}
    carbon = set()
    for w, m in mods.items():
        if 'Carbon' in (item_name.get(m.get('itemId', 0) & M) or ''):
            carbon |= albedos(w)
    fin = sorted(hx(w) for w in special[0] if w in mods and albedos(w) & carbon)
    steer = words.get(hx(STEER_WORD))
    if not steer:
        raise SystemExit('the steering option is not in the steer list')
    # each finish's list (its slot) and every word of that list: the page swaps it for the car's own finish of the
    # same list, on a car whose record has one
    fcat = {w: hx(mods[int(w, 16)]['slot']) for w in fin}
    cats = {c: sorted(hx(x) for x, m in mods.items() if hx(m.get('slot', 0)) == c) for c in sorted(set(fcat.values()))}
    presets = {'elegyFinishes': {'model': ELEGY, 'words': [[w, fcat[w]] for w in fin], 'cats': cats},
               'tightTurning': {'model': steer[1], 'kind': 'steer', 'word': hx(STEER_WORD), 'name': steer[2]}}
    stats = {'kinds': len(kinds), 'words': len(words), 'elegyFinishes': len(fin)}
    return {'format': FORMAT,
            'about': "Built by tools/gen_studiohandling.py from Save Garage's own game extraction (the vehicle parts "
                     "library, the vehicle packs and the handling records). The idea is expcodes' (see CREDITS.md). "
                     "Field names are Save Garage's own.",
            'stats': stats, 'kinds': kinds, 'words': dict(sorted(words.items())), 'presets': presets}


def dumps(d):
    return json.dumps(d, ensure_ascii=False, separators=(',', ':')) + '\n'


def main(argv):
    check = '--check' in argv
    args = [a for a in argv if a != '--check']
    if len(args) != 6:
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
