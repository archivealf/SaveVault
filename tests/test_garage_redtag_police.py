"""The red tag on added cars and the police look (engine/garage.py RED TAG and POLICE LOOK, engine/garagepolice.py; 1.44.2).

RED TAG: 1.42.2 to 1.44.1 wrote every added car with a record as VehicleBitSets 48 (0x20 | 0x10), the stock build's
configuration hash as its serial, a record numbered 0 in its bytes 24-25 and a registration row under it. None of that
is a shape the game writes for a car it bought, registered or gave in the story (the evidence classes below check it on
the owner's game-only saves where they are on this machine). New adds are written as the game writes its own: bits 32,
a serial of its own, a numbered record, no registration row. The "untag" edit clears the 0x10 bit, and only that, on cars
an editor added (a registration row under a non-edition car, or a record numbered 0); a car the game itself marked is
left alone (read_only). That 0x10 IS the red tag is INFERRED, not proven: the repair is experimental and untested on a PS5.

POLICE LOOK: Neon Tide's method (GPL-3.0-or-later): a patrol car's part list under the model's normal spec, item and
configuration, offered for the Tempesta and the '19 Buffalo (PS5-tested in 1.48.0, so no longer only with experimental). 0x4e72e665 is the police Gauntlet
Hellfire's spec item, which read() now names.

Synthetic saves for the mechanics; the owner's game-only saves (when present) for the evidence and a whole-save run."""
import os
import pathlib
import struct
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import test_garage_upgrades as tu
import test_garage_rebuild as tr
import featurelib as fl
import garage
import garagedata as gd
import garagepolice as gp
import garagestock as gs
import money

M32 = 0xffffffff
SAVES = '/home/helm/projects/gta-6-save/research_scratch/features/saves/'
GAME_ONLY = ['A0', 'A1', 'A2', 'A3', 'A4', 'A5', 'A5as', 'A6a', 'A6as', 'A6b', 'A6c_as', 'B7a', 'B7as_a', 'B7as_b', 'B7b']
HAVE_SAVES = all(os.path.exists(SAVES + n) for n in GAME_ONLY)
TEMPESTA, BUFFALO6, LOWLINE, GAUNTLET4 = 0x1044926f, 0x36f2d2cf, 0x57a536c6, 0x734c5e50
COMET_S2, BALLER_STD, IMPALER80 = garage.J('comet7'), garage.J('baller8'), garage.J('impaler6')


def item_of(name):
    return next(m['item'] for m in garage.MODELS.values() if m['name'] == name)


def old_shape_save(cars):
    """A synthetic save whose cars carry VehicleBitSets 48, as 1.42.2 to 1.44.1 wrote every added car with a record."""
    keep = garage.PARKED_BITS
    garage.PARKED_BITS = garage.REGISTERED_BITS
    try:
        return tu._make_garage_save(cars)
    finally:
        garage.PARKED_BITS = keep


def sections(b):
    ents, secs, _, _, _ = money._load(b)
    return {e[0]: s for e, s in zip(ents, secs)}


def bits_of(b):
    v = garage._view(fl.Save(b).text(money.SEC_INV))
    return {r['cols'][garage.V_KEY] & M32: r['cols'][garage.V_BITS] for r in v['vehicles']}


