# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Nitro/boost on a vehicle with no engine to tune (1.64.0, branch nitrocrash-164; Discord #support, rcg5).

The game's vehicle data gives the firetruck (Pumper) and the wheelchair a boost slot (nitrous or KERS) but no engine
to tune, and fitting one crashes the game when the vehicle is called or spawned ("nitro on my firetruck crashed the
game after calling scooterbros"; "wheel chair with nitro crashes the app too when calling it in"). Save Garage used to
accept the edit and write it, so a player could build a save that crashed the game. It now refuses the boost on those
models (garage.py BOOST_CRASH_MODELS, mod_boost_crash) on every path that writes a mod -- an add's mods, a parked car's
mods, and under the experimental force override -- with a clear message, instead of writing an edit that only breaks the
save. Clearing the slot back to stock stays allowed (so a save that already holds one can be fixed), every other slot on
those vehicles stays editable, and ordinary cars still take a boost. The previously-reported path raises a clean
FeatureError, never an unhandled exception, and reading a save with one of these vehicles never crashes.
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import featurelib as fl
import garage as g
from test_garage_aircraft_call import Mixin, Synthetic  # noqa: F401  synthetic garage + compendium base

J = g.J
NITROUS = J('nitrous_boost_basic')        # 0x587b20f4
KERS = 0x1b6f6504
FIRETRUCK = J('firetruk2')
WHEELCHAIR = 0xb9c8d333
COMET = J('comet7')                       # an ordinary car: still takes a boost
ROOT = pathlib.Path(__file__).resolve().parents[1]
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'vi', 'zh-CN', 'zh-TW']


class Table(unittest.TestCase):
    def test_curated_set_is_exactly_the_two_reports(self):
        self.assertEqual(g.BOOST_CRASH_MODELS, frozenset({FIRETRUCK, WHEELCHAIR}))
        # both really have a boost slot in the data (the slot is the problem, not a missing one)
        for mh in g.BOOST_CRASH_MODELS:
            self.assertIn('boost', g.gmods.slots(mh))
            self.assertEqual({g.gmods.NAME.get(w) for w in g.gmods.slots(mh)['boost']['options']},
                             {'Nitrous Boost', 'KERS Boost'})


class CheckMods(unittest.TestCase):
    def refused(self, mh, part, force=False):
        with self.assertRaises(fl.FeatureError) as e:
            g._check_mods(mh, [('boost', part)], force=force)
        self.assertEqual(str(e.exception), 'mod_boost_crash')

    def test_both_boosts_refused_on_both_models(self):
        for mh in (FIRETRUCK, WHEELCHAIR):
            self.refused(mh, NITROUS)
            self.refused(mh, KERS)

    def test_refused_even_under_force(self):
        # the experimental force override lets any word through, but never one that only crashes the game (as mod_tracker)
        self.refused(FIRETRUCK, NITROUS, force=True)
        self.refused(WHEELCHAIR, KERS, force=True)

    def test_clearing_to_stock_is_allowed(self):
        # None (back to the stock part) is how a player fixes a save that already holds one: it must not be refused
        for mh in (FIRETRUCK, WHEELCHAIR):
            self.assertEqual(g._check_mods(mh, [('boost', None)]), {'boost': (None, 0)})

    def test_ordinary_cars_still_take_a_boost(self):
        self.assertEqual(g._check_mods(COMET, [('boost', NITROUS)])['boost'][0], NITROUS)
        self.assertEqual(g._check_mods(COMET, [('boost', KERS)])['boost'][0], KERS)

    def test_other_slots_on_the_oddballs_still_edit(self):
        # only the boost is refused; the firetruck's own livery is a normal mod
        livery = g.gmods.slots(FIRETRUCK)['livery']['options'][0]
        self.assertEqual(g._check_mods(FIRETRUCK, [('livery', livery)])['livery'][0], livery)


