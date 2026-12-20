# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""GitHub #400 again on 1.61.0 (XAgarthaX, PS5): Vicki with every part ticked still comes out with piercings, "even
ears" (engine/charlooks.py THE PLAYER'S SHOP PIERCINGS, 1.61.1).

1.61.0 took only the shop's face piercings (main list) out of the look records. The game also keeps an ear piercing of
the wardrobe list (4) in a look record of hers beside the outfit she wears (saves/SARC0000 (2): hoop 02d135cb in
13cbed55, not in 3db5f65a), and 1.61.0 wrote Vicki's face into that record with Lucia's earring still in it. Now a look
with another character's face takes every piercing out of the look records (look_piercing); the outfit she wears and
the saved outfits keep theirs; the kept copy puts them back byte for byte."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import test_mandysave_157 as MS
import test_piercings_161 as T

EAR, HOOP = '%08x' % T.EAR, '02d135cb'      # ear piercings of the wardrobe list (4); the hoop has a garment name
REAL = T.SAVES / 'SARC0000 (2)'              # game-written: the hoop in look record 13cbed55 and in the outfit she wears
ALL = T.ALL


def look_pierced(b):
    """{look record: [piercings]} (saved outfits and the outfit she wears left out)."""
    t = L.fl.Save(b).text(L.LOOKS)
    return {'%08x' % sl: [k for k, _ in kits if L.look_piercing(k)] for sl, _, kits in L.records(t, 'lucia')
            if any(L.look_piercing(k) for k, _ in kits)}


class Kinds(unittest.TestCase):
    def test_what_counts(self):
        for k in ('8875e24c', 'f7eb8cb6', EAR, HOOP, '4f4a1246'):
            self.assertTrue(L.look_piercing(k), k)
        self.assertFalse(L.shop_piercing(EAR))
        self.assertFalse(L.shop_piercing(HOOP))
        for k in ('9b098d4e', 'e76ee9cc', '9349b1d7', '56c8472f', '49ac91c5', ''):     # head, Vicki's head, decals, hair
            self.assertFalse(L.look_piercing(k), k)

    def test_vicki_holds_none(self):
        """Vicki's confirmed look holds no piercing of any kind (her two face decals are decorations, not piercings)."""
        p = L.PRESETS[('lucia', 'vicki')]
        for g in ('face', 'hair', 'body', 'worn', 'outfit', 'looked'):
            self.assertEqual([x for x in p.get(g) or [] if L.look_piercing(x[0] if isinstance(x, (list, tuple)) else x)], [], g)


class Synthetic(unittest.TestCase):
    def setUp(self):
        self.b = T.save()

    def test_the_ear_piercing_leaves_her_looks(self):
        for parts in (ALL, ['face', 'hair', 'body'], ['face']):
            out, _ = T.go(self.b, 'vicki', parts)
            for slot in (T.LOOK, T.LOOK2):
                self.assertNotIn(EAR, MS.kits(out, slot), parts)
            self.assertEqual(EAR in MS.kits(out, T.WORN), 'outfit' not in parts, parts)
            self.assertEqual(T.go(out, 'vicki', parts), (out, []), parts)

    def test_without_the_face_it_stays(self):
        out, _ = T.go(self.b, 'vicki', ['hair', 'body', 'outfit'])
        self.assertIn(EAR, MS.kits(out, T.LOOK))

    def test_put_back_byte_for_byte(self):
        own = L.read(self.b)['characters']['lucia']['own']
        out, _ = T.go(self.b, 'vicki')
        back, _ = MS.go(out, restore=own)
        self.assertEqual(back, self.b)


@unittest.skipUnless(REAL.exists(), 'the saves are not on this machine')
class RealSave(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = REAL.read_bytes()

    def test_preconditions(self):
        self.assertEqual(look_pierced(self.b), {'13cbed55': [HOOP]})

    def test_vicki_every_part(self):
        own = L.read(self.b)['characters']['lucia']['own']
        for parts in (ALL, ['face', 'hair', 'body']):
            out, _ = T.go(self.b, 'vicki', parts)
            self.assertEqual(look_pierced(out), {}, parts)        # 1.61.0 left the hoop in 13cbed55 under Vicki's face
            st = L.worn_state(L.fl.Save(out).text(L.LOOKS), 'lucia')
            self.assertEqual(HOOP in [k for k, _ in st['kits'][1]], 'outfit' not in parts, parts)
            self.assertEqual(T.go(out, 'vicki', parts), (out, []), parts)
            # the looks come back byte for byte (this save holds six barber hairstyle rows; several rows come out
            # and Put back doesn't return them, barber.py SEVERAL HAIRSTYLE ROWS, so the inventory differs, as in 1.61.0)
            back, _ = MS.go(out, restore=own)
            self.assertEqual(L.fl.Save(back).text(L.LOOKS), L.fl.Save(self.b).text(L.LOOKS), parts)


if __name__ == '__main__':
    unittest.main()