class NewAddsAreTheGamesShape(unittest.TestCase):
    """An added car with a record: bits 32 (no tag bit), a serial of its own, a numbered record, no registration row."""
    def setUp(self):
        self.base = tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001}])

    def test_every_offered_build_goes_in_untagged(self):
        configs = {d['config'] & M32 for d in gs.STOCK.values()} | {d.get('config', 0) & M32 for d in gd.DONORS.values()}
        for mh in (tr.GS_DONOR, tr.GS_NATIVE, tr.GS_SHARED, tr.GS_MOTO, TEMPESTA):
            mode, out, nrec, nv, kids = tr._add_rows(self.base, '%08x' % mh)
            self.assertEqual((mode, nrec), ('donor', 1), '%08x' % mh)
            self.assertEqual(nv['cols'][garage.V_BITS], garage.PARKED_BITS)
            self.assertNotIn(nv['cols'][garage.V_SERIAL] & M32, configs)
            self.assertFalse(any(k['slot'] == garage.S_REGISTRATION for k in kids))
            car = next(c for c in garage.read(out)['vehicles'] if c['key'] == '%08x' % (nv['cols'][garage.V_KEY] & M32))
            self.assertFalse(car['tagged'])
            self.assertFalse(car['untagEdit'])

    def test_built_records_are_numbered_donors_keep_the_games_number(self):
        d = garage._tracker_free(gs.STOCK[tr.GS_NATIVE])                     # as written: no tracker word (TRACKERS)
        raw, _crc = garage._record_raw_bytes(d, key=0x12345678)
        self.assertEqual(struct.unpack_from('<H', raw, 24)[0], garage._record_number(0x12345678))
        self.assertEqual(garage._record_number(0x12345678), 0x1234 ^ 0x5678)
        self.assertEqual(garage._record_number(0xabcdabcd), 1)               # never 0
        raw0, _ = garage._record_raw_bytes(d)                                 # a check of the build alone: no number
        self.assertEqual(struct.unpack_from('<H', raw0, 24)[0], 0)
        donor = garage._tracker_free(gd.DONORS[TEMPESTA])                      # written without its tracker word (TRACKERS)
        self.assertEqual(garage._record_raw_bytes(donor, key=0x12345678)[0][24:26], bytes.fromhex(donor['hex'])[24:26])

    def test_the_registration_row_switch_is_off(self):
        self.assertFalse(garage.ADD_REGISTRATION_ROW)
        self.assertFalse(any(slot == garage.S_REGISTRATION for mh in garage.MODELS for _i, slot, _e in garage._vehicle_child_rows(mh)))


class Untag(unittest.TestCase):
    """The repair: clear TAG_BIT on cars an editor added, one cell each, nothing else."""
    def setUp(self):
        # 0x1001: a registration row under it, as 1.42.2 to 1.44.1 wrote; 0x1002: the tag bit with a numbered record and
        # no row, the shape of a car the game itself marked (the synthetic records carry a number, 0x1234)
        self.b = old_shape_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001, 'kids': [(garage.S_REGISTRATION, garage.REGISTRATION_ITEM)]},
                                 {'model': 'tulip', 'spot': 1, 'key': 0x1002}])

    def test_read_offers_the_added_car_only(self):
        r = garage.read(self.b)
        self.assertEqual(r['untag'], {'count': 1, 'experimental': True, 'tested': False})
        cars = {c['key']: c for c in r['vehicles']}
        self.assertEqual((cars['00001001']['tagged'], cars['00001001']['untagEdit'], cars['00001001']['untagWhy']), (True, True, None))
        self.assertEqual((cars['00001002']['tagged'], cars['00001002']['untagEdit'], cars['00001002']['untagWhy']), (True, False, 'game'))

    def test_a_record_numbered_0_marks_an_editor_add_too(self):
        s = fl.Save(self.b)
        v = garage._view(s.text(money.SEC_INV))
        nums = garage._record_numbers(s)
        self.assertEqual(set(nums.values()), {0x1234})
        state = garage._untag_state(v, {**nums, 0x1002: 0})
        self.assertEqual(sorted(state.values(), key=str), [None, None])

    def test_all_clears_only_the_bit_and_again_is_a_no_op(self):
        out, log = garage.apply(self.b, {'untag': 'all'})
        self.assertEqual(bits_of(out), {0x1001: 32, 0x1002: 48})
        self.assertEqual([x['step'] for x in log], ['untag'])
        self.assertTrue(log[0]['experimental'] and (log[0]['from'], log[0]['to']) == (48, 32))
        self.assertTrue(log[0]['label'].startswith('Red tag cleared: Chavos XS'))
        a, c = sections(self.b), sections(out)
        self.assertEqual({k for k in a if a[k] != c[k]}, {money.SEC_INV})     # nothing but the inventory changes
        self.assertEqual(len(a[money.SEC_INV]), len(c[money.SEC_INV]))         # one 2-digit number for another
        diff = [i for i, (x, y) in enumerate(zip(a[money.SEC_INV], c[money.SEC_INV])) if x != y]
        self.assertEqual(diff, [diff[0], diff[0] + 1])                         # both digits of that one number
        self.assertEqual((a[money.SEC_INV][diff[0]:diff[0] + 2], c[money.SEC_INV][diff[0]:diff[0] + 2]), (b'48', b'32'))
        again, log2 = garage.apply(out, {'untag': 'all'})
        self.assertEqual((again, log2), (out, []))
        self.assertEqual(garage.read(out)['untag']['count'], 0)

    def test_by_key(self):
        out, log = garage.apply(self.b, {'untag': ['00001001']})
        self.assertEqual(bits_of(out), {0x1001: 32, 0x1002: 48})
        self.assertEqual(len(log), 1)
        self.assertEqual(garage.apply(out, {'untag': ['00001001']}), (out, []))   # already clear: skipped

    def test_refusals(self):
        for choice, code in (({'untag': ['0000beef']}, 'stale_item'), ({'untag': ['00001002']}, 'read_only'),
                             ({'untag': 'some'}, 'bad_request'), ({'untag': [True]}, 'bad_request'), ({'untag': 5}, 'bad_request')):
            with self.assertRaises(fl.FeatureError) as e:
                garage.apply(self.b, choice)
            self.assertEqual(str(e.exception), code, choice)


