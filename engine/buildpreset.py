# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""BUILD PRESETS (1.60.0; Discord #feature-requests 1581147991668953200, also 1580345770614202480 and
1580013448790540288: "save a car's build and put it on several cars at once instead of one by one").
EXPERIMENTAL, NOT TESTED ON A PS5: the parts and the paint finish are the Mod shop's edits (garage.py MODS and PAINT
FINISH), which are experimental one car at a time, and a bulk write of them has never been loaded on a PS5.

WHAT A PRESET IS
  One parked car's paint finish and Mod shop parts, under a name, kept in Save Garage's own data folder
  (<DATA>/buildpresets.json, Store below), never in a save:
    {"id": "bp-<12 hex>", "name": text (1 to 40), "at": seconds, "model": 8 hex (the car it was taken from),
     "label": that model's name, "finish": 8 hex or null (a garagepaint Paint Type item),
     "parts": {slot suffix: 8 hex part word}}   (slots of garagemods.SLOTS, in that order)
  take() reads it from a car of a save (garage.read's view of it): the finish its paint type words are, and every
  slot's part that is one of its model's own options (a part of another model, a locked slot or a word the Mod shop
  can't write is left out, and said so). Unsaved Mod shop picks of that car can be laid over it ("pending").

KINDS (what the page lets the player pick to apply; KIND below)
  colour  the paint finish and the part finishes (respray_*: bumpers, hood, mirrors, trim, roof, calipers, ...)
  tint    the headlight and tail light tints
  wheels  rims, wheel size, tyre lettering
  part    everything else: body kit, lights, livery, plate design and frame, engine, transmission, boost, interior
  Colours and tints are the shop's shared lists (garagemods.SHARED): the same options on every model that has the
  slot, so they fit any car whose model has it. The paint finish fits any car whose paint the Paint Type edit can
  change. A part fits only a model that has the slot and lists that part.

HOW ONE CAR IS PLANNED (plan, _plan_car): per item of the preset, in order
  applied   it fits and the car doesn't have it yet: it goes in the edit;
  already   the car has it already: nothing to write (the page drops a pending pick of that slot, so the car ends up as
            the preset says);
  skipped   with why: the car's own (not_parked, no_record, shared, layout, no_slots: garage.read's modWhy; stale_item:
            no car of the save has that record id), the paint's (paint_layout, paint_pns), no_slot (the model has no
            such slot), not_offered (it has the slot but not that part), locked (the save holds the slot twice), or
            refused (the Garage edit itself refused this car in the trial run: detail is its code).
  A part is matched to a model's own only where the game makes them the same thing: a plate design's word of the
  model's kind (each design has a car word and a bike word, garageplatedesigns) and, in a shared slot, an option of
  the same game name (garagemods.NAME: the engine stages of another engine family). Nothing else is matched, and
  the Mod shop's Force override is never used.

WHAT IS WRITTEN
  Nothing by this module: the edit is the Garage's own {"mods": [{key, set}], "finishes": [{key, finish}],
  "experimental": true} (garage.apply), with every check, read-back and refusal those edits have. The page stages it
  in the save's changes the way the bulk plate tool does (each car's Mod shop picks and paint finish, Undo puts them
  back), so Save edits and its backup of the save work as for every other Garage edit. plan(trial=True) runs that
  edit on the save once (nothing kept) and moves a car the Garage refuses to skipped. apply() is the same edit in one
  call (the engine tests); when nothing applies it returns the very bytes it was given.
