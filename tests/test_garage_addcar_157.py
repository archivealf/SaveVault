# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""addcar-157 (Discord, 10 Dec 2026): added cars and garage spots, and added road cars that crash when called.

kevin3606_: "when maxed out at 40 using the experimental garages it'll freeze the game or put the added cars in
'spot 1' when there is already a car there". garage.py picks a spot from _taken (CHOOSING A SPOT): a car standing in a
garage spot, or a car outside the garages naming a property and spot. A car standing in ONE garage whose columns
(Properties, ParkingSpots) name ANOTHER property's spot was left out, so that spot was given to an added car; the
owner's own saves hold such a car (a car in Port Gellhorn Station Garage naming Shore Court Garage spot 1). Since
1.57.0 every spot a row names holds, and the add takes the next free one or is refused. These tests check, on
synthetic saves with full and partly full garages up to the phone's 40: no added car ever gets a spot a car stands in
or names (a phone-list, impounded or edition car, a car in another garage, a car added in the same edit), a car going
out in the same edit frees its spot, and with no free spot the add is refused.

beeb.o, hearts4icecoffee, vzfg: added Sandking XL, '70 Ganado, Coquette, '19 Buffalo, '07 Buffalo and Akane crash
when ScooterBrothers delivers them. Nothing written differs from a game-written car of the shape the game writes, so
the cause is not known (dev_scratch/research/addcar-157.md); these cars carry a warning on their Add card
(CRASH_WARN_CALL, crashWarnCallText), in all 14 languages. A car standing in a garage that the page lists with the
loose cars (another car holds its spot) says "In a garage" and can be removed there."""
import json
import pathlib
import shutil
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth
import nodescript
import featurelib as fl
import garage as g
import money
import test_garage_upgrades as tu
import test_garage_remove as tr
from test_vehicles_all_discovered import veh_save

M32 = 0xffffffff
ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = ROOT / 'ui' / 'app.js'
I18N = ROOT / 'ui' / 'i18n'
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW']
TULIP, ALLANDER, COMET = '%08x' % g.J('tulip'), '%08x' % g.J('allander'), '%08x' % g.J('comet7')


def with_compendium(b):
    """The garage sections of a synthetic save with the rest of a save that has a compendium (an add lists the model)."""
    gsave, comp = fl.Save(b), fl.Save(veh_save())
    return synth.container([(h, gsave.text(h)) for h in (g.SEC_INV, g.SEC_VEH)] +
                           [(e[0], d) for e, d in zip(comp.ents, comp.secs) if e[0] not in (g.SEC_INV, g.SEC_VEH)])


def set_cols(b, index, **cols):
    """b with vehicle row `index` (the vehicles list's order) given the columns asked: prop (a property id), park (a
    spot index) and impound (an impound lot id)."""
    s = fl.Save(b)
    pl = fl.payload(s.text(money.SEC_INV), money.SEC_INV)
    veh = pl[g.K_INVS][0][g.K_VEH]

    def col(k):
        c = veh[k]
        return c if isinstance(c, list) else c['$data']
    if 'prop' in cols:
        col(g.V_PROP)[index] = g._s32(cols['prop'])
    if 'park' in cols:
        col(g.V_PARK)[index] = g._s32(g.SPOT[cols['park']])
    if 'impound' in cols:
        col(g.V_IMPOUND)[index] = g._s32(cols['impound'])
    s.set_text(money.SEC_INV, synth.code_section(money.SEC_INV, pl))
    return s.build()


def pids(b):
    gs = g._garages(g._view(fl.Save(b).text(money.SEC_INV)))
    return next(x['pid'] for x in gs if x['capacity'] == 2), next(x['pid'] for x in gs if x['capacity'] == 1)


def spots_of(b):
    """[spot id of every car standing in a garage spot], in the vehicles list's order."""
    v = g._view(fl.Save(b).text(money.SEC_INV))
    mg = {(x['pid'], x['ambient']) for x in g._garages(v)}
    out = []
    for r in v['vehicles']:
        where, spot = g._locate_vehicle(v, r, mg)
        if where == 'garage' and spot:
            out.append(g._spot_id(*spot))
    return out


