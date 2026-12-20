# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Character glitches, ONE HAIRSTYLE (1.61.0, glitchhair; GitHub #408, ashk-a11y, Xbox: a hairstyle added from the
search or as a typed hash went in beside Lucia's ponytail and never showed in the game). Checked here, on
test_mandysave_157's small synthetic save (the outfit she wears 9d26590d, a saved outfit, the game's 23-entry render
cache and the two outfit pointers) and, where they are on this machine, on game-written saves:

- a hairstyle added replaces the hairstyle of every look record (the outfit she wears among them, saved outfits
  never), for Lucia and Jason; every other kit of each record stays where it was;
- one with a render-cache entry (a Character looks hair) gets it in the cache and both outfit pointers on the outfit
  she wears, as charlooks writes a look's hair (charlooks.worn_hair); dropping it takes the entry back out;
- the barber hairstyle row comes out of the inventory (barber.cut_style), on a game-written save;
- a colour, a beard and any other kit work as before: no cache, pointer or inventory change;
- the same edit again changes nothing."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import os
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import barber as BB
import charlooks as L
import featurelib as fl
import mmchar as M
import money
import outfitdata as D
import player as P
import test_mandysave_157 as MS
import test_mmchar_157 as MM

LOOK, LOOK2, WORN, SAVED = MS.LOOK, MS.LOOK2, MS.WORN, MS.SAVED
PONYTAIL, STORY_COLOUR, J_STYLE = 'c3705dc9', 'b9691420', 'cce8414e'      # her story ponytail and colour; his own hair
BUN = '49ac91c5'                    # Vicki's bun: a Character looks hair, with a render-cache entry
ANDRES = 'd54e7d3e'                 # Andres De Leon's hair on Jason: a Character looks hair, with an entry
DREADS = '4582082d'                 # "Dreadlocks, braided (very long), style 30": the search's hair of GitHub #408, no entry
COLOUR = '42a9a6b5'                 # Intense Blonde Balayage, a barber colour of hers
STUBBLE, BEARD = '1f9f4954', 'b5a160bd'   # his own Short stubble; the barber's Patchy Chevron & Goatee
TATTOO = '%08x' % MM.NEW_A
OUTFIT_SLOTS = {int(x, 16) for x in D.OUTFIT_SLOTS}
LATE = MM.SAVES + 'SARC0009'        # game-written: Lucia and Jason with barber hair and one hairstyle row each


def edit(who='lucia', add=(), drop=()):
    return {'experimental': True, who: {'add': list(add), 'drop': list(drop)}}


def worn(b, who='lucia'):
    return L.worn_state(fl.Save(b).text(P.LOOKS), who)


def worn_kits(b, who='lucia'):
    return [k for k, _ in worn(b, who)['kits'][1]]


def cache_ids(b, who='lucia'):
    return [L._kitid(e) for e in worn(b, who)['cache'][1]]


def pointers(b, who='lucia'):
    return {k: v[1] for k, v in worn(b, who)['ptr'].items()}


def hexes(recs):
    return {s: ['%08x' % k for k, _ in kits] for s, kits in recs.items()}


