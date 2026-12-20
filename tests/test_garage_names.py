"""Garage names and edition garages (engine/garagedata.py PROPERTIES and EDITION_CARS; 1.48.0).

The names come from ricothebold's checks in the game. Del Rio Boulevard Garage (03a8c82a) and Southside Storage
(6a1e2fa5) are in his game-written save, so they are no longer "edited saves only" (layout "game"). The '55 Stanier's
edition garage stays 6b73f22b (Port Gellhorn Station Garage): every game-written save of the owner's with the car
parked names it until the player parked it elsewhere (82398b06, Shore Court Garage, in the 2 Dec saves and in
ricothebold's). The Dominator Buggy and the '55 Stanier are flagged garageOnly: their one-spot garage goes with them."""
import pathlib
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import garage
import test_garage_tracker as tt

NAMES = {0x03a8c82a: 'Del Rio Boulevard Garage', 0x6a1e2fa5: 'Southside Storage', 0x82398b06: 'Shore Court Garage',
         0x846ae545: 'Persistence Road Garage', 0x25797657: 'Atlantic Court Garage', 0x7223969a: 'Wyatt Motors',
         0x4035403b: 'Vela Rota Drive Garage', 0x3ce76600: 'Mitchel Auto Center', 0x1d2920c4: 'Bonita Court Garage',
         0xd11302f8: '7th Ave Garage', 0x6b73f22b: 'Port Gellhorn Station Garage'}


class Names(unittest.TestCase):
    def test_names(self):
        for pid, name in NAMES.items():
            self.assertEqual(garage.property_label(pid), name)
            self.assertEqual(garage.PROPERTIES[pid]['label'], name)

    def test_seen_in_a_game_save(self):
        for pid in (0x03a8c82a, 0x6a1e2fa5):
            self.assertEqual(garage.PROPERTIES[pid]['layout'], 'game')
            self.assertEqual(garage.PROPERTIES[pid]['kind'], 'garage')

    def test_stanier_keeps_its_edition_garage(self):
        self.assertEqual(garage.EDITIONS[garage.J('stanier55')]['garage'], 0x6b73f22b)
        self.assertEqual(garage.PROPERTIES[0x6b73f22b]['kind'], 'edition')

    @unittest.skipUnless(tt.HAVE_BACKUP, 'the owner\'s 24 Nov 2026 backup is not on this machine')
    def test_edition_cars_read(self):
        r = garage.read(tt.backup(5))
        eds = {e['name']: e for e in r['editionCars']}
        self.assertEqual({n for n, e in eds.items() if e['garageOnly']}, {'dominatorbuggy', 'stanier55'})
        self.assertEqual(eds['stanier55']['garageLabel'], 'Port Gellhorn Station Garage')
        st = next(v for v in r['vehicles'] if v['model'] == '%08x' % garage.J('stanier55'))
        self.assertEqual((st['where'], st['spotId']), ('exclusive', '6b73f22b:0'))


if __name__ == '__main__':
    unittest.main()
