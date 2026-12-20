"""The Garage's mod editor (engine/garage.py MODS; 1.51.0, EXPERIMENTAL, not tested on a PS5).

Checked here: the generated tables (garagemods.py: items are the shop's vehiclemod_<part> items, no tracker anywhere);
the evidence the write rests on, read again from the owner's game-written saves (B7a -> B7b: the '70 Ganado's bought
parts went into empty slots, each with its row); the refusals; the write on copies of a real save (a slot's word
swapped in place, the old row out and a new row in, the stock taking word and row out, everything else as it was, the
result read back, applying again a no-op); the mods of an added car; read()'s shape; and the generator's output up
to date when the game data is on this machine."""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import copyedits
import featurelib as fl
import garage
import garagemods as gm
import money

ROOT = pathlib.Path(__file__).resolve().parent.parent
J = garage.J
M32 = 0xffffffff
SAVES = '/home/helm/projects/gta-6-save/research_scratch/features/saves/'
GAME = SAVES + 'A6a'                     # game-written, end of story: a parked '80 Impaler and Chavos XS
B7A, B7B = SAVES + 'B7a', SAVES + 'B7b'  # playthrough B before and after 25 mods on the '70 Ganado
IMPALER, CHAVOS = 0x6d5e8964, 0x958e300a  # record ids in A6a
FREE = '72254fb4:0'                      # a free spot in A6a
GAMEDATA = '/home/helm/sandbox/gamefiles/'
HAVE = {p: os.path.exists(p) for p in (GAME, B7A, B7B)}


def model_of(name):
    return next(m['hash'] for m in garage.MODELS.values() if m['name'] == name)


def view(b):
    s = fl.Save(b)
    return garage._view(s.text(garage.SEC_INV)), fl.payload(s.text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]


def changed_sections(a, b):
    sa, sb = fl.Save(a), fl.Save(b)
    ta, tb = {e[0]: t for e, t in zip(sa.ents, sa.secs)}, {e[0]: t for e, t in zip(sb.ents, sb.secs)}
    return {k for k in set(ta) | set(tb) if ta.get(k) != tb.get(k)}


def car(b, key):
    return next(c for c in garage.read(b)['vehicles'] if c['key'] == fl.hexid(key))


class Tables(unittest.TestCase):
    def test_items_are_the_shops_vehiclemod_items(self):
        for name in ('ganado_bumf_01', 'ganado_bumr_01', 'ganado_splitter_01', 'impaler6_bumf_01', 'rim_uni_10_suv_013'):
            self.assertEqual(gm.ITEM[J(name)], J('vehiclemod_' + name), name)

    def test_no_tracker_or_marker_anywhere(self):
        bad = set(garage.TRACKER_WORDS) | set(garage.TRACKER_ITEMS) | {0x41c9fac3, J('null')}
        for mh, slots in gm.MODS.items():
            for s, (opts, stock, _n) in slots.items():
                self.assertFalse(set(gm.words(opts)) & bad, (mh, s))
                self.assertFalse(set(gm.words(stock)) & bad, (mh, s))
                self.assertTrue(set(gm.words(stock)) <= set(gm.words(opts)), (mh, s))
        self.assertFalse(set(gm.ITEM) & bad or set(gm.ITEM.values()) & bad or set(gm.LOOSE_SLOT) & bad)

    def test_slots(self):
        self.assertEqual([J(s) for s in ('bumper_f', 'bumper_r', 'spoiler', 'bonnet', 'exhaust', 'livery', 'rims', 'splitter',
                                         'roof_attachments', 'aerials')],
                         [0xe7a4b1f5, 0x8d48fd33, 0x8cb81681, 0x659da09b, 0x80116e55, 0x805d8f10, 0x5fbd8e4d, 0x473ddc0c,
                          0xff4fb4a6, 0xee6777a4])
        self.assertEqual(set(gm.LABELS), {s for s, _ in gm.SLOTS})
        for _s, lab in gm.SLOTS:
            self.assertNotIn('\u2014', lab)
        # the '19 Buffalo's police livery (its configuration 3) is a livery-slot part
        self.assertIn(0x888559ca, gm.slots(model_of('buffalo6'))['livery']['options'])

    @unittest.skipUnless(os.path.exists(GAMEDATA + 'work/itemdb/catalog_sp.json'), "the game's data isn't on this machine")
    def test_generator_up_to_date(self):
        v = GAMEDATA + 'out/vehicles/vehicles/'
        r = subprocess.run([sys.executable, '-I', str(ROOT / 'tools' / 'gen_garagemods.py'), v + 'vehicles.json',
                            v + 'liveries.json', GAMEDATA + 'work/itemdb/catalog_sp.json',
                            GAMEDATA + 'out/text/data.rpf/data/lang/american_final.rpf', '--check'],
                           capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), 'up to date', r.stderr)


