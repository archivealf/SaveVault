# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.59.1, POLICE TRUNKS (garage.py; Discord, roxxiee.5oh, 1.58.0: "with the exception of the police Tempesta" the
police '19 Buffalo, Gauntlet Hellfire, Coquette D10 and Lowline she added wouldn't let her characters stow a bag).
1.57.0 to 1.59.0 gave a police look garagedata's trunk only, so every police look and variant but the Tempesta's and
the Montagne's went in with no trunk row. Now each gets its model's own trunk row, the plain car's; a car added before
gets it from the Trunks tab without experimental; a shared car whose code has no trunk row gets the model's."""
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: E402,F401  (puts engine/ on the path)
import featurelib as fl  # noqa: E402
import garage as g  # noqa: E402
import garagepolice as gp  # noqa: E402
import garagepolicevariants as gpv  # noqa: E402
import money  # noqa: E402
import vehicleshare as vs  # noqa: E402
from test_garage_trunks_add_157 import base_save, added, guids  # noqa: E402
from test_vehicle_share import car_save, H, KEY  # noqa: E402

J = money.joaat
TEMPESTA, BUFFALO6, LOWLINE, COQUETTE4, GAUNTLET4 = (J(n) for n in ('tempesta', 'buffalo6', 'lowline', 'coquette4', 'gauntlet4'))
ENFORCER = next(k for k, x in gpv.BY_KEY.items() if x['label'] == 'Enforcer Coquette')
HELLFIRE = next(k for k, x in gpv.BY_KEY.items() if x['label'] == 'Police Gauntlet Hellfire (config 15)')


def trunks(rows):
    return [r for r in rows if r[1] == g.S_TRUNK]


class TheRows(unittest.TestCase):
    def test_every_police_look_and_variant_has_its_models_trunk(self):
        looks = [mh for mh in g.MODELS if gp.police_parts(mh)]
        self.assertEqual(set(looks), {TEMPESTA, BUFFALO6, LOWLINE})
        for mh in looks:
            self.assertEqual(trunks(g._written_child_rows(mh, True)), [(g.TRUNK_ITEM[g.MODELS[mh]['trunk']], g.S_TRUNK, False)],
                             g.MODELS[mh]['name'])
        for key, x in gpv.BY_KEY.items():
            mh, size = x['model'], g.MODELS[x['model']]['trunk']
            want = [(g.TRUNK_ITEM[size], g.S_TRUNK, False)] if size else []
            self.assertEqual(trunks(g._written_child_rows(mh, True, key)), want, x['label'])

    def test_the_reported_cars(self):
        # the report's police cars: the '19 Buffalo and Lowline looks, the Coquette D10 and Gauntlet Hellfire variants
        for mh, key, size in ((BUFFALO6, None, 4), (LOWLINE, None, 4), (COQUETTE4, ENFORCER, 2), (GAUNTLET4, HELLFIRE, 2)):
            self.assertEqual(trunks(g._written_child_rows(mh, True, key)), [(g.TRUNK_ITEM[size], g.S_TRUNK, False)], hex(mh))

    def test_a_police_look_is_the_plain_cars_rows(self):
        # no game-made rows (the Tempesta has those): the plain car's wear and trunk rows, in the same order
        for mh in (BUFFALO6, LOWLINE):
            self.assertEqual(g._written_child_rows(mh, True), g._written_child_rows(mh))

    def test_the_tempesta_keeps_its_game_made_rows(self):
        self.assertEqual(g._written_child_rows(TEMPESTA, True), [r for r in gp.mod_rows(TEMPESTA) if r[0] not in g.TRACKER_ITEMS])
        self.assertEqual(len(trunks(g._written_child_rows(TEMPESTA, True))), 1)

    def test_no_trunk_where_the_model_has_none(self):
        # the Riot, the Ambulance, the Pumper: no size for the model, so no trunk row, as before
        for key, x in gpv.BY_KEY.items():
            if not g.MODELS[x['model']]['trunk']:
                self.assertEqual(trunks(g._written_child_rows(x['model'], True, key)), [], x['label'])


