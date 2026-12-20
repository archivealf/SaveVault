"""BUILD PRESETS (engine/buildpreset.py, 1.60.0; Discord #feature-requests 1581147991668953200; EXPERIMENTAL, bulk mod
writes not tested on a PS5): one car's paint finish and Mod shop parts kept under a name in the data folder, applied to
several cars, each car getting only what fits its model.

Checked here: what fits a model (a part only where the model has the slot and lists it; colours and tints wherever the
model has the slot; a plate design's word of the model's kind; an engine stage of another family by its game name);
the preset's strict check; take() from a car (its own options only, the page's pending picks laid over, the refusals);
on a copy of a game-written save: a preset applied to cars of the same model (everything applies, read back, applied
again a no-op), to other models (what fits applies, the rest is skipped with why), colours only (nothing else on the
car changes), the skipped-parts report (a car not parked, a shared record, a record id no car has, a slot the save
holds twice, a car the Garage edit refuses in the trial), and the save left byte-identical when nothing applies; the
Store in the data folder (never the save); the app's routes; the page's strings in all 14 languages."""
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import buildpreset as bp
import featurelib as fl
import garage
import garagemods as gm
import garagepaint as gpaint
import garageplatedesigns as gpd

ROOT = pathlib.Path(__file__).resolve().parents[1]
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW']
SAVE = '/home/helm/projects/gta-6-save/saves/SARC0000'      # game-written, 24 cars, most of them parked with mods
HAVE = os.path.exists(SAVE)
PARAGON, PARAGON2, PARAGON3 = 'fc89d1a2', 'ee55fb38', 'bc5194d2'   # three Paragons (model e550775b)
JUBILEE, COMET, VITELLO, RHINO = 'c238867f', 'fbf36949', '100d51fc', '5a8dca9f'
ITALI_SHARED, GANADO_AWAY = '446c1233', '8bbbd23f'               # a shared record; a car not parked in a spot
BIKE, CAR = 0x4e4efe36, 0xe550775b                               # SFB 1000 (a bike), Paragon (a car)
_CACHE = {}


def save():
    if 'b' not in _CACHE:
        with open(SAVE, 'rb') as fh:
            _CACHE['b'] = fh.read()
    return _CACHE['b']


def view(b):
    if b is save():
        if 'v' not in _CACHE:
            _CACHE['v'] = garage.read(b)
        return _CACHE['v']
    return garage.read(b)


def car(b, key):
    return next(v for v in view(b)['vehicles'] if v.get('key') == key)


def preset(**kw):
    p = {'id': 'bp-0123456789ab', 'name': 'Test', 'at': 0, 'model': fl.hexid(CAR), 'label': 'Paragon', 'finish': None,
         'parts': {}}
    p.update(kw)
    return p


def taken(key, name='Build'):
    if ('take', key) not in _CACHE:
        _CACHE[('take', key)] = bp.take(view(save()), key, name)
    return _CACHE[('take', key)]