"""
import json
import os
import re
import secrets
import time
from pathlib import Path

import featurelib as fl
import garage
import garagemods as gm
import garagepaint as gpaint
import garageplatedesigns as gpd

FORMAT, VERSION = 'save-garage-build-presets', 1
FILE_NAME = 'buildpresets.json'
MAX_PRESETS = 100
MAX_NAME = 40
MAX_CARS = garage.MAX_VEHICLES
MAX_FILE = 1 << 20
PAINT = 'paint'                                   # the paint finish's place among the slots
KINDS = ('colour', 'tint', 'wheels', 'part')
TINT_SLOTS = frozenset({'light_tint_front', 'light_tint_rear'})
WHEEL_SLOTS = frozenset({'rims', 'wheel_rim_size', 'tyres_sidewall_sticker'})
COLOUR_SLOTS = frozenset(s for s in gm.LABELS if s.startswith('respray_'))
NEVER = frozenset(garage.TRACKER_WORDS) | frozenset(garage.TRACKER_ITEMS) | garage.OMITTED_PARTS
ID = re.compile(r'bp-[0-9a-f]{12}')
HEX8 = re.compile(r'[0-9a-f]{8}')
CTRL = re.compile(r'[\x00-\x1f\x7f<>]')
NOTE = ('Experimental, not tested on a PS5: a preset is written through the Mod shop (parts) and the Paint Type '
        '(paint finish), car by car, and applying it to many cars at once has not been tried on a PS5. Back up your '
        'save first.')


def kind(slot):
    """The kind of a slot (KINDS), PAINT for the paint finish."""
    if slot == PAINT or slot in COLOUR_SLOTS:
        return 'colour'
    if slot in TINT_SLOTS:
        return 'tint'
    if slot in WHEEL_SLOTS:
        return 'wheels'
    return 'part'


def _label(slot):
    return 'Paint finish' if slot == PAINT else gm.LABELS.get(slot, slot)


def _name(slot, w):
    """The game's name of a part (or of a finish), None when it has none."""
    if slot == PAINT:
        f = gpaint.FINISHES.get(w)
        return f['name'] if f else None
    if slot == 'plate_front_rear' and w in gpd.WORD:
        return gpd.BY_DESIGN[gpd.WORD[w][0]][2]
    return gm.NAME.get(w)


def _item(slot, w, **kw):
    return dict({'kind': kind(slot), 'slot': slot, 'label': _label(slot), 'part': fl.hexid(w), 'name': _name(slot, w)}, **kw)


def _hex(x, code='bad_request'):
    if isinstance(x, str) and HEX8.fullmatch(x.lower()):
        return int(x, 16)
    raise fl.FeatureError(code)


# ------------------------------------------------------------------ the preset itself (untrusted: a file, the page)

def check(p):
    """A preset as kept and sent (the dict in the module notes), checked strictly and normalised (hex in lower case,
    parts in SLOTS order). bad_preset: another shape, a slot that isn't a Mod shop slot, a part word of 0, ffffffff or
    a tracker, a finish that isn't one of the game's Paint Type items, or nothing in it."""
    if not isinstance(p, dict) or set(p) - {'id', 'name', 'at', 'model', 'label', 'finish', 'parts'}:
        raise fl.FeatureError('bad_preset')
    pid, name, at, label = p.get('id'), p.get('name'), p.get('at', 0), p.get('label', '')
    if not isinstance(pid, str) or not ID.fullmatch(pid) or not isinstance(name, str) or not name.strip() or \
            len(name) > MAX_NAME or CTRL.search(name) or not isinstance(label, str) or len(label) > 80 or \
            CTRL.search(label) or isinstance(at, bool) or not isinstance(at, int) or at < 0:
        raise fl.FeatureError('bad_preset')
    model = _hex(p.get('model'), 'bad_preset')
    finish = p.get('finish')
    if finish is not None:
        finish = _hex(finish, 'bad_preset')
        if finish not in gpaint.FINISHES:
            raise fl.FeatureError('bad_preset')
    parts = p.get('parts', {})
    if not isinstance(parts, dict) or len(parts) > len(gm.SLOTS):
        raise fl.FeatureError('bad_preset')
    clean = {}
    for slot, _lab in gm.SLOTS:
        if slot not in parts:
            continue
        w = _hex(parts[slot], 'bad_preset')
        if w in (0, 0xffffffff) or w in NEVER or gm.ITEM.get(w, 0) in NEVER:
            raise fl.FeatureError('bad_preset')
        clean[slot] = fl.hexid(w)
    if set(parts) - set(clean) or (finish is None and not clean):
        raise fl.FeatureError('bad_preset')
    return {'id': pid, 'name': name.strip(), 'at': at, 'model': fl.hexid(model), 'label': label,
            'finish': fl.hexid(finish) if finish is not None else None, 'parts': clean}


def _items(p):
    """[(slot, word)] of a checked preset: the paint finish first, then the parts in SLOTS order."""
    out = [(PAINT, int(p['finish'], 16))] if p['finish'] else []
    return out + [(slot, int(w, 16)) for slot, w in p['parts'].items()]


def _vehicles(view_or_bytes):
    if isinstance(view_or_bytes, (bytes, bytearray)):
        return garage.read(bytes(view_or_bytes))['vehicles']
    return view_or_bytes['vehicles']


