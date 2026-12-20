# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
""""That part of the save is read-only." (Discord #issues, 7 Dec 2026, 1.54.0, a manual save): a parked car switched
onto its police spec (garage.py POLICE SPEC, #155) and given a new plate or an upgrade in the same edit was refused
read_only, though read() offered all three on that car.

The spec switch was written in place before the rest of the edit was planned, and a car on its police spec reads as
'layout' for PLATES and UPGRADES (its record no longer names the model's base spec), so the plate or the upgrade planned
after it found a car it couldn't change. The spec now goes after the rest, as if the plate and the upgrade had been saved
first, which a PS5 save takes: the same bytes as the two edits one after the other."""
import os
import pathlib
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import test_garage_rebuild as tr
import featurelib as fl
import garage as g
from money import joaat as J

BISON = J('bison1800')                       # a PS5-tested police spec (#155), so no Experimental needed
SARC0005 = ('/home/helm/projects/gta-6-save/backups/20261124-052755_session-20261124-052644/decrypted-original/'
            'sdimg_SAVEDATASARC0005/SARC0005')


class SpecWithPlateAndUpgrade(unittest.TestCase):
    def parked(self, path):
        if not os.path.exists(path):
            self.skipTest('the save is not on this computer')
        base = open(path, 'rb').read()
        r = g.read(base)
        kinds = {p['id']: p['kind'] for p in r['properties']}
        spot = next(o['id'] for o in r['spots'] if o['free'] and not o['experimental'] and kinds[o['property']] == 'garage')
        plain, _ = g.apply(base, {'add': [{'model': fl.hexid(BISON), 'spot': spot, 'record': 'donor'}]})
        car = next(v for v in g.read(plain)['vehicles'] if v.get('spotId') == spot)
        self.assertEqual((car['policeSpec'], car['specEdit'], car['plateEdit'], car['upgradeEdit']), (False, True, True, True))
        return plain, car

    def check(self, path):
        plain, car = self.parked(path)
        k = car['key']
        spec = {'specs': [{'key': k, 'police': True}]}
        rest = {'plates': [{'key': k, 'from': car['plate'], 'to': 'ABC123'}], 'upgrades': [{'key': k, 'add': ['turbo']}]}
        for part in ({'plates': rest['plates']}, {'upgrades': rest['upgrades']}, rest):
            out, log = g.apply(plain, dict(spec, **part))           # 1.54.0: read_only
            self.assertEqual(log[-1]['step'], 'police_spec')
            first, _ = g.apply(plain, part)
            self.assertEqual(out, g.apply(first, spec)[0])          # as the rest saved first, then the spec
        now = next(v for v in g.read(out)['vehicles'] if v['key'] == k)
        self.assertTrue(now['policeSpec'])
        self.assertEqual(now['plate'].replace(' ', ''), 'ABC123')
        # a car on its police spec reads no upgrades ('layout'), so the turbo is read on the edit before the spec
        self.assertIn('turbo', next(v for v in g.read(first)['vehicles'] if v['key'] == k)['upgrades']['installed'])
        # the spec alone and the rest alone are as before
        self.assertEqual(len(g.apply(plain, spec)[1]), 1)
        self.assertEqual(len(g.apply(plain, rest)[1]), 2)

    def test_the_playthrough_save(self):
        self.check(tr.REAL)

    def test_sarc0005(self):
        self.check(SARC0005)


if __name__ == '__main__':
    unittest.main()