def added_spots(log):
    return [x['spot'] for x in log if x.get('step') == 'vehicle']


def free(b):
    return {sp['id']: sp['free'] for sp in g.read(b)['spots']}


class NamedSpots(unittest.TestCase):
    """A spot another car's columns name is never given to an added car (CHOOSING A SPOT, 1.57.0)."""

    def car_in_other_garage(self):
        # one car standing in the 1-spot garage whose columns name the 2-spot garage's spot 1, the spot garage.py
        # fills a garage_02 from (where the game parks): the shape the owner's saves hold
        b = with_compendium(tu._make_garage_save([{'model': 'chavosxs', 'spot': 2, 'key': 0x1001}]))
        p2, _p1 = pids(b)
        return set_cols(b, 0, prop=p2, park=1), p2

    def test_a_car_in_another_garage_holds_the_spot_its_columns_name(self):
        b, p2 = self.car_in_other_garage()
        self.assertFalse(free(b)['%08x:1' % p2])                 # the page shows it Taken
        self.assertTrue(free(b)['%08x:0' % p2])
        out, log = g.apply(b, {'add': [{'model': TULIP}]})
        self.assertEqual(added_spots(log), ['%08x:0' % p2])      # 1.56.0 put it in spot 1 (index 1, "Spot 2")
        with self.assertRaises(fl.FeatureError) as e:            # asked for by name: refused
            g.apply(b, {'add': [{'model': TULIP, 'spot': '%08x:1' % p2}]})
        self.assertEqual(str(e.exception), 'spot_taken')

    def test_with_every_other_spot_full_the_add_is_refused(self):
        b, p2 = self.car_in_other_garage()
        b, _ = g.apply(b, {'add': [{'model': TULIP}]})           # takes the 2-spot garage's spot 0
        with self.assertRaises(fl.FeatureError) as e:
            g.apply(b, {'add': [{'model': ALLANDER}]})
        self.assertEqual(str(e.exception), 'no_free_spot')
        self.assertEqual(sorted(set(spots_of(b))), sorted(spots_of(b)))

    def test_a_car_in_its_own_property_holds_only_its_own_spot(self):
        # the columns don't say indoor or parking: a car standing in the property its columns name holds its own spot
        # and nothing more, as before (applying an add again stays a no-op)
        b = with_compendium(tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001}]))
        p2, _p1 = pids(b)
        f = free(b)
        self.assertFalse(f['%08x:0' % p2])
        self.assertTrue(f['%08x:1' % p2])
        out, log = g.apply(b, {'add': [{'model': TULIP}]})
        self.assertEqual(added_spots(log), ['%08x:1' % p2])
        out2, log2 = g.apply(out, {'add': [{'model': TULIP, 'spot': '%08x:1' % p2}]})
        self.assertEqual(out2, out)                               # the same add again changes nothing

    def phone(self, storage='pool', **cols):
        b = with_compendium(tr._make_phone_save([{'model': 'tulip', 'storage': storage}]))
        p2, p1 = pids(b)
        v = g._view(fl.Save(b).text(money.SEC_INV))
        idx = next(i for i, r in enumerate(v['vehicles']) if r['item'] == g.MODELS[g.J('tulip')]['item'])
        return set_cols(b, idx, prop=p1, park=0, **cols), p1

    def test_a_phone_list_car_naming_a_spot_holds_it(self):
        b, p1 = self.phone()
        self.assertFalse(free(b)['%08x:0' % p1])
        with self.assertRaises(fl.FeatureError) as e:
            g.apply(b, {'add': [{'model': COMET, 'spot': '%08x:0' % p1}]})
        self.assertEqual(str(e.exception), 'spot_taken')

    def test_an_impounded_car_naming_a_spot_holds_it(self):
        b, p1 = self.phone(storage='personal', impound=0x007845b8)
        self.assertFalse(free(b)['%08x:0' % p1])
        out, log = g.apply(b, {'add': [{'model': COMET}]})
        self.assertNotIn('%08x:0' % p1, added_spots(log))