class Police(unittest.TestCase):
    """The police look: Neon Tide's patrol-car part lists on the normal car; PS5-tested, so without experimental (1.48.0)."""
    def setUp(self):
        self.base = tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001}])

    def test_offered_models(self):
        self.assertEqual(set(garage.police_models()), {TEMPESTA, BUFFALO6, LOWLINE})
        cat = {c['model']: c['policeLook'] for c in garage.read(self.base)['catalogue']}
        self.assertEqual({m for m, on in cat.items() if on}, {'%08x' % TEMPESTA, '%08x' % BUFFALO6, '%08x' % LOWLINE})

    def test_refusals(self):
        for add, exp, code in (({'model': '%08x' % tr.GS_NATIVE, 'police': True}, False, 'no_police_build'),
                               ({'model': '%08x' % tr.GS_NATIVE, 'police': True}, True, 'no_police_build'),
                               ({'model': '%08x' % TEMPESTA, 'police': True, 'record': 'none'}, True, 'bad_request'),
                               ({'model': '%08x' % TEMPESTA, 'police': 'yes'}, True, 'bad_request')):
            with self.assertRaises(fl.FeatureError) as e:
                garage._choice({'add': [add], 'experimental': exp})
            self.assertEqual(str(e.exception), code, add)
        for mh in (TEMPESTA, BUFFALO6, LOWLINE):            # police looks require no experimental
            req = garage._choice({'add': [{'model': '%08x' % mh, 'police': True}]})
            self.assertTrue(req['add'][0]['police'] and not req['experimental'])

    def add(self, mh):
        s = fl.Save(self.base)
        t = s.text(money.SEC_INV)
        v = garage._view(t)
        ctx = garage._context(s, v)
        req = garage._choice({'add': [{'model': '%08x' % mh, 'police': True}], 'experimental': True})
        gives, adds = garage._plan(req, v, ctx)
        rows, recs, objects = garage._build(v, ctx, gives, adds)
        return rows, recs

    def test_tempesta(self):
        rows, recs = self.add(TEMPESTA)
        veh = [r for r in rows if r['list'] == 2]
        self.assertEqual(len(veh), 1)
        self.assertEqual(veh[0][garage.I], garage.MODELS[TEMPESTA]['item'])         # the normal car's item
        self.assertEqual(veh[0][garage.V_BITS], garage.PARKED_BITS)
        kids = [(r[garage.I], r[garage.S], r[garage.F]) for r in rows if r['list'] == 1]
        # a game-made Tempesta's rows, less its tracker row (TRACKERS, 1.50.0)
        self.assertEqual(kids, [r for r in gp.mod_rows(TEMPESTA) if r[0] not in garage.TRACKER_ITEMS])
        self.assertEqual(len(kids), len(gp.mod_rows(TEMPESTA)) - 1)
        (key, d, _plate, _number), = recs
        raw, _crc = garage._record_raw_bytes(d, key=key)
        self.assertEqual(struct.unpack_from('<II', raw, 16), (garage.J('tempesta_base_spec'), TEMPESTA))
        words = garage.record_words(raw)
        self.assertEqual(list(words), [p for p in gp.police_parts(TEMPESTA) if p not in garage.OMITTED_PARTS])
        self.assertTrue(set(gp.POLICE_MARKERS) <= set(words))
        self.assertEqual(garage.record_plate(raw)[:3:2], ('garage', garage.DONOR_BYTES))
        self.assertNotEqual(struct.unpack_from('<H', raw, 24)[0], 0)

    def test_buffalo_gets_the_usual_rows(self):
        rows, recs = self.add(BUFFALO6)
        kids = [(r[garage.I], r[garage.S], r[garage.F]) for r in rows if r['list'] == 1]
        self.assertEqual(kids, garage._vehicle_child_rows(BUFFALO6))                 # POLICE TRUNKS: the plain car's rows
        (key, d, _plate, _number), = recs
        words = garage.record_words(garage._record_raw_bytes(d, key=key)[0])
        self.assertEqual(len(words), 156)                                           # the patrol car's 157 less its
        self.assertNotIn(garage.INTEGRATED_TRACKER, words)                         # integrated tracker (TRACKERS)
        self.assertIn(0xb7ec0dd7, words)                                            # cmn_siren_roofbar1_02

    def test_lowline_police_look_uses_base_spec_and_strips_tracker(self):
        rows, recs = self.add(LOWLINE)
        veh = [r for r in rows if r['list'] == 2]
        self.assertEqual(len(veh), 1)
        self.assertEqual(veh[0][garage.I], garage.MODELS[LOWLINE]['item'])          # vehiclespec_lowline_base_spec_item
        kids = [(r[garage.I], r[garage.S], r[garage.F]) for r in rows if r['list'] == 1]
        self.assertEqual(kids, garage._vehicle_child_rows(LOWLINE, True))
        (key, d, _plate, _number), = recs
        raw, _crc = garage._record_raw_bytes(d, key=key)
        self.assertEqual(struct.unpack_from('<II', raw, 16), (garage.J('lowline_base_spec'), LOWLINE))
        words = garage.record_words(raw)
        self.assertEqual(len(words), 158)                                           # 159 street donor parts less integrated tracker
        self.assertNotIn(garage.INTEGRATED_TRACKER, words)
        self.assertTrue(set(gp.POLICE_MARKERS) <= set(words))
        self.assertIn(0xb7ec0dd7, words)                                            # cmn_siren_roofbar1_02


    def test_police_spec_items(self):
        self.assertEqual(gp.POLICE_ITEMS[0x4e72e665], 'gauntlet4')                # the board's "Tempesta Police" row
        self.assertEqual(garage.J('gauntlet4'), GAUNTLET4)
        self.assertEqual(garage.J('gauntlet4_police_spec'), 0x672d55bc)
        self.assertFalse(set(gp.POLICE_ITEMS) & {m['item'] for m in garage.MODELS.values()})


