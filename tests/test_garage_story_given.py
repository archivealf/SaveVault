"""Vanessa's garage (Del Rio Boulevard Garage, 03a8c82a) and the 1010 quest's Southside Storage (6a1e2fa5) are given by
a quest, not sold (engine/garagedata.py PROPERTIES, 1.49.0). 1.48.0 had them as Vice City Real Estate garages, so
giving one wrote a $0 Real Estate purchase the game never writes for a garage the story gives, and the page didn't tag
them "Given by the story". A save the quest gave the garage to reads it as owned; a save without it gets it the way the
story leaves it: the property's rows, its state and propertiesowned + 1, no ledger entry."""
import json
import os
import pathlib
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import featurelib as fl
import garage
import test_garage_tracker as tt

DEL_RIO, SOUTHSIDE, PERSISTENCE = 0x03a8c82a, 0x6a1e2fa5, 0x846ae545
LATE_SAVE = '/home/helm/projects/gta-6-save/saves/SARC0005'    # ricothebold's Chapter 3 save, which owns both


def ledger_entries(b):
    book = garage._ledger(fl.Save(b).text(garage.SEC_LEDGER))
    return [e for L in garage.K_LEDGER_LISTS for e in book.get(L, []) if isinstance(e, dict)]


def prop(r, pid):
    return next(p for p in r['properties'] if p['id'] == '%08x' % pid)


class Data(unittest.TestCase):
    def test_given_by_the_story_not_sold(self):
        for pid in (DEL_RIO, SOUTHSIDE):
            p = garage.PROPERTIES[pid]
            self.assertEqual((p['kind'], p['sold'], p['storyGiven'], p['counted'], p['layout']), ('garage', False, True, True, 'game'))
        self.assertTrue(garage.PROPERTIES[PERSISTENCE]['sold'])


@unittest.skipUnless(tt.HAVE_BACKUP, 'the owner\'s 24 Nov 2026 backup is not on this machine')
class Give(unittest.TestCase):
    def test_given_the_way_the_story_gives_it(self):
        b = tt.backup(5)
        r0 = garage.read(b)
        self.assertFalse(prop(r0, DEL_RIO)['owned'])
        out, log = garage.apply(b, {'properties': {'give': ['%08x' % DEL_RIO]}})
        r = garage.read(out)
        p = prop(r, DEL_RIO)
        self.assertEqual((p['owned'], p['layoutOk'], p['storyGiven'], p['sold']), (True, True, True, False))
        self.assertEqual(ledger_entries(out), ledger_entries(b))                 # no Real Estate purchase
        self.assertEqual(r['propertiesOwned']['value'], r0['propertiesOwned']['value'] + 1)
        entry = next(x for x in log if x.get('step') == 'property')
        self.assertIsNone(entry['ledger'])
        again, _ = garage.apply(out, {'properties': {'give': ['%08x' % DEL_RIO]}})
        self.assertEqual(again, out)

    def test_a_sold_garage_still_gets_its_purchase(self):
        b = tt.backup(5)
        out, _ = garage.apply(b, {'properties': {'give': ['%08x' % PERSISTENCE]}})
        self.assertNotEqual(ledger_entries(out), ledger_entries(b))                # the $0 Real Estate purchase


@unittest.skipUnless(os.path.exists(LATE_SAVE), 'the late-story save is not on this machine')
class GameWritten(unittest.TestCase):
    def test_owned_in_the_game_written_save(self):
        r = garage.read(open(LATE_SAVE, 'rb').read())
        for pid in (DEL_RIO, SOUTHSIDE):
            p = prop(r, pid)
            self.assertEqual((p['owned'], p['layoutOk'], p['storyGiven']), (True, True, True), p['label'])
        self.assertTrue(r['propertiesOwned']['consistent'])


if __name__ == '__main__':
    unittest.main()
