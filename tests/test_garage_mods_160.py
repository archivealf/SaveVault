"""The Garage mod editor's 1.60.0 slots (engine/garage.py MODS, 1.60.0 SLOTS; EXPERIMENTAL, not tested on a PS5): the
tail light tint beside the headlight tint, and front lights and the bikes' own parts per model.

Checked here: the 14 tail light tint words pinned to their names (joaat); the generated tables (the tail light tint on
the models whose own data or a game-written save has one, all 14 options with a plain name, no shop item, read on any
model; the per-model slots with the shop's items); the shape the write rests on, read from game-written saves (a rear
tint word in the record never has a row; every row of the per-model slots names the word its record holds); the
Experimental gate and the refusals; a round trip on a copy of a real save (a rear tint swapped in place, added, taken
out for the stock, no row added or taken, applied again a no-op); a bike's new slots on the 100% save; the tail light
tint on an added car; read()'s names for the page; the page's groups and the new labels in all 14 languages."""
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
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW']
SAVES = '/home/helm/projects/gta-6-save/research_scratch/features/saves/'
GAME = SAVES + 'A6a'                     # game-written, end of story
FREE = '72254fb4:0'                      # a free spot in A6a
REAR = '/home/helm/projects/gta-6-save/saves/SARC0000'   # a game-written save with tail light tints on parked cars
VITELLO, DUBSTA, NO_TINT = 0x1d98d085, 0x80854b37, 0xf5ebea7b   # record ids in it (Black 70%, Black 90%, none)
VIC = ('/home/helm/projects/gta-6-save/research_scratch/megasave/vic100/dec/sdimg_sce_sdmemory/sdimg_sce_sdmemory/'
       'memory.dat')                     # the 100% save, game-written
SANCHEZ = 0x2278d2ea                     # a record id in the 100% save
HAVE, HAVE_REAR, HAVE_VIC = os.path.exists(GAME), os.path.exists(REAR), os.path.exists(VIC)
NEW = ('light_tint_rear', 'lights_front', 'bike_windshield', 'bike_fairing_front', 'bike_fairing_rear', 'bike_mudguard_f',
       'bike_mudguard_r', 'bike_handlebars', 'bike_handguards', 'bike_forks', 'fuel_tank', 'sprocket')
BIKE = NEW[2:]
# the community's words, each pinned to its hash, with the page's plain name
REAR_WORDS = {
    0xef849027: ('light_tint_rear_none', 'None'),
    0x46439b70: ('light_tint_rear_black_10', 'Black 10%'),
    0x24de9186: ('light_tint_rear_black_30', 'Black 30%'),
    0x174ff8a9: ('light_tint_rear_black_50', 'Black 50%'),
    0x758f0146: ('light_tint_rear_black_70', 'Black 70%'),
    0xee04746f: ('light_tint_rear_black_90', 'Black 90%'),
    0x33003d0a: ('light_tint_rear_blue_01', 'Blue'),
    0xaced1616: ('light_tint_rear_cyan_01', 'Cyan'),
    0x9ee476b4: ('light_tint_rear_green_01', 'Green'),
    0x3da95474: ('light_tint_rear_orange_01', 'Orange'),
    0x85d43c26: ('light_tint_rear_pink_01', 'Pink'),
    0x6d956233: ('light_tint_rear_red_01', 'Red'),
    0xc92ebbd3: ('light_tint_rear_yellow_01', 'Yellow'),
    0x50bee929: ('light_tint_rear_purple_01', 'Purple'),
}
RED, BLACK_70 = 0x6d956233, 0x758f0146


def view(b):
    s = fl.Save(b)
    return garage._view(s.text(garage.SEC_INV)), fl.payload(s.text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]


def car(b, key):
    return next(c for c in garage.read(b)['vehicles'] if c['key'] == fl.hexid(key))


def words_of(b, key):
    _v, recs = view(b)
    i = next(i for i, r in enumerate(recs) if r[garage.K_REC_ID] & M32 == key)
    return list(garage.record_words(garage._record_raw(recs[i]))), i, recs