def _car(vehicles, key):
    k = fl.hexid(_hex(key, 'stale_item'))
    hits = [v for v in vehicles if v.get('key') == k]
    if not hits:
        raise fl.FeatureError('stale_item')
    if len(hits) > 1:
        raise fl.FeatureError('record_shared')
    return hits[0]


def take(b, key, name, pending=None):
    """A new preset from the car with record id `key` of save b (bytes, or garage.read's result): its paint finish
    and every slot's part that is one of its model's own options. pending ({"set": {slot: part hex or null}, "finish":
    hex or null}, optional): the page's unsaved Mod shop picks of that car, laid over it (a slot set to null leaves
    the preset; a part that isn't an option of the model is left out). Returns {"preset": the preset (check() holds),
    "left": [{slot, label, part, name, why}] the parts left out: why other_model (a part of another model, Parts from
    other cars), locked or not_offered}. Refused: stale_item, record_shared, preset_read_only (neither the parts nor
    the paint of this car can be changed here), preset_empty (nothing to keep), bad_request."""
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > MAX_NAME or CTRL.search(name):
        raise fl.FeatureError('bad_request')
    v = _car(_vehicles(b), key)
    pf = v.get('paintFinish') or {}
    if not v.get('modEdit') and not pf.get('edit'):
        raise fl.FeatureError('preset_read_only')
    mh = int(v['model'], 16)
    own = gm.slots(mh)
    parts, left = {}, []
    if v.get('modEdit'):
        for slot, x in ((v.get('mods') or {}).get('slots') or {}).items():
            if x.get('part') is None or slot not in own:
                continue
            w = int(x['part'], 16)
            why = 'locked' if x.get('locked') else 'other_model' if x.get('other') else \
                None if w in own[slot]['options'] and w not in NEVER else 'not_offered'
            if why:
                left.append(_item(slot, w, why=why))
            else:
                parts[slot] = w
    finish = int(pf['item'], 16) if pf.get('edit') and pf.get('item') else None
    if pending is not None:
        if not isinstance(pending, dict) or set(pending) - {'set', 'finish'}:
            raise fl.FeatureError('bad_request')
        pset = pending.get('set') or {}
        if not isinstance(pset, dict):
            raise fl.FeatureError('bad_request')
        for slot, part in pset.items():
            if slot not in gm.LABELS:
                raise fl.FeatureError('bad_request')
            if not v.get('modEdit') or slot not in own:
                continue
            if part is None:
                parts.pop(slot, None)
                continue
            w = _hex(part)
            if w in own[slot]['options'] and w not in NEVER:
                parts[slot] = w
            else:
                parts.pop(slot, None)
                left.append(_item(slot, w, why='not_offered'))
        if pending.get('finish') is not None and pf.get('edit'):
            w = _hex(pending['finish'])
            if w in gpaint.FINISHES:
                finish = w
    if finish is None and not parts:
        raise fl.FeatureError('preset_empty')
    p = check({'id': 'bp-' + secrets.token_hex(6), 'name': name.strip(), 'at': int(time.time()), 'model': v['model'],
               'label': str(v.get('label') or '')[:80], 'finish': fl.hexid(finish) if finish is not None else None,
               'parts': {slot: fl.hexid(w) for slot, w in parts.items()}})
    return {'preset': p, 'left': left}


# ------------------------------------------------------------------ one preset on several cars

def _fit(mh, slot, w):
    """(the word this model takes for part w of slot, how: 'same' or 'matched') or (None, why: no_slot, not_offered)."""
    sl = gm.slots(mh)
    if slot not in sl:
        return None, 'no_slot'
    opts = sl[slot]['options']
    if w in opts:
        return w, 'same'
    if slot == 'plate_front_rear' and w in gpd.WORD:     # the same plate design, drawn for a car or for a bike
        d = gpd.BY_DESIGN[gpd.WORD[w][0]]
        for x in (d[3], d[4]):
            if x in opts:
                return x, 'matched'
    if slot in gm.SHARED and gm.NAME.get(w):            # a shared slot's option of the same game name
        for x in opts:
            if gm.NAME.get(x) == gm.NAME[w]:
                return x, 'matched'
    return None, 'not_offered'


def _kinds(kinds):
    if kinds is None:
        return frozenset(KINDS)
    if not isinstance(kinds, (list, tuple)) or not kinds or any(k not in KINDS for k in kinds):
        raise fl.FeatureError('bad_request')
    return frozenset(kinds)