class SameEdit(unittest.TestCase):
    def empty(self):
        return with_compendium(tu._make_garage_save([]))

    def test_cars_added_together_take_different_spots(self):
        b = self.empty()
        out, log = g.apply(b, {'add': [{'model': TULIP}, {'model': ALLANDER}, {'model': COMET}]})
        got = added_spots(log)
        self.assertEqual(len(got), 3)
        self.assertEqual(len(set(got)), 3)
        self.assertEqual(sorted(spots_of(out)), sorted(got))
        self.assertFalse(any(free(out).values()))

    def test_one_more_than_the_free_spots_is_refused(self):
        b = self.empty()
        with self.assertRaises(fl.FeatureError) as e:
            g.apply(b, {'add': [{'model': TULIP}, {'model': ALLANDER}, {'model': COMET}, {'model': '%08x' % g.J('banshee')}]})
        self.assertEqual(str(e.exception), 'no_free_spot')

    def test_two_cars_asked_into_one_spot_are_refused(self):
        b = self.empty()
        p2, _p1 = pids(b)
        with self.assertRaises(fl.FeatureError) as e:
            g.apply(b, {'add': [{'model': TULIP, 'spot': '%08x:0' % p2}, {'model': ALLANDER, 'spot': '%08x:0' % p2}]})
        self.assertEqual(str(e.exception), 'spot_taken')

    def test_a_car_going_out_frees_its_spot_for_a_car_coming_in(self):
        b = with_compendium(tu._make_garage_save([{'model': 'chavosxs', 'spot': 0, 'key': 0x1001},
                                                  {'model': 'tulip', 'spot': 1, 'key': 0x1002},
                                                  {'model': 'comet7', 'spot': 2, 'key': 0x1003}]))
        p2, _p1 = pids(b)
        out, log = g.apply(b, {'remove': ['00001002'], 'add': [{'model': ALLANDER, 'spot': '%08x:1' % p2}]})
        self.assertEqual(added_spots(log), ['%08x:1' % p2])
        self.assertEqual(sorted(spots_of(out)), sorted(set(spots_of(out))))   # one car a spot
        self.assertEqual(len(spots_of(out)), 3)
        # a removal that matches no car frees nothing: the add is refused
        with self.assertRaises(fl.FeatureError) as e:
            g.apply(b, {'remove': ['0000beef'], 'add': [{'model': ALLANDER, 'spot': '%08x:1' % p2}]})
        self.assertEqual(str(e.exception), 'spot_taken')


class NearForty(unittest.TestCase):
    """Saves at 37 to 40 vehicles: the 40 limit and the free spots together."""

    def save(self, loose):
        cars = [{'model': 'tulip', 'storage': 'pool', 'serial': 0x9000 + i} for i in range(loose)]
        return with_compendium(tr._make_phone_save(cars))         # + one car parked in the 2-spot garage's spot 0

    def count(self, b):
        return len(g._view(fl.Save(b).text(money.SEC_INV))['vehicles'])

    def test_up_to_forty_each_car_gets_its_own_free_spot(self):
        b = self.save(37)                                          # 38 vehicles, 2 spots free
        self.assertEqual(self.count(b), 38)
        out, log = g.apply(b, {'add': [{'model': ALLANDER}, {'model': COMET}]})
        self.assertEqual(self.count(out), 40)
        self.assertEqual(len(set(added_spots(log))), 2)
        self.assertEqual(sorted(spots_of(out)), sorted(set(spots_of(out))))
        self.assertFalse(any(free(out).values()))

    def test_at_forty_with_a_spot_free_the_limit_refuses(self):
        b = self.save(38)                                          # 39 vehicles, 2 spots free
        out, _ = g.apply(b, {'add': [{'model': ALLANDER}]})        # 40
        self.assertTrue(any(free(out).values()))
        with self.assertRaises(fl.FeatureError) as e:
            g.apply(out, {'add': [{'model': COMET}]})
        self.assertEqual(str(e.exception), 'vehicle_limit')

    def test_more_cars_than_spots_near_forty_is_refused_not_doubled_up(self):
        b = self.save(36)                                          # 37 vehicles, 2 spots free, room for 3 by count
        with self.assertRaises(fl.FeatureError) as e:
            g.apply(b, {'add': [{'model': ALLANDER}, {'model': COMET}, {'model': '%08x' % g.J('banshee')}]})
        self.assertEqual(str(e.exception), 'no_free_spot')


