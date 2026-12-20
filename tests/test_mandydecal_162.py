"""Mandy's make-up decals surfaced as removable tattoos (1.63.0, mandydecal; GitHub #424, EstVsq).

The community Mandy save and the Lucia looks built on it (Mandy, Sexyy Red, Valentina, Vicki and Nicole) carry two
skin decals, bdee046e and a28df068 ("Mandy's make-up", a mark on the right hand among them). They are drawn in the
Face and make-up part, in the look records' face group, not as tattoo kits (their role is 'decal'), so the Tattoos
list never held them and no button took them off. charlooks.MAKEUP_DECALS adds them to LOOK_TATTOOS, so look_tattoos
counts them like the bald NPCs' skin decals: the Tattoos list surfaces them (read 'lookTattoos') and putting Lucia's
own look back takes them off with the rest of the look. The looks still write the decals unchanged (the working saves
confirmed them, so no confirmed output changes). The separate legitimate own-tattoo 4ddc4266 stays as it was. On
test_charlooks_157's small synthetic save (nothing here comes from a real save)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import charlooks as L
import charlooksdata as C
import test_charlooks_157 as CL

DECALS = ['a28df068', 'bdee046e']                 # sorted, as look_tattoos returns them
LOOKS = ('mandy', 'tal_sr', 'valentina', 'vicki', 'nicole')   # the Lucia looks built on the Mandy save
OWN_TATTOO = '4ddc4266'                           # the separate legitimate own-tattoo that must be kept


class Data(unittest.TestCase):
    def test_the_decals(self):
        """Both are the 'decal' role in the face group, and neither character's own kit."""
        self.assertEqual(sorted(L.MAKEUP_DECALS), DECALS)
        for k in L.MAKEUP_DECALS:
            self.assertEqual(L.ROLES[k], 'decal', k)
            self.assertEqual(L.GROUP[L.ROLES[k]], 'face', k)
            self.assertNotIn(k, C.OWN['lucia'], k)
            self.assertNotIn(k, C.OWN['jason'], k)

    def test_in_look_tattoos(self):
        """Both are in LOOK_TATTOOS now; the bald NPCs' and other look notes' decals still are too."""
        self.assertTrue(L.MAKEUP_DECALS <= L.LOOK_TATTOOS)
        note_tattoos = {k for d in L.LOOK_NOTES.values() for k in d['tattoos']}
        self.assertTrue(note_tattoos <= L.LOOK_TATTOOS)

    def test_the_own_tattoo_is_kept(self):
        """4ddc4266 is a 'tattoo', not among the make-up decals, and Vicki still carries it in her body."""
        self.assertEqual(L.ROLES[OWN_TATTOO], 'tattoo')
        self.assertNotIn(OWN_TATTOO, L.MAKEUP_DECALS)
        vbody = [k for k, _ in L.PRESETS[('lucia', 'vicki')]['body']]
        self.assertIn(OWN_TATTOO, vbody)

    def test_the_looks_carry_the_decals(self):
        """Each of the five Lucia looks still carries both decals in its face (unchanged)."""
        for pid in LOOKS:
            face = [k for k, _ in L.PRESETS[('lucia', pid)]['face']]
            self.assertTrue(set(L.MAKEUP_DECALS) <= set(face), pid)

    def test_look_tattoos_counts_them(self):
        """look_tattoos surfaces the two make-up decals and the own tattoo from a records list carrying all three."""
        head = next(k for k, r in C.OWN['lucia'].items() if r == 'head')
        recs = [(0x3db5f65a, (0, 0), [(head, 'x'), (OWN_TATTOO, 'x')] + [(k, 'x') for k in L.MAKEUP_DECALS])]
        self.assertEqual(L.look_tattoos('lucia', recs), sorted([OWN_TATTOO] + DECALS))


class Write(unittest.TestCase):
    def setUp(self):
        self.b = CL.save()

    def test_each_look_surfaces_and_the_own_look_removes(self):
        """Each look writes the decals unchanged; the Tattoos list names them, and the own look takes them off."""
        for pid in LOOKS:
            out, _ = CL.go(self.b, 'lucia', preset=pid, parts=['face', 'hair', 'body'])
            written = {k for k, _ in CL.kits(out, 'lucia', CL.LOOK)}
            self.assertTrue(set(L.MAKEUP_DECALS) <= written, pid)         # still written, unchanged by the fix
            c = L.read(out, lazy=True)['characters']['lucia']
            self.assertTrue(set(DECALS) <= set(c['lookTattoos']), (pid, c['lookTattoos']))
            own, _ = CL.go(out, 'lucia', preset='own', parts=['face', 'hair', 'body'])
            self.assertEqual(L.read(own, lazy=True)['characters']['lucia']['lookTattoos'], [], pid)
            self.assertFalse(set(L.MAKEUP_DECALS) & {k for k, _ in CL.kits(own, 'lucia', CL.LOOK)}, pid)


if __name__ == '__main__':
    unittest.main()
