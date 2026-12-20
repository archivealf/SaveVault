# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""truckcode-160 (Discord thread 1581380635505991810, "Weaponized monster truck (needs fixing)", 12 Dec 2026): a '20
Marshall monster truck shared as a code, with an APC turret in its bed and a camo livery in the game's screenshot.
Every reply that imported it got the truck without the weapons and the livery. The code is a fixture here, as posted
(public in the thread, a space and all).

- The code holds the Marshall's whole record as Share read it: 139 part words and 23 rows. Not the APC's turret
  (07b616d2, the APC's one turret option, garagearmed's weapon mount) and no livery at all: the livery slot is empty.
  An import writes every word and row of it, so nothing was dropped on the way in.
- Why the code lacked them: Share read the save as it was opened, and the page keeps every Garage edit (a Studio merge,
  a livery, a part) in its draft, applied to that original on each Save. A car changed in Save Garage was shared
  without the changes. Share now sends the page's Garage edit and vehicleshare.share() exports each car as that edit
  leaves it ('withEdits'), or says why it couldn't ('editsLeftOut').
- A code with another model's body part (Parts from other cars, the Studio's Merge) was refused whole on import
  (share_wrong_part). It goes in now where the model has that slot, and is left out where it doesn't, with how many
  and which slots on the import card (notes) and in the import's log ('skipped')."""
import json
import pathlib
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'engine'))
import featurelib as fl  # noqa: E402
import garage as g  # noqa: E402
import garagemods as gm  # noqa: E402
import savedit  # noqa: E402
import vehicleshare as vs  # noqa: E402
import test_vehicle_share as tv  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = ROOT / 'ui' / 'app.js'
MARSHALL = '49863e9c'
APC_TURRET = '07b616d2'

# the code as posted in the thread (with the space the chat left in it)
CODE = ('SGV2-2KyW1nuwELq4J8izvey3KARyfUHBt0beJdsfIu5BjgePOMkdwhhC8ZsYviU0zg8rHd7wg6Lhncj4YogqxJajakRWXZig05rPZVONfs5y0Z2w'
        'PcDRhPapW79wbihTVWLZ3BZ0yFTM8cmHCrDYrF31kfvWCHUBefFcqFGZF5j6KH9rQE2dC0PQ2 FveIHudfACDpU7gJJqCBvQ9qADdlcZ0qSR1S'
        'vsZOPW8WuvExkAOnpKvrPhb63yKLAK8rvrPsgX5fQLewQXHxQH0N4EfKOT5j4kA23VTllMFWZhh8BRUhw4CyOtULdRvCxD1rpa6tarwfzUCnSL'
        'yqoi9A1o5iD17PKY1aqxdStZgCeFIw9v9KEmWaqWykGCwjoJbEUC16bDycA27OAkTcL2CBU83FyS')
KEY = '00001001'


def a_livery_of_another_model(mh):
    """A livery word that is another model's and not one the shop shares (vehicleshare.notes: livery_other)."""
    lo, loose = vs._livery_owners(), vs._loose_liveries()
    return next('%08x' % w for w, o in sorted(lo.items()) if o and mh not in o and w not in loose)


def merge_edit(*words):
    """The Studio's Merge of parts from other cars on the Chavos XS at key 1001, as the page's Save sends it."""
    return {'mmSwaps': [{'key': KEY, 'put': list(words), 'drop': []}]}


class TheThreadsCode(unittest.TestCase):
    def test_what_the_code_holds(self):
        car = vs.decode(CODE)
        self.assertEqual(car['model'], MARSHALL)
        self.assertEqual((len(car['words']), len(car['rows'])), (139, 23))
        self.assertEqual(vs.catalogue_check(car)['label'], "'20 Marshall")
        self.assertNotIn(APC_TURRET, car['words'])
        mh = int(MARSHALL, 16)
        slots = g._slot_words(mh, [int(x, 16) for x in car['words']])
        self.assertEqual(slots['livery'], [])                                     # no livery in it at all
        self.assertFalse(set(int(x, 16) for x in car['words']) & set(vs._livery_owners()))
        self.assertEqual(vs.notes(car), [])

    def test_an_import_writes_every_word_and_row(self):
        car = vs.decode(CODE)
        b = tv.car_save()
        spot = next(s['id'] for s in g.read(b)['spots'] if s['free'])
        p = vs.preview(b, car, {'spot': spot})
        self.assertIsNone(p['refused'])
        self.assertIn('log', p['trial'])
        self.assertEqual(p['check']['skipped'], [])
        out, log = savedit.apply(b, {'garage': {'shared': [{'code': CODE, 'spot': spot}], 'experimental': True}})
        step = next(e for e in log if e.get('step') == 'shared')
        self.assertEqual(step['skipped'], [])
        back = vs.export(out, step['key'], parking=True)['car']
        self.assertEqual(back['words'], car['words'])
        self.assertEqual(back['rows'][:len(car['rows'])], car['rows'])


