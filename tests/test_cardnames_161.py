"""GitHub #403 (Xbox, confirmed in game): the card sets pick left the right cards, but for JOH, Eduni and N1N the game's
Collections menu shows another player for them than Save Garage named. The lists of cards left use carddata.SHOWN;
keys, items and the item labels stay as they were."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import test_collectibles2_kenton as base                # puts engine/ on the path
import carddata
import collectibles2 as K
import featurelib as fl

SHOWN = {
    0x0343c784: 'Zaria “RI RI” Luckett (1 of 3)', 0x331a3317: 'Zaria “RI RI” Luckett (2 of 3)',
    0x4ee46f64: 'Zaria “RI RI” Luckett (3 of 3)',
    0x06c445b2: 'Right Wing (1 of 3)', 0x2e5df19d: 'Right Wing (2 of 3)', 0xce5e68e1: 'Right Wing (3 of 3)',
    0x092176f0: 'Meghan (1 of 3)', 0x0da43565: 'Meghan (2 of 3)', 0x19d57817: 'Meghan (3 of 3)',
}


class CardNames403(unittest.TestCase):
    def test_the_three_players_left_are_named_as_the_game_shows_them(self):
        self.assertEqual(carddata.SHOWN, SHOWN)
        for k, nm in SHOWN.items():
            self.assertEqual(K.CARD_SHOWN[k], nm)
        self.assertEqual({(K.CARD_TEAM[k], K.CARD_PLAYER[k]) for k in SHOWN},
                         {('joh', 'kelly'), ('eduni', 'effects'), ('n1n', 'serena')})

    def test_keys_items_and_item_labels_unchanged(self):
        self.assertEqual((K.CARD_ITEM[0x0343c784], K.CARD_LABEL[0x0343c784]), (0xa42a186c, 'Kelly (Purple)'))
        self.assertEqual((K.CARD_ITEM[0x06c445b2], K.CARD_LABEL[0x06c445b2]), (0x577d19cf, 'Side Effect (Blue)'))
        self.assertEqual((K.CARD_ITEM[0x0da43565], K.CARD_LABEL[0x0da43565]), (0xbbe76628, 'Serena (Gold)'))
        # partners not swapped: SARC0001 (game-written) picked up n1nmeghanbronze and got Meghan - Bronze
        self.assertEqual((K.CARD_ITEM[0x3ffcccce], K.CARD_SHOWN[0x3ffcccce]), (0x3d6b815e, 'Meghan (Bronze)'))
        self.assertEqual(K.CARD_SHOWN[0x0c8425d7], 'Zaria “RI RI” Luckett (Gold)')
        self.assertEqual(K.CARD_SHOWN[0x7d4b1705], 'Right Wing (Gold)')
        others = [k for k in K.CARDS if k not in SHOWN]
        self.assertEqual(len(others), 471)
        self.assertTrue(all(K.CARD_SHOWN[k] == K.CARD_LABEL[k] for k in others))

    def test_sets_pick_lists_the_names_the_game_shows(self):
        teams = {t['team']: t for t in
                 next(c for c in K.read(base.save())['categories'] if c['key'] == 'cards')['setsButOne']['teams']}
        self.assertEqual(teams['joh']['leftOut'], ['Zaria “RI RI” Luckett (%d of 3)' % n for n in (1, 2, 3)])
        self.assertEqual(teams['eduni']['leftOut'], ['Right Wing (%d of 3)' % n for n in (1, 2, 3)])
        self.assertEqual(teams['n1n']['leftOut'], ['Meghan (%d of 3)' % n for n in (1, 2, 3)])
        tabs = K._tables(fl.Save(base.save()).text(K.SEC))
        plan = {p['team']: p for p in K._sets_plan(tabs)}
        self.assertEqual((plan['joh']['player'], plan['eduni']['player'], plan['n1n']['player']),
                         ('kelly', 'effects', 'serena'))                          # the same keys are left as before


if __name__ == '__main__':
    unittest.main()
