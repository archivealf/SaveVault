# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""WIDER CALLS (garage.py CALLABLE_EXP, 1.57.0, EXPERIMENTAL, not tested on a PS5). From expcodes' fork
(github.com/expcodes/save-garage, my-mods branch, engine/garage.py CALL_CLASSES), ported with credit in CREDITS.md:
trucks, boats, SUVs, industrial, emergency, utility, transport, off-road, other land vehicles and bikes can be called
with ScooterBrothers from a road car's slot like an aircraft. Trains, trailers and Unclassified (the wheelchair that
crashed the game) never; HELD_BACK and the edition cars never. read() keeps 'callable' for the PS5-tested set and marks
the new ones 'callableExp'; a call needs "experimental": true as every call does; the page never ticks one by default
and shows the crash warning on its card."""
from pathlib import Path
import re
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import synth  # noqa: F401,E402  (adds engine/ to sys.path)
import featurelib as fl
import garage as g
from test_garage_aircraft_call import Mixin, Synthetic

ROOT = Path(__file__).resolve().parents[1]
MULE, WHEELCHAIR, AMLC2, SEASHARK = g.J('mule'), 0xb9c8d333, 0x194ee929, 0xc2974024


class Sets(unittest.TestCase):
    def test_classes(self):
        self.assertTrue(g.CALLABLE_EXP and not (g.CALLABLE_EXP & g.CALLABLE))
        self.assertEqual(g.CALL_ANY, g.CALLABLE | g.CALLABLE_EXP)
        classes = {g.MODELS[mh]['class'] for mh in g.CALLABLE_EXP}
        self.assertLessEqual(classes, set(g.CALL_CLASSES_EXP))
        self.assertFalse(classes & {'Trains', 'Trailers', 'Unclassified', 'Aircraft'})
        self.assertNotIn(WHEELCHAIR, g.CALL_ANY)
        self.assertNotIn(AMLC2, g.CALL_ANY)
        self.assertIn(MULE, g.CALLABLE_EXP)
        self.assertIn(SEASHARK, g.CALLABLE_EXP)
        self.assertFalse(g.CALLABLE_EXP & set(g.HELD_BACK) or g.CALLABLE_EXP & set(g.EDITIONS))
        self.assertTrue(all(g.MODELS[mh]['tag'] == 'garage_unseen' for mh in g.CALLABLE_EXP))

    def test_tested_set_unchanged(self):
        # the PS5-tested set is the aircraft and the Military class, as in 1.53.1
        self.assertTrue(all(mh in g.AIRCRAFT or g.MODELS[mh]['class'] == 'Military' for mh in g.CALLABLE))


class WideCall(Mixin, unittest.TestCase):
    model = MULE
    setUp = Synthetic.setUp

    def test_round_trip(self):
        if g._donor(MULE, False) is None:
            self.skipTest('no record for the Mule')
        self.check_round_trip()

    def test_needs_experimental(self):
        self.assertRaisesRegex(fl.FeatureError, 'experimental_only|model_not_garageable', g.apply, self.base, self.call({'experimental': False}))

    def test_never_trains_or_the_wheelchair(self):
        for mh in (AMLC2, WHEELCHAIR):
            with self.assertRaises(fl.FeatureError) as e:
                g.apply(self.base, self.call(model=fl.hexid(mh)))
            self.assertIn(str(e.exception), ('bad_slot_model', 'no_donor', 'model_held_back', 'unknown_model'))

    def test_catalogue_flags(self):
        cat = {c['model']: c for c in g.read(self.base)['catalogue']}
        mule = cat[fl.hexid(MULE)]
        self.assertFalse(mule['callable'])
        self.assertEqual(mule['callableExp'], g._donor(MULE, False) is not None)
        self.assertFalse(any(c['callableExp'] for c in cat.values() if c['class'] in ('Trains', 'Trailers', 'Unclassified')))
        self.assertFalse(any(c['callableExp'] and c['callable'] for c in cat.values()))


class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = (ROOT / 'ui' / 'app.js').read_text('utf-8')

    def test_offered_never_ticked_and_warned(self):
        self.assertIn('const gaCallOk = (expOn, a, m, so) => expOn && (m?.callable || m?.callableExp)', self.app)
        wanted = re.search(r'const gaCallWanted = [^\n]+', self.app).group(0)
        self.assertNotIn('callableExp', wanted)                       # never called by default
        self.assertIn('|| m?.callableExp);', re.search(r'const gaCrashProne = [^\n]+', self.app).group(0))
        self.assertIn('GA_CALL_WIDE', self.app)

    def test_credit(self):
        self.assertIn('Wider ScooterBrothers calls', (ROOT / 'CREDITS.md').read_text('utf-8'))
        self.assertIn("from expcodes' fork, github.com/expcodes/save-garage", (ROOT / 'engine' / 'garage.py').read_text('utf-8'))


if __name__ == '__main__':
    unittest.main()
