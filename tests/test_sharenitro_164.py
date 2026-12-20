# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Nitro/boost crash via the shared-vehicle code import (nitrocrash-164 gap, found in review).

garage.py refuses a nitrous/KERS boost on the firetruck and wheelchair on the add, parked, studio-swap and quick-upgrade
paths (BOOST_CRASH_MODELS, test_garage_nitrocrash_164), because the game crashes when one of those vehicles is called or
spawned with a boost fitted. The shared-vehicle code import (vehicleshare.prepare) wrote the record's words straight from
the code, so a code (hand-made or edited) that named the firetruck or wheelchair with a boost word slipped the boost in
and built a save that crashes the game. vehicleshare.catalogue_check now refuses such a code (mod_boost_crash, the same
message), on both the {'car'} and {'code'} forms, so no write path lets a boost onto those models. A normal car's boost
and a non-boost firetruck/wheelchair build still import."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import garage as g
import garagemods as gm
import vehicleshare as vs
import test_vehicle_share as tv

FIRE = g.J('firetruk2')
WC = 0xb9c8d333
NITROUS = g.J('nitrous_boost_basic')
KERS = 0x1b6f6504
COMET = g.J('comet7')


def car(mh, words):
    return vs.check_car({'model': '%08x' % mh, 'preset': '00000000', 'name': ['00000000', '00000000'],
                         'plate': vs.PLACEHOLDERS[0], 'words': ['%08x' % w for w in words], 'rows': []})


class ShareImportBoostCrash(unittest.TestCase):
    def setUp(self):
        self.b = tv.car_save()

    def free_spot(self):
        return next(s['id'] for s in g.read(self.b)['spots'] if s['free'])

    def import_refused(self, entry):
        with self.assertRaises(fl.FeatureError) as e:
            g.apply(self.b, {'shared': [dict(entry, spot=self.free_spot())], 'experimental': True})
        return str(e.exception)

    def test_car_form_refused_on_both_models_and_boosts(self):
        for mh in (FIRE, WC):
            for w in (NITROUS, KERS):
                self.assertEqual(self.import_refused({'car': car(mh, [w])}), 'mod_boost_crash')

    def test_code_form_refused(self):
        # a boost also cannot slip in through an encoded SGV2 code (decode -> catalogue_check)
        code = vs.encode(car(FIRE, [NITROUS]))
        self.assertEqual(self.import_refused({'code': code}), 'mod_boost_crash')

    def test_replace_target_refused_too(self):
        v = g.read(self.b)['vehicles'][0]
        with self.assertRaises(fl.FeatureError) as e:
            g.apply(self.b, {'shared': [{'car': car(WC, [KERS]), 'replace': v['key']}], 'experimental': True})
        self.assertEqual(str(e.exception), 'mod_boost_crash')

    def test_catalogue_check_and_preview_surface_the_refusal(self):
        with self.assertRaises(fl.FeatureError) as e:
            vs.catalogue_check(car(FIRE, [NITROUS]))
        self.assertEqual(str(e.exception), 'mod_boost_crash')
        self.assertEqual(vs.preview(self.b, car(WC, [KERS]))['refused'], 'mod_boost_crash')

    def test_normal_car_with_a_boost_still_imports(self):
        out, log = g.apply(self.b, {'shared': [{'car': car(COMET, [NITROUS]), 'spot': self.free_spot()}],
                                    'experimental': True})
        self.assertTrue([e for e in log if e.get('step') == 'shared'])

    def test_non_boost_firetruck_build_still_imports(self):
        livery = gm.slots(FIRE)['livery']['options'][0]
        out, log = g.apply(self.b, {'shared': [{'car': car(FIRE, [livery]), 'spot': self.free_spot()}],
                                    'experimental': True})
        self.assertTrue([e for e in log if e.get('step') == 'shared'])


if __name__ == '__main__':
    unittest.main()
