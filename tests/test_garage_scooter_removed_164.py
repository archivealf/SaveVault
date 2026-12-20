# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Removing a car takes it out of the ScooterBrothers request list (Discord, tedzisback, 1.64.0: "cars I removed still
show when requesting a vehicle"). In the game the phone / ScooterBrothers list reads the vehicle rows in the inventory
by their ItemId (garage.py AIRCRAFT CALLED WITH SCOOTERBROTHERS; the phone lists at most 40 vehicles, ui save_vehicle_limit),
and a called special vehicle is one such row on a road car's slot. These tests lock the invariant that drives that list:
after a remove, the car's row, its SerialNumber (in the inventory vehicle sublist and in ScriptVehicleTracking) and its
record are all gone, so nothing stale lingers for the list to show; a callable car still present stays listed.

Save Garage's garage remove already does this (it drops the row and record and takes the SerialNumber out of
ScriptVehicleTracking, _clean_tracking). No save-side list separate from the vehicle rows holds a removed car: the
request list the player sees is the game's own, rebuilt from the loaded save, so a car SG removed cannot come from the
save data. These tests guard that a future change to the remove path can't leave a stale request-list entry behind."""
import json
import os
import unittest

import synth                         # noqa: F401  adds engine/ to sys.path on import
import featurelib as fl
import garage as g
import money
from test_garage_upgrades import _make_garage_save
from test_vehicles_all_discovered import veh_save

LAZER, BANSHEE, MAVERICK = 0xb39b0ae6, 0xc1e908d2, 0x9d0450ca
COMET7 = g.J('comet7')
REAL = '/home/helm/projects/gta-6-save/research_scratch/local_save_structure/data/decrypted-original/sdimg_sce_sdmemory/memory.dat'


def _view(save):
    return g._view(fl.Save(save).text(money.SEC_INV))


def _inv_serials(save):
    """Every non-zero SerialNumber in the inventory vehicle sublist: what the phone / ScooterBrothers list reads."""
    return {r['cols'][g.V_SERIAL] & g.M32 for r in _view(save)['vehicles'] if r['cols'][g.V_SERIAL] & g.M32}


def _inv_keys(save):
    return {r['cols'][g.V_KEY] & g.M32 for r in _view(save)['vehicles'] if r['cols'][g.V_KEY] & g.M32}


def _tracked(save):
    try:
        return g._tracked_serials(json.loads(fl.Save(save).text(g.SEC_TRACK)))
    except (money.SaveError, ValueError, TypeError):
        return set()


def _row_ids(save, guid):
    for r in _view(save)['vehicles']:
        if ('%016x' % (r['guid'] & g.M64)) == guid:
            return r['cols'][g.V_SERIAL] & g.M32, r['cols'][g.V_KEY] & g.M32
    return None


class Synthetic(unittest.TestCase):
    """A called special vehicle (the ScooterBrothers list's own case) and a plain car in a built garage save."""

    def setUp(self):
        garage = fl.Save(_make_garage_save([]))
        comp = fl.Save(veh_save())
        self.base = synth.container([(h, garage.text(h)) for h in (g.SEC_INV, g.SEC_VEH)] +
                                    [(e[0], d) for e, d in zip(comp.ents, comp.secs)])
        self.spots = [o['id'] for o in g.read(self.base)['spots'] if o['free'] and not o['experimental']]

    def _added_guid(self, before, save):
        new = [v for v in g.read(save)['vehicles'] if v['guid'] not in before]
        self.assertEqual(len(new), 1)
        return new[0]

    def test_called_car_removed_leaves_the_list(self):
        before = {v['guid'] for v in g.read(self.base)['vehicles']}
        # a plain car that must survive, and a ScooterBrothers-called LAZER (listed under the road car's name)
        out, _ = g.apply(self.base, {'experimental': True, 'add': [{'model': fl.hexid(COMET7), 'spot': self.spots[0]}]})
        keep = self._added_guid(before, out)
        after_keep = {v['guid'] for v in g.read(out)['vehicles']}
        out, _ = g.apply(out, {'experimental': True,
                               'add': [{'model': fl.hexid(LAZER), 'slotModel': fl.hexid(BANSHEE), 'spot': self.spots[1]}]})
        called = self._added_guid(after_keep, out)
        self.assertEqual(called['slotModel'], 'Banshee')                 # in ScooterBrothers under the road car's name
        ser, key = _row_ids(out, called['guid'])
        self.assertIn(ser, _inv_serials(out))

        removed, log = g.apply(out, {'experimental': True, 'remove': ['guid:' + called['guid']]})
        self.assertTrue(any(x.get('step') == 'remove' for x in log))
        guids = {v['guid'] for v in g.read(removed)['vehicles']}
        self.assertNotIn(called['guid'], guids)                         # gone from the list
        self.assertIn(keep['guid'], guids)                              # the present car still there
        self.assertNotIn(ser, _inv_serials(removed))                    # no stale serial in the vehicle sublist
        self.assertNotIn(key, _inv_keys(removed))                       # no stale record key on any row
        self.assertNotIn(ser, _tracked(removed))                        # and not left in ScriptVehicleTracking

    def test_add_then_remove_is_a_round_trip(self):
        out, _ = g.apply(self.base, {'experimental': True,
                                     'add': [{'model': fl.hexid(LAZER), 'slotModel': fl.hexid(BANSHEE), 'spot': self.spots[0]}]})
        g0 = {v['guid'] for v in g.read(self.base)['vehicles']}
        called = self._added_guid(g0, out)
        back, _ = g.apply(out, {'experimental': True, 'remove': ['guid:' + called['guid']]})
        # the inventory and the vehicle records return to the original bytes (garage.py: the stats and compendium the
        # add touched stay as it left them, but nothing of the car's row or record is left to show in the list)
        self.assertEqual(fl.Save(back).text(money.SEC_INV), fl.Save(self.base).text(money.SEC_INV))
        self.assertEqual(fl.payload(fl.Save(back).text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS],
                         fl.payload(fl.Save(self.base).text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS])


@unittest.skipUnless(os.path.exists(REAL), 'the real decrypted save is not on this machine')
class RealSave(unittest.TestCase):
    """A plain garage car on one of the owner's decrypted saves: removing it clears it from the request list."""

    def setUp(self):
        self.base = open(REAL, 'rb').read()

    def test_garage_car_removed_leaves_the_list(self):
        v = _view(self.base)
        main_garage = {(gg['pid'], gg['ambient']) for gg in g._garages(v)}
        parked = [r for r in v['vehicles'] if g._locate_vehicle(v, r, main_garage)[0] == 'garage']
        self.assertGreaterEqual(len(parked), 2, 'need two parked cars to prove one survives')
        target = '%016x' % (parked[0]['guid'] & g.M64)
        keep = '%016x' % (parked[1]['guid'] & g.M64)
        ser, key = _row_ids(self.base, target)

        self.assertIn(ser, _inv_serials(self.base))
        out, log = g.apply(self.base, {'experimental': True, 'remove': ['guid:' + target]})
        self.assertTrue(any(x.get('step') == 'remove' for x in log))
        guids = {'%016x' % (r['guid'] & g.M64) for r in _view(out)['vehicles']}
        self.assertNotIn(target, guids)
        self.assertIn(keep, guids)
        self.assertNotIn(ser, _inv_serials(out))
        self.assertNotIn(key, _inv_keys(out))
        self.assertNotIn(ser, _tracked(out))


if __name__ == '__main__':
    unittest.main()