@unittest.skipUnless(HAVE[B7A] and HAVE[B7B], "the owner's playthrough B saves aren't on this machine")
class Evidence(unittest.TestCase):
    """B7a -> B7b, game only: the Ganado's bought body parts went into slots that were empty (the stock), each with
    the shop's row under the car; its rims were swapped. One word per slot before and after."""
    def ganado(self, path):
        v, recs = view(open(path, 'rb').read())
        r = next(r for r in v['vehicles'] if r['item'] == garage.MODELS[model_of('ganado')]['item'])
        raw = garage._record_raw(next(x for x in recs if x[garage.K_REC_ID] & M32 == r['cols'][garage.V_KEY] & M32))
        return garage._slot_words(model_of('ganado'), garage.record_words(raw)), v['kids'].get(r['guid'], [])

    def test_bought_parts(self):
        before, kids_a = self.ganado(B7A)
        after, kids_b = self.ganado(B7B)
        bought = {'bumper_f': J('ganado_bumf_01'), 'bumper_r': J('ganado_bumr_01'), 'splitter': J('ganado_splitter_01'),
                  'bonnet': 0xfcd0f37d, 'exhaust': 0xd888195c, 'intakes': 0x3f3539c7, 'roof_attachments': 0x0723ab1a}
        for slot, word in bought.items():
            self.assertEqual(before[slot], [], slot)
            self.assertEqual(after[slot], [word], slot)
            sh = J('slotid_vmod_ganado_base_%s' % slot)
            self.assertEqual([k['item'] for k in kids_a if k['slot'] == sh], [])
            self.assertEqual([k['item'] for k in kids_b if k['slot'] == sh], [gm.ITEM[word]])
        self.assertEqual(before['rims'], [0x73c57f61])          # rim_muscle_005 ...
        self.assertEqual(after['rims'], [0x12f6d8ce])           # ... replaced
        for ws in list(before.values()) + list(after.values()):
            self.assertLessEqual(len(ws), 1)