class AddAndParked(Mixin, unittest.TestCase):
    model = FIRETRUCK
    setUp = Synthetic.setUp

    def add(self, mh, mods=None, slot_model=None):
        pick = {'model': fl.hexid(mh), 'spot': self.spot}
        if mods is not None:
            pick['mods'] = mods
        if slot_model is not None:
            pick['slotModel'] = slot_model
        return {'experimental': True, 'add': [pick]}

    def assert_boost_crash(self, choice):
        with self.assertRaises(fl.FeatureError) as e:
            g.apply(self.base, choice)
        self.assertEqual(str(e.exception), 'mod_boost_crash')

    def test_add_with_boost_refused(self):
        for mh in (FIRETRUCK, WHEELCHAIR):
            self.assert_boost_crash(self.add(mh, mods={'boost': fl.hexid(NITROUS)}))
            self.assert_boost_crash(self.add(mh, mods={'boost': fl.hexid(KERS)}))

    def test_add_without_boost_works_and_reads(self):
        # the whole point: the vehicle still adds, reads and shows its mod editor; only the boost is off limits
        for mh in (FIRETRUCK, WHEELCHAIR):
            out, log = g.apply(self.base, self.add(mh))
            self.assertTrue([x for x in log if x.get('step') == 'vehicle'])
            cars = [c for c in g.read(out)['vehicles'] if c['model'] == fl.hexid(mh)]
            self.assertEqual(len(cars), 1)
            self.assertIsNone(cars[0]['modWhy'])          # editable, no crash reading it

    def test_parked_boost_refused(self):
        # add it clean, then try to fit a boost on the parked car (the MODS editor path)
        for mh in (FIRETRUCK, WHEELCHAIR):
            out, _ = g.apply(self.base, self.add(mh))
            key = next(c['key'] for c in g.read(out)['vehicles'] if c['model'] == fl.hexid(mh))
            with self.assertRaises(fl.FeatureError) as e:
                g.apply(out, {'experimental': True, 'mods': [{'key': key, 'set': {'boost': fl.hexid(NITROUS)}}]})
            self.assertEqual(str(e.exception), 'mod_boost_crash')

    def test_quick_nitrous_upgrade_refused(self):
        # the Garage's quick "add nitrous" upgrade (the PS5-tested UPGRADES path) is the likeliest button rcg5 hit
        for mh in (FIRETRUCK, WHEELCHAIR):
            out, _ = g.apply(self.base, self.add(mh))
            key = next(c['key'] for c in g.read(out)['vehicles'] if c['model'] == fl.hexid(mh))
            with self.assertRaises(fl.FeatureError) as e:
                g.apply(out, {'experimental': True, 'upgrades': [{'key': key, 'add': ['nitrous']}]})
            self.assertEqual(str(e.exception), 'mod_boost_crash')
            # the combo refuses atomically (nothing written) when it contains nitrous
            with self.assertRaises(fl.FeatureError):
                g.apply(out, {'experimental': True, 'upgrades': [{'key': key, 'add': ['turbo', 'transmission', 'nitrous']}]})
            # turbo and transmission alone are not reported as crashing and still apply
            g.apply(out, {'experimental': True, 'upgrades': [{'key': key, 'add': ['turbo', 'transmission']}]})

    def test_non_boost_mod_on_oddball_still_applies(self):
        # a firetruck livery writes and reads back, proving the refusal is scoped to the boost
        livery = g.gmods.slots(FIRETRUCK)['livery']['options'][0]
        out, log = g.apply(self.base, self.add(FIRETRUCK, mods={'livery': fl.hexid(livery)}))
        self.assertTrue([x for x in log if x.get('step') == 'vehicle'])
        car = next(c for c in g.read(out)['vehicles'] if c['model'] == fl.hexid(FIRETRUCK))
        self.assertEqual(car['mods']['slots']['livery']['part'], fl.hexid(livery))


class StudioSwap(unittest.TestCase):
    """The Car Editor Studio part swap (mmSwaps) places a part word directly, so it must refuse a boost word on these
    models too (it uses the 1.54 slot data, which has no boost slot, so the word is matched, not the slot)."""
    def _swap(self, mh, put):
        # _swap_changes receives put as ints (what _swap_spec produces)
        st = {'words': [0x11111111], 'model': mh,
              'slots': {sl: {'words': [], 'rows': []} for sl in g.gmods.slots(mh)}}
        return g._swap_changes(st, {'put': [put], 'drop': [], 'rows': []})

    def test_boost_word_refused_via_swap(self):
        for mh in (FIRETRUCK, WHEELCHAIR):
            for w in (NITROUS, KERS):
                with self.assertRaises(fl.FeatureError) as e:
                    self._swap(mh, w)
                self.assertEqual(str(e.exception), 'mod_boost_crash')

    def test_boost_word_on_ordinary_car_and_non_boost_part_still_swap(self):
        self.assertIn(NITROUS, self._swap(COMET, NITROUS)[0])                 # a normal car keeps the boost
        livery = g.gmods.slots(FIRETRUCK)['livery']['options'][0]
        self.assertIn(livery, self._swap(FIRETRUCK, livery)[0])              # a non-boost part on the oddball is fine


class Message(unittest.TestCase):
    EN = ('A nitrous or KERS boost crashes the game on this vehicle, which has no engine to tune, so Save Garage '
          'leaves it off. You can still set the boost back to Stock.')

    def test_wired_in_app_js_without_em_dash(self):
        app = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn('save_mod_boost_crash:', app)
        self.assertIn(self.EN, app)
        self.assertNotIn('—', self.EN)

    def test_in_all_languages_without_em_dash(self):
        import json
        for lang in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / (lang + '.json')).read_text(encoding='utf-8'))
            self.assertIn(self.EN, d, lang)
            self.assertTrue(d[self.EN].strip(), lang)
            self.assertNotIn('—', d[self.EN], lang)


if __name__ == '__main__':
    unittest.main()