class RealSave(unittest.TestCase):
    """The owner's game-written save with the car in Port Gellhorn Station Garage naming Shore Court Garage spot 1."""
    PATH = pathlib.Path('/home/helm/projects/gta-6-save/research_scratch/leonida/birdtest/SARC0000')

    @unittest.skipUnless(PATH.exists(), 'the owner\'s save is not on this machine')
    def test_the_named_spot_shows_taken_and_no_spot_is_doubled(self):
        b = self.PATH.read_bytes()
        out = g.read(b)
        f = {sp['id']: sp['free'] for sp in out['spots']}
        self.assertIn('82398b06:0', f)
        self.assertFalse(f['82398b06:0'])
        if '82398b06:ambient:0' in f:
            self.assertFalse(f['82398b06:ambient:0'])
        try:
            res, log = g.apply(b, {'add': [{'model': TULIP}], 'experimental': True})
        except fl.FeatureError as e:
            self.assertIn(str(e), ('no_free_spot', 'parking_only', 'vehicle_limit'))
            return
        taken = g._taken(g._view(fl.Save(b).text(money.SEC_INV)))
        for sp in added_spots(log):
            pid, rest = sp.split(':', 1)
            amb = rest.startswith('ambient:')
            self.assertNotIn((int(pid, 16), amb, int(rest.split(':')[-1])), taken)


class CallWarning(unittest.TestCase):
    def test_reported_models_carry_the_call_warning_with_a_reason(self):
        for n in ('sandking_4dr', 'ganado', 'coquette', 'buffalo6', 'buffalo', 'akane'):
            self.assertIn(g.J(n), g.CRASH_WARN_CALL, n)
            self.assertTrue(g.CRASH_WARN_CALL[g.J(n)].strip(), n)
        self.assertIn('kit', g.CRASH_WARN_CALL[g.J('ganado')])
        self.assertNotIn('—', g.CRASH_WARN_CALL_TEXT)
        self.assertIn('backup', g.CRASH_WARN_CALL_TEXT)
        self.assertIn('ScooterBrothers', g.CRASH_WARN_CALL_TEXT)

    def test_read_gives_the_flag_and_the_text(self):
        out = g.read(with_compendium(tu._make_garage_save([])))
        self.assertEqual(out['crashWarnCallText'], g.CRASH_WARN_CALL_TEXT)
        cat = {c['model']: c for c in out['catalogue']}
        self.assertTrue(cat['%08x' % g.J('sandking_4dr')]['crashWarnCall'])
        self.assertFalse(cat[ALLANDER]['crashWarnCall'])
        self.assertFalse(cat[ALLANDER]['crashWarn'])

    def test_the_warning_changes_nothing_written(self):
        b = with_compendium(tu._make_garage_save([]))
        out, log = g.apply(b, {'add': [{'model': '%08x' % g.J('sandking_4dr')}]})
        self.assertEqual(len(added_spots(log)), 1)