@unittest.skipUnless(HAVE[GAME], 'the game-written save A6a is not on this machine')
class OnARealSave(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix='sg-mods-')
        p = os.path.join(cls.tmp, 'A6a')
        shutil.copyfile(GAME, p)
        cls.b = open(p, 'rb').read()
        cls.imp = car(cls.b, IMPALER)
        cls.cat = {x['slot']: x for x in garage.mod_catalogue([cls.imp['model']])['models'][cls.imp['model']]}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def refused(self, choice, code):
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(self.b, choice)
        self.assertEqual(str(e.exception), code)

    def mods(self, key, set_, exp=True):
        return {'mods': [{'key': fl.hexid(key), 'set': set_}], 'experimental': exp}

    def test_read_shape(self):
        r = garage.read(self.b)
        self.assertTrue(self.imp['modEdit'])
        self.assertIsNone(self.imp['modWhy'])
        self.assertEqual(self.imp['mods']['slots']['bumper_f'], {'part': '3260d199', 'item': '64b218ac', 'locked': False})
        self.assertIsNone(self.imp['mods']['slots']['bonnet']['part'])
        self.assertFalse(set(self.imp['mods']['words']) & {fl.hexid(w) for w in garage.TRACKER_WORDS})
        self.assertEqual(r['mods']['experimental'], True)
        self.assertEqual(r['mods']['tested'], False)
        self.assertIn('not tested on a PS5', r['mods']['note'])
        self.assertIn(self.imp['model'], r['mods']['models'])
        self.assertIn(fl.hexid(model_of('buffalo6')), r['mods']['addModels'])
        self.assertEqual(set(r['mods']['models'][self.imp['model']][0]), {'slot', 'hash', 'label', 'stock', 'options', 'nullable',
                                                                         'new', 'model3d'})
        baller = next(c for c in r['vehicles'] if c['key'] == '190407df')
        # PR #329: a character's personal car (not in a garage spot) takes mods too, from its own record
        self.assertEqual((baller['modEdit'], baller['modWhy']), (True, None))
        self.assertTrue(baller['mods']['words'])

    def test_refusals(self):
        other = [o for o in self.cat['bumper_f']['options'] if o != '3260d199'][0]
        self.refused(self.mods(IMPALER, {'bumper_f': other}, exp=False), 'experimental_only')
        self.refused(self.mods(IMPALER, {'bumper_f': '3a402c7e'}), 'mod_tracker')
        self.refused(self.mods(IMPALER, {'bumper_f': 'bcd8a25f'}), 'mod_tracker')
        self.refused(self.mods(IMPALER, {'bumper_f': self.cat['bumper_r']['options'][0]}), 'mod_wrong_slot')
        self.refused(self.mods(IMPALER, {'skirts': None}), 'mod_wrong_slot')            # the Impaler has no skirts slot
        self.refused(self.mods(IMPALER, {'bumper_f': '12345678'}), 'mod_unknown_part')
        self.refused(self.mods(IMPALER, {'bumper_f': 'nothex'}), 'mod_unknown_part')
        self.refused(self.mods(IMPALER, [['bumper_f', None], ['e7a4b1f5', None]]), 'mod_slot_twice')
        self.refused(self.mods(IMPALER, {'rims': None}), 'mod_no_stock')
        self.refused(self.mods(IMPALER, {'chassis': None}), 'mod_unknown_slot')
        self.refused(self.mods(IMPALER, {}), 'bad_request')
        # the Baller ST-D isn't parked: since PR #329 it is a personal car whose mods can be changed (no refusal here)
        self.refused(self.mods(0x11111111, {'bumper_f': None}), 'stale_item')
        self.refused({'mods': [{'key': fl.hexid(IMPALER), 'set': {'bumper_f': None}, 'x': 1}], 'experimental': True}, 'bad_request')

    def test_swap_a_part(self):
        other = [o for o in self.cat['bumper_f']['options'] if o != '3260d199'][0]
        v0, recs0 = view(self.b)
        out, log = garage.apply(self.b, self.mods(IMPALER, {'bumper_f': other}))
        self.assertEqual(changed_sections(self.b, out), {money.SEC_INV, garage.SEC_VEH})
        self.assertEqual(len(log), 1)
        self.assertEqual((log[0]['step'], log[0]['experimental'], log[0]['tested'], log[0]['mods']), ('mods', True, False, {'bumper_f': other}))
        v1, recs1 = view(out)
        # the record: the word swapped in place, the same length, every other word and byte as it was
        idx = next(i for i, r in enumerate(recs0) if r[garage.K_REC_ID] & M32 == IMPALER)
        a, b = garage._record_raw(recs0[idx]), garage._record_raw(recs1[idx])
        wa, wb = garage.record_words(a), garage.record_words(b)
        diff = [i for i, (x, y) in enumerate(zip(wa, wb)) if x != y]
        self.assertEqual(len(wa), len(wb))
        self.assertEqual([(wa[i], wb[i]) for i in diff], [(0x3260d199, int(other, 16))])
        self.assertEqual(len(a), len(b))
        self.assertEqual([i for i in range(len(a)) if a[i] != b[i]], list(range(42 + 4 * diff[0], 46 + 4 * diff[0])))
        self.assertEqual([r for i, r in enumerate(recs0) if i != idx], [r for i, r in enumerate(recs1) if i != idx])
        # the rows: the old bumper row gone, a new one with the new part's item (a fresh GUID), the rest as they were
        r = next(r for r in v0['vehicles'] if r['cols'][garage.V_KEY] & M32 == IMPALER)
        sh = J('slotid_vmod_impaler6_base_bumper_f')
        k0 = {(k['guid'], k['item'], k['slot']) for k in v0['kids'][r['guid']]}
        k1 = {(k['guid'], k['item'], k['slot']) for k in v1['kids'][r['guid']]}
        (old,) = k0 - k1
        (new,) = k1 - k0
        self.assertEqual(old[1:], (0x64b218ac, sh))
        self.assertEqual(new[1:], (gm.ITEM[int(other, 16)], sh))
        self.assertNotIn(new[0], {k['guid'] for k in v0['rows']})
        self.assertEqual(len(v1['rows']), len(v0['rows']))
        self.assertEqual(car(out, IMPALER)['mods']['slots']['bumper_f']['part'], other)
        # applying again changes nothing
        out2, log2 = garage.apply(out, self.mods(IMPALER, {'bumper_f': other}))
        self.assertEqual((out2, log2), (out, []))

    def test_stock_and_a_new_slot(self):
        bonnet = self.cat['bonnet']['options'][0]
        out, log = garage.apply(self.b, self.mods(IMPALER, {'exhaust': None, 'bonnet': bonnet}))
        v0, recs0 = view(self.b)
        v1, recs1 = view(out)
        idx = next(i for i, r in enumerate(recs0) if r[garage.K_REC_ID] & M32 == IMPALER)
        wa = list(garage.record_words(garage._record_raw(recs0[idx])))
        wb = list(garage.record_words(garage._record_raw(recs1[idx])))
        want = [w for w in wa if w != 0x7228ca5d] + [int(bonnet, 16)]
        self.assertEqual(wb, want)
        c = car(out, IMPALER)['mods']['slots']
        self.assertEqual((c['exhaust']['part'], c['exhaust']['item']), (None, None))
        self.assertEqual(c['bonnet']['part'], bonnet)
        self.assertEqual(c['bonnet']['item'], fl.hexid(gm.ITEM[int(bonnet, 16)]) if int(bonnet, 16) in gm.ITEM else None)
        self.assertEqual(log[0]['rows']['removed'], 1)
        # and back to the stock, the save's own bytes for the record
        out2, _ = garage.apply(out, self.mods(IMPALER, {'bonnet': None}))
        self.assertIsNone(car(out2, IMPALER)['mods']['slots']['bonnet']['part'])

    def test_two_cars_at_once(self):
        ch = garage.mod_catalogue([car(self.b, CHAVOS)['model']])['models']
        spoiler = next(x for x in list(ch.values())[0] if x['slot'] == 'spoiler')['options'][0]
        out, log = garage.apply(self.b, {'mods': [{'key': fl.hexid(IMPALER), 'set': {'bumper_r': None}},
                                                  {'key': fl.hexid(CHAVOS), 'set': {'spoiler': spoiler}}], 'experimental': True})
        self.assertEqual([x['key'] for x in log], [fl.hexid(IMPALER), fl.hexid(CHAVOS)])
        self.assertEqual(car(out, CHAVOS)['mods']['slots']['spoiler']['part'], spoiler)
        self.assertIsNone(car(out, IMPALER)['mods']['slots']['bumper_r']['part'])
        self.assertEqual(car(out, CHAVOS)['plate'], car(self.b, CHAVOS)['plate'])

    def test_an_added_car(self):
        m = fl.hexid(model_of('buffalo6'))
        cat = {x['slot']: x for x in garage.mod_catalogue([m])['models'][m]}
        bf = cat['bumper_f']['options'][0]
        add = {'model': m, 'spot': FREE, 'mods': {'bumper_f': bf, 'livery': '888559ca'}}
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(self.b, {'add': [add]})
        self.assertEqual(str(e.exception), 'experimental_only')
        for bad, code in ((dict(add, record='none'), 'bad_request'), (dict(add, mods={'bumper_f': '3a402c7e'}), 'mod_tracker'),
                          (dict(add, mods={'bumper_f': cat['bumper_r']['options'][0]}), 'mod_wrong_slot')):
            with self.assertRaises(fl.FeatureError) as e:
                garage.apply(self.b, {'add': [bad], 'experimental': True})
            self.assertEqual(str(e.exception), code)
        plain, _ = garage.apply(self.b, {'add': [{'model': m, 'spot': FREE}], 'experimental': True})
        out, log = garage.apply(self.b, {'add': [add], 'experimental': True})
        self.assertEqual(next(x for x in log if x.get('step') == 'vehicle')['mods'], {'bumper_f': bf, 'livery': '888559ca'})
        c = next(c for c in garage.read(out)['vehicles'] if c['spotId'] == FREE)
        self.assertTrue(c['modEdit'])
        self.assertEqual(c['mods']['slots']['bumper_f']['part'], bf)
        self.assertEqual(c['mods']['slots']['livery'], {'part': '888559ca', 'item': None, 'locked': False})
        self.assertEqual(c['mods']['slots']['bumper_f']['item'], fl.hexid(gm.ITEM[int(bf, 16)]))
        self.assertIsNone(c['trackerKind'])
        p = next(c for c in garage.read(plain)['vehicles'] if c['spotId'] == FREE)
        self.assertEqual(set(c['mods']['words']) - set(p['mods']['words']), {bf, '888559ca'})
        v1, _ = view(out)
        r = next(r for r in v1['vehicles'] if fl.hexid(r['cols'][garage.V_KEY]) == c['key'])
        self.assertFalse(any(k['item'] in garage.TRACKER_ITEMS for k in v1['kids'][r['guid']]))


