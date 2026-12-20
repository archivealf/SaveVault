# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""GitHub #544 (reporter on PS5): "give every property in one go" with Experimental on handed over all four story
safehouses (Jason's safehouse 85e736e9, the Port Gellhorn motel 2bfc1c7d, the Y Hotel 5c9c70e7, the Billionaire
penthouse 01c675fb), the not-in-game Ocean Beach garage (1d285cdb) and the two garages the game never sells (54b80379,
5f5294a6). A later chapter then showed every home on the map at once and the Y Hotel valet stopped working, and Remove a
garage refused to undo it (not_removable).

  PREVENTION (garage.py): the story-breaking kinds (safehouse, story, unavailable) and NOT_IN_GAME are never handed over
  by a blanket give. Giving one needs the per-item confirm properties.giveStory as well as "experimental": true
  (give_breaks_story without it). A normal Vice City Real Estate garage still gives with no confirm; impound lots give
  with "experimental" as before.

  RECOVERY (garage.py; experimental, wants a PS5 A/B): properties.recover removes the story safehouses, story
  properties, unavailable garages and NOT_IN_GAME garage that Remove a garage refuses, the way the reporter's PS5
  recovery did: it leaves propertiesowned exactly as the game wrote it, never touches the bank history and deletes no
  car. The Y Hotel is kept (safehouse_kept) so its valet can work again."""
import sys
import pathlib
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  puts engine/ on sys.path
import featurelib as fl
import garage
import test_garage_unown_158 as t

SAFEHOUSES = ['85e736e9', '2bfc1c7d', '5c9c70e7', '01c675fb']   # Jason's, motel, Y Hotel, penthouse
Y_HOTEL = '5c9c70e7'
OCEAN = '1d285cdb'
UNAVAILABLE = ['54b80379', '5f5294a6']
NORMAL = '846ae545'                                             # a Vice City Real Estate garage (PERSISTENCE in #313)


def owned(b):
    return {p['id'] for p in garage.read(b)['properties'] if p['owned']}


class Prevention(unittest.TestCase):
    """A blanket give never silently hands over a story safehouse / unavailable / not-in-game garage (#544)."""

    def setUp(self):
        self.base = t.fresh()

    def refused(self, code, choice):
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(self.base, choice)
        self.assertEqual(str(e.exception), code)
        return getattr(e.exception, 'detail', None)

    def test_story_breaking_kinds_classified(self):
        self.assertTrue(garage._give_breaks_story(0x85e736e9))      # safehouse
        self.assertTrue(garage._give_breaks_story(0x54b80379))      # unavailable
        self.assertTrue(garage._give_breaks_story(0x1d285cdb))      # NOT_IN_GAME
        self.assertFalse(garage._give_breaks_story(0x846ae545))     # a normal Real Estate garage
        self.assertFalse(garage._give_breaks_story(0x93e591d7))     # an impound lot (every save has it)

    def test_blanket_give_refuses_each_story_breaking_property(self):
        for pid in SAFEHOUSES + [OCEAN] + UNAVAILABLE:
            with self.subTest(pid=pid):
                # the whole point: ticking it into a plain give, even with Experimental, is refused and names the property
                detail = self.refused('give_breaks_story', {'experimental': True, 'properties': {'give': [pid]}})
                self.assertEqual(detail, garage.property_label(int(pid, 16)))

    def test_normal_garage_still_given_without_a_confirm(self):
        out, _ = garage.apply(self.base, {'properties': {'give': [NORMAL], 'ledger': False}})
        self.assertIn(NORMAL, owned(out))

    def test_impound_still_given_with_experimental_only(self):
        impound = next(p['id'] for p in garage.read(self.base)['properties'] if p['kind'] == 'impound' and not p['owned'])
        out, _ = garage.apply(self.base, {'experimental': True, 'properties': {'give': [impound], 'ledger': False}})
        self.assertIn(impound, owned(out))

    def test_confirmed_give_goes_through(self):
        out, _ = garage.apply(self.base, {'experimental': True, 'properties': {'give': SAFEHOUSES, 'giveStory': SAFEHOUSES, 'ledger': False}})
        self.assertTrue(set(SAFEHOUSES) <= owned(out))

    def test_confirm_for_a_property_not_given_is_a_bad_request(self):
        self.refused('bad_request', {'experimental': True, 'properties': {'give': [], 'giveStory': [Y_HOTEL]}})

    def test_confirm_needs_experimental(self):
        # without experimental the give of a safehouse is experimental_only (as before), never a silent give
        self.refused('experimental_only', {'properties': {'give': [Y_HOTEL], 'giveStory': [Y_HOTEL]}})


class Recovery(unittest.TestCase):
    """Undo an out-of-order safehouse give the way the reporter's PS5 recovery did (#544)."""

    def setUp(self):
        self.base = t.fresh()
        # reproduce the bug: give all four safehouses, the Ocean Beach garage and the two unavailable garages at once
        self.broken, _ = garage.apply(self.base, {'experimental': True, 'properties': {
            'give': SAFEHOUSES + [OCEAN] + UNAVAILABLE, 'giveStory': SAFEHOUSES + [OCEAN] + UNAVAILABLE}})

    def test_read_marks_recoverable_but_never_the_y_hotel(self):
        props = {p['id']: p for p in garage.read(self.broken)['properties']}
        for pid in ['85e736e9', '2bfc1c7d', '01c675fb', OCEAN] + UNAVAILABLE:
            self.assertTrue(props[pid]['removal']['recover']['recoverable'], pid)
        self.assertIsNone(props[Y_HOTEL]['removal'].get('recover'))   # the Y Hotel is never offered for recovery

    def test_recovery_keeps_the_y_hotel_and_removes_the_rest(self):
        rec = ['85e736e9', '2bfc1c7d', '01c675fb', OCEAN] + UNAVAILABLE
        po_before = garage.read(self.broken)['propertiesOwned']['value']
        ledger_before = len(t.checking(self.broken))
        out, log = garage.apply(self.broken, {'experimental': True, 'properties': {'recover': rec}})
        r = garage.read(out)
        self.assertIsNone(r['problem'])
        self.assertIn(Y_HOTEL, owned(out))                     # kept, so the valet can work again
        self.assertTrue(all(pid not in owned(out) for pid in rec))
        # propertiesowned left exactly as the game wrote it (no - 1), and the bank history untouched
        self.assertEqual(r['propertiesOwned']['value'], po_before)
        self.assertEqual(len(t.checking(out)), ledger_before)
        step = next(x for x in log if x.get('step') == 'property_remove' and x.get('property') == OCEAN)
        self.assertEqual((step['experimental'], step['tested'], step.get('recover'), step['ledger']), (True, False, True, None))

    def test_recovery_refuses_the_y_hotel(self):
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(self.broken, {'experimental': True, 'properties': {'recover': [Y_HOTEL]}})
        self.assertEqual(str(e.exception), 'safehouse_kept')

    def test_recovery_refuses_a_kind_it_does_not_cover(self):
        # a normal Real Estate garage, an edition garage and an impound lot are not the recovery's job
        g2, _ = garage.apply(self.base, {'properties': {'give': [NORMAL], 'ledger': False}})
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(g2, {'experimental': True, 'properties': {'recover': [NORMAL]}})
        self.assertEqual(str(e.exception), 'not_removable')

    def test_recovery_needs_experimental(self):
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(self.broken, {'properties': {'recover': ['85e736e9']}})
        self.assertEqual(str(e.exception), 'experimental_only')

    def test_recovery_never_deletes_a_car(self):
        # a car that belongs to a safehouse keeps it (garage_has_cars), exactly as Remove a garage does
        save = t.make_save(props=[(0x85e736e9, 2000)], cars=[('tulip', None, 0, 0x4242, 0x85e736e9)], ledger=[])
        with self.assertRaises(fl.FeatureError) as e:
            garage.apply(save, {'experimental': True, 'properties': {'recover': ['85e736e9']}})
        self.assertEqual(str(e.exception), 'garage_has_cars')


class MergeUi(unittest.TestCase):
    """gaMerge restores the giveStory confirm with the give, outside the sameSave block, so a give of a story-breaking
    kind copied to another save (copyedits.py re-derives giveStory) is not refused give_breaks_story there (GitHub #544)."""

    def test_give_story_confirm_rides_with_the_give(self):
        app = (pathlib.Path(__file__).resolve().parent.parent / 'ui' / 'app.js').read_text('utf-8')
        add_loop = app.index('for (const a of e.add || [])')              # after the sameSave-only block
        give_at = app.index('e.properties?.give || []) g.give[')
        story_at = app.index('e.properties?.giveStory || [])')
        self.assertGreater(give_at, add_loop, 'the give restore is outside the sameSave block')
        self.assertGreater(story_at, give_at, 'the giveStory restore sits with the give, not inside sameSave')
        self.assertLess(story_at - give_at, 400, 'the giveStory restore is adjacent to the give restore')


if __name__ == '__main__':
    unittest.main()