NODE = r"""
const assert = require('assert');
const src = require('fs').readFileSync(process.argv[1], 'utf8');
const grab = name => { const i = src.indexOf('  function ' + name + '('); assert.ok(i >= 0, name); return src.slice(i, src.indexOf('\n  }\n', i) + 4); };
const line = a => { const i = src.indexOf(a); assert.ok(i >= 0, a); let j = src.indexOf(';\n', i); return src.slice(i, j + 2); };
const esc = s => String(s), T = s => s, nf = {format: n => String(n)};
const S = {garage: {f: {crashWarnText: 'SPAWN', crashWarnCallText: 'CALL', maxVehicles: 40, vehicles: []}}};
eval((line('  const gaCrashProne =') + line('  const gaCrashWarn =')).replace(/^  const /gm, 'var ') + grab('gaLooseWhere'));
const out = {};
out.call = gaCrashWarn('f', {}, {crashWarnCall: true});
out.callSlot = gaCrashWarn('f', {slotModel: 'c1e908d2'}, {crashWarnCall: true});
out.plain = gaCrashWarn('f', {}, {});
out.spawn = gaCrashWarn('f', {}, {crashWarn: true});
out.whereGarage = gaLooseWhere({where: 'garage', storage: null});
out.wherePool = gaLooseWhere({where: 'storage', storage: 'pool'});
out.wherePersonal = gaLooseWhere({where: 'storage', storage: 'personal'});
console.log(JSON.stringify(out));
"""

NEW_KEYS = [
    g.CRASH_WARN_CALL_TEXT,
    'In a garage',
    'A car in a garage shows here when another car holds its spot, or when its spot isn’t one this page lists, so it '
    'can still be removed.',
    'A player reports that at 40, with every spot full, ScooterBrothers couldn’t deliver cars and the game froze. If '
    'you call cars, keep a place or two free.',
]


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = nodescript.run(['node', '-e', NODE, str(UI)], capture_output=True, text=True, timeout=60)
        if r.returncode:
            raise AssertionError(r.stderr)
        cls.out = json.loads(r.stdout)

    def test_call_warning_on_the_add_card(self):
        self.assertIn('CALL', self.out['call'])
        self.assertNotIn('SPAWN', self.out['call'])
        self.assertEqual(self.out['plain'], '')
        self.assertIn('SPAWN', self.out['spawn'])
        self.assertNotIn('CALL', self.out['callSlot'])        # a car called as another carries the call category's

    def test_a_garage_car_with_the_loose_cars_says_so(self):
        self.assertEqual(self.out['whereGarage'], 'In a garage')
        self.assertEqual(self.out['wherePool'], 'Phone list')
        self.assertEqual(self.out['wherePersonal'], 'Personal vehicle')


class PageSource(unittest.TestCase):
    app = UI.read_text(encoding='utf-8')

    def test_search_finds_a_called_car_by_its_scooterbrothers_name(self):
        self.assertIn("${c.v?.slotModel || ''}", self.app)
        self.assertIn("${v.slotModel || ''}", self.app)

    def test_taking_out_a_loose_car_keeps_another_cars_removal(self):
        i = self.app.index("if (a === 'ga-rmloose')")
        body = self.app[i:self.app.index('gaTidy(s.file); gaRender();', i)]
        self.assertNotIn('if (car.v?.spotId) delete g.remove[car.v.spotId]', body)
        self.assertIn('sr.ident === gaLooseId(car.v)', body)

    def test_garage_filter_and_note_for_loose_garage_cars(self):
        self.assertIn("['garage', 'In a garage', '']", self.app)
        self.assertIn('ga-loose-garage', self.app)

    def test_limit_card_has_the_call_advice(self):
        self.assertIn(NEW_KEYS[3], self.app)


class Translations(unittest.TestCase):
    def test_every_new_string_in_every_language(self):
        for code in LANGS:
            d = json.loads((I18N / f'{code}.json').read_text(encoding='utf-8'))
            for k in NEW_KEYS:
                self.assertIn(k, d, (code, k[:50]))
                self.assertTrue(d[k] and d[k] != k, (code, k[:50]))
                self.assertNotIn('—', d[k], (code, k[:50]))
                self.assertIn('ScooterBrothers' if 'ScooterBrothers' in k else '', d[k], (code, k[:50]))


if __name__ == '__main__':
    unittest.main()