class Fit(unittest.TestCase):
    """What fits a model, from the generated Mod shop data alone (no save)."""

    def test_kinds(self):
        self.assertEqual(bp.kind('paint'), 'colour')
        self.assertEqual(bp.kind('respray_wheel_brake_caliper'), 'colour')
        self.assertEqual(bp.kind('light_tint_rear'), 'tint')
        self.assertEqual(bp.kind('rims'), 'wheels')
        self.assertEqual(bp.kind('bumper_f'), 'part')
        self.assertEqual(bp.kind('engine'), 'part')
        self.assertTrue(all(s in gm.SHARED for s in bp.COLOUR_SLOTS | bp.TINT_SLOTS))   # the shop's shared lists

    def test_a_part_only_where_the_model_has_the_slot_and_the_part(self):
        sl = gm.slots(CAR)
        own = sl['bumper_f']['options'][0] if 'bumper_f' in sl else None
        slot = 'bumper_f' if own is not None else next(s for s in sl if s not in gm.SHARED)
        own = sl[slot]['options'][0]
        self.assertEqual(bp._fit(CAR, slot, own), (own, 'same'))
        other = next(w for mh in gm.MODS if mh != CAR for w in gm.slots(mh).get(slot, {}).get('options', ())
                     if w not in sl[slot]['options'])
        self.assertEqual(bp._fit(CAR, slot, other), (None, 'not_offered'))
        missing = next(s for s, _ in gm.SLOTS if s not in gm.slots(BIKE) and s not in gm.SHARED)
        self.assertEqual(bp._fit(BIKE, missing, 0x12345678), (None, 'no_slot'))

    def test_colours_and_tints_fit_every_model_with_the_slot(self):
        for slot in sorted(bp.COLOUR_SLOTS | bp.TINT_SLOTS):
            have = [mh for mh in gm.MODS if slot in gm.slots(mh)]
            w = gm.slots(have[0])[slot]['options'][0]
            for mh in have:
                word, how = bp._fit(mh, slot, w)
                self.assertIsNotNone(word, (slot, hex(mh)))
                self.assertIn(word, gm.slots(mh)[slot]['options'])

    def test_a_plate_design_goes_on_as_the_models_own_kind(self):
        d = gpd.DESIGNS[0]                               # (definition, group, name, car word, bike word, shop)
        self.assertEqual(bp._fit(BIKE, 'plate_front_rear', d[3]), (d[4], 'matched'))
        self.assertEqual(bp._fit(CAR, 'plate_front_rear', d[4]), (d[3], 'matched'))
        self.assertEqual(bp._fit(CAR, 'plate_front_rear', d[3]), (d[3], 'same'))

    def test_an_engine_stage_of_another_family_by_its_game_name(self):
        fams = {}
        for mh in gm.MODS:
            if 'engine' in gm.slots(mh):
                fams.setdefault(frozenset(gm.slots(mh)['engine']['options']), mh)
        a, b = list(fams.values())[:2]
        for w in gm.slots(a)['engine']['options']:
            word, how = bp._fit(b, 'engine', w)
            self.assertEqual(how, 'matched')
            self.assertEqual(gm.NAME[word], gm.NAME[w])
            self.assertIn(word, gm.slots(b)['engine']['options'])

    def test_body_parts_are_never_matched_by_name(self):
        for mh in list(gm.MODS)[:60]:
            for slot, d in gm.slots(mh).items():
                if slot in gm.SHARED or slot == 'plate_front_rear':
                    continue
                for w in d['options'][:3]:
                    for other in (CAR, BIKE):
                        word, how = bp._fit(other, slot, w)
                        self.assertNotEqual(how, 'matched', (slot, hex(w)))


class Check(unittest.TestCase):
    def test_a_good_preset_is_normalised(self):
        w = gm.slots(CAR)['rims']['options'][0]
        p = bp.check(preset(finish='A6EFCF0A', parts={'rims': fl.hexid(w).upper(), 'respray_ext_trim1': '866fa046'}))
        self.assertEqual(p['finish'], 'a6efcf0a')
        self.assertEqual(list(p['parts']), ['rims', 'respray_ext_trim1'])         # SLOTS order
        self.assertEqual(p['parts']['rims'], fl.hexid(w))

    def test_refused(self):
        bad = [preset(parts={}),                                                  # nothing in it
               preset(finish='12345678'),                                         # not a Paint Type item
               preset(parts={'not_a_slot': '12345678'}),
               preset(parts={'rims': '00000000'}), preset(parts={'rims': 'ffffffff'}),
               preset(parts={'rims': fl.hexid(garage.ADVANCED_TRACKER)}),         # a tracker word, never
               preset(parts={'rims': fl.hexid(next(iter(garage.TRACKER_ITEMS)))}),
               preset(parts={'rims': 'xyz'}), preset(name=''), preset(name='x' * 41), preset(name='<b>'),
               preset(id='bp-1'), preset(model='zz'), dict(preset(finish='a6efcf0a'), extra=1), 'not a dict']
        for p in bad:
            with self.assertRaises(fl.FeatureError) as e:
                bp.check(p)
            self.assertEqual(str(e.exception), 'bad_preset', p)


