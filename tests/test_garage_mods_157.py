"""The Garage mod editor's 1.57.0 slots (engine/garage.py MODS, 1.57.0 SLOTS; EXPERIMENTAL, not tested on a PS5): the
interior and body slots the Customize panel showed read-only (INSTALLED_PART_SLOTS) whose game-written shape is the
one MODS writes.

Checked here: the generated tables (canards, roof scoop, side steps, induction with the turbo, roll cage and the bikes'
seats per model; hood catches, steering wheel, shifter, interior plaque and tyre lettering from the shop's shared items;
tyres, a car's seats, window tint, paint, the body kit and the brake discs left out; each option's item the shop's and
its name the game's); the shape the write rests on, read from game-written saves (every row of a new slot names the word
the record holds); that each new slot is written in exactly the shape of a slot already written (the bumper's, and for
induction the turbo row UPGRADES writes); the Experimental gate and the refusals; a round trip on copies of real saves
(set, read back word by word and row by row, applied again a no-op, back to the stock); the new slots on an added car;
read()'s names for the page; the page's groups and the new labels in all 14 languages."""
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import featurelib as fl
import garage
import garagemods as gm
import garagepartswap as gps
import invrepair
import money
import vehicleshare

J = garage.J
M32 = 0xffffffff
ROOT = pathlib.Path(__file__).resolve().parents[1]
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr']
SAVES = '/home/helm/projects/gta-6-save/research_scratch/features/saves/'
GAME = SAVES + 'A6a'                     # game-written, end of story: a parked '80 Impaler with an interior bought
VIC = ('/home/helm/projects/gta-6-save/research_scratch/megasave/vic100/dec/sdimg_sce_sdmemory/sdimg_sce_sdmemory/'
       'memory.dat')                     # the 100% save, game-written: canards, roof scoops, roll cages, side steps, seats
IMPALER, TULIP, COMET = 0x6d5e8964, 0xa4cfd1e1, 0xf01edcde      # record ids in A6a
TEMPESTA, CARACARA, SANCHEZ = 0x9a445ab4, 0x3a0a95e3, 0x2278d2ea  # record ids in the 100% save
FREE = '72254fb4:0'                      # a free spot in A6a
HAVE, HAVE_VIC = os.path.exists(GAME), os.path.exists(VIC)
NEW = ('bumper_f_canards', 'roof_scoops', 'sidesteps', 'induction', 'bonnet_catches', 'interior_rollcage', 'steering',
       'seats', 'interior_shifter_head', 'plaques', 'tyres_sidewall_sticker')
SHOP = ('bonnet_catches', 'steering', 'interior_shifter_head', 'plaques', 'tyres_sidewall_sticker')
TURBO = garage.UPGRADES['turbo']


def view(b):
    s = fl.Save(b)
    return garage._view(s.text(garage.SEC_INV)), fl.payload(s.text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]


def car(b, key):
    return next(c for c in garage.read(b)['vehicles'] if c['key'] == fl.hexid(key))


def named(model, slot, name):
    return next(w for w in gm.slots(J(model))[slot]['options'] if gm.NAME.get(w) == name)


def words_of(b, key):
    _v, recs = view(b)
    i = next(i for i, r in enumerate(recs) if r[garage.K_REC_ID] & M32 == key)
    return list(garage.record_words(garage._record_raw(recs[i]))), i, recs


def kids_of(b, key):
    v, _ = view(b)
    r = next(r for r in v['vehicles'] if r['cols'][garage.V_KEY] & M32 == key)
    return {k['guid']: k for k in v['kids'][r['guid']]}


def copy_of(path, tmp, name):
    p = os.path.join(tmp, name)
    shutil.copyfile(path, p)
    return open(p, 'rb').read()