def kids_of(b, key):
    v, _ = view(b)
    r = next(r for r in v['vehicles'] if r['cols'][garage.V_KEY] & M32 == key)
    return {k['guid']: k for k in v['kids'][r['guid']]}


def read_bytes(path):
    with open(path, 'rb') as fh:
        return fh.read()


def copy_of(path, tmp, name):
    p = os.path.join(tmp, name)
    shutil.copyfile(path, p)
    return read_bytes(p)


def mods(key, set_, exp=True):
    return {'mods': [{'key': fl.hexid(key), 'set': {k: fl.hexid(w) if w is not None else None for k, w in set_.items()}}],
            'experimental': exp}


class Hashes(unittest.TestCase):
    def test_the_14_words_are_their_names(self):
        for w, (name, _lab) in REAR_WORDS.items():
            self.assertEqual(J(name), w, name)
            self.assertEqual(money.joaat(name), w, name)
        self.assertEqual(J('light_tint_rear'), 0x95786aeb)          # the slot of the game's data (part groups, library)
        self.assertEqual(J('light_tint_front'), 0x1ead7c99)

    def test_the_slot_names_of_the_per_model_slots(self):
        # each a vehicles.json mod slot (named in the studio data now) and the row's slotid_vmod_<model>_base_<suffix>
        # of a game-written save (the 100% save and the community saves read for the findings)
        self.assertEqual({s: J(s) for s in ('bike_windshield', 'bike_fairing_front', 'bike_fairing_rear', 'bike_mudguard_f',
                                            'bike_mudguard_r', 'bike_handguards')},
                         {'bike_windshield': 0x06def7cd, 'bike_fairing_front': 0x2c78798f, 'bike_fairing_rear': 0x54376a3c,
                          'bike_mudguard_f': 0xf8b27977, 'bike_mudguard_r': 0x487b1907, 'bike_handguards': 0x5b2d3e8a})
        self.assertEqual(J('slotid_vmod_sfb1000_base_bike_mudguard_f'), 0x69f9a976)
        self.assertEqual(J('slotid_vmod_alvinov1_base_bike_handguards'), 0x257858ac)
        studio = json.loads((ROOT / 'ui' / 'studio' / 'studio-cars.json').read_text(encoding='utf-8'))['slots']
        for s in NEW:
            self.assertEqual(studio.get('%08x' % J(s)), s, s)