class Synthetic(unittest.TestCase):
    def setUp(self):
        self.b = MS.save(ptr=SAVED)                         # she has the saved outfit on

    def test_preconditions(self):
        self.assertIn(BUN, L.ALL_CACHE)
        self.assertNotIn(DREADS, L.ALL_CACHE)
        self.assertEqual({M._kind('lucia', int(h, 16)) for h in (PONYTAIL, BUN, DREADS)}, {'style'})
        self.assertIn(PONYTAIL, MS.kits(self.b, LOOK))
        self.assertEqual(pointers(self.b), {L.K_ACTIVE: '%08x' % SAVED, L.K_LAST: '%08x' % SAVED})

    def test_a_hairstyle_replaces_hers(self):
        k0 = hexes(MM.kits(self.b, 'lucia'))
        out, log = M.apply(self.b, edit(add=[DREADS]))
        k1 = hexes(MM.kits(out, 'lucia'))
        for slot, kits in k0.items():
            if slot in OUTFIT_SLOTS:
                self.assertEqual(k1[slot], kits)                          # a saved outfit: never written
                continue
            self.assertNotIn(PONYTAIL, k1[slot])
            self.assertEqual(k1[slot], [k for k in kits if k != PONYTAIL] + [DREADS])   # the rest where it was
        self.assertIn(STORY_COLOUR, k1[LOOK])                             # her hair colour stays
        self.assertEqual((log[0]['added'], log[0]['replaced']), (len([s for s in k0 if s not in OUTFIT_SLOTS]), 1))
        # no entry for it: the cache and the outfit she has on stay as they were, as for any look
        self.assertEqual(cache_ids(out), cache_ids(self.b))
        self.assertEqual(pointers(out), pointers(self.b))
        self.assertNotIn('cache', log[0])
        self.assertEqual(MM.kits(out, 'jason'), MM.kits(self.b, 'jason'))
        self.assertEqual(M.apply(out, edit(add=[DREADS])), (out, []))     # again: nothing to do
        self.assertEqual(MM.changed_sections(self.b, out), [P.LOOKS])     # no hairstyle row in this inventory

    def test_the_outfit_she_wears_gets_the_hair_as_a_look_writes_it(self):
        out, log = M.apply(self.b, edit(add=[BUN]))
        self.assertEqual(worn_kits(out), worn_kits(self.b) + [BUN])
        self.assertIn(BUN, cache_ids(out))
        self.assertEqual(cache_ids(out)[L.CACHE_A], BUN)                  # the hair's place: the second zone, first
        self.assertEqual(len(cache_ids(out)), len(cache_ids(self.b)))
        self.assertEqual(pointers(out), {L.K_ACTIVE: '%08x' % WORN, L.K_LAST: '%08x' % WORN})
        self.assertTrue(log[0]['cache'])
        self.assertEqual(log[0]['pointers'], sorted([L.K_ACTIVE, L.K_LAST]))
        # the same cache charlooks gives a worn record with this hair, and the same write again changes nothing
        self.assertEqual(L.worn_hair(fl.Save(out).text(P.LOOKS), 'lucia', {BUN}), ([], {}))
        self.assertEqual(M.apply(out, edit(add=[BUN])), (out, []))
        self.assertEqual(MM.kits(out, 'jason'), MM.kits(self.b, 'jason'))
        self.assertEqual(worn(out, 'jason')['cache'][1], worn(self.b, 'jason')['cache'][1])
        # another hairstyle in its place: the bun and its entry come out
        out2, _ = M.apply(out, edit(add=[DREADS]))
        self.assertNotIn(BUN, worn_kits(out2))
        self.assertIn(DREADS, worn_kits(out2))
        self.assertNotIn(BUN, cache_ids(out2))
        self.assertEqual(cache_ids(out2), cache_ids(self.b))

    def test_dropping_the_hair_takes_its_entry_out(self):
        out, _ = M.apply(self.b, edit(add=[BUN]))
        back, log = M.apply(out, edit(drop=[BUN]))
        self.assertNotIn(BUN, worn_kits(back))
        self.assertEqual(cache_ids(back), cache_ids(self.b))
        self.assertTrue(log[0]['cache'])
        self.assertNotIn(PONYTAIL, MS.kits(back, LOOK))                    # a drop puts no hair back

    def test_jason(self):
        k0 = hexes(MM.kits(self.b, 'jason'))
        self.assertIn(J_STYLE, k0[LOOK])
        out, log = M.apply(self.b, edit('jason', add=[ANDRES]))
        k1 = hexes(MM.kits(out, 'jason'))
        self.assertEqual(k1[LOOK], [k for k in k0[LOOK] if k != J_STYLE] + [ANDRES])
        self.assertEqual(hexes(MM.kits(out, 'lucia')), hexes(MM.kits(self.b, 'lucia')))
        self.assertEqual(log[0]['character'], 'jason')

    def test_jason_a_looks_facial_hair_keeps_its_entry(self):
        # a Character looks preset wears a beard kit as his brows (860f28c2, which grooming() calls his own): the look
        # put its render-cache entry there, and a hairstyle added after it must leave that entry while he wears it
        look, _ = L.apply(self.b, {'experimental': True, 'jason': {'preset': 'andres_deleon'}})
        self.assertIn('860f28c2', worn_kits(look, 'jason'))
        self.assertTrue(L.grooming('jason', '860f28c2'))
        self.assertIn('860f28c2', cache_ids(look, 'jason'))
        out, _ = M.apply(look, edit('jason', add=[DREADS]))
        self.assertIn('860f28c2', worn_kits(out, 'jason'))
        self.assertIn('860f28c2', cache_ids(out, 'jason'))
        self.assertNotIn(ANDRES, cache_ids(out, 'jason'))                 # the hair taken off: its entry out
        self.assertEqual(M.apply(out, edit('jason', add=[DREADS])), (out, []))

    def test_a_colour_works_as_before(self):
        k0 = hexes(MM.kits(self.b, 'lucia'))
        out, log = M.apply(self.b, edit(add=[COLOUR]))
        k1 = hexes(MM.kits(out, 'lucia'))
        self.assertEqual(k1[LOOK], [k for k in k0[LOOK] if k != STORY_COLOUR] + [COLOUR])
        self.assertIn(PONYTAIL, k1[LOOK])                                 # the hairstyle stays
        self.assertEqual(log[0]['replaced'], 1)
        self.assertEqual(cache_ids(out), cache_ids(self.b))
        self.assertEqual(pointers(out), pointers(self.b))
        self.assertFalse({'cache', 'pointers', 'styleRow'} & set(log[0]))
        self.assertEqual(MM.changed_sections(self.b, out), [P.LOOKS])

    def test_a_beard_works_as_before(self):
        k0 = hexes(MM.kits(self.b, 'jason'))
        self.assertIn(STUBBLE, k0[LOOK])
        out, log = M.apply(self.b, edit('jason', add=[BEARD]))
        k1 = hexes(MM.kits(out, 'jason'))
        self.assertEqual(k1[LOOK], [k for k in k0[LOOK] if k != STUBBLE] + [BEARD])
        self.assertIn(J_STYLE, k1[LOOK])                                  # his hairstyle stays
        self.assertEqual(worn(out, 'jason')['cache'][1], worn(self.b, 'jason')['cache'][1])
        self.assertEqual(pointers(out, 'jason'), pointers(self.b, 'jason'))
        self.assertFalse({'cache', 'pointers', 'styleRow'} & set(log[0]))

    def test_any_other_kit_works_as_before(self):
        k0 = hexes(MM.kits(self.b, 'lucia'))
        out, log = M.apply(self.b, edit(add=[TATTOO]))
        k1 = hexes(MM.kits(out, 'lucia'))
        for slot, kits in k0.items():
            self.assertEqual(k1[slot], kits if slot in OUTFIT_SLOTS else kits + [TATTOO])
        self.assertEqual(worn(out)['cache'][1], worn(self.b)['cache'][1])
        self.assertEqual(pointers(out), pointers(self.b))
        self.assertEqual(log[0]['replaced'], 0)
        self.assertFalse({'cache', 'pointers', 'styleRow'} & set(log[0]))

    def test_still_experimental(self):
        self.assertEqual(MM.code(lambda: M.apply(self.b, {'lucia': {'add': [DREADS]}})), 'wardrobe_experimental_off')


