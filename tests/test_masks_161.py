"""Novelty heads and masks that don't stay on (masks-161; two players on Discord, 13 Dec 2026: "the fur mask and the
rat mask are gone after loading or reloading"; 12 Dec: the furry head taken off when the Mascot outfit is put on). The
mascot heads and the try-on masksnovelty pieces are kits like any other: no unlock list holds them, no Save Garage write
takes them out, and the game drops them itself (the owner's PS5 dropped the werewolf, rabbit, creepy and horned demon
colours after a load; a mascot head came off even at the car trunk). So the page says so where they are picked
(outfits.py HEAD TIP, HEAD_TIP). Nothing here changes what is written to a save. Synthetic saves only."""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (puts engine/ on the path)
import garmentdrops
import itemcode
import items
import moddedlooks
import outfitdata as D
import outfiteditor as X
import outfits as O
import tryonpieces
import test_outfits as T

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
HEAD_TIP = ('The game often takes novelty heads and masks off, such as the mascot heads and the animal masks: players found '
            'them gone after a load or when the outfit was put on, even at the car trunk. Save Garage writes the mask as you '
            'pick it, and nothing in the save can make the game keep it on.')
MASCOT_HEAD = 'b6f2da7a'        # the head of Jason's game outfit "Mascot" (masksnovelty_mr1_060)
HEADS = ('c69879c5', '764295ab', 'f253ef95',                     # the mascot heads (try-on)
         'b93f835c', '04912531', 'ed18ae9d', 'f6ecd8e2', '1304977e',   # werewolf, rabbit, animal head, zombie, monster
         '4ffd3a23', 'bbf65c54')                                  # werewolf colours the owner's PS5 dropped after a load
SHOP_MASKS = ('7b4ab8f2', '52250128', '44f79a15', '9f80b78e')     # Creepy Woman/Man, 1 Hole Ski Masks: catalogue items


class Pieces(unittest.TestCase):
    def test_the_novelty_heads(self):
        for h in (MASCOT_HEAD,) + HEADS:
            self.assertTrue(O.head_piece(h), h)
            self.assertTrue(O.head_piece(int(h, 16)), h)
            self.assertNotIn(int(h, 16), items.ITEMS)              # never a wardrobe item
        for h in ('4ffd3a23', 'bbf65c54'):
            self.assertIn(int(h, 16), garmentdrops.DROPPED)
        self.assertEqual(len(O.head_ids()), 1 + sum(1 for p in tryonpieces.PIECES if p['model'].startswith('masksnovelty_')))
        self.assertEqual(O.head_ids(), sorted(set(O.head_ids())))

    def test_not_the_shop_masks_or_other_pieces(self):
        for h in SHOP_MASKS + ('0bd741ce', '7f442986', '6fa0a94b', '6df7e091', '82c4094b'):   # masquerade, surgical, suit, vest
            self.assertFalse(O.head_piece(h), h)

    def test_head_pieces_of_kits(self):
        self.assertEqual(O.head_pieces([[MASCOT_HEAD, '44e21c90'], ['6df7e091', '44e21c90'], [MASCOT_HEAD, '44e21c90']]),
                         [MASCOT_HEAD])
        self.assertEqual(O.head_pieces([0xc69879c5, '7b4ab8f2']), ['c69879c5'])


class Page(unittest.TestCase):
    def test_editor_sends_them(self):
        self.assertEqual(X.read(T.save())['headPieces'], O.head_ids())

    def test_ready_made_outfits_name_their_head(self):
        r = O.read(T.save())
        seen = {}
        for c in r['characters']:
            for o in c['outfits']:
                seen[o['id']] = o['headPieces']
        mascot = next(o['id'] for o in D.OUTFITS if o['who'] == 'jason' and o['name'] == 'Mascot')
        self.assertEqual(seen[mascot], [MASCOT_HEAD])
        party = next(o['id'] for o in D.OUTFITS if o['who'] == 'jason' and o['name'] == 'Costume Party')
        self.assertEqual(seen[party], [])

    def test_costume_looks_name_their_head(self):
        looks = {lk['id']: lk for ls in moddedlooks.read()['looks'].values() for lk in ls}
        self.assertEqual(looks['j-co-mascot-orange']['headPieces'], ['c69879c5'])
        self.assertEqual(looks['j-co-werewolf']['headPieces'], ['b93f835c'])
        for lk in looks.values():
            self.assertEqual(lk['headPieces'], O.head_pieces(lk['target']['kits']))

    def test_item_code_says_it(self):
        for h in (MASCOT_HEAD, 'c69879c5', 'b93f835c', '4ffd3a23'):
            self.assertTrue(itemcode.lookup(h)['head'], h)
        for h in SHOP_MASKS:
            self.assertFalse(itemcode.lookup(h)['head'], h)

    def test_page_says_it(self):
        self.assertIn("const HEAD_TIP = '%s';" % HEAD_TIP, APP)
        self.assertIn('D_.headPieces', APP)
        self.assertEqual(APP.count('headTipLi(o.headPieces)'), 2)          # both ready-made outfit lists
        self.assertIn('headTipLi(lk.headPieces)', APP)                      # the Costume looks
        self.assertIn('r.head', APP)                                        # an item code
        self.assertIn('oeHeads(s.file).has(', APP)                          # the Outfit editor's toasts


class Text(unittest.TestCase):
    def test_every_language(self):
        self.assertNotIn('—', HEAD_TIP)
        self.assertEqual(len(LANGS), 15)
        for lang, d in LANGS.items():
            with self.subTest(lang=lang):
                self.assertTrue(d.get(HEAD_TIP), 'missing')
                self.assertNotIn('—', d[HEAD_TIP])


if __name__ == '__main__':
    unittest.main()