@unittest.skipUnless(HAVE, 'needs a game-written save with parked cars')
class Take(unittest.TestCase):
    def test_a_car_s_own_parts_and_finish(self):
        got = taken(JUBILEE)
        p, v = got['preset'], car(save(), JUBILEE)
        self.assertEqual(p['model'], v['model'])
        self.assertEqual(p['finish'], v['paintFinish']['item'])
        own = gm.slots(int(v['model'], 16))
        for slot, w in p['parts'].items():
            self.assertEqual(v['mods']['slots'][slot]['part'], w)
            self.assertIn(int(w, 16), own[slot]['options'])
        # its livery is no option of the Jubilee's Mod shop lists: left out, and said so
        self.assertIn(('livery', 'not_offered'), [(x['slot'], x['why']) for x in got['left']])
        self.assertNotIn('livery', p['parts'])
        self.assertEqual(bp.check(p), p)

    def test_pending_picks_are_laid_over(self):
        v = car(save(), PARAGON)
        sl = gm.slots(int(v['model'], 16))
        cur = v['mods']['slots']['rims']['part']
        other = next(fl.hexid(w) for w in sl['rims']['options'] if fl.hexid(w) != cur)
        some = next(s for s, x in v['mods']['slots'].items() if x['part'] and s != 'rims')
        fin = next(fl.hexid(f) for f in gpaint.OFFER if fl.hexid(f) != v['paintFinish']['item'])
        p = bp.take(view(save()), PARAGON, 'Pending', {'set': {'rims': other, some: None}, 'finish': fin})['preset']
        self.assertEqual(p['parts']['rims'], other)
        self.assertNotIn(some, p['parts'])
        self.assertEqual(p['finish'], fin)

    def test_refused(self):
        b = view(save())
        for key, code in ((GANADO_AWAY, 'preset_read_only'), (ITALI_SHARED, 'preset_read_only'), ('01234567', 'stale_item')):
            with self.assertRaises(fl.FeatureError) as e:
                bp.take(b, key, 'x')
            self.assertEqual(str(e.exception), code, key)
        for name in ('', ' ', 'x' * 41, 'a<b'):
            with self.assertRaises(fl.FeatureError):
                bp.take(b, PARAGON, name)


