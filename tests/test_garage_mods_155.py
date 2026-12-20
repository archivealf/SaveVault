"""The Garage mod editor's 1.55.0 slots (engine/garage.py MODS, 1.55.0 SLOTS; EXPERIMENTAL, not tested on a PS5).

Checked here: the generated tables (the shop's shared rims by wheel family, wheel size, plate design, frame and position,
the part finishes, headlight tint, exhaust flames, engine stages by family, transmission levels and boost; each option's
item the shop's vehiclemod_<word name> item; factory paint, paint finish, Pay'n'Spray paint, window tint, the chassis
respray and the roof colour left out); the shape the write rests on, read again from a game-written save (every new
slot's word in the record has the shop's row under the car); the refusals; a round trip on a copy of a real save (every
new slot set at once, the result read back word by word and row by row, applied again a no-op, back to the stock); the
new slots on an added car; and read()'s names and wheel types for the page."""
import os
import pathlib
import shutil
import sys
import tempfile
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import featurelib as fl
import garage
import garagemods as gm
import money
import vehicleshare

J = garage.J
M32 = 0xffffffff
SAVES = '/home/helm/projects/gta-6-save/research_scratch/features/saves/'
GAME = SAVES + 'A6a'                     # game-written, end of story: a parked Comet S2, '80 Impaler, Chavos XS, '72 Tulip
COMET, TULIP = 0xf01edcde, 0xa4cfd1e1    # record ids in A6a
FREE = '72254fb4:0'                      # a free spot in A6a
HAVE = os.path.exists(GAME)


def view(b):
    s = fl.Save(b)
    return garage._view(s.text(garage.SEC_INV)), fl.payload(s.text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]


def car(b, key):
    return next(c for c in garage.read(b)['vehicles'] if c['key'] == fl.hexid(key))


def named(mh, slot, name):
    return next(w for w in gm.slots(mh)[slot]['options'] if gm.NAME.get(w) == name)