class ShareWhatThePageShows(unittest.TestCase):
    def setUp(self):
        self.b = tv.car_save()
        self.livery = a_livery_of_another_model(tv.H['chavosxs'])

    def test_the_merged_turret_and_livery_are_in_the_code(self):
        saved = vs.export(self.b, KEY)['car']
        self.assertNotIn(APC_TURRET, saved['words'])
        r = vs.share(self.b, [KEY], merge_edit(APC_TURRET, self.livery))
        self.assertEqual(r['edits'], 'applied')
        x = r['cars'][0]
        self.assertTrue(x['withEdits'])
        self.assertNotIn('editsLeftOut', x)
        self.assertIn(APC_TURRET, x['car']['words'])
        self.assertIn(self.livery, x['car']['words'])
        car = vs.decode(x['code'])
        self.assertEqual(car, x['car'])
        # and they go in with the import, into another save, word for word
        other, _ = g.apply(tv.car_save(), {'remove': [KEY]})
        out, log = g.apply(other, {'shared': [{'code': x['code']}], 'experimental': True})
        step = next(e for e in log if e.get('step') == 'shared')
        back = vs.export(out, step['key'], parking=True)['car']
        self.assertEqual(back['words'], car['words'])
        self.assertEqual([n['kind'] for n in vs.notes(car)], ['livery_other'])

    def test_no_edit_and_an_edit_of_another_car(self):
        saved = vs.export(self.b, KEY)
        r = vs.share(self.b, [KEY])
        self.assertIsNone(r['edits'])
        self.assertEqual(r['cars'][0]['car'], saved['car'])
        self.assertNotIn('withEdits', r['cars'][0])
        other = {'mmSwaps': [{'key': '00001002', 'put': [APC_TURRET], 'drop': []}]}
        r = vs.share(self.b, [KEY], other)
        self.assertEqual(r['edits'], 'applied')
        self.assertEqual(r['cars'][0]['car'], saved['car'])
        self.assertNotIn('withEdits', r['cars'][0])

    def test_an_edit_that_cant_be_applied_leaves_the_car_as_saved(self):
        saved = vs.export(self.b, KEY)['car']
        r = vs.share(self.b, [KEY], {'mods': [{'key': KEY, 'set': {}}]})
        self.assertEqual(r['edits'], 'bad_request')
        self.assertEqual(r['cars'][0]['editsLeftOut'], 'bad_request')
        self.assertEqual(r['cars'][0]['car'], saved)
        r = vs.share(self.b, [KEY], {'remove': [KEY]})                         # the edit takes the car out
        self.assertEqual(r['edits'], 'applied')
        self.assertEqual(r['cars'][0]['editsLeftOut'], 'stale_item')
        self.assertEqual(r['cars'][0]['car'], saved)
        with self.assertRaises(fl.FeatureError):                                 # no such car, edit or not
            vs.share(self.b, ['0000dead'], merge_edit(APC_TURRET))

    def test_the_api_takes_the_pages_edit(self):
        import tempfile
        import app
        import test_api_guards as ag
        with tempfile.TemporaryDirectory() as tmp:
            (pathlib.Path(tmp) / 'SARC0001').write_bytes(self.b)
            slot = {'file': ag.SLOT, 'inner': 'SARC0001', 'dir': tmp, 'modified': False}
            state = {'console': ag.CONSOLE, 'session': tmp, 'slots': [slot], 'localEdit': False}
            app.CACHE.clear()
            with patch.dict(app.STATE, state):
                _, out = ag.request('POST', '/api/garage/share', {'file': ag.SLOT, 'key': KEY, 'garage': merge_edit(APC_TURRET)})
                self.assertEqual(out['edits'], 'applied')
                self.assertTrue(out['cars'][0]['withEdits'])
                self.assertIn(APC_TURRET, vs.decode(out['cars'][0]['code'])['words'])
                self.assertIn(APC_TURRET, vs.parse_file(out['file'])[0]['words'])
                _, out = ag.request('POST', '/api/garage/share', {'file': ag.SLOT, 'key': KEY})
                self.assertIsNone(out['edits'])
                self.assertNotIn(APC_TURRET, vs.decode(out['cars'][0]['code'])['words'])
                _, out = ag.request('POST', '/api/garage/share', {'file': ag.SLOT, 'key': KEY, 'garage': ['x']})
                self.assertEqual(out['refused'], 'bad_request')

    def test_the_page_sends_its_edit(self):
        js = UI.read_text('utf-8')
        i = js.index("if (a === 'vsh-copy' || a === 'vsh-file' || a === 'vsh-all') {")
        body = js[i:js.index("if (a === 'vsh-read')", i)]
        self.assertIn('gaEdit(g)', body)
        self.assertIn('garage: edit', body)
        self.assertIn('editsLeftOut', body)
        self.assertIn('withEdits', body)