class Tables(unittest.TestCase):
    def test_new_slots(self):
        labels = dict(gm.SLOTS)
        self.assertEqual(gm.NEW_160, NEW)
        self.assertEqual(labels['light_tint_rear'], 'Tail light tint')
        self.assertEqual({s: labels[s] for s in NEW[1:]}, {
            'lights_front': 'Front lights', 'bike_windshield': 'Windshield', 'bike_fairing_front': 'Front fairing',
            'bike_fairing_rear': 'Rear fairing', 'bike_mudguard_f': 'Front mudguard', 'bike_mudguard_r': 'Rear mudguard',
            'bike_handlebars': 'Handlebars', 'bike_handguards': 'Handguards', 'bike_forks': 'Forks', 'fuel_tank': 'Tank cap',
            'sprocket': 'Sprocket'})
        self.assertTrue(set(NEW) <= set(gm.NEW))
        order = [s for s, _ in gm.SLOTS]
        self.assertEqual(order.index('light_tint_rear'), order.index('light_tint_front') + 1)   # beside the headlight tint
        for _s, lab in gm.SLOTS:
            self.assertNotIn('—', lab)
        self.assertNotIn('truckbed', labels)                 # left out: may change the trunk (the findings)
        self.assertTrue({s for s, _ in gm.SLOTS} <= set(invrepair.VMOD_SUFFIXES))
        self.assertFalse(set(NEW) & set(gps.SLOTS))           # parts from other cars: not these slots (yet)

    def test_rear_tint_is_shared_and_not_3d_like_the_front(self):
        for s in ('light_tint_front', 'light_tint_rear'):
            self.assertIn(s, gm.SHARED)
            self.assertIn(s, gm.NOT_3D)
            self.assertIn(s, vehicleshare.SHARED_SLOTS)
        self.assertFalse(set(BIKE) & set(gm.SHARED))
        self.assertFalse(set(NEW[1:]) & set(gm.NOT_3D))

    def test_rear_tint_options(self):
        models = sorted(garage.MODELS[mh]['name'] for mh in gm.MODS if 'light_tint_rear' in gm.slots(mh))
        self.assertEqual(len(models), 45)
        # own data: a configuration's part (the Cypher, the Vitello), a part group (the '19 Buffalo, the PMP 700); SEEN:
        # game-written saves (the Comet, the Dominator, the Zorrusso)
        self.assertTrue({'cypher', 'vitello', 'buffalo6', 'pmp700', 'comet7', 'dominator7', 'zorrusso'} <= set(models))
        for mh in gm.MODS:
            sl = gm.slots(mh).get('light_tint_rear')
            if not sl:
                continue
            self.assertEqual(set(sl['options']), set(REAR_WORDS))
            self.assertTrue(sl['nullable'])                   # every one of them has a configuration without one
        for w, (_name, lab) in REAR_WORDS.items():
            self.assertEqual(gm.NAME[w], lab)
            self.assertNotIn(w, gm.ITEM)                      # the shop has no item: written as the word alone
            self.assertEqual(gm.LOOSE_SLOT[w], 'light_tint_rear')   # read as the slot's on any model
        cyp = gm.slots(J('cypher'))['light_tint_rear']
        self.assertEqual(set(cyp['stock']), {0x174ff8a9, 0x24de9186, 0xaced1616})   # its configurations' own
        self.assertEqual(gm.slots(J('comet7'))['light_tint_rear']['stock'], ())
        self.assertNotIn('light_tint_rear', gm.slots(J('tulip')))                    # no data, no save: not offered

    def test_per_model_slots_have_the_shops_items(self):
        for model, slot in (('sanchez', 'bike_forks'), ('sanchez', 'sprocket'), ('sanchez', 'fuel_tank'),
                            ('sfb1000', 'bike_mudguard_f'), ('alvinov1', 'bike_handguards'), ('alvinov1', 'bike_windshield'),
                            ('cliffhanger', 'bike_handlebars'), ('blazer4', 'bike_fairing_rear'), ('blazer4', 'bike_fairing_front'),
                            ('tempesta', 'lights_front')):
            opts = gm.slots(J(model))[slot]['options']
            self.assertTrue(opts, (model, slot))
            withitem = [w for w in opts if gm.ITEM.get(w)]
            self.assertTrue(withitem, (model, slot))
            for w in withitem:                                # the catalogue's vehiclemod item, named by the game
                self.assertTrue(gm.NAME.get(w), (model, slot, hex(w)))
        self.assertIn('Custom Front Fairing', {gm.NAME.get(w) for w in gm.slots(J('blazer4'))['bike_fairing_front']['options']})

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


@unittest.skipUnless(HAVE_REAR and HAVE_VIC, 'the game-written saves are not on this machine')
class Evidence(unittest.TestCase):
    def test_a_rear_tint_never_has_a_row(self):
        n = 0
        for path in (REAR, VIC):
            for c in garage.read(read_bytes(path))['vehicles']:
                x = c.get('modEdit') and c['mods']['slots'].get('light_tint_rear')
                if x and x['part']:
                    self.assertIn(int(x['part'], 16), REAR_WORDS)
                    self.assertIsNone(x['item'])
                    n += 1
        self.assertGreaterEqual(n, 4)

    def test_per_model_rows_name_the_records_word(self):
        n = 0
        for path in (REAR, VIC):
            for c in garage.read(read_bytes(path))['vehicles']:
                if not c.get('modEdit'):
                    continue
                for s, x in c['mods']['slots'].items():
                    if s in NEW and x['item'] is not None:
                        self.assertIsNotNone(x['part'], (c['key'], s))
                        self.assertEqual(x['item'], fl.hexid(gm.ITEM[int(x['part'], 16)]), (c['key'], s))
                        n += 1
        self.assertGreaterEqual(n, 10)