@unittest.skipUnless(HAVE, 'needs a game-written save with parked cars')
class Apply(unittest.TestCase):
    def test_compatible_same_model(self):
        p = taken(PARAGON)['preset']
        b = save()
        out, r = bp.apply(b, p, [PARAGON2, PARAGON3])
        self.assertNotEqual(out, b)
        for c in r['cars']:
            self.assertEqual(c['skipped'], [], c['key'])                       # the same model takes everything
            self.assertEqual(len(c['applied']) + len(c['already']), len(p['parts']) + (1 if p['finish'] else 0))
        self.assertEqual(r['counts']['cars'], sum(1 for c in r['cars'] if c['set'] or c['finish']))
        self.assertTrue(r['log'] and all(x['what'] == 'garage' and x['experimental'] and x['tested'] is False for x in r['log']))
        v2 = garage.read(out)
        for key in (PARAGON2, PARAGON3):
            c2 = next(v for v in v2['vehicles'] if v.get('key') == key)
            self.assertEqual(c2['paintFinish']['item'], p['finish'])
            for slot, w in p['parts'].items():
                self.assertEqual(c2['mods']['slots'][slot]['part'], w, (key, slot))
        # applied again: nothing left to do, and the bytes stay
        again, r2 = bp.apply(out, p, [PARAGON2, PARAGON3])
        self.assertIs(again, out)
        self.assertEqual(r2['counts']['cars'], 0)
        self.assertIsNone(r2['edit'])

    def test_incompatible_models_take_what_fits(self):
        p = taken(JUBILEE)['preset']
        b = save()
        r = bp.plan(b, p, [COMET, RHINO], trial=False)
        comet, rhino = r['cars']
        why = {x['slot']: x['why'] for x in rhino['skipped']}
        # the Rhino Tank has none of the Jubilee's body, wheel or plate slots
        for slot in ('spoiler', 'diffuser', 'rims', 'wheel_rim_size', 'plate_front_rear'):
            self.assertEqual(why.get(slot), 'no_slot', slot)
        # the Comet has a spoiler slot, but not the Jubilee's spoiler: not_offered; its shared colours fit
        cwhy = {x['slot']: x['why'] for x in comet['skipped']}
        self.assertEqual(cwhy.get('spoiler'), 'not_offered')
        self.assertTrue(any(x['kind'] == 'colour' and x['slot'] != 'paint' for x in comet['applied']))
        for c in (comet, rhino):
            model = int(c['model'], 16)
            for slot, w in c['set'].items():
                self.assertIn(int(w, 16), gm.slots(model)[slot]['options'])        # only the model's own options
            for x in c['skipped']:
                self.assertIn(x['why'], ('no_slot', 'not_offered', 'locked'))
                self.assertNotIn(x['slot'], c['set'])
        out, r2 = bp.apply(b, p, [COMET, RHINO])
        v2 = garage.read(out)
        for c in r2['cars']:
            c2 = next(v for v in v2['vehicles'] if v.get('key') == c['key'])
            for slot, w in c['set'].items():
                self.assertEqual(c2['mods']['slots'][slot]['part'], w)
            before = car(b, c['key'])
            for x in c['skipped']:                                                   # a skipped slot is as it was
                if x['slot'] in before['mods']['slots']:
                    self.assertEqual(c2['mods']['slots'][x['slot']], before['mods']['slots'][x['slot']])

    def test_colours_only(self):
        p = taken(JUBILEE)['preset']
        b = save()
        out, r = bp.apply(b, p, [VITELLO, COMET], kinds=['colour'])
        self.assertEqual(r['kinds'], ['colour'])
        listed = [x for c in r['cars'] for x in c['applied'] + c['already'] + c['skipped']]
        self.assertTrue(listed and all(x['kind'] == 'colour' for x in listed))
        self.assertTrue(r['counts']['cars'])
        v2 = garage.read(out)
        for c in r['cars']:
            before, after = car(b, c['key']), next(v for v in v2['vehicles'] if v.get('key') == c['key'])
            for slot, ss in before['mods']['slots'].items():
                if bp.kind(slot) != 'colour':
                    self.assertEqual(after['mods']['slots'][slot], ss, (c['key'], slot))   # no tint, wheel or part moved
                elif slot in c['set']:
                    self.assertEqual(after['mods']['slots'][slot]['part'], c['set'][slot])
            self.assertEqual(after['paintFinish']['item'], c['fitFinish'] or before['paintFinish']['item'])
            self.assertEqual(after['upgrades'], before['upgrades'])
            self.assertEqual(after['plate'], before['plate'])
        # a preset that holds only colours goes the same way with every kind asked
        only = dict(p, parts={s: w for s, w in p['parts'].items() if bp.kind(s) == 'colour'})
        r2 = bp.plan(b, only, [VITELLO, COMET], trial=False)
        self.assertEqual({c['key']: c['set'] for c in r2['cars']}, {c['key']: c['set'] for c in r['cars']})

    def test_skipped_report(self):
        p = taken(PARAGON)['preset']
        b = save()
        r = bp.plan(b, p, [GANADO_AWAY, ITALI_SHARED, '01234567', RHINO])
        away, shared, gone, rhino = r['cars']
        n = len(p['parts']) + (1 if p['finish'] else 0)
        self.assertEqual((away['why'], len(away['skipped'])), ('not_parked', n))
        self.assertTrue(all(x['why'] == 'not_parked' for x in away['skipped']))
        self.assertEqual(shared['why'], 'shared')
        self.assertEqual((gone['why'], {x['why'] for x in gone['skipped']}), ('stale_item', {'stale_item'}))
        self.assertIsNone(rhino['why'])                                          # the Rhino takes the paint at least
        for c in r['cars']:
            for x in c['skipped']:
                self.assertEqual(set(x) >= {'kind', 'slot', 'label', 'part', 'name', 'why'}, True)
                self.assertEqual(x['label'], 'Paint finish' if x['slot'] == 'paint' else gm.LABELS[x['slot']])
        self.assertEqual(r['counts']['skipped'], sum(len(c['skipped']) for c in r['cars']))
        self.assertEqual(json.loads(json.dumps(r)), r)                           # the page gets it as JSON

    def test_a_locked_slot_is_skipped(self):
        p = taken(PARAGON)['preset']
        b = save()
        vs = view(b)
        slot = next(iter(p['parts']))
        v = json.loads(json.dumps(vs))
        target = next(x for x in v['vehicles'] if x.get('key') == PARAGON2)
        target['mods']['slots'][slot]['locked'] = True
        c = bp._plan_car(target, PARAGON2, bp.check(p), frozenset(bp.KINDS))
        self.assertIn((slot, 'locked'), [(x['slot'], x['why']) for x in c['skipped']])
        self.assertNotIn(slot, c['set'])

    def test_the_trial_moves_a_refused_car_to_skipped(self):
        p = taken(PARAGON)['preset']
        b = save()
        real = garage.apply

        def refuse_one(bb, edit):
            if any(m['key'] == PARAGON3 for m in edit.get('mods', []) + edit.get('finishes', [])):
                raise fl.FeatureError('verify_failed')
            return real(bb, edit)
        with mock.patch.object(garage, 'apply', side_effect=refuse_one):
            r = bp.plan(b, p, [PARAGON2, PARAGON3])
        ok, bad = r['cars']
        self.assertTrue(ok['set'] or ok['finish'])
        self.assertEqual((bad['set'], bad['finish'], bad['applied']), ({}, None, []))
        self.assertTrue(bad['skipped'] and {(x['why'], x.get('detail')) for x in bad['skipped']} == {('refused', 'verify_failed')})
        self.assertEqual([m['key'] for m in r['edit'].get('mods', [])], [PARAGON2])

    def test_nothing_applied_leaves_the_save_byte_identical(self):
        b = save()
        p = taken(PARAGON)['preset']
        body = dict(p, finish=None, parts={s: w for s, w in p['parts'].items() if bp.kind(s) == 'part'
                                           and s not in gm.slots(0x2ea68690)})   # parts the Rhino Tank has no slot for
        for pre, keys, kinds in ((p, [PARAGON], None),                          # the car it was taken from
                                 (body, [RHINO], None),                         # nothing of it fits
                                 (p, [GANADO_AWAY, ITALI_SHARED], None),        # cars it can't change
                                 (p, [RHINO], ['tint'])):                       # a kind the preset has nothing of for it
            out, r = bp.apply(b, pre, keys, kinds)
            self.assertIs(out, b)
            self.assertEqual(out, b)
            self.assertIsNone(r['edit'])
            self.assertEqual(r['log'], [])
        with open(SAVE, 'rb') as fh:
            self.assertEqual(fh.read(), b)                                      # the file itself never written

    def test_bad_requests(self):
        p = taken(PARAGON)['preset']
        for keys, kinds in (([], None), ('x', None), ([PARAGON, PARAGON], None), (['zz'], None), ([PARAGON] * 41, None),
                            ([PARAGON], []), ([PARAGON], ['paint']), ([PARAGON], 'colour')):
            with self.assertRaises(fl.FeatureError):
                bp.plan(save(), p, keys, kinds, trial=False)


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='bp160_')
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.store = bp.Store(self.tmp)

    def test_put_list_rename_drop(self):
        self.assertEqual(self.store.all(), [])
        a = preset(id='bp-aaaaaaaaaaaa', name='A', finish='a6efcf0a')
        b = preset(id='bp-bbbbbbbbbbbb', name='B', finish='42d5b274')
        self.store.put(a)
        self.store.put(b)
        self.assertEqual([p['id'] for p in self.store.all()], [b['id'], a['id']])          # newest first
        self.store.put(dict(a, name='A again'))
        self.assertEqual([p['name'] for p in self.store.all()], ['A again', 'B'])
        self.store.rename(b['id'], 'Bee')
        self.assertEqual(self.store.get(b['id'])['name'], 'Bee')
        with self.assertRaises(fl.FeatureError):
            self.store.rename('bp-cccccccccccc', 'x')
        self.store.drop(a['id'])
        self.assertEqual([p['id'] for p in self.store.all()], [b['id']])
        d = json.loads((pathlib.Path(self.tmp) / bp.FILE_NAME).read_text('utf-8'))
        self.assertEqual((d['format'], d['version']), (bp.FORMAT, bp.VERSION))
        self.assertFalse(list(pathlib.Path(self.tmp).glob('*.tmp')))

    def test_cap_and_bad_files(self):
        for i in range(bp.MAX_PRESETS + 5):
            self.store.put(preset(id='bp-%012x' % i, finish='a6efcf0a'))
        self.assertEqual(len(self.store.all()), bp.MAX_PRESETS)
        path = pathlib.Path(self.tmp) / bp.FILE_NAME
        path.write_text('{not json', 'utf-8')
        self.assertEqual(self.store.all(), [])
        path.write_text(json.dumps({'format': bp.FORMAT, 'version': 1, 'presets': [
            preset(finish='a6efcf0a'), {'id': 'bp-0123456789ab'}, preset(parts={'rims': fl.hexid(garage.ADVANCED_TRACKER)})]}), 'utf-8')
        self.assertEqual([p['id'] for p in self.store.all()], ['bp-0123456789ab'])    # the bad ones left out
        with self.assertRaises(fl.FeatureError):
            self.store.put({'id': 'bp-0123456789ab'})