@unittest.skipUnless(HAVE_SAVES, "the owner's game-only saves are not on this machine")
class Evidence(unittest.TestCase):
    """What the owner's game-only saves prove (RED TAG in garage.py's notes)."""
    @classmethod
    def setUpClass(cls):
        cls.saves = {}
        for n in GAME_ONLY:
            s = fl.Save(open(SAVES + n, 'rb').read())
            cls.saves[n] = (s, garage._view(s.text(money.SEC_INV)))

    def rows(self):
        for n, (s, v) in self.saves.items():
            for r in v['vehicles']:
                yield n, s, v, r, v['by_guid'].get(r['parent_guid']) is v['exclusive']

    def test_no_game_row_has_a_configuration_serial_and_every_record_is_numbered(self):
        configs = {d['config'] & M32 for d in gs.STOCK.values()}
        self.assertFalse([n for n, _s, _v, r, ed in self.rows() if not ed and r['cols'][garage.V_SERIAL] & M32 in configs])
        nums = [x for s, _v in self.saves.values() for x in garage._record_numbers(s).values()]
        self.assertEqual(len(nums), 140)
        self.assertNotIn(0, nums)

    def test_the_tag_bit_is_on_the_comet_s2_and_baller_st_d_only(self):
        tagged = {r['item'] for _n, _s, _v, r, ed in self.rows() if not ed and r['cols'][garage.V_BITS] & garage.TAG_BIT}
        self.assertEqual(tagged, {item_of('comet7'), item_of('baller8')})
        st = fl.Stats(self.saves['A6b'][0].text(fl.STATS))
        for name in ('comet7', 'baller8'):
            self.assertEqual(st.value('stolen', name + '_base_spec'), 0)
            self.assertEqual(st.value('numpurchased', name + '_base_spec'), 0)
        # the Comet S2 kept the bit and never had a mod bought; the Baller ST-D lost it at A4, then took its first mod
        self.assertEqual((st.value('spendvehiclemods', 'comet7_base_spec'), st.value('nummods', 'comet7_base_spec')), (0, 0))
        self.assertEqual(st.value('spendvehiclemods', 'baller8_base_spec'), 90)
        baller = {n: r['cols'][garage.V_BITS] for n, _s, _v, r, _e in self.rows() if r['item'] == item_of('baller8')}
        self.assertTrue(baller['A3'] & garage.TAG_BIT and not baller['A4'] & garage.TAG_BIT)

    def test_registering_a_car_writes_no_registration_row(self):
        a3, a4 = (fl.Stats(self.saves[n][0].text(fl.STATS)) for n in ('A3', 'A4'))
        self.assertEqual((a3.value('lifetimemoneyspent', 'vehicleregistration'), a4.value('lifetimemoneyspent', 'vehicleregistration')), (0, 1050))
        self.assertEqual((a3.value('numpurchased', 'impaler6_base_spec'), a4.value('numpurchased', 'impaler6_base_spec')), (0, 1))
        _s, v = self.saves['A4']
        imp = next(r for r in v['vehicles'] if r['item'] == item_of('impaler6'))
        self.assertFalse(any(k['slot'] == garage.S_REGISTRATION for k in v['kids'].get(imp['guid'], [])))
        self.assertFalse(imp['cols'][garage.V_BITS] & garage.TAG_BIT)
        regs = [(ed, any(k['slot'] == garage.S_REGISTRATION for k in v['kids'].get(r['guid'], []))) for _n, _s, v, r, ed in self.rows()]
        self.assertEqual(sum(1 for ed, reg in regs if reg), sum(1 for ed, _ in regs if ed))  # edition cars only
        self.assertFalse(any(reg and not ed for ed, reg in regs))

    def test_no_game_car_is_offered_for_untag(self):
        for n, (s, v) in self.saves.items():
            state = garage._untag_state(v, garage._record_numbers(s))
            self.assertNotIn(None, state.values(), n)
        b = open(SAVES + 'A6b', 'rb').read()
        comet = next(c for c in garage.read(b)['vehicles'] if c['model'] == '%08x' % COMET_S2)
        self.assertEqual((comet['tagged'], comet['untagEdit'], comet['untagWhy']), (True, False, 'game'))
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(b, {'untag': [comet['key']]})
        self.assertEqual(str(e.exception), 'read_only')
        self.assertEqual(garage.apply(b, {'untag': 'all'}), (b, []))

    def test_police_look_whole_save_add_untag_and_remove(self):
        b = open(SAVES + 'A6b', 'rb').read()
        out, log = garage.apply(b, {'add': [{'model': '%08x' % TEMPESTA, 'police': True, 'spot': '72254fb4:0'},
                                            {'model': '%08x' % BUFFALO6, 'police': True, 'spot': 'a5e222d4:0'}],
                                    'untag': 'all'})
        steps = [x for x in log if x.get('step') == 'vehicle']
        self.assertEqual(len(steps), 2)
        self.assertTrue(all(x['police'] and not x['experimental'] and '(police look)' in x['label'] and x['donor']['source'] == 'police'
                            for x in steps))
        cars = [c for c in garage.read(out)['vehicles'] if c['model'] in ('%08x' % TEMPESTA, '%08x' % BUFFALO6)]
        self.assertEqual(len(cars), 2)
        self.assertFalse(any(c['tagged'] for c in cars))
        self.assertTrue(all(c['plateEdit'] and c['upgradeEdit'] for c in cars))
        removed, _ = garage.apply(out, {'remove': [c['key'] for c in cars]})
        a, c = sections(b), sections(removed)
        self.assertEqual(a[money.SEC_INV], c[money.SEC_INV])
        self.assertEqual(a[garage.SEC_VEH], c[garage.SEC_VEH])

    def test_a_car_added_the_old_way_is_repaired_and_the_comet_left_alone(self):
        b = open(SAVES + 'A6b', 'rb').read()
        keep = (garage.PARKED_BITS, garage.ADD_REGISTRATION_ROW)
        garage.PARKED_BITS, garage.ADD_REGISTRATION_ROW = garage.REGISTERED_BITS, True
        try:
            old, _ = garage.apply(b, {'add': [{'model': '%08x' % tr.GS_DONOR, 'spot': 'a5e222d4:0'}]})
        finally:
            garage.PARKED_BITS, garage.ADD_REGISTRATION_ROW = keep
        r = garage.read(old)
        self.assertEqual(r['untag']['count'], 1)
        fixed, log = garage.apply(old, {'untag': 'all'})
        self.assertEqual(len(log), 1)
        after = {c['label']: c for c in garage.read(fixed)['vehicles']}
        self.assertFalse(after['Baller']['tagged'])
        self.assertTrue(after['Comet S2']['tagged'])


if __name__ == '__main__':
    unittest.main()