def _plan_car(v, key, p, kinds):
    """One car's plan (module notes, HOW ONE CAR IS PLANNED): {key, label, model, why (the car's own reason nothing
    fits, or None), applied, already, skipped, set: {slot: hex} (the changes), finish (hex or None: the change),
    fit: {slot: hex} and fitFinish (what the car ends up with from the preset: applied and already)}."""
    items = [(slot, w) for slot, w in _items(p) if kind(slot) in kinds]
    out = {'key': key, 'label': v.get('label') if v else None, 'model': v.get('model') if v else None, 'why': None,
           'applied': [], 'already': [], 'skipped': [], 'set': {}, 'finish': None, 'fit': {}, 'fitFinish': None}
    if v is None:
        out['why'] = 'stale_item'
        out['skipped'] = [_item(slot, w, why='stale_item') for slot, w in items]
        return out
    mh = int(v['model'], 16) if v.get('model') else None
    mods = v.get('mods') or {}
    pf = v.get('paintFinish') or {}
    for slot, w in items:
        if slot == PAINT:
            if not pf.get('edit'):
                out['skipped'].append(_item(slot, w, why=pf.get('why') or 'layout'))
            elif pf.get('item') == fl.hexid(w):
                out['already'].append(_item(slot, w))
                out['fitFinish'] = fl.hexid(w)
            else:
                out['applied'].append(_item(slot, w, **({'from': pf['item']} if pf.get('item') else {})))
                out['finish'] = out['fitFinish'] = fl.hexid(w)
            continue
        if not v.get('modEdit') or mh is None:
            out['skipped'].append(_item(slot, w, why=v.get('modWhy') or 'layout'))
            continue
        word, how = _fit(mh, slot, w)
        if word is None:
            out['skipped'].append(_item(slot, w, why=how))
            continue
        cur = (mods.get('slots') or {}).get(slot)
        if cur is None:                                  # a slot read() doesn't show for this car: not the Mod shop's
            out['skipped'].append(_item(slot, w, why='no_slot'))
            continue
        if cur.get('locked'):
            out['skipped'].append(_item(slot, w, why='locked'))
            continue
        extra = {'as': fl.hexid(word), 'asName': _name(slot, word)} if how == 'matched' else {}
        out['fit'][slot] = fl.hexid(word)
        if cur.get('part') == fl.hexid(word):
            out['already'].append(_item(slot, w, **extra))
        else:
            out['applied'].append(_item(slot, w, **extra, **({'from': cur['part']} if cur.get('part') else {})))
            out['set'][slot] = fl.hexid(word)
    if not v.get('modEdit') and not pf.get('edit'):       # neither its parts nor its paint can be changed here
        out['why'] = v.get('modWhy') or pf.get('why') or 'layout'
    return out


def _edit(cars):
    """The Garage edit (garage.apply's choice) of the planned cars' changes, or None when there are none."""
    mods = [{'key': c['key'], 'set': dict(c['set'])} for c in cars if c['set']]
    fins = [{'key': c['key'], 'finish': c['finish']} for c in cars if c['finish']]
    if not mods and not fins:
        return None
    return dict({'experimental': True}, **({'mods': mods} if mods else {}), **({'finishes': fins} if fins else {}))


def _refuse(c, code):
    """Move a planned car's changes to skipped: the Garage edit refused it (code)."""
    for x in c['applied']:
        c['skipped'].append(dict(x, why='refused', detail=code))
    for slot in c['set']:
        c['fit'].pop(slot, None)
    if c['finish']:
        c['fitFinish'] = None
    c['applied'], c['set'], c['finish'] = [], {}, None


def _trial(b, cars):
    """Run the edit on save b once, nothing kept. When the Garage refuses it, each car with changes is tried on its own
    and the ones it refuses are moved to skipped (why refused, detail its code); when it refuses none of them on its
    own (the edit as a whole is too big for the save, say), every car with changes is."""
    edit = _edit(cars)
    if edit is None:
        return
    try:
        garage.apply(b, edit)
        return
    except fl.FeatureError as e:
        whole = str(e)
    doing = [c for c in cars if c['set'] or c['finish']]
    bad = 0
    for c in doing:
        try:
            garage.apply(b, _edit([c]))
        except fl.FeatureError as e:
            _refuse(c, str(e))
            bad += 1
    if not bad:
        for c in doing:
            _refuse(c, whole)
    elif _edit(cars) is not None:
        try:
            garage.apply(b, _edit(cars))
        except fl.FeatureError as e:
            for c in [c for c in cars if c['set'] or c['finish']]:
                _refuse(c, str(e))