@unittest.skipUnless(HAVE, 'needs a game-written save with parked cars')
class Routes(unittest.TestCase):
    """engine/app.py's /api/garage/buildpresets and /api/garage/buildpreset-preview: the preset in the data folder,
    the save never written."""

    def test_save_preview_delete(self):
        import app
        tmp = tempfile.mkdtemp(prefix='bp160app_')
        self.addCleanup(shutil.rmtree, tmp, True)
        b = save()
        slot = {'file': 'SARC0000'}
        with mock.patch.object(app, 'DATA', pathlib.Path(tmp)), mock.patch.dict(app.STATE, {'session': tmp}), \
                mock.patch.object(app, 'slot_by_file', lambda f: slot if f == 'SARC0000' else None), \
                mock.patch.object(app, 'slot_bytes', lambda s: b):
            self.assertEqual(app.build_presets_list()['presets'], [])
            r = app.build_presets_post('/api/garage/buildpresets', {'action': 'save', 'file': 'SARC0000', 'key': PARAGON, 'name': 'Mine'})
            self.assertEqual(r['saved']['name'], 'Mine')
            self.assertEqual([p['id'] for p in r['presets']], [r['saved']['id']])
            self.assertTrue((pathlib.Path(tmp) / bp.FILE_NAME).exists())
            pv = app.build_presets_post('/api/garage/buildpreset-preview', {'file': 'SARC0000', 'id': r['saved']['id'], 'keys': [PARAGON2]})
            self.assertTrue(pv['experimental'] and pv['tested'] is False and pv['cars'][0]['key'] == PARAGON2)
            self.assertEqual(app.build_presets_post('/api/garage/buildpreset-preview', {'file': 'SARC0000', 'id': 'bp-000000000000', 'keys': [PARAGON2]})['refused'], 'preset_gone')
            self.assertEqual(app.build_presets_post('/api/garage/buildpresets', {'action': 'save', 'file': 'SARC0000', 'key': GANADO_AWAY, 'name': 'x'})['refused'], 'preset_read_only')
            self.assertEqual(app.build_presets_post('/api/garage/buildpresets', {'action': 'delete', 'id': r['saved']['id']})['presets'], [])
            self.assertEqual(app.build_presets_post('/api/garage/buildpresets', {'action': 'nope'})['refused'], 'bad_request')
        with open(SAVE, 'rb') as fh:
            self.assertEqual(fh.read(), b)

    def test_routes_are_wired(self):
        src = (ROOT / 'engine' / 'app.py').read_text('utf-8')
        self.assertIn("if path == '/api/garage/buildpresets':", src)
        self.assertIn("if path in ('/api/garage/buildpresets', '/api/garage/buildpreset-preview'):", src)
        self.assertRegex(src, r"'/api/garage/remove-preview', '/api/garage/recover-preview', '/api/garage/buildpresets',\s+'/api/garage/buildpreset-preview'\) and not xbox_multi")