class Tables(unittest.TestCase):
    def test_new_slots(self):
        labels = dict(gm.SLOTS)
        for s in ('wheel_rim_size', 'plate_front_rear', 'plate_base', 'plate_position', 'respray_ext_bumper_f',
                  'respray_ext_bumper_r', 'respray_ext_bonnet', 'respray_ext_mirrors', 'respray_ext_trim1', 'respray_ext_roof',
                  'respray_ext_spoiler_body', 'respray_ext_bedliner', 'respray_eng_exh_tips', 'respray_int_stitching',
                  'respray_wheel_brake_caliper', 'light_tint_front', 'exhaust_vfx', 'engine', 'transmission', 'boost'):
            self.assertIn(s, labels)
            self.assertIn(s, gm.NEW)
        for _s, lab in gm.SLOTS:
            self.assertNotIn('—', lab)
        # left out: where the colour is held isn't proven (row without a word), or the shape isn't the game's
        # (1.57.0 offers induction, test_garage_mods_157.py)
        for s in ('manufacturer_paint', 'manufacturer_paint_type', 'paynspray_paint', 'manufacturer_window_tints',
                  'respray_chs_frame', 'respray_ext_roof_colour', 'brakediscs', 'tracker'):
            self.assertNotIn(s, labels)
        self.assertTrue(set(gm.NOT_3D) <= set(gm.NEW))
        self.assertNotIn('plate_front_rear', gm.NOT_3D)
        self.assertTrue(set(gm.SHARED) <= vehicleshare.SHARED_SLOTS)

    def test_items_are_the_shops(self):
        # the item of each new option is joaat('vehiclemod_' + the word's name), as for the parts before
        for name in ['cmn_statmod_transmission%d' % k for k in (1, 2, 3)] + ['nitrous_boost_basic'] + \
                ['cmn_statmod_rim_size_increase_%02d' % k for k in range(10)] + \
                ['%s_statmod_engine%d' % (f, k) for f in ('hiend', 'sport', 'street', 'muscle', 'retro', 'offroad') for k in (1, 2, 3, 4)]:
            self.assertEqual(gm.ITEM[J(name)], J('vehiclemod_' + name), name)
        self.assertEqual(gm.ITEM[0x1b6f6504], 0xc9a48bc7)                 # KERS Boost
        self.assertEqual(gm.NAME[0x1b6f6504], 'KERS Boost')
        self.assertEqual(gm.ITEM[J('rim_uni_10_suv_013')], J('vehiclemod_rim_uni_10_suv_013'))

    def test_engine_by_family(self):
        stages = ['Engine Upgrade Stage %d' % k for k in (1, 2, 3, 4)]
        # the Coquette D10's configurations use the hiend stages: all four of the family are offered, nothing else
        e = gm.slots(J('coquette4'))['engine']
        self.assertEqual(set(e['options']), {J('hiend_statmod_engine%d' % k) for k in (1, 2, 3, 4)})
        self.assertEqual(sorted(gm.NAME[w] for w in e['options']), stages)
        # the '70 Ganado's configurations name none (cmn only), a game-written save showed its retro stage 1
        self.assertEqual(set(gm.slots(J('ganado'))['engine']['options']), {J('retro_statmod_engine%d' % k) for k in (1, 2, 3, 4)})
        # the bikes' family, by their configurations
        self.assertEqual(set(gm.slots(J('sanchez'))['engine']['options']), {0xd11fcc53, 0xdf3a6888, 0x78871b1f, 0x86e837e1})
        # a model whose family isn't known has no engine slot ('72 Tulip: cmn only)
        self.assertNotIn('engine', gm.slots(J('tulip')))
        # every engine word is recognised in the record, offered or not
        for w in (J('cmn_statmod_engine3'), J('cmn_statmod_motor1'), J('donk_statmod_engine4')):
            self.assertEqual(gm.LOOSE_SLOT[w], 'engine')

    def test_rims_by_wheel_family(self):
        rims = gm.slots(J('ganado'))['rims']['options']
        self.assertGreater(len(rims), 400)
        types = {gm.GROUP.get(w) for w in rims}
        self.assertTrue({'muscle', 'donk', 'highend', 'lowrider', 'race', 'street', 'offroad', 'hotrod'} <= types)
        self.assertFalse(any(t and t.startswith('motorbike') for t in types))
        self.assertNotIn('serv911', types)
        bike = gm.slots(J('sanchez'))['rims']['options']
        self.assertTrue(all((gm.GROUP.get(w) or '').startswith('motorbike') for w in bike))
        # "Classic Muscle Fives", a shared rim a game-written '70 Ganado wears that its own data doesn't list
        self.assertIn('Classic Muscle Fives', {gm.NAME.get(w) for w in rims})

    def test_shop_slots(self):
        sizes = gm.slots(J('ganado'))['wheel_rim_size']['options']
        self.assertEqual(sorted(gm.NAME[w] for w in sizes), sorted('Sizing: %d' % k for k in range(1, 28)))
        tints = {gm.NAME.get(w) for w in gm.slots(J('cometretro'))['light_tint_front']['options']}
        self.assertTrue({'Red Tint', 'No Tint', '50% Black Tint'} <= tints)
        self.assertIn('Cyan flame', {gm.NAME.get(w) for w in gm.slots(J('comet7'))['exhaust_vfx']['options']})
        self.assertIn('Leonida Bass', {gm.NAME.get(w) for w in gm.slots(J('comet7'))['plate_front_rear']['options']})
        self.assertIn('Twisted Plate Frame', {gm.NAME.get(w) for w in gm.slots(J('comet7'))['plate_base']['options']})
        self.assertIn('Custom Off-Road Plate Position', {gm.NAME.get(w) for w in gm.slots(J('sanchez'))['plate_position']['options']})
        self.assertEqual({gm.NAME.get(w) for w in gm.slots(J('comet7'))['transmission']['options']},
                         {'Transmission Upgrade Level %d' % k for k in (1, 2, 3)})
        self.assertEqual({gm.NAME.get(w) for w in gm.slots(J('comet7'))['boost']['options']}, {'Nitrous Boost', 'KERS Boost'})
        # no transmission or boost for what has no engine of its own to tune: aircraft, boats, bicycles
        for mh, m in garage.MODELS.items():
            if m['class'] in ('Aircraft', 'Watercraft', 'Trains', 'Trailers') or m['gameClass'] in ('VC_CYCLE', 'VC_BOAT'):
                self.assertFalse({'transmission', 'boost', 'engine'} & set(gm.slots(mh)), m['name'])

    def test_stock_in_options_and_one_slot_per_word(self):
        for mh in gm.MODS:
            sl = gm.slots(mh)
            seen = {}
            for s, d in sl.items():
                self.assertTrue(set(d['stock']) <= set(d['options']), (hex(mh), s))
                for w in d['options']:
                    self.assertNotIn(w, seen, (hex(mh), s, hex(w)))
                    seen[w] = s
                    self.assertIn(gm.LOOSE_SLOT.get(w, s), (s,), (hex(mh), s, hex(w)))