@unittest.skipUnless(HAVE_REAR, 'the game-written save with tail light tints is not on this machine')
class RearTintOnARealSave(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix='sg-mods160-')
        cls.b = copy_of(REAR, cls.tmp, 'rear')

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def refused(self, choice, code):
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(self.b, choice)
        self.assertEqual(str(e.exception), code)

    def test_gate_and_refusals(self):
        self.refused(mods(VITELLO, {'light_tint_rear': RED}, exp=False), 'experimental_only')
        self.refused(mods(VITELLO, {'light_tint_rear': 0x701cdf46}), 'mod_wrong_slot')    # a headlight tint word
        self.refused(mods(VITELLO, {'light_tint_front': RED}), 'mod_wrong_slot')         # a tail light word up front
        self.refused(mods(VITELLO, {'light_tint_rear': 0x12345678}), 'mod_unknown_part')
        self.refused(mods(VITELLO, {'light_tint_rear': 0xbcd8a25f}), 'mod_tracker')

    def test_swap_in_place_no_row(self):
        self.assertEqual(car(self.b, VITELLO)['mods']['slots']['light_tint_rear'], {'part': fl.hexid(BLACK_70), 'item': None,
                                                                                    'locked': False})
        out, log = garage.apply(self.b, mods(VITELLO, {'light_tint_rear': RED}))
        self.assertEqual((len(log), log[0]['experimental'], log[0]['tested']), (1, True, False))
        s0, s1 = fl.Save(self.b), fl.Save(out)
        # only the records change: no row is written for a tail light tint, so the inventory stays as it was
        self.assertEqual({e[0] for e, a, b in zip(s0.ents, s0.secs, s1.secs) if a != b}, {garage.SEC_VEH})
        wa, idx, recs0 = words_of(self.b, VITELLO)
        wb, _, recs1 = words_of(out, VITELLO)
        exp = list(wa)
        exp[exp.index(BLACK_70)] = RED
        self.assertEqual(wb, exp)
        self.assertEqual([r for i, r in enumerate(recs0) if i != idx], [r for i, r in enumerate(recs1) if i != idx])
        self.assertEqual(kids_of(self.b, VITELLO), kids_of(out, VITELLO))        # no row added, none taken
        self.assertEqual(car(out, VITELLO)['mods']['slots']['light_tint_rear'], {'part': fl.hexid(RED), 'item': None,
                                                                                 'locked': False})
        self.assertEqual(garage.apply(out, mods(VITELLO, {'light_tint_rear': RED})), (out, []))
        # back to the stock: the word out, the rows as they were
        out2, _ = garage.apply(out, mods(VITELLO, {'light_tint_rear': None}))
        self.assertEqual(words_of(out2, VITELLO)[0], [w for w in wa if w != BLACK_70])
        self.assertEqual(kids_of(out2, VITELLO), kids_of(self.b, VITELLO))

    def test_added_to_a_car_without_one(self):
        wa = words_of(self.b, NO_TINT)[0]
        self.assertFalse(set(wa) & set(REAR_WORDS))
        out, _ = garage.apply(self.b, mods(NO_TINT, {'light_tint_rear': 0x50bee929}))
        self.assertEqual(words_of(out, NO_TINT)[0], wa + [0x50bee929])
        self.assertEqual(kids_of(out, NO_TINT), kids_of(self.b, NO_TINT))

    def test_with_the_headlight_tint(self):
        # both lamp tints at once: the front with its shop row, the rear its word alone
        front = next(w for w in gm.slots(J('dubsta'))['light_tint_front']['options'] if gm.NAME.get(w) == 'Red Tint')
        before = car(self.b, DUBSTA)['mods']['slots']
        out, _ = garage.apply(self.b, mods(DUBSTA, {'light_tint_front': front, 'light_tint_rear': RED}))
        after = car(out, DUBSTA)['mods']['slots']
        self.assertEqual(after['light_tint_front'], {'part': fl.hexid(front), 'item': fl.hexid(gm.ITEM[front]), 'locked': False})
        self.assertEqual(after['light_tint_rear'], {'part': fl.hexid(RED), 'item': None, 'locked': False})
        k0, k1 = kids_of(self.b, DUBSTA), kids_of(out, DUBSTA)
        added = [k1[g] for g in k1 if g not in k0]
        self.assertEqual([(k['item'], k['slot']) for k in added], [(gm.ITEM[front], J('slotid_vmod_dubsta_base_light_tint_front'))])
        self.assertTrue(before['light_tint_front']['item'] is None or len([g for g in k0 if g not in k1]) == 1)

    def test_read_names_for_the_page(self):
        r = garage.read(self.b)['mods']
        page = {x['slot']: x for x in r['slots']}
        self.assertTrue(page['light_tint_rear']['new'])
        self.assertEqual(page['light_tint_rear']['label'], 'Tail light tint')
        vit = {x['slot']: x for x in r['models'][fl.hexid(J('vitello'))]}
        self.assertTrue(vit['light_tint_rear']['new'])
        self.assertFalse(vit['light_tint_rear']['model3d'])
        self.assertEqual(sorted(vit['light_tint_rear']['options']), sorted(fl.hexid(w) for w in REAR_WORDS))
        for w, (_n, lab) in REAR_WORDS.items():
            self.assertEqual(r['names'].get(fl.hexid(w)), lab)