class PartsFromOtherCarsInACode(unittest.TestCase):
    def setUp(self):
        self.b = tv.car_save()
        self.mh = tv.H['chavosxs']
        mine, own = gm.slots(self.mh), vs._own_words(self.mh)
        owners, where = vs._body_index()
        others = [w for w in sorted(owners) if self.mh not in owners[w] and w not in own]
        self.kept = next('%08x' % w for w in others if any(s in mine for s in where[w]))
        self.left = next('%08x' % w for w in others if not any(s in mine for s in where[w]))
        self.left_slot = gm.LABELS[sorted(where[int(self.left, 16)])[0]]
        x = vs.export(self.b, KEY)['car']
        self.car = dict(x, words=x['words'] + [self.kept, self.left])

    def test_kept_where_the_model_has_the_slot_left_out_where_it_doesnt(self):
        chk = vs.catalogue_check(self.car)
        self.assertEqual(chk['otherParts'], 1)
        self.assertEqual([s['word'] for s in chk['skipped']], [self.left])
        self.assertEqual(chk['skipped'][0]['why'], 'no_slot')
        kinds = {n['kind']: n for n in vs.notes(self.car)}
        self.assertEqual(kinds['parts_other']['count'], 1)
        self.assertEqual(kinds['parts_skipped']['count'], 1)
        self.assertEqual(kinds['parts_skipped']['slots'], [self.left_slot])
        self.assertEqual(kinds['parts_skipped']['words'], [self.left])

    def test_the_import_says_what_it_left_out(self):
        b0, _ = g.apply(self.b, {'remove': [KEY]})
        p = vs.preview(b0, self.car, {'spot': next(s['id'] for s in g.read(b0)['spots'] if s['free'])})
        self.assertIsNone(p['refused'])
        self.assertIn('log', p['trial'])
        out, log = g.apply(b0, {'shared': [{'car': self.car}], 'experimental': True})
        step = next(e for e in log if e.get('step') == 'shared')
        self.assertEqual(step['skipped'], [{'word': self.left, 'slot': p['check']['skipped'][0]['slot'], 'why': 'no_slot'}])
        self.assertIn('1 part from other cars left out, this model has no %s' % self.left_slot.lower(), step['label'])
        back = vs.export(out, step['key'], parking=True)['car']['words']
        self.assertIn(self.kept, back)
        self.assertNotIn(self.left, back)
        self.assertEqual(back, [w for w in self.car['words'] if w != self.left])
        again, _ = g.apply(out, {'shared': [{'car': self.car, 'spot': step['spot']}], 'experimental': True})
        self.assertEqual(again, out)                                             # the same import again: no change

    def test_another_models_row_is_still_refused(self):
        other_slot = '%08x' % (g.J('slotid_vmod_comet7_base_bumper_f') & 0xffffffff)
        car = dict(self.car, rows=self.car['rows'] + [['00000077', other_slot, False, 1]])
        with self.assertRaises(fl.FeatureError) as cm:
            vs.catalogue_check(car)
        self.assertEqual(str(cm.exception), 'share_wrong_part')


class Strings(unittest.TestCase):
    KEYS = ('Your changes in Save Garage couldn’t be added to it, so it is the car as the save holds it. Save shows which '
            'change is refused.',
            'Your changes take this car out of its garage spot, so it is the car as the save holds it.',
            'It has your changes to this car in Save Garage.',
            'Parts from other cars:', 'They go in exactly as they were shared, but the game may not show a part made for '
            'another car.', 'Left out:', 'part from another car', 'parts from other cars',
            'This car has no place for them: the game has no such slot on this model.',
            'This car has a mod row of another model. The code may be damaged, or made for another car.',
            'A shared car has a mod row of another model, so it wasn’t added.')

    def test_in_all_14_languages(self):
        app = UI.read_text('utf-8')
        for k in self.KEYS:
            self.assertIn("'%s'" % k, app)
            self.assertNotIn('\u2014', k)
        for lang in ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW'):
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % lang)).read_text('utf-8'))
            for k in self.KEYS:
                self.assertTrue(d.get(k), (lang, k[:40]))
                self.assertNotIn('\u2014', d[k])


if __name__ == '__main__':
    unittest.main()
