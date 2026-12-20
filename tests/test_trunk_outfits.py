"""The 1.53.0 PS5 round's outfit findings (owner, 6 Dec 2026): Saved Outfits takes masks and face covers off, which a
car trunk keeps (outfits.trunk_piece, the page's trunk tip, never written to a save), and a pullover hoodie in BASE hid
Jason's All-black tryhard (equip.no_base: the game never wears that kind in BASE, so neither state_for nor the Outfit
editor gives it BASE any more, and the look wears the hood down). Synthetic saves only (test_outfits' fixture)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import equip
import featurelib as fl
import moddedlooks as M
import outfitdata as D
import outfiteditor as X
import outfits as O
import test_outfits as T

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
HOODIE = 0xdab21d5b                         # Hoxxoh Hoodie (Black), garment_s01_hoodiepullover_mr1_010_001
HOODDOWN, HOODUP, BASE = 0x9ed83011, 0xa03cdd16, 0x44e21c90
FREE = '563e915a'
TIP = ('The game takes masks and face covers off when you wear this outfit from Saved Outfits. To keep them on, add it '
       'to your car’s trunk in the game (Add to trunk in the wardrobe, up to 5 outfits) and change at the trunk.')


class TrunkPieces(unittest.TestCase):
    def test_what_the_ps5_took_off_is_named(self):
        # the masks the PS5 took off (ski mask, Creepy Woman Mask, black surgical mask), the neck gaiters of the
        # Cartel Heist looks, and what the owner's trunk tests kept (diving mask, air tank, full respirator, bandana)
        for g in ('44f79a15', '7b4ab8f2', '6fa0a94b', '88c33563', '796bab68', 'cbab7572', 'f7016e22', '1f0413a1',
                  'f402de5f', 'e2473ae8', 'ba4d4518'):
            self.assertTrue(O.trunk_piece(g), g)

    def test_what_stayed_on_is_not(self):
        # glasses and caps stayed on from Saved Outfits on the PS5; a mascot head came off even from a trunk; a hoodie
        for g in ('ff589435', 'e3570f00', '9b8c3c63', 'c8c19db6', 'aa0360d4', 'b6f2da7a', '431ebb22', 'dab21d5b'):
            self.assertFalse(O.trunk_piece(g), g)

    def test_trunk_pieces_keeps_order_and_takes_any_shape(self):
        self.assertEqual(O.trunk_pieces([['dab21d5b', '9ed83011'], ['88c33563', '44e21c90'], ('88c33563', '44e21c90')]), ['88c33563'])
        self.assertEqual(O.trunk_pieces([0x7b4ab8f2, '44f79a15']), ['7b4ab8f2', '44f79a15'])
        self.assertEqual(O.trunk_pieces([]), [])
        ids = O.trunk_ids()
        self.assertEqual(ids, sorted(set(ids)))
        self.assertTrue({'44f79a15', '7b4ab8f2', '6fa0a94b', '796bab68'} <= set(ids))
        self.assertTrue(all(O.trunk_piece(g) for g in ids))

    def test_reads_carry_them(self):
        b = T.save()
        for c in O.read(b)['characters']:
            for o in c['outfits']:
                self.assertEqual(o['trunkPieces'], O.trunk_pieces(O.BY_ID[o['id']]['kits']))
            for sl in c['outfitSlots']:
                self.assertEqual(sl['trunkPieces'], O.trunk_pieces([(k['id'], k['state']) for k in sl['kits']]))
        jumpsuit = next(o for c in O.read(b)['characters'] for o in c['outfits'] if o['id'] == 'l-9dc7a0b3')
        self.assertEqual(jumpsuit['trunkPieces'], ['f402de5f'])
        self.assertEqual(X.read(b)['trunkPieces'], O.trunk_ids())
        looks = {lk['id']: lk for v in M.read()['looks'].values() for lk in v}
        self.assertEqual(looks['l-md-anime']['trunkPieces'], ['7b4ab8f2'])
        self.assertEqual(looks['j-md-stealth']['trunkPieces'], ['6fa0a94b'])
        self.assertEqual(looks['j-md-riot-hero']['trunkPieces'], [])

    def test_the_page_shows_the_tip_in_12_languages(self):
        self.assertIn(TIP, APP)
        for sel in ('trunkTipLi(o.trunkPieces)', 'trunkTipLi(lk.trunkPieces)', 'D_.trunkPieces'):
            self.assertIn(sel, APP)
        for code, d in LANGS.items():
            self.assertIn(TIP, d, code)
            self.assertNotIn('—', d[TIP], code)
            self.assertIn('Add to trunk', d[TIP], code)
            self.assertIn('5', d[TIP], code)


class HoodieState(unittest.TestCase):
    def test_the_game_never_wears_a_pullover_hoodie_in_base(self):
        self.assertEqual(equip.garment_kind(HOODIE), 'hoodiepullover')
        for who in ('jason', 'lucia'):
            self.assertTrue(equip.no_base(who, HOODIE))
            self.assertNotIn(BASE, equip.kind_states(who, HOODIE))
            self.assertIn(HOODDOWN, equip.kind_states(who, HOODIE))
        self.assertEqual(equip.kind_states('jason', HOODIE)[:2], (HOODDOWN, HOODUP))
        self.assertFalse(equip.no_base('jason', 0xf8511dd0))      # a long-sleeved top: BASE is the game's state for it
        self.assertEqual(equip.garment_kind(0x6fa0a94b), None)     # a costume piece without a known name

    def test_no_bundled_outfit_has_one_in_base(self):
        for o in D.OUTFITS:
            for g, s in o['kits']:
                if equip.no_base(o['who'], int(g, 16)):
                    self.assertIn(int(s, 16), equip.kind_states(o['who'], int(g, 16)), (o['id'], g, s))

    def test_state_for_no_longer_answers_base(self):
        b = T.save()
        s = fl.Save(b)
        ev = X._Evidence(s.text(X.SEC), s.text(X.money.SEC_INV), 'jason')
        slot = equip._kit_slot(HOODIE, ev.rowmap)
        st, why = equip.state_for(ev.t, 'jason', HOODIE, slot, ev.rowmap)
        self.assertIsNone(st)
        self.assertIn('hoodiepullover', why)
        self.assertEqual(ev.model_states()['%08x' % HOODIE], '%08x' % HOODDOWN)   # the page puts it on hood down
        self.assertNotIn('%08x' % HOODIE, ev.untested())

    def test_the_editor_refuses_base_and_takes_hood_down(self):
        b = T.save()
        def chk(state):
            e = {'jason': {'slots': {FREE: {'kits': [['%08x' % HOODIE, '%08x' % state], ['7dcfb6c3', '44e21c90']], 'label': 'cbe62f7c'}}}}
            return X.check_pieces(b, e)['jason'][FREE].get('%08x' % HOODIE, [])
        self.assertEqual(chk(BASE), ['unknown_state'])
        self.assertEqual(chk(HOODDOWN), [])
        self.assertEqual(chk(HOODUP), [])

    def test_a_base_hoodie_already_in_the_save_can_go_hood_down(self):
        # round 1's save held the hoodie in BASE (Save Garage wrote it); putting it hood down needs no acknowledgement
        b = T.save()
        e = {'jason': {'slots': {FREE: {'kits': [['%08x' % HOODIE, '%08x' % BASE]], 'label': 'cbe62f7c'}}, 'acknowledgeUnverified': True}}
        b, _ = X.apply(b, e)
        e = {'jason': {'slots': {'6d89bedc': {'kits': [['%08x' % HOODIE, '%08x' % HOODDOWN]], 'label': 'cbe62f7c'}}}}
        self.assertEqual(X.check(b, e)['jason']['6d89bedc'], [])

    def test_the_look_wears_the_hood_down(self):
        lk = next(x for x in M.LOOKS if x['id'] == 'j-md-all-black')
        self.assertEqual(dict(lk['kits'])['dab21d5b'], '%08x' % HOODDOWN)
        b = T.save()
        self.assertEqual(X.check(b, {'jason': {'slots': {FREE: M.target(lk)}}})['jason'][FREE], [])


if __name__ == '__main__':
    unittest.main()