@unittest.skipUnless(HAVE, 'the game-written save A6a is not on this machine')
class Evidence(unittest.TestCase):
    """The shape the write copies: in a game-written save every new slot's word in a parked car's record has the shop's
    item for that word in a row at slotid_vmod_<model>_base_<slot> (the '72 Tulip's exhaust tips and stitching are the
    one car of the saves read whose rows name another colour than its record)."""
    def test_word_and_row_agree(self):
        b = open(GAME, 'rb').read()
        n = 0
        for c in garage.read(b)['vehicles']:
            if not c.get('modEdit'):
                continue
            for s, x in c['mods']['slots'].items():
                if s not in gm.NEW and s != 'rims' or x['part'] is None:
                    continue
                if c['key'] == fl.hexid(TULIP) and s in ('respray_eng_exh_tips', 'respray_int_stitching'):
                    self.assertNotEqual(x['item'], fl.hexid(gm.ITEM[int(x['part'], 16)]))
                    continue
                self.assertEqual(x['item'], fl.hexid(gm.ITEM[int(x['part'], 16)]), (c['key'], s))
                n += 1
        self.assertGreaterEqual(n, 40)


@unittest.skipUnless(HAVE, 'the game-written save A6a is not on this machine')
class OnARealSave(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix='sg-mods155-')
        p = os.path.join(cls.tmp, 'A6a')
        shutil.copyfile(GAME, p)
        cls.b = open(p, 'rb').read()
        mh = J('comet7')
        cls.want = {
            'rims': next(w for w in gm.slots(mh)['rims']['options'] if gm.GROUP.get(w) == 'muscle'),
            'wheel_rim_size': J('cmn_statmod_rim_size_increase_03'),
            'plate_front_rear': named(mh, 'plate_front_rear', 'Leonida Bass'),
            'plate_base': named(mh, 'plate_base', 'Twisted Plate Frame'),
            'respray_ext_bumper_f': named(mh, 'respray_ext_bumper_f', '24K Brushed Gold'),
            'respray_wheel_brake_caliper': named(mh, 'respray_wheel_brake_caliper', 'Purple'),
            'light_tint_front': named(mh, 'light_tint_front', 'Red Tint'),
            'exhaust_vfx': named(mh, 'exhaust_vfx', 'Cyan flame'),
            'engine': J('sport_statmod_engine4'),
            'transmission': J('cmn_statmod_transmission2'),
            'boost': 0x1b6f6504,                                    # KERS
        }

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def mods(self, key, set_, exp=True):
        return {'mods': [{'key': fl.hexid(key), 'set': set_}], 'experimental': exp}

    def refused(self, choice, code):
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(self.b, choice)
        self.assertEqual(str(e.exception), code)

    def test_refusals(self):
        self.refused(self.mods(COMET, {'engine': fl.hexid(J('sport_statmod_engine2'))}, exp=False), 'experimental_only')
        self.refused(self.mods(COMET, {'engine': fl.hexid(J('hiend_statmod_engine4'))}), 'mod_unknown_part')   # another family
        self.refused(self.mods(COMET, {'engine': fl.hexid(J('cmn_statmod_engine2'))}), 'mod_unknown_part')    # never offered
        self.refused(self.mods(TULIP, {'engine': None}), 'mod_wrong_slot')                                   # no family known
        self.refused(self.mods(COMET, {'engine': fl.hexid(J('cmn_statmod_transmission2'))}), 'mod_wrong_slot')
        self.refused(self.mods(COMET, {'rims': fl.hexid(next(w for w in gm.slots(J('sanchez'))['rims']['options']))}),
                     'mod_unknown_part')                                                                     # a bike rim
        self.refused(self.mods(COMET, {'manufacturer_paint': None}), 'mod_unknown_slot')
        self.refused(self.mods(COMET, {'manufacturer_window_tints': None}), 'mod_unknown_slot')
        self.refused(self.mods(COMET, {'respray_chs_frame': None}), 'mod_unknown_slot')
        self.refused(self.mods(COMET, {'boost': 'bcd8a25f'}), 'mod_tracker')
        self.refused(self.mods(COMET, {'respray_int_stitching': None}), 'mod_no_stock')

    def test_round_trip(self):
        v0, recs0 = view(self.b)
        before = car(self.b, COMET)
        out, log = garage.apply(self.b, self.mods(COMET, {k: fl.hexid(w) for k, w in self.want.items()}))
        self.assertEqual(len(log), 1)
        self.assertEqual((log[0]['experimental'], log[0]['tested']), (True, False))
        s0, s1 = fl.Save(self.b), fl.Save(out)
        changed = {e[0] for e, a, b in zip(s0.ents, s0.secs, s1.secs) if a != b}
        self.assertEqual(changed, {money.SEC_INV, garage.SEC_VEH})
        # read back, word by word: each slot's old word swapped in place or added at the end, nothing else changed
        v1, recs1 = view(out)
        idx = next(i for i, r in enumerate(recs0) if r[garage.K_REC_ID] & M32 == COMET)
        wa = list(garage.record_words(garage._record_raw(recs0[idx])))
        wb = list(garage.record_words(garage._record_raw(recs1[idx])))
        exp = list(wa)
        for s, w in self.want.items():
            old = before['mods']['slots'][s]['part']
            if old is None:
                exp.append(w)
            else:
                exp[exp.index(int(old, 16))] = w
        self.assertEqual(wb, exp)
        self.assertEqual([r for i, r in enumerate(recs0) if i != idx], [r for i, r in enumerate(recs1) if i != idx])
        # row by row: each slot's old row out, one new row with the shop's item for the new word, everything else kept
        r = next(r for r in v0['vehicles'] if r['cols'][garage.V_KEY] & M32 == COMET)
        k0 = {(k['guid'], k['item'], k['slot']) for k in v0['kids'][r['guid']]}
        k1 = {(k['guid'], k['item'], k['slot']) for k in v1['kids'][r['guid']]}
        added = sorted((i, sl) for _, i, sl in k1 - k0)
        self.assertEqual(added, sorted((gm.ITEM[w], J('slotid_vmod_comet7_base_%s' % s)) for s, w in self.want.items()))
        gone = {(i, sl) for _, i, sl in k0 - k1}
        self.assertEqual(gone, {(int(x['item'], 16), J('slotid_vmod_comet7_base_%s' % s)) for s, x in before['mods']['slots'].items()
                                if s in self.want and x['item']})
        self.assertEqual(len(v1['rows']), len(v0['rows']) + len(added) - len(gone))
        self.assertFalse(any(i in garage.TRACKER_ITEMS for i, _ in added))
        after = car(out, COMET)
        for s, w in self.want.items():
            self.assertEqual(after['mods']['slots'][s], {'part': fl.hexid(w), 'item': fl.hexid(gm.ITEM[w]), 'locked': False}, s)
        self.assertEqual(after['plate'], before['plate'])
        # UPGRADES see the slots as held by another item (Level 2, KERS), as a game-written car with them is
        self.assertEqual(set(after['upgrades']['blocked']), {'transmission', 'nitrous'})
        # applied again: nothing
        self.assertEqual(garage.apply(out, self.mods(COMET, {k: fl.hexid(w) for k, w in self.want.items()})), (out, []))
        # back to the stock (each of these slots is empty in some configuration of the Comet S2): word and row out
        back = {s: None for s in ('light_tint_front', 'exhaust_vfx', 'engine', 'transmission', 'boost')}
        out2, _ = garage.apply(out, self.mods(COMET, back))
        c2 = car(out2, COMET)
        for s in back:
            self.assertEqual(c2['mods']['slots'][s], {'part': None, 'item': None, 'locked': False})
        self.assertEqual(c2['upgrades']['blocked'], [])

    def test_an_added_car(self):
        m = fl.hexid(J('buffalo6'))
        mh = J('buffalo6')
        mods = {'rims': fl.hexid(next(w for w in gm.slots(mh)['rims']['options'] if gm.GROUP.get(w) == 'donk')),
                'wheel_rim_size': fl.hexid(J('cmn_statmod_rim_size_increase_05')),
                'respray_ext_bumper_r': fl.hexid(named(mh, 'respray_ext_bumper_r', 'Chrome')),
                'transmission': fl.hexid(J('cmn_statmod_transmission1'))}
        out, log = garage.apply(self.b, {'add': [{'model': m, 'spot': FREE, 'mods': mods}], 'experimental': True})
        self.assertEqual(next(x for x in log if x.get('step') == 'vehicle')['mods'], mods)
        c = next(c for c in garage.read(out)['vehicles'] if c['spotId'] == FREE)
        self.assertTrue(c['modEdit'])
        for s, w in mods.items():
            self.assertEqual(c['mods']['slots'][s], {'part': w, 'item': fl.hexid(gm.ITEM[int(w, 16)]), 'locked': False}, s)

    def test_read_names_for_the_page(self):
        r = garage.read(self.b)['mods']
        self.assertIn('not tested on a PS5', r['newNote'])
        comet = {x['slot']: x for x in r['models'][fl.hexid(J('comet7'))]}
        self.assertTrue(comet['engine']['new'] and not comet['engine']['model3d'])
        self.assertTrue(comet['plate_front_rear']['new'] and comet['plate_front_rear']['model3d'])
        self.assertFalse(comet['bumper_f']['new'])
        self.assertEqual(r['names'][fl.hexid(J('sport_statmod_engine4'))], 'Engine Upgrade Stage 4')
        self.assertEqual(r['groups'][fl.hexid(self.want['rims'])], 'muscle')
        self.assertTrue(all(x['new'] == (x['slot'] in gm.NEW) for x in r['slots']))


if __name__ == '__main__':
    unittest.main()