class TheAdd(unittest.TestCase):
    def setUp(self):
        self.base = base_save()

    def check(self, mh, key, size):
        a = {'model': fl.hexid(mh), 'record': 'donor', 'police': True}
        if key is not None:
            a['variant'] = fl.hexid(key)
        out, log = g.apply(self.base, {'add': [a]})
        row, kids, _v = added(out, guids(self.base), mh)
        tr = [k for k in kids if k['slot'] == g.S_TRUNK]
        self.assertEqual([(k['list'], k['item'], k['qty'], k['eq']) for k in tr], [(1, g.TRUNK_ITEM[size], 1, False)], hex(mh))
        self.assertEqual([(k['item'], k['slot'], k['eq']) for k in kids], g._written_child_rows(mh, True, key))
        car, = [c for c in g.read(out)['vehicles'] if c['model'] == fl.hexid(mh)]
        self.assertTrue(car['policeLook'])
        self.assertEqual((car['trunk']['size'], car['trunk']['slots']), (size, []))
        return out, car

    def test_police_looks(self):
        self.check(BUFFALO6, None, 4)
        self.check(LOWLINE, None, 4)
        self.check(TEMPESTA, None, 2)

    def test_police_variants(self):
        self.check(COQUETTE4, ENFORCER, 2)
        self.check(GAUNTLET4, HELLFIRE, 2)

    def test_a_bag_goes_in_with_the_add(self):
        # the Trunks tab's edit of the police car being added: a stash bag in its first slot, no experimental
        bag = {'slotIndex': 0, 'item': '0f8b3aa4', 'qty': 1, 'contents': [{'item': 'faef2a6a', 'qty': 5}]}
        out, _ = g.apply(self.base, {'add': [{'model': fl.hexid(BUFFALO6), 'record': 'donor', 'police': True,
                                               'trunkEdit': {'size': 4, 'slots': [bag]}}]})
        car, = [c for c in g.read(out)['vehicles'] if c['model'] == fl.hexid(BUFFALO6)]
        self.assertEqual(car['trunk']['size'], 4)
        self.assertEqual([s['item'] for s in car['trunk']['slots']], ['0f8b3aa4'])


class AddedBefore(unittest.TestCase):
    """A police look added by 1.57.0 to 1.59.0 (no trunk row): the Trunks tab gives it the model's trunk, Experimental off."""
    def test_the_trunks_tab_adds_it(self):
        base = base_save()
        with mock.patch.dict(g.MODELS[BUFFALO6], {'trunk': None}):     # what 1.57.0 to 1.59.0 wrote
            old, _ = g.apply(base, {'add': [{'model': fl.hexid(BUFFALO6), 'record': 'donor', 'police': True}]})
        r = g.read(old)
        car, = [c for c in r['vehicles'] if c['model'] == fl.hexid(BUFFALO6)]
        self.assertTrue(car['policeLook'])
        self.assertFalse((car.get('trunk') or {}).get('size'))
        # the page offers the model's size from the catalogue (ui/app.js gaTrunks: "Add a 4-slot trunk")
        m, = [x for x in r['catalogue'] if x['model'] == fl.hexid(BUFFALO6)]
        self.assertEqual(m['trunk'], 4)
        fixed, _ = g.apply(old, {'trunks': [{'guid': car['guid'], 'size': 4}]})
        car2, = [c for c in g.read(fixed)['vehicles'] if c['model'] == fl.hexid(BUFFALO6)]
        self.assertEqual((car2['trunk']['size'], car2['trunk']['slots']), (4, []))
        _row, kids, _v = added(fixed, guids(base), BUFFALO6)
        self.assertEqual([(k['item'], k['eq'], k['qty']) for k in kids if k['slot'] == g.S_TRUNK], [(g.TRUNK_ITEM[4], False, 1)])


class SharedCars(unittest.TestCase):
    def setUp(self):
        self.car = vs.export(car_save(), '%08x' % KEY)['car']   # a Chavos XS with a size-4 trunk row

    def test_a_code_without_a_trunk_gets_the_models(self):
        bare = dict(self.car, rows=[r for r in self.car['rows'] if int(r[1], 16) != g.S_TRUNK])
        self.assertEqual(len(bare['rows']), len(self.car['rows']) - 1)
        sh = vs.prepare({'car': bare})
        self.assertEqual(g.MODELS[H['chavosxs']]['trunk'], 4)
        self.assertEqual(trunks(sh['rows']), [(g.TRUNK_ITEM[4], g.S_TRUNK, False, 1)])
        self.assertEqual(sh['rows'][:-1], [(int(a, 16), int(s, 16), eq, q) for a, s, eq, q in bare['rows']])

    def test_a_code_with_a_trunk_keeps_it(self):
        sh = vs.prepare({'car': self.car})
        self.assertEqual(sh['rows'], [(int(a, 16), int(s, 16), eq, q) for a, s, eq, q in self.car['rows']])


if __name__ == '__main__':
    unittest.main()
