# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""GitHub #400 (XAgarthaX, 1.60.1 on a PS5 14.40): "If Lucia has piercings and you switch to Vicki in the editor,
Vicki ends up with Lucia's piercings"; removed in the game they came back after a restart, and writing Vicki again
brought them all back (engine/charlooks.py THE PLAYER'S SHOP PIERCINGS).

Vicki's look holds no piercing; the piercings were Lucia's own shop face piercings (catalogue piercings of the main
list), worn as kits in her look records, which every look left where they were. The working Vicki, Sexyy Red, Nicole
and Mandy saves own such piercings and hold none of their kits in a look record or the worn record. So a look that
puts another character's face on takes them out; 'own', a story disguise and a look without the face leave them; the
game's ear piercings (list 4) stay; the kept copy puts them back byte for byte."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import items
import money
import test_mandysave_157 as MS
import test_outfits as T

BASE = MS.BASE
LOOK, LOOK2, WORN, SAVED = MS.LOOK, MS.LOOK2, MS.WORN, MS.SAVED
SHOP = (0x8875e24c, 0xf7eb8cb6)        # two of the shop's face piercings (main list): in presidentsdaughter's saves
EAR = 0x2b393269                       # an ear piercing of the wardrobe list (4), worn through an outfit
ALL = ['face', 'hair', 'body', 'outfit']
SAVES = pathlib.Path('/home/helm/projects/gta-6-save/saves')
REAL = SAVES / 'SARC0009'              # game-written: three shop piercings in her three look records, rows for them


def save(pierce=SHOP):
    """MS.save()'s Lucia, with shop face piercings in her two look records (after her fourth kit, as a bought one sits
    among her face kits) and an ear piercing in her look and in the outfit she wears."""
    mine = lambda kits: kits[:4] + [(h, BASE) for h in pierce] + [(EAR, BASE)] + kits[4:]      # noqa: E731
    look = MS.her_look()
    rec = {LOOK: (mine(look), 0, 0), LOOK2: (mine(look[:11]), 0, 0), WORN: ([(MS.OWNGARMENT, BASE), (EAR, BASE)] + [(h, BASE) for h in pierce], 0, 0),
           SAVED: ([(MS.OWNGARMENT, BASE)], T.OUTFIT, 0)}
    jl = [(int(k, 16), BASE) for g in ('face', 'hair', 'body') for k in L.OWN_LOOK['jason'][g]]
    return money.repad(T.save(app=MS.appearance(rec, {LOOK: (jl, 0, 0)})))


def shop_in(b, slot):
    return [k for k in MS.kits(b, slot) if int(k, 16) in SHOP]


def go(b, pid, parts=ALL, **extra):
    return MS.go(b, preset=pid, parts=parts, **extra)


class Data(unittest.TestCase):
    def test_the_kits(self):
        for h in SHOP:
            self.assertTrue(L.shop_piercing('%08x' % h))
            self.assertEqual((items.ITEMS[h]['k'], items.ITEMS[h]['l']), ('piercing', 1))
        self.assertFalse(L.shop_piercing('%08x' % EAR))                   # list 4: the game's ear piercings
        self.assertFalse(L.shop_piercing('9b098d4e'))                      # her head
        self.assertFalse(L.shop_piercing(''))

    def test_vicki_brings_no_piercing(self):
        """The cause isn't Vicki's data: none of the kits her confirmed look writes is a piercing."""
        p = L.PRESETS[('lucia', 'vicki')]
        self.assertTrue(p.get('cw'))
        for g in ('face', 'hair', 'body', 'worn', 'outfit'):
            for k, _ in p[g]:
                self.assertNotEqual((items.ITEMS.get(int(k, 16)) or {}).get('k'), 'piercing', (g, k))

    def test_which_looks_take_them(self):
        P = L.PRESETS
        self.assertTrue(L.takes_piercings(P[('lucia', 'vicki')], ['face']))
        self.assertTrue(L.takes_piercings(P[('lucia', 'andrea')], ['face', 'hair']))
        self.assertFalse(L.takes_piercings(P[('lucia', 'vicki')], ['hair', 'body', 'outfit']))
        self.assertFalse(L.takes_piercings({'id': 'own', 'src': 'own'}, ['face']))
        self.assertFalse(L.takes_piercings(P[('lucia', 'story_d5a7889f')], ['face', 'hair']))


class Write(unittest.TestCase):
    def setUp(self):
        self.b = save()
        self.clean = save(pierce=())
        self.assertEqual(shop_in(self.b, LOOK), ['%08x' % h for h in SHOP])

    def test_vicki_takes_them_out(self):
        """Vicki, with and without her clothes: no shop piercing left in her looks or the outfit she wears; everything
        else as on the same save without them, the ear piercing included."""
        for parts in (ALL, ['face', 'hair', 'body'], ['face']):
            out, log = go(self.b, 'vicki', parts)
            want, _ = go(self.clean, 'vicki', parts)
            for slot in (LOOK, LOOK2, WORN):
                self.assertEqual(shop_in(out, slot), [], (parts, '%08x' % slot))
                self.assertEqual(MS.kits(out, slot), MS.kits(want, slot), (parts, '%08x' % slot))
            # 1.61.1 (test_piercings_1611): the ear piercing goes from her look records too; the outfit she wears
            # keeps it unless the Outfit part is ticked
            self.assertNotIn('%08x' % EAR, MS.kits(out, LOOK))
            self.assertEqual('%08x' % EAR in MS.kits(out, WORN), 'outfit' not in parts, parts)
            self.assertEqual(go(out, 'vicki', parts), (out, []), parts)          # the same edit again changes nothing
            self.assertEqual(log[0]['look'], 'vicki')

    def test_other_faces_too(self):
        for pid in ('mandy', 'andrea', 'valentina'):
            out, _ = go(self.b, pid, ['face', 'hair', 'body'])
            self.assertEqual(shop_in(out, LOOK) + shop_in(out, LOOK2), [], pid)

    def test_without_the_face_they_stay(self):
        out, _ = go(self.b, 'vicki', ['hair', 'body', 'outfit'])
        self.assertEqual(shop_in(out, LOOK), ['%08x' % h for h in SHOP])
        self.assertEqual(shop_in(out, LOOK2), ['%08x' % h for h in SHOP])

    def test_own_and_story_leave_them(self):
        for pid in ('own', 'story_d5a7889f'):
            out, _ = go(self.b, pid, ['face', 'hair', 'body'])
            self.assertEqual(shop_in(out, LOOK), ['%08x' % h for h in SHOP], pid)

    def test_put_back_returns_them_byte_for_byte(self):
        own = L.read(self.b)['characters']['lucia']['own']
        out, _ = go(self.b, 'vicki')
        out, _ = go(out, 'mandy', ['face', 'body'])
        back, log = MS.go(out, restore=own)
        self.assertEqual(back, self.b)
        self.assertEqual(log[0]['look'], 'restore')
        self.assertEqual(MS.go(back, restore=own), (back, []))

    def test_a_copy_matches_with_or_without_them(self):
        """A save written before 1.61.0 (the piercings still in the looks) and one written since take the same copy."""
        kits = [(k, BASE) for k in ('9b098d4e', '8875e24c', '1058a252')]
        self.assertEqual(L.kept('lucia', kits), L.kept('lucia', [x for x in kits if x[0] != '8875e24c']))


@unittest.skipUnless(REAL.exists(), 'the saves are not on this machine')
class RealSave(unittest.TestCase):
    def test_vicki_on_a_game_written_save(self):
        b = REAL.read_bytes()
        t = L.fl.Save(b).text(L.LOOKS)
        before = {sl: [k for k, _ in kits if L.shop_piercing(k)] for sl, _, kits in L.records(t, 'lucia')}
        self.assertEqual(sum(len(v) for v in before.values()), 9)          # three in each of her three looks
        own = L.read(b)['characters']['lucia']['own']
        out, _ = go(b, 'vicki')
        t2 = L.fl.Save(out).text(L.LOOKS)
        self.assertEqual([k for _, _, kits in L.records(t2, 'lucia') for k, _ in kits if L.shop_piercing(k)], [])
        self.assertEqual(L.shop_piercings(out, 'lucia'), L.shop_piercings(b, 'lucia'))   # she still owns them
        back, _ = MS.go(out, restore=own)
        self.assertEqual(back, b)


if __name__ == '__main__':
    unittest.main()