class Tables(unittest.TestCase):
    def test_new_slots(self):
        labels = dict(gm.SLOTS)
        self.assertEqual(gm.NEW_157, NEW)
        self.assertEqual({s: labels[s] for s in NEW}, {
            'bumper_f_canards': 'Canards', 'roof_scoops': 'Roof scoop', 'sidesteps': 'Side steps', 'induction': 'Induction',
            'bonnet_catches': 'Hood catches', 'interior_rollcage': 'Roll cage', 'steering': 'Steering wheel', 'seats': 'Seats',
            'interior_shifter_head': 'Shifter', 'plaques': 'Interior plaque', 'tyres_sidewall_sticker': 'Tyre lettering'})
        self.assertTrue(set(NEW) <= set(gm.NEW))
        for _s, lab in gm.SLOTS:
            self.assertNotIn('—', lab)
        # the slots the Customize panel shows read-only that stay so: no word in the record (tyres, window tint, paint,
        # the body kit), or no shop name (brake discs)
        for s in ('tyre_presets', 'manufacturer_window_tints', 'manufacturer_paint', 'manufacturer_paint_type',
                  'paynspray_paint', 'body_kit', 'brakediscs'):
            self.assertNotIn(s, labels)
        ro = {s for s, _ in garage.INSTALLED_PART_SLOTS}
        self.assertEqual(ro - set(labels), {'brakediscs', 'body_kit', 'manufacturer_window_tints', 'tyre_presets',
                                             'paynspray_paint', 'manufacturer_paint'})
        # the roll cage's slot is joaat('interior_rollcage'), the slot vehicles.json gives it
        self.assertEqual(J('interior_rollcage'), 0x75705483)

    def test_seats_only_where_the_data_has_them(self):
        # only the bikes' (and the Airgator's) data has a seats slot; a car's seat row is held with no word in the record
        for mh in gm.MODS:
            if 'seats' in gm.slots(mh):
                self.assertIn(garage.MODELS[mh]['class'], ('Bikes', 'Watercraft'), garage.MODELS[mh]['name'])
        for m in ('impaler6', 'tempesta', 'schafters', 'italirsx', 'zorrusso', 'vitello'):
            self.assertNotIn('seats', gm.slots(J(m)), m)
        self.assertEqual(gm.LOOSE_SLOT[0x3cd18f74], 'seats')    # Modern High-end Seats: recognised, never offered on a car

    def test_shared_3d_and_other_tables(self):
        self.assertTrue(set(SHOP) <= set(gm.SHARED) <= vehicleshare.SHARED_SLOTS)
        self.assertEqual([s for s in NEW if s in gm.NOT_3D], ['tyres_sidewall_sticker'])
        self.assertFalse(set(NEW) & set(gps.SLOTS))           # parts from other cars: not these slots (yet)
        self.assertTrue({s for s, _ in gm.SLOTS} <= set(invrepair.VMOD_SUFFIXES))
        # a shared car with a turbo is no other model's part, though induction offers the turbo on the models with it
        self.assertNotIn(TURBO['word'], vehicleshare._body_owners())

    def test_items_are_the_shops(self):
        # each option's item: the catalogue's for the word, the one the game-written saves hold under the car
        for model, slot, name, word, item in (
                ('tempesta', 'bumper_f_canards', 'Bolt-on Canards', 0x77524e5a, 0x1c452dec),
                ('schafters', 'roof_scoops', 'Double Roof Scoop', 0xadab865b, 0x487960a2),
                ('caracara4x4', 'sidesteps', 'Stepped Piped Side Steps', 0xef3f7c69, 0x587dd73d),
                ('tempesta', 'interior_rollcage', 'Roll Cage', 0x9b865b6f, 0xa409893b),
                ('sanchez', 'seats', 'Custom Seat', 0x929ba26b, 0x749f8915),
                ('impaler6', 'steering', 'Chrome Lowrider Uni Spoke', 0x83b13570, 0x2387a82a),
                ('impaler6', 'interior_shifter_head', 'Gun Grip Shifter Head', 0x17ba9289, 0xd072adaa),
                ('impaler6', 'plaques', 'Vice City Car Club Alternate Plaque', 0x1ac417f5, 0x13cdd65c),
                ('impaler6', 'bonnet_catches', 'Pull Pin Catches', 0x94836042, 0xb3fe62f0),
                ('impaler6', 'tyres_sidewall_sticker', 'Whiteline II', 0xb7276713, 0x65f82459),
                ('italirsx', 'bonnet_catches', 'Modern Catches', 0x4e64d406, 0x5f223939),
                ('italirsx', 'tyres_sidewall_sticker', 'Red Litebeam', 0x0dbe16e6, 0x94902e46)):
            self.assertIn(word, gm.slots(J(model))[slot]['options'], (model, slot))
            self.assertEqual((gm.ITEM[word], gm.NAME[word]), (item, name), (model, slot))

    def test_shop_lists(self):
        # the shop's shared items of the slot's category, every one named by the game, on every model with the slot
        sizes = {'bonnet_catches': 6, 'steering': 89, 'interior_shifter_head': 14, 'plaques': 20, 'tyres_sidewall_sticker': 141}
        for s, n in sizes.items():
            models = [mh for mh in gm.MODS if s in gm.slots(mh)]
            self.assertGreater(len(models), 5, s)
            for mh in models:
                opts = gm.slots(mh)[s]['options']
                self.assertGreaterEqual(len([w for w in opts if w in gm.NAME and gm.ITEM.get(w)]), n, (s, hex(mh)))
        self.assertIn('Grippy Lowrider Uni Spoke', {gm.NAME.get(w) for w in gm.slots(J('impaler6'))['steering']['options']})
        self.assertIn('Dice Shifter Head', {gm.NAME.get(w) for w in gm.slots(J('impaler6'))['interior_shifter_head']['options']})
        # a game-written save showed them where the model's own data doesn't (SEEN)
        self.assertIn('bonnet_catches', gm.slots(J('italirsx')))
        self.assertIn('tyres_sidewall_sticker', gm.slots(J('cavalcade3')))

    def test_induction_offers_the_turbo(self):
        models = [mh for mh in gm.MODS if 'induction' in gm.slots(mh)]
        self.assertGreater(len(models), 20)
        for mh in models:
            opts = gm.slots(mh)['induction']['options']
            self.assertIn(TURBO['word'], opts)
            self.assertGreater(len(opts), 1)
        self.assertEqual((gm.ITEM[TURBO['word']], gm.NAME[TURBO['word']]), (TURBO['item'], 'Turbo Upgrade'))
        self.assertEqual(gm.LOOSE_SLOT[TURBO['word']], 'induction')
        self.assertIn('Bug Catcher', {gm.NAME.get(w) for w in gm.slots(J('impaler6'))['induction']['options']})

    def test_stock_in_options_and_one_slot_per_word(self):
        for mh in gm.MODS:
            seen = {}
            for s, d in gm.slots(mh).items():
                self.assertTrue(set(d['stock']) <= set(d['options']), (hex(mh), s))
                for w in d['options']:
                    self.assertNotIn(w, seen, (hex(mh), s, hex(w)))
                    seen[w] = s
                    self.assertEqual(gm.LOOSE_SLOT.get(w, s), s, (hex(mh), s, hex(w)))
                    self.assertNotIn(w, garage.TRACKER_WORDS)