class Requests(unittest.TestCase):
    def test_choice(self):
        req = garage._choice({'mods': [{'key': '6d5e8964', 'set': {'E7A4B1F5': None, 'spoiler': '0x0000abcd'}}], 'experimental': True})
        self.assertEqual(req['mods'], [{'key': IMPALER, 'set': [('bumper_f', None), ('spoiler', 0xabcd)]}])
        with self.assertRaises(fl.FeatureError) as e:
            garage._choice({'mods': [{'key': '6d5e8964', 'set': {'bumper_f': None}}]})
        self.assertEqual(str(e.exception), 'experimental_only')
        with self.assertRaises(fl.FeatureError) as e:
            garage._choice({'mods': [{'key': '6d5e8964', 'set': {'bumper_f': None}}, {'key': '6D5E8964', 'set': {'bumper_r': None}}],
                            'experimental': True})
        self.assertEqual(str(e.exception), 'bad_request')
        self.assertEqual(copyedits.count({'garage': {'mods': [{'key': '6d5e8964', 'set': {'bumper_f': None, 'spoiler': None}}]}}), 2)

    def test_catalogue(self):
        out = garage.mod_catalogue(['36f2d2cf', 'nonsense', 'ffffffff'])
        self.assertEqual(list(out['models']), ['36f2d2cf'])
        self.assertEqual(out['models']['36f2d2cf'][0]['slot'], 'bumper_f')
        self.assertEqual(out['models']['36f2d2cf'][0]['hash'], 'e7a4b1f5')


if __name__ == '__main__':
    unittest.main()
