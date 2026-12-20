# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Three books named by their keys (engine/collectibles2.py MAGAZINE_BOOK_TITLES, GitHub #266, jimbofreedman): Lethal
By Design (f23c4e7e), Ashes of Glory (01832c64) and Orca: A Whole Different Animal (970debe3), tied to their keys by
game-written saves made before and after each pickup in one fresh game. Checked: the titles are the map text's
(ui/map/places.json), each key is one of the books the game writes, the read's bookTitles, and the ID lookup's labels.

Synthetic saves only (tests/synth.py); the save is test_collectibles2_kenton's own."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import collectibles2 as K
import hashnames
import test_collectibles2_kenton as base

ROOT = pathlib.Path(__file__).resolve().parents[1]
TITLES = {0xf23c4e7e: 'Lethal By Design', 0x01832c64: 'Ashes of Glory', 0x970debe3: 'Orca: A Whole Different Animal'}


def _map_titles():
    out = set()

    def walk(v):
        if isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, str):
            out.add(v)
    walk(json.loads((ROOT / 'ui' / 'map' / 'places.json').read_text(encoding='utf-8')))
    return out


class BookTitles(unittest.TestCase):
    def test_the_three(self):
        self.assertEqual(K.MAGAZINE_BOOK_TITLES, TITLES)

    def test_each_is_a_book_the_game_writes(self):
        self.assertLessEqual(set(K.MAGAZINE_BOOK_TITLES), set(K.MAGAZINE_BOOKS))
        self.assertEqual(len(set(K.MAGAZINE_BOOK_TITLES.values())), len(K.MAGAZINE_BOOK_TITLES))

    def test_titles_are_the_map_text(self):
        self.assertLessEqual(set(K.MAGAZINE_BOOK_TITLES.values()), _map_titles())

    def test_read_gives_the_titles(self):
        m = next(c for c in K.read(base.save())['categories'] if c['key'] == 'magazines')
        self.assertEqual(m['bookTitles'], {'f23c4e7e': 'Lethal By Design', '01832c64': 'Ashes of Glory',
                                           '970debe3': 'Orca: A Whole Different Animal'})
        self.assertLessEqual(set(m['bookTitles']), set(m['books']))

    def test_lookup_names_them(self):
        for h, t in TITLES.items():
            self.assertEqual(hashnames.lookup(h), {'kind': 'Collectible', 'text': 'Book: ' + t})


if __name__ == '__main__':
    unittest.main()