@unittest.skipUnless(HAVE and HAVE_VIC, 'the game-written saves A6a and the 100% save are not on this machine')
class Evidence(unittest.TestCase):
    """The shape the write copies: in game-written saves every row of a new slot under a parked car is the shop's item
    for the word that car's record holds in the slot (a word without a row is a configuration's part, as before)."""
    def test_word_and_row_agree(self):
        n, slots = 0, set()
        for path in (GAME, VIC):
            for c in garage.read(open(path, 'rb').read())['vehicles']:
                if not c.get('modEdit'):
                    continue
                for s, x in c['mods']['slots'].items():
                    if s not in NEW or x['item'] is None:
                        continue
                    self.assertIsNotNone(x['part'], (c['key'], s))
                    self.assertEqual(x['item'], fl.hexid(gm.ITEM[int(x['part'], 16)]), (c['key'], s))
                    n += 1
                    slots.add(s)
        self.assertGreaterEqual(n, 25)
        self.assertEqual(slots, set(NEW) - {'induction'})     # induction's rows in these two are none (the turbo's elsewhere)


@unittest.skipUnless(HAVE, 'the game-written save A6a is not on this machine')
class OnARealSave(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix='sg-mods157-')
        cls.b = copy_of(GAME, cls.tmp, 'A6a')
        cls.want = {
            'steering': named('impaler6', 'steering', 'Grippy Lowrider Uni Spoke'),
            'plaques': named('impaler6', 'plaques', 'Westside Plaque'),
            'interior_shifter_head': named('impaler6', 'interior_shifter_head', 'Dice Shifter Head'),
            'bonnet_catches': named('impaler6', 'bonnet_catches', 'Quick Release Catches'),
            'tyres_sidewall_sticker': named('impaler6', 'tyres_sidewall_sticker', 'White Zenshin'),
            'interior_rollcage': gm.slots(J('impaler6'))['interior_rollcage']['options'][0],
            'induction': named('impaler6', 'induction', 'Bug Catcher'),
        }

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def mods(self, key, set_, exp=True):
        return {'mods': [{'key': fl.hexid(key), 'set': {k: fl.hexid(w) if w is not None else None for k, w in set_.items()}}],
                'experimental': exp}

    def refused(self, choice, code):
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(self.b, choice)
        self.assertEqual(str(e.exception), code)

    def test_experimental_gate_and_refusals(self):
        for s, w in self.want.items():                       # every new slot, as every Mod shop slot: Experimental only
            self.refused(self.mods(IMPALER, {s: w}, exp=False), 'experimental_only')
        self.refused(self.mods(IMPALER, {'tyre_presets': None}), 'mod_unknown_slot')
        self.refused(self.mods(IMPALER, {'manufacturer_window_tints': None}), 'mod_unknown_slot')
        self.refused(self.mods(IMPALER, {'seats': 0x929ba26b}), 'mod_wrong_slot')          # a bike's seat on a car
        self.refused(self.mods(IMPALER, {'tyres_sidewall_sticker': self.want['steering']}), 'mod_wrong_slot')
        self.refused(self.mods(COMET, {'bumper_f_canards': 0x77524e5a}), 'mod_unknown_part')  # the Tempesta's canards
        self.refused(self.mods(IMPALER, {'steering': 0xbcd8a25f}), 'mod_tracker')

    def test_same_shape_as_a_proven_slot(self):
        before = car(self.b, IMPALER)
        bumper = next(w for w in gm.slots(J('impaler6'))['bumper_f']['options']
                      if fl.hexid(w) != before['mods']['slots']['bumper_f']['part'] and gm.ITEM.get(w))
        want = dict(self.want, bumper_f=bumper)
        out, log = garage.apply(self.b, self.mods(IMPALER, want))
        self.assertEqual((len(log), log[0]['experimental'], log[0]['tested']), (1, True, False))
        s0, s1 = fl.Save(self.b), fl.Save(out)
        self.assertEqual({e[0] for e, a, b in zip(s0.ents, s0.secs, s1.secs) if a != b}, {money.SEC_INV, garage.SEC_VEH})
        # the record, word by word: each slot's old word swapped in place, or added at the end, nothing else changed
        wa, idx, recs0 = words_of(self.b, IMPALER)
        wb, _, recs1 = words_of(out, IMPALER)
        exp = list(wa)
        for s, w in want.items():
            old = before['mods']['slots'][s]['part']
            if old is None:
                exp.append(w)
            else:
                exp[exp.index(int(old, 16))] = w
        self.assertEqual(wb, exp)
        self.assertEqual([r for i, r in enumerate(recs0) if i != idx], [r for i, r in enumerate(recs1) if i != idx])
        # the rows: each slot's old row out, one new row with the shop's item at slotid_vmod_impaler6_base_<slot>, and
        # every new row (the new slots' and the bumper's) the same in all but its GUID, item and slot
        k0, k1 = kids_of(self.b, IMPALER), kids_of(out, IMPALER)
        added = [k1[g] for g in k1 if g not in k0]
        self.assertEqual(sorted((k['item'], k['slot']) for k in added),
                         sorted((gm.ITEM[w], J('slotid_vmod_impaler6_base_%s' % s)) for s, w in want.items()))
        gone = sorted((k0[g]['item'], k0[g]['slot']) for g in k0 if g not in k1)
        self.assertEqual(gone, sorted((int(x['item'], 16), J('slotid_vmod_impaler6_base_%s' % s))
                                      for s, x in before['mods']['slots'].items() if s in want and x['item']))
        shape = lambda k: (k['list'], k['parent'], k['parent_guid'], k['qty'], k['eq'])
        ref = next(k for k in added if k['slot'] == J('slotid_vmod_impaler6_base_bumper_f'))
        self.assertEqual({shape(k) for k in added}, {shape(ref)})
        after = car(out, IMPALER)
        for s, w in want.items():
            self.assertEqual(after['mods']['slots'][s], {'part': fl.hexid(w), 'item': fl.hexid(gm.ITEM[w]), 'locked': False}, s)
        self.assertEqual(after['plate'], before['plate'])
        # applied again: nothing
        self.assertEqual(garage.apply(out, self.mods(IMPALER, want)), (out, []))
        # back to the stock where the model's configurations leave the slot empty: word and row out
        back = {s: None for s in want if gm.slots(J('impaler6'))[s]['nullable'] and s != 'bumper_f'}
        self.assertTrue({'steering', 'plaques', 'induction', 'interior_rollcage'} <= set(back))
        out2, _ = garage.apply(out, self.mods(IMPALER, back))
        c2 = car(out2, IMPALER)
        for s in back:
            self.assertEqual(c2['mods']['slots'][s], {'part': None, 'item': None, 'locked': False}, s)
        self.assertFalse(set(words_of(out2, IMPALER)[0]) & {self.want[s] for s in back})

    def test_turbo_is_the_upgrades_write(self):
        # induction holds UPGRADES' turbo: picked in the Mod shop it is the same word and row UPGRADES writes
        o1, _ = garage.apply(self.b, {'upgrades': [{'key': fl.hexid(TULIP), 'add': ['turbo']}]})
        o2, _ = garage.apply(self.b, self.mods(TULIP, {'induction': TURBO['word']}))
        self.assertEqual(words_of(o1, TULIP)[0], words_of(o2, TULIP)[0])
        rows = lambda b: sorted((k['item'], k['slot'], k['list'], k['qty'], k['eq']) for k in kids_of(b, TULIP).values())
        self.assertEqual(rows(o1), rows(o2))
        c = car(o2, TULIP)
        self.assertEqual(c['mods']['slots']['induction'], {'part': fl.hexid(TURBO['word']), 'item': fl.hexid(TURBO['item']),
                                                            'locked': False})
        self.assertIn('turbo', c['upgrades']['installed'])
        # a blower in its place: the turbo's word and row out, and UPGRADES shows the turbo blocked, as on a game-made car
        blower = named('tulip', 'induction', next(n for n in (gm.NAME.get(w) for w in gm.slots(J('tulip'))['induction']['options'])
                                                   if n and n != 'Turbo Upgrade'))
        o3, _ = garage.apply(o2, self.mods(TULIP, {'induction': blower}))
        self.assertNotIn(TURBO['word'], words_of(o3, TULIP)[0])
        self.assertNotIn(TURBO['item'], {k['item'] for k in kids_of(o3, TULIP).values()})
        self.assertIn('turbo', car(o3, TULIP)['upgrades']['blocked'])

    def test_an_added_car(self):
        mh = J('tempesta')
        mods = {'bumper_f_canards': fl.hexid(named('tempesta', 'bumper_f_canards', 'Bolt-on Canards')),
                'roof_scoops': fl.hexid(named('tempesta', 'roof_scoops', 'Double Roof Scoop')),
                'steering': fl.hexid(named('tempesta', 'steering', 'Grippy Lowrider Uni Spoke')),
                'tyres_sidewall_sticker': fl.hexid(named('tempesta', 'tyres_sidewall_sticker', 'Red Litebeam'))}
        self.assertTrue(gm.slots(mh))
        out, log = garage.apply(self.b, {'add': [{'model': fl.hexid(mh), 'spot': FREE, 'mods': mods}], 'experimental': True})
        self.assertEqual(next(x for x in log if x.get('step') == 'vehicle')['mods'], mods)
        c = next(c for c in garage.read(out)['vehicles'] if c['spotId'] == FREE)
        self.assertTrue(c['modEdit'])
        for s, w in mods.items():
            self.assertEqual(c['mods']['slots'][s], {'part': w, 'item': fl.hexid(gm.ITEM[int(w, 16)]), 'locked': False}, s)

    def test_read_names_for_the_page(self):
        r = garage.read(self.b)['mods']
        self.assertTrue(r['experimental'])
        self.assertIn('not tested on a PS5', r['newNote'])
        page = {x['slot']: x for x in r['slots']}
        for s in NEW:
            self.assertTrue(page[s]['new'], s)
        imp = {x['slot']: x for x in r['models'][fl.hexid(J('impaler6'))]}
        self.assertTrue(set(self.want) <= set(imp))
        for s in self.want:
            self.assertTrue(imp[s]['new'], s)
            self.assertEqual(imp[s]['model3d'], s != 'tyres_sidewall_sticker', s)
            self.assertEqual(imp[s]['label'], gm.LABELS[s])
        for s, w in self.want.items():                       # the Impaler's roll cage has no name: the page says Option 1
            self.assertEqual(r['names'].get(fl.hexid(w)), gm.NAME.get(w), s)
            self.assertTrue(s == 'interior_rollcage' or gm.NAME.get(w), s)
        self.assertEqual(r['names'][fl.hexid(TURBO['word'])], 'Turbo Upgrade')
        self.assertEqual(r['names'][fl.hexid(self.want['steering'])], 'Grippy Lowrider Uni Spoke')
        # the read-only list keeps showing what a car holds, the new slots included
        self.assertIn('Steering wheel', car(self.b, IMPALER)['installedParts'])