@unittest.skipUnless(HAVE_VIC, 'the 100% save is not on this machine')
class BikeOnThe100Save(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix='sg-mods160v-')
        cls.b = copy_of(VIC, cls.tmp, 'vic100')

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_bike_parts_round_trip(self):
        sl, before = gm.slots(J('sanchez')), car(self.b, SANCHEZ)['mods']['slots']
        want = {}
        for s in ('bike_forks', 'sprocket', 'fuel_tank', 'bike_handguards'):
            want[s] = next(w for w in sl[s]['options'] if fl.hexid(w) != before[s]['part'] and gm.ITEM.get(w))
        out, log = garage.apply(self.b, mods(SANCHEZ, want))
        self.assertEqual(len(log), 1)
        wa, wb = words_of(self.b, SANCHEZ)[0], words_of(out, SANCHEZ)[0]
        exp = list(wa)
        for s, w in want.items():
            old = before[s]['part']
            if old is None:
                exp.append(w)
            else:
                exp[exp.index(int(old, 16))] = w
        self.assertEqual(wb, exp)
        k0, k1 = kids_of(self.b, SANCHEZ), kids_of(out, SANCHEZ)
        self.assertEqual(sorted((k1[g]['item'], k1[g]['slot']) for g in k1 if g not in k0),
                         sorted((gm.ITEM[w], J('slotid_vmod_sanchez_base_%s' % s)) for s, w in want.items()))
        self.assertEqual(sorted((k0[g]['item'], k0[g]['slot']) for g in k0 if g not in k1),
                         sorted((int(x['item'], 16), J('slotid_vmod_sanchez_base_%s' % s)) for s, x in before.items()
                                if s in want and x['item']))
        after = car(out, SANCHEZ)['mods']['slots']
        for s, w in want.items():
            self.assertEqual(after[s], {'part': fl.hexid(w), 'item': fl.hexid(gm.ITEM[w]), 'locked': False}, s)
        self.assertEqual(garage.apply(out, mods(SANCHEZ, want)), (out, []))