@unittest.skipUnless(os.path.exists(LATE), "the players' saves aren't on this machine")
class GameSave(unittest.TestCase):
    """SARC0009, game-written: Lucia's barber hairstyle 04978c49 with its one row, Jason's cce8414e with his."""
    @classmethod
    def setUpClass(cls):
        with open(LATE, 'rb') as f:
            cls.b = f.read()

    def row(self, b, who):
        return (BB.style_row(fl.Save(b).text(money.SEC_INV), who)[0] or {}).get('item')

    def test_lucia_the_search_hair_replaces_hers_and_the_row_comes_out(self):
        old = self.row(self.b, 'lucia')
        self.assertEqual(old, '04978c49')
        k0 = hexes(MM.kits(self.b, 'lucia'))
        out, log = M.apply(self.b, edit(add=[DREADS]))
        k1 = hexes(MM.kits(out, 'lucia'))
        for slot, kits in k0.items():
            if slot in OUTFIT_SLOTS:
                self.assertEqual(k1[slot], kits)
            else:
                self.assertEqual(k1[slot], [k for k in kits if k != old] + [DREADS])    # her colours and the rest stay
        self.assertTrue(any(old in kits for kits in k0.values()))
        self.assertIn(DREADS, worn_kits(out))
        self.assertEqual(cache_ids(out), cache_ids(self.b))               # no entry for it: the cache as it was
        self.assertEqual(pointers(out), pointers(self.b))
        # the row: out with items.py's Remove write, nothing else in the inventory
        self.assertIsNone(self.row(out, 'lucia'))
        self.assertEqual((log[0]['styleRow'], log[0]['styleItem']), ('out', old))
        t0 = fl.Save(self.b).text(money.SEC_INV)
        self.assertEqual(BB.cut_style(t0, 'lucia', {DREADS})[0], fl.Save(out).text(money.SEC_INV))
        self.assertEqual(self.row(out, 'jason'), self.row(self.b, 'jason'))
        self.assertEqual(sorted(MM.changed_sections(self.b, out)), sorted([P.LOOKS, money.SEC_INV]))
        self.assertEqual(MM.kits(out, 'jason'), MM.kits(self.b, 'jason'))
        self.assertEqual(M.apply(out, edit(add=[DREADS])), (out, []))

    def test_jason_a_look_hair_with_its_entry(self):
        old = self.row(self.b, 'jason')
        out, log = M.apply(self.b, edit('jason', add=[ANDRES]))
        k0, k1 = hexes(MM.kits(self.b, 'jason')), hexes(MM.kits(out, 'jason'))
        for slot, kits in k0.items():
            if slot not in OUTFIT_SLOTS:
                self.assertEqual(k1[slot], [k for k in kits if k != J_STYLE] + [ANDRES])
        self.assertEqual(worn_kits(out, 'jason'), worn_kits(self.b, 'jason') + [ANDRES])
        self.assertIn(ANDRES, cache_ids(out, 'jason'))
        self.assertEqual(pointers(out, 'jason'), {L.K_ACTIVE: '%08x' % WORN, L.K_LAST: '%08x' % WORN})
        self.assertEqual((log[0]['styleRow'], log[0]['styleItem']), ('out', old))
        self.assertEqual(MM.kits(out, 'lucia'), MM.kits(self.b, 'lucia'))
        self.assertEqual(worn(out, 'lucia')['cache'][1], worn(self.b, 'lucia')['cache'][1])
        self.assertEqual(M.apply(out, edit('jason', add=[ANDRES])), (out, []))

    def test_a_colour_leaves_the_row(self):
        out, log = M.apply(self.b, edit(add=[COLOUR]))
        self.assertEqual(self.row(out, 'lucia'), self.row(self.b, 'lucia'))
        self.assertEqual(MM.changed_sections(self.b, out), [P.LOOKS])
        self.assertEqual(cache_ids(out), cache_ids(self.b))


if __name__ == '__main__':
    unittest.main()
