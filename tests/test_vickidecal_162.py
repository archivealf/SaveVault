"""Mandy's base body decal surfaced as a removable tattoo (1.63.0, vickidecal; GitHub #400/#424).

The community Mandy save and the Lucia looks built on it carry, besides the two make-up decals (mandydecal, #424), a
body decal d7ecebfc in the look records' body group. The Mandy, Sexyy Red and Vicki looks write it (not Valentina or
Nicole). The game's data gives it no role at all (ROLES.get is None, not even 'decal'), so the Tattoos list never held
it and no button took it off: on Lucia's body it rendered as a stray placeholder arm mark that could not be removed.
charlooks.BODY_DECALS adds it to LOOK_TATTOOS the same way MAKEUP_DECALS adds the make-up pair, so look_tattoos
surfaces it (read 'lookTattoos') and putting Lucia's own look back takes it off with the rest of the body group. The
looks still write the decal unchanged (the working saves confirmed them, so no confirmed output changes). Vicki's own
tattoo 4ddc4266 and the make-up decals stay as they were. On test_charlooks_157's small synthetic save (nothing here
comes from a real save)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import charlooks as L
import charlooksdata as C
import test_charlooks_157 as CL

BODY_DECAL = 'd7ecebfc'                            # Mandy's base body decal
CARRY = ('mandy', 'tal_sr', 'vicki')               # the Lucia looks whose records write it (charlooksworn body/after)
NOT_CARRY = ('valentina', 'nicole')                # built on the save but without this decal


class Data(unittest.TestCase):
    def test_the_body_decal(self):
        """d7ecebfc is BODY_DECALS, has no role in the game's data (why it was missed), and is nobody's own kit."""
        self.assertEqual(L.BODY_DECALS, frozenset({BODY_DECAL}))
        self.assertIsNone(L.ROLES.get(BODY_DECAL))             # not 'decal', not 'tattoo', not anything
        self.assertNotIn(BODY_DECAL, C.OWN['lucia'])
        self.assertNotIn(BODY_DECAL, C.OWN['jason'])

    def test_in_look_tattoos(self):
        """It is in LOOK_TATTOOS now, next to the make-up decals and the other looks' decals."""
        self.assertIn(BODY_DECAL, L.LOOK_TATTOOS)
        self.assertTrue(L.MAKEUP_DECALS <= L.LOOK_TATTOOS)

    def test_which_looks_carry_it(self):
        """Mandy, Sexyy Red and Vicki write it in their body group; Valentina and Nicole do not carry it at all."""
        for pid in CARRY:
            body = [k for k, _ in L.PRESETS[('lucia', pid)]['body']]
            self.assertIn(BODY_DECAL, body, pid)
        for pid in NOT_CARRY:
            kits = [k for g in ('face', 'hair', 'body') for k, _ in L.PRESETS[('lucia', pid)][g]]
            self.assertNotIn(BODY_DECAL, kits, pid)

    def test_look_tattoos_counts_it(self):
        """look_tattoos surfaces the body decal from a records list that carries it."""
        head = next(k for k, r in C.OWN['lucia'].items() if r == 'head')
        recs = [(0x3db5f65a, (0, 0), [(head, 'x'), (BODY_DECAL, 'x')])]
        self.assertEqual(L.look_tattoos('lucia', recs), [BODY_DECAL])


class Write(unittest.TestCase):
    def setUp(self):
        self.b = CL.save()

    def test_each_carrying_look_surfaces_and_the_own_look_removes(self):
        """Each carrying look writes the decal unchanged; the Tattoos list names it, and the own look takes it off."""
        for pid in CARRY:
            out, _ = CL.go(self.b, 'lucia', preset=pid, parts=['face', 'hair', 'body'])
            written = {k for k, _ in CL.kits(out, 'lucia', CL.LOOK)}
            self.assertIn(BODY_DECAL, written, pid)                    # still written, unchanged by the fix
            c = L.read(out, lazy=True)['characters']['lucia']
            self.assertIn(BODY_DECAL, c['lookTattoos'], (pid, c['lookTattoos']))
            own, _ = CL.go(out, 'lucia', preset='own', parts=['face', 'hair', 'body'])
            oc = L.read(own, lazy=True)['characters']['lucia']
            self.assertNotIn(BODY_DECAL, oc['lookTattoos'], pid)
            self.assertNotIn(BODY_DECAL, {k for k, _ in CL.kits(own, 'lucia', CL.LOOK)}, pid)

    def test_a_non_carrying_look_does_not_surface_it(self):
        """Valentina does not carry the decal, so it is not in her lookTattoos."""
        out, _ = CL.go(self.b, 'lucia', preset='valentina', parts=['face', 'hair', 'body'])
        self.assertNotIn(BODY_DECAL, L.read(out, lazy=True)['characters']['lucia']['lookTattoos'])


if __name__ == '__main__':
    unittest.main()