@unittest.skipUnless(HAVE, 'the game-written save A6a is not on this machine')
class AnAddedCar(unittest.TestCase):
    def test_tail_light_tint_on_an_added_car(self):
        tmp = tempfile.mkdtemp(prefix='sg-mods160a-')
        try:
            b = copy_of(GAME, tmp, 'A6a')
            set_ = {'light_tint_rear': fl.hexid(RED)}
            out, log = garage.apply(b, {'add': [{'model': fl.hexid(J('comet7')), 'spot': FREE, 'mods': set_}], 'experimental': True})
            self.assertEqual(next(x for x in log if x.get('step') == 'vehicle')['mods'], set_)
            c = next(c for c in garage.read(out)['vehicles'] if c['spotId'] == FREE)
            self.assertEqual(c['mods']['slots']['light_tint_rear'], {'part': fl.hexid(RED), 'item': None, 'locked': False})
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class Page(unittest.TestCase):
    def test_groups_hold_the_new_slots(self):
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        block = js[js.index('  const GE_GROUPS = ['):js.index('  // FORCE override (garage.py MODS FORCE')]
        for s in NEW:
            self.assertIn("'%s'" % s, block, s)
        # the tail light tint beside the headlight tint, in the Lights group the Mod shop and the studio share
        self.assertIn("['lights', 'Lights and flames', ['light_tint_front', 'light_tint_rear', 'lights_front', 'exhaust_vfx'], 'sparkles']",
                      block)
        self.assertIn("['bike', 'Bike parts', [", block)
        self.assertEqual(js.count("['rear', 'Exhaust and truck bed'], ['bike', 'Bike parts']]"), 2)   # both studio layouts
        # the studio's lamp tint row steps aside where the Mod shop has the slot (one place to pick it, one way to write)
        self.assertIn("const ST_LIGHT_SLOT = {lf: 'light_tint_front', lr: 'light_tint_rear'};", js)
        self.assertIn('(ST_LIGHT_SLOT[k] && shop.has(ST_LIGHT_SLOT[k]))', js)

    @unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
    def test_studio_lamp_tints_without_model_categories(self):
        import nodescript
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')

        def take(a, b):
            start = js.index(a)
            return js[start:js.index(b, start)]

        script = (take('  const joaat = ', '  // a mods set') +
                  take('  function mmHqWords(', '  // a finish by its name') +
                  take('  const ST_LIGHT = [', "  // EXPCODES' FORK: BODY PAINT AS THE SAVE"))
        script += r"""
const assert = require('node:assert/strict');
const T = String, esc = String, ic = () => '', PM_BADGE = '';
const front = {slot:'light_tint_front'}, rear = {slot:'light_tint_rear'};
const car = {kind:'car', v:{mods:{words:['87781935','c92ebbd3'], slots:{
  light_tint_front:{part:'87781935'}, light_tint_rear:{part:'c92ebbd3'}}}}};
const MMHQ = {game:{tint:{[0x87781935]:['lf','ffff00','Yellow'], [0xc92ebbd3]:['lr','ffff00','Yellow']}}};
let slots = [front, rear];
const geSlots = () => slots, pmStore = () => ({}), geSwaps = () => ({}), stDoorIs = () => false;
const M = {cats:[{lk:'if'}, {lk:'ir'}], words:[], d:{opts:{}, optCat:new Map()}};
const panel = () => stLightUi({}, car, M, sl => '[' + sl.slot + ']');
assert.match(panel(), /Lamp tint[\s\S]*\[light_tint_front\]\[light_tint_rear\]/);
assert.doesNotMatch(panel(), /data-k="l[fr]"/);
slots = [front];
assert.match(panel(), /\[light_tint_front\][\s\S]*data-k="lr"/);
slots = [front, rear];
M.cats.push({lk:'lf', slot:front});
assert.doesNotMatch(panel(), /light_tint_front|data-k="lf"/);
MMHQ.game = null;  // older pack, no shared tint table
assert.match(panel(), /\[light_tint_rear\]/);
assert.doesNotMatch(panel(), /light_tint_front|data-k=/);
// Clearing the rear tint must remove its old colour from the preview even without an optCat entry.
const gePicks = () => ({light_tint_rear:'ef849027'});
assert.deepEqual(mmHqWords('file', car, M.d), [0x87781935, 0xef849027]);
"""
        result = nodescript.run(['node', '-e', script], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_labels_in_every_language(self):
        keys = [gm.LABELS[s] for s in NEW] + ['Bike parts', 'Written as the game keeps them: one word in the car’s record. '
                                                            'Only the headlight and tail light tints have been seen in a save so far, so keep a backup.']
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % code)).read_text(encoding='utf-8'))
            for k in keys:
                self.assertTrue(d.get(k), (code, k))
                self.assertNotEqual(d[k], k, (code, k))
                self.assertNotIn('—', d[k], (code, k))
                self.assertFalse(re.search(r'\{\d\}', d[k]), (code, k))


if __name__ == '__main__':
    unittest.main()
