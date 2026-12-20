# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Replacing a parked car with a game configuration look or Standout Vehicle, in place (garage.py replace + the add's
standout path: STANDOUT VEHICLES, GAME CONFIGURATION LOOKS). The replacement keeps the garage spot, the old car's rows
and record go completely, and an invalid target is refused before anything is written. Synthetic saves only."""
import pathlib
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import test_garage_upgrades as tu
from test_vehicles_all_discovered import veh_save
import featurelib as fl
import garage
import money
import standout

M32 = 0xffffffff
H = {m['name']: mh for mh, m in garage.MODELS.items()}
TEMPESTA = 0x1044926f
GOLD = 0x6a3806d9                    # the Gold Rush Tempesta: a plain Standout Vehicle (not police, not called)


def keys(b):
    v = garage._view(fl.Save(b).text(money.SEC_INV))
    return sorted('%08x' % (r['cols'][garage.V_KEY] & M32) for r in v['vehicles'])


def records(b):
    recs = fl.payload(fl.Save(b).text(garage.SEC_VEH), garage.SEC_VEH)[garage.K_RECORDS]
    return sorted('%08x' % (r[garage.K_REC_ID] & M32) for r in recs)


class ReplaceWithConfig(unittest.TestCase):
    def setUp(self):
        # a garage save with two parked cars, merged with the vehicles-compendium sections the standout path reads
        gar = fl.Save(tu._make_garage_save([{'model': 'comet7', 'spot': 0, 'key': 0x1001},
                                            {'model': 'tulip', 'spot': 1, 'key': 0x1002}]))
        comp = fl.Save(veh_save())
        self.b = synth.container([(h, gar.text(h)) for h in (garage.SEC_INV, garage.SEC_VEH)] +
                                 [(e[0], data) for e, data in zip(comp.ents, comp.secs) if e[0] not in (garage.SEC_INV, garage.SEC_VEH)])
        self.r = garage.read(self.b)
        self.car = next(v for v in self.r['vehicles'] if v['key'] == '00001001')
        self.recipe = standout.recipe(TEMPESTA, GOLD)

    def _choice(self, **extra):
        pick = dict({'key': '00001001', 'model': fl.hexid(TEMPESTA), 'standout': fl.hexid(GOLD)}, **extra)
        return {'experimental': True, 'replace': [pick]}

    def test_replace_swaps_the_config_in_place(self):
        out, log = garage.apply(self.b, self._choice())
        r2 = garage.read(out)
        # one car out, one in: the count is unchanged and the old record key is gone
        self.assertEqual(len(r2['vehicles']), len(self.r['vehicles']))
        self.assertNotIn('00001001', keys(out))
        self.assertNotIn('00001001', records(out))
        self.assertIn('00001002', keys(out))                         # the other car is untouched
        # the Standout stands in the freed spot, written as the game writes that configuration
        view = garage._view(fl.Save(out).text(money.SEC_INV))
        new = next(c for c in view['vehicles'] if c['item'] == self.recipe['item'])
        self.assertEqual(new['cols'][garage.V_PRESET] & M32, self.recipe['saved_preset'])
        placed = next(v for v in r2['vehicles'] if v['model'] == fl.hexid(TEMPESTA))
        self.assertEqual(placed['spotId'], self.car['spotId'])       # same garage, same spot
        self.assertEqual([x.get('step') for x in log if x.get('step') in ('remove', 'vehicle')], ['remove', 'vehicle'])

    def test_no_leftover_rows_from_the_old_car(self):
        v0 = garage._view(fl.Save(self.b).text(money.SEC_INV))
        old = next(r for r in v0['vehicles'] if (r['cols'][garage.V_KEY] & M32) == 0x1001)
        sub = {r['guid'] for r in garage._subtree(v0, old['guid'])}
        out, _ = garage.apply(self.b, self._choice())
        v1 = garage._view(fl.Save(out).text(money.SEC_INV))
        self.assertFalse(sub & {r['guid'] for r in v1['rows']})      # none of the old car's rows remain

    def test_applying_again_changes_nothing(self):
        out, _ = garage.apply(self.b, self._choice())
        self.assertEqual(garage.apply(out, self._choice()), (out, []))

    def test_invalid_target_is_refused(self):
        with self.assertRaises(fl.FeatureError) as cm:              # a preset the model has no recipe for
            garage.apply(self.b, self._choice(standout='deadbeef'))
        self.assertEqual(cm.exception.args[0], 'unknown_standout')

    def test_a_config_replacement_needs_experimental(self):
        with self.assertRaises(fl.FeatureError) as cm:
            garage.apply(self.b, {'replace': [{'key': '00001001', 'model': fl.hexid(TEMPESTA), 'standout': fl.hexid(GOLD)}]})
        self.assertEqual(cm.exception.args[0], 'experimental_only')

    def test_standout_and_police_together_is_refused(self):
        with self.assertRaises(fl.FeatureError) as cm:
            garage.apply(self.b, self._choice(police=True))
        self.assertEqual(cm.exception.args[0], 'bad_request')


if __name__ == '__main__':
    unittest.main()