@unittest.skipUnless(HAVE_VIC, 'the 100% save is not on this machine')
class OnThe100Save(unittest.TestCase):
    """Canards, roof scoop, roll cage, side steps and the bikes' seats on cars the game itself modded."""
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix='sg-mods157v-')
        cls.b = copy_of(VIC, cls.tmp, 'vic100')

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def round_trip(self, key, model, set_):
        before = car(self.b, key)
        choice = {'mods': [{'key': fl.hexid(key), 'set': {s: fl.hexid(w) if w is not None else None for s, w in set_.items()}}],
                  'experimental': True}
        out, log = garage.apply(self.b, choice)
        self.assertEqual(len(log), 1)
        wa, wb = words_of(self.b, key)[0], words_of(out, key)[0]
        exp = list(wa)
        for s, w in set_.items():
            old = before['mods']['slots'][s]['part']
            if old is None:
                exp.append(w)
            elif w is None:
                exp.remove(int(old, 16))
            else:
                exp[exp.index(int(old, 16))] = w
        self.assertEqual(wb, exp)
        k0, k1 = kids_of(self.b, key), kids_of(out, key)
        self.assertEqual(sorted((k1[g]['item'], k1[g]['slot']) for g in k1 if g not in k0),
                         sorted((gm.ITEM[w], J('slotid_vmod_%s_base_%s' % (model, s))) for s, w in set_.items()
                                if w is not None and gm.ITEM.get(w)))
        self.assertEqual(sorted((k0[g]['item'], k0[g]['slot']) for g in k0 if g not in k1),
                         sorted((int(x['item'], 16), J('slotid_vmod_%s_base_%s' % (model, s)))
                                for s, x in before['mods']['slots'].items() if s in set_ and x['item']))
        after = car(out, key)
        for s, w in set_.items():
            self.assertEqual(after['mods']['slots'][s]['part'], fl.hexid(w) if w is not None else None, s)
        self.assertEqual(garage.apply(out, choice), (out, []))
        return out

    def test_canards_scoop_and_roll_cage(self):
        sl = gm.slots(J('tempesta'))
        other = lambda s: next(w for w in sl[s]['options'] if fl.hexid(w) != car(self.b, TEMPESTA)['mods']['slots'][s]['part'])
        self.round_trip(TEMPESTA, 'tempesta', {'bumper_f_canards': other('bumper_f_canards'), 'roof_scoops': other('roof_scoops'),
                                               'interior_rollcage': None})

    def test_side_steps(self):
        sl = gm.slots(J('caracara4x4'))['sidesteps']
        now = car(self.b, CARACARA)['mods']['slots']['sidesteps']['part']
        self.round_trip(CARACARA, 'caracara4x4', {'sidesteps': next(w for w in sl['options'] if fl.hexid(w) != now and gm.ITEM.get(w))})

    def test_bike_seats(self):
        out = self.round_trip(SANCHEZ, 'sanchez', {'seats': None})
        self.assertEqual(car(out, SANCHEZ)['mods']['slots']['seats'], {'part': None, 'item': None, 'locked': False})


class Page(unittest.TestCase):
    def test_groups_hold_the_new_slots(self):
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        block = js[js.index('  const GE_GROUPS = ['):js.index('  // FORCE override (garage.py MODS FORCE')]
        for s in NEW:
            self.assertIn("'%s'" % s, block, s)
        self.assertIn("['interior', 'Interior', ['steering', 'seats', 'interior_shifter_head', 'plaques', 'interior_rollcage'], 'user']",
                      block)
        # the studio's Interior section is the Mod shop's interior group
        self.assertIn("interior: [['interior', 'Interior']]", js)

    def test_labels_in_every_language(self):
        keys = [gm.LABELS[s] for s in NEW] + ['Interior']
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % code)).read_text(encoding='utf-8'))
            for k in keys:
                self.assertTrue(d.get(k), (code, k))
                self.assertNotIn('—', d[k], (code, k))
                self.assertFalse(re.search(r'\{\d\}', d[k]), (code, k))


if __name__ == '__main__':
    unittest.main()
