"""Vests and body armour that disappear (vests-161; agtit, knm8 and thoro550 on Discord, 13 Dec 2026). The Body Armor
vest, the shop's in any colour and the costume colours of the same model (Jason's Soldier and Operation Savage Glory
hold 82c4094b), is the armour the game itself puts on and takes off (outfits.py VEST TIP). The Outfit editor's ARMOUR
TIP left that model out, so those outfits had no note: now the editor and the ready-made outfits say so (VEST_TIP).
Nothing here changes what is written to a save. Synthetic saves only."""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (puts engine/ on the path)
import items
import outfitdata as D
import outfiteditor as X
import outfits as O
import player as P
import removeclothes
import test_outfits as T

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
VEST_TIP = ('This outfit has a Body Armor vest. The game treats it as the armour you wear: it can take the vest off when the '
            'armour runs out, put a vest you buy in its place, and keep a worn vest on when you change into another outfit, '
            'at the car trunk too. If the vest goes, put this outfit on again at a wardrobe, or add the vest again here.')
SOLDIER = '82c4094b'            # Jason's Soldier and Operation Savage Glory: a costume colour of the Body Armor, no item
LUCIA_STORY = '156cf7e4'        # Lucia's Operation Savage Glory 02 armour, the same model


class Pieces(unittest.TestCase):
    def test_the_body_armor_model_in_every_colour(self):
        for who, vs in P.VESTS.items():
            for v in vs:
                self.assertTrue(O.vest_piece(v), '%08x' % v)
        for h in (SOLDIER, LUCIA_STORY, '03fc7fc1', '2a434c52'):
            self.assertTrue(O.vest_piece(h), h)
            self.assertNotIn(int(h, 16), items.ITEMS)        # costume colours: never an item, so never removed as one

    def test_other_armour_keeps_the_armour_tip(self):
        for h in ('0ee1c578', '5599fb5b', '24fa27f3', '8c81e84d', '1b3f8f56'):     # sheriff/SWAT, police vest, motocross
            self.assertFalse(O.vest_piece(h), h)
            self.assertTrue(O.armour_piece(h), h)
        for h in ('94cb20e2', '6fa0a94b'):
            self.assertFalse(O.vest_piece(h), h)
        self.assertFalse(set(O.vest_ids()) & set(O.armour_ids()))
        self.assertEqual(O.vest_ids(), sorted(set(O.vest_ids())))
        self.assertTrue({SOLDIER, LUCIA_STORY} <= set(O.vest_ids()))

    def test_remove_clothes_never_takes_a_vest(self):
        for who in ('lucia', 'jason'):
            for g in list(items.VEST_GARMENTS) + [int(h, 16) for h in O.vest_ids()]:
                self.assertFalse(removeclothes._clothing(g, who), '%08x' % g)


class Page(unittest.TestCase):
    def test_editor_sends_them(self):
        self.assertEqual(X.read(T.save())['vestPieces'], O.vest_ids())

    def test_ready_made_outfits_name_their_vest(self):
        r = O.read(T.save())
        seen = {}
        for c in r['characters']:
            for o in c['outfits']:
                seen[o['id']] = o['vestPieces']
                self.assertEqual(o['vestPieces'], [g['id'] for g in o['garments'] if O.vest_piece(g['id'])])
        soldier = next(o['id'] for o in D.OUTFITS if o['who'] == 'jason' and o['name'] == 'Soldier' and SOLDIER in dict(o['kits']))
        self.assertEqual(seen[soldier], [SOLDIER])
        swat = next(o['id'] for o in D.OUTFITS if o['who'] == 'jason' and o['name'] == 'SWAT')
        self.assertEqual(seen[swat], [])

    def test_page_says_it(self):
        self.assertIn("const VEST_TIP = '%s';" % VEST_TIP, APP)
        self.assertIn("D_.vestPieces", APP)
        self.assertEqual(APP.count('vestTipLi(o.vestPieces)'), 2)          # both ready-made outfit lists
        self.assertIn('esc(VEST_TIP)', APP)


class Text(unittest.TestCase):
    def test_every_language(self):
        self.assertNotIn('—', VEST_TIP)
        self.assertEqual(len(LANGS), 15)
        for lang, d in LANGS.items():
            with self.subTest(lang=lang):
                self.assertTrue(d.get(VEST_TIP), 'missing')
                self.assertNotIn('—', d[VEST_TIP])


if __name__ == '__main__':
    unittest.main()