class Page(unittest.TestCase):
    """ui/app.js's Build presets panel: marked experimental, staged as Mod shop picks with Undo, every string in all 14
    languages, no em dash."""

    @classmethod
    def setUpClass(cls):
        src = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        start = src.index('  // BUILD PRESETS (1.60.0; Discord')
        cls.block = src[start:src.index("if (e.target.open) bpLoad(false); } }, true);", start)]
        cls.src = src

    def strings(self):
        b = self.block
        out = set(re.findall(r"T\('((?:[^'\\]|\\.)*)'\)", b))
        out |= {m.group(1) for m in re.finditer(r"\b\w+: '((?:[^'\\]|\\.)*)'", b) if re.search(r'[a-z] [a-z]', m.group(1))}
        out |= set(re.findall(r"\['\w+', '([^']+)'\]", b))
        out |= set(re.findall(r"const BP_NOTE = '([^']+)'", b))
        out |= {s for s in re.findall(r"<span>([A-Z][^<$]+)</span>", b)}
        out |= set(re.findall(r"T\(P\.list \? '([^']+)' : '([^']+)'\)", b)[0])
        return {s for s in out if re.search('[A-Za-z]{2}', s)}

    def test_wired_and_marked(self):
        self.assertIn('${gaBuildPresets(s)}', self.src)
        self.assertIn("riskTag('experimental')", self.block)
        self.assertIn('gaExpOn(file)', self.block)                      # applying needs Experimental on
        self.assertIn('P.undo', self.block)
        self.assertIn("'/api/garage/buildpreset-preview'", self.block)
        for why in ('not_parked', 'no_record', 'shared', 'layout', 'no_slots', 'paint_layout', 'paint_pns', 'no_slot',
                    'not_offered', 'locked', 'refused', 'stale_item', 'other_model'):
            self.assertRegex(self.block, r'\b%s: ' % why)

    def test_every_string_in_14_languages(self):
        strings = self.strings()
        self.assertGreater(len(strings), 40)
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % code)).read_text('utf-8'))
            missing = sorted(s for s in strings if not d.get(s))
            self.assertEqual(missing, [], code)
            for s in strings:
                self.assertNotIn(chr(0x2014), d[s], (code, s))
                self.assertEqual(sorted(re.findall(r'\{\d+\}', s)), sorted(re.findall(r'\{\d+\}', d[s])), (code, s))
        for s in strings:
            self.assertNotIn(chr(0x2014), s)

    def test_no_em_dash_in_the_engine(self):
        for f in ('engine/buildpreset.py', 'tests/test_buildpreset_160.py'):
            self.assertNotIn(chr(0x2014), (ROOT / f).read_text('utf-8'), f)


if __name__ == '__main__':
    unittest.main()