def _keys(keys):
    if not isinstance(keys, list) or not 1 <= len(keys) <= MAX_CARS:
        raise fl.FeatureError('bad_request')
    out = [fl.hexid(_hex(k.lower() if isinstance(k, str) else k)) for k in keys]
    if len(set(out)) != len(out):
        raise fl.FeatureError('bad_request')
    return out


def plan(b, preset, keys, kinds=None, trial=True):
    """What preset (check()) does to the cars of save b named by record id (keys, 1 to 40), only the kinds asked
    (KINDS; all by default): {"experimental": true, "tested": false, "note", "preset": its id, "kinds", "cars": [the
    plan of each car, in the order asked], "counts": {cars (that change), applied, already, skipped}, "edit": the Garage
    edit or None}. trial: run the edit once on b (nothing kept) and move any car the Garage refuses to skipped."""
    p = check(preset)
    kinds = _kinds(kinds)
    keys = _keys(keys)
    vehicles = garage.read(b)['vehicles']
    by_key = {}
    for v in vehicles:
        if v.get('key'):
            by_key.setdefault(v['key'], []).append(v)
    cars = []
    for k in keys:
        hits = by_key.get(k) or []
        c = _plan_car(hits[0] if len(hits) == 1 else None, k, p, kinds)
        if len(hits) > 1:
            c['why'] = 'record_shared'
            for x in c['skipped']:
                x['why'] = 'record_shared'
        cars.append(c)
    if trial:
        _trial(b, cars)
    return {'experimental': True, 'tested': False, 'note': NOTE, 'preset': p['id'], 'kinds': [k for k in KINDS if k in kinds],
            'cars': cars, 'edit': _edit(cars),
            'counts': {'cars': sum(1 for c in cars if c['set'] or c['finish']),
                       'applied': sum(len(c['applied']) for c in cars), 'already': sum(len(c['already']) for c in cars),
                       'skipped': sum(len(c['skipped']) for c in cars)}}


def apply(b, preset, keys, kinds=None):
    """The preset on those cars of save b in one Garage edit: (new bytes, the plan with "log": the Garage's log).
    When nothing applies, b itself comes back, byte for byte, and log is empty."""
    r = plan(b, preset, keys, kinds, trial=False)
    if r['edit'] is None:
        r['log'] = []
        return b, r
    out, log = garage.apply(b, r['edit'])
    r['log'] = log
    return out, r


# ------------------------------------------------------------------ where presets are kept

class Store:
    """The presets of this computer: one JSON file in Save Garage's data folder ({"format", "version", "presets":
    [newest first]}), at most MAX_PRESETS. A preset that doesn't pass check() (a hand-edited file) is left out when
    read; a file that can't be read is an empty list, never an error, and is only replaced by a put or a drop."""

    def __init__(self, folder):
        self.path = Path(folder) / FILE_NAME

    def all(self):
        try:
            if self.path.stat().st_size > MAX_FILE:
                return []
            d = json.loads(self.path.read_text('utf-8'))
        except (OSError, ValueError):
            return []
        if not isinstance(d, dict) or d.get('format') != FORMAT or not isinstance(d.get('presets'), list):
            return []
        out, ids = [], set()
        for x in d['presets']:
            try:
                p = check(x)
            except fl.FeatureError:
                continue
            if p['id'] not in ids:
                ids.add(p['id'])
                out.append(p)
        return out[:MAX_PRESETS]

    def get(self, pid):
        return next((p for p in self.all() if p['id'] == pid), None)

    def _write(self, presets):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + '.tmp')
        tmp.write_text(json.dumps({'format': FORMAT, 'version': VERSION, 'presets': presets}, ensure_ascii=False,
                                  indent=1), 'utf-8')
        os.replace(tmp, self.path)
        return presets

    def put(self, preset):
        """Keep a preset (first in the list; one of the same id is replaced). Returns the list."""
        p = check(preset)
        return self._write(([p] + [x for x in self.all() if x['id'] != p['id']])[:MAX_PRESETS])

    def rename(self, pid, name):
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > MAX_NAME or CTRL.search(name):
            raise fl.FeatureError('bad_request')
        cur = self.all()
        if not any(p['id'] == pid for p in cur):
            raise fl.FeatureError('preset_gone')
        return self._write([dict(p, name=name.strip()) if p['id'] == pid else p for p in cur])

    def drop(self, pid):
        cur = self.all()
        return self._write([p for p in cur if p['id'] != pid]) if any(p['id'] == pid for p in cur) else cur
