# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Vehicle paint colour mapping (Car Editor Studio body paint, ui/app.js stPtMap / stPaintOpts; the data is the
game.json pack's "paint" table served from the assets host, built outside this repo by the expcodes fork's
scripts/gamedata.py).

Reported on Discord (thread 1582524133965561946): "selecting white in Car Editor Studio shows as hot pink in game,
and selecting white in game shows as hot pink in Car Editor Studio". That is a claim that a paint colour word and its
colour name/swatch are swapped between what Save Garage shows and what the game writes.

This test pins the correct mapping so a future pack regeneration that swaps white and hot pink (the exact reported
failure mode) is caught. It pins the game's own paint colour WORDS from this repo's standout recipes
(engine/standoutdata.py, read straight from game-written saves) against the car each word belongs to, so the ground
truth lives in the repo and the test always runs. When the game.json pack is present on the machine it also checks,
in both directions, that the pack ties each of those words to the right colour name and swatch.

What was verified when this test was written (see dev_scratch/todo_164/colormap.md): the mapping is CORRECT, not
swapped. White's primary word 0x7607d92b resolves to White (a white car, the Murica Dominator); hot pink's primary
word 0x666809c5 resolves to Hot Pink (a pink car, the Seashell Boomazoom); reading and writing share one map
(stPtMap), so both directions agree. The reported swap could not be reproduced from the data here, so no colour index
was changed: a blind change would only shift the bug. A stale downloaded pack is the likely cause on the reporter's
machine."""
import colorsys
import json
import os
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import standoutdata as sd  # noqa: E402

# The game's own paint colour WORDS, each taken from a standout recipe (engine/standoutdata.py) whose name states its
# colour, so the word is ground truth read from a game-written save. (recipe key, colour word, layer, colour name).
# layer: P primary, S secondary, T tertiary. The pack's paint.w[layer][1] (the colour words) must line up with
# paint.col (the colour list) so that each word below carries the stated colour name and swatch.
ANCHORS = [
    ((0x196f9418, 0x084b316a), 0x7607d92b, 'P', 'White', 'd7d7d7'),       # Murica Dominator: white
    ((0x0d4e5f4d, 0xe7ef6335), 0xbf536a49, 'P', 'Pure White', 'ffffff'),  # Preziosa Cheetah: pure white
    ((0xba5334ac, 0x842a9a8f), 0xcd483452, 'P', 'Black', '0d0d0d'),       # Charred Toros: black
    ((0xa9cd7aa5, 0x0e3292e8), 0x666809c5, 'P', 'Hot Pink', 'db2c7b'),    # Seashell Boomazoom: hot pink
    ((0x258c9364, 0x993e3cb6), 0x446817d4, 'T', 'Hot Pink', 'db2c7b'),    # Pink Licorice Astron: hot pink
]

# The pair the report says is swapped. If the pack ever maps one to the other's colour, the tie checks below fail.
WHITE_WORD = 0x7607d92b
HOT_PINK_WORD = 0x666809c5


def _find_pack():
    """The game.json pack (served from the assets host, not in this repo). Returns its 'paint' dict or None."""
    cand = []
    env = os.environ.get('SG_ASSETS3D') or os.environ.get('SG_MMHQ_GAME')
    if env:
        p = pathlib.Path(env)
        cand += [p, p / 'mm-hq' / 'game.json', p / 'game.json']
    cand += [
        pathlib.Path.home() / 'srv' / 'assets3d' / 'mm-hq' / 'game.json',
        ROOT / 'assets' / 'mm-hq' / 'game.json',
    ]
    for p in cand:
        try:
            if p.is_file():
                d = json.loads(p.read_text())
                if isinstance(d.get('paint'), dict) and d['paint'].get('w') and d['paint'].get('col'):
                    return d['paint']
        except (OSError, ValueError):
            continue
    return None


def _is_whiteish(hexstr):
    r, g, b = (int(hexstr[i:i + 2], 16) for i in (0, 2, 4))
    return max(r, g, b) - min(r, g, b) < 25 and max(r, g, b) > 150


def _is_pink(hexstr):
    r, g, b = (int(hexstr[i:i + 2], 16) for i in (0, 2, 4))
    if max(r, g, b) - min(r, g, b) < 25:
        return False
    h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    hue = h * 360
    return s > 0.4 and (hue > 290 or hue < 15)


class GroundTruthWords(unittest.TestCase):
    """Repo-only: the colour words are where this repo says they are, in a car of that colour. Always runs."""

    def test_recipes_hold_their_colour_word(self):
        for key, word, layer, name, _hexstr in ANCHORS:
            self.assertIn(key, sd.RECIPES, f'recipe {tuple(hex(k) for k in key)} missing')
            parts = {p & 0xffffffff for p in sd.RECIPES[key]['parts']}
            self.assertIn(word, parts,
                          f'{sd.RECIPES[key]["name"]} should hold the {name} word 0x{word:08x}')

    def test_white_and_hot_pink_are_distinct_words(self):
        # The report is a white<->hot pink swap: the two must be different words to begin with.
        self.assertNotEqual(WHITE_WORD, HOT_PINK_WORD)


class PackTie(unittest.TestCase):
    """Pack-dependent: the game.json pack ties each word to the right colour name and swatch, both directions.
    Skipped when the pack is not on the machine (it is served from the assets host, not bundled in this repo)."""

    @classmethod
    def setUpClass(cls):
        cls.paint = _find_pack()
        if cls.paint is None:
            raise unittest.SkipTest('game.json paint pack not found on this machine')
        cls.col = cls.paint['col']
        cls.w = cls.paint['w']
        # word -> [layer, kind, index] over every layer and kind, as ui/app.js stPtMap builds it.
        cls.wmap = {}
        for lay, lists in cls.w.items():
            for kind, words in enumerate(lists):
                for i, word in enumerate(words):
                    cls.wmap.setdefault(word & 0xffffffff, []).append((lay, kind, i))

    def test_no_colour_word_is_ambiguous(self):
        # stPtMap keeps one entry per word; a word in two places would read as the wrong colour. The pack must not
        # have any such collision (this is what keeps read and write agreeing).
        for key, word, _lay, name, _hx in ANCHORS:
            locs = self.wmap.get(word, [])
            self.assertEqual(len(locs), 1, f'{name} word 0x{word:08x} appears in {len(locs)} paint slots: {locs}')

    def test_read_word_resolves_to_its_colour(self):
        # Reading: the game's word for the colour maps to that colour's name and a matching swatch (what the Studio
        # shows for a car painted this colour in the game).
        for key, word, layer, name, hexstr in ANCHORS:
            (lay, kind, idx), = self.wmap[word]
            self.assertEqual(kind, 1, f'0x{word:08x} should be a colour word (kind 1), got kind {kind}')
            self.assertEqual(lay, layer, f'0x{word:08x} expected layer {layer}, got {lay}')
            entry = self.col[idx]
            self.assertEqual(entry[1], name, f'word 0x{word:08x} should read as {name!r}, got {entry[1]!r}')
            self.assertEqual(entry[0].lower(), hexstr, f'{name} swatch should be #{hexstr}, got #{entry[0]}')

    def test_pick_colour_writes_its_word(self):
        # Writing: picking the colour named X in layer L writes exactly the game's word for it (what the game then
        # renders). col is layer-independent, so the colour's index is found in col and the word read from w[L][1].
        for key, word, layer, name, _hx in ANCHORS:
            idx = next((i for i, c in enumerate(self.col) if c[1] == name), None)
            self.assertIsNotNone(idx, f'colour {name!r} not in the pack')
            self.assertEqual(self.w[layer][1][idx] & 0xffffffff, word,
                             f'picking {name!r} in layer {layer} should write 0x{word:08x}')

    def test_white_and_hot_pink_not_swapped(self):
        # The exact reported failure: white must not resolve to hot pink, nor hot pink to white, in either direction.
        (lay_w, _k, i_w), = self.wmap[WHITE_WORD]
        (lay_p, _k2, i_p), = self.wmap[HOT_PINK_WORD]
        self.assertTrue(_is_whiteish(self.col[i_w][0]),
                        f'white word reads swatch #{self.col[i_w][0]} ({self.col[i_w][1]})')
        self.assertTrue(_is_pink(self.col[i_p][0]),
                        f'hot pink word reads swatch #{self.col[i_p][0]} ({self.col[i_p][1]})')
        self.assertNotIn('pink', (self.col[i_w][1] or '').lower())
        self.assertNotIn('white', (self.col[i_p][1] or '').lower())
        # name -> word direction too
        i_white_name = next(i for i, c in enumerate(self.col) if c[1] == 'White')
        i_hotpink_name = next(i for i, c in enumerate(self.col) if c[1] == 'Hot Pink')
        self.assertNotEqual(self.w['P'][1][i_white_name] & 0xffffffff, HOT_PINK_WORD)
        self.assertNotEqual(self.w['P'][1][i_hotpink_name] & 0xffffffff, WHITE_WORD)


if __name__ == '__main__':
    unittest.main()
