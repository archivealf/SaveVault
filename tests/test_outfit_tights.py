"""1.57.0 TIGHTS UNDER UNDERWEAR (engine/outfiteditor.py, the module docstring's paragraph of that name): Lucia's Fishnet
Tights with underwear or bikini bottoms. Players on Discord (comeoutside, vxnv) couldn't save a bikini or underwear with
the fishnets (slot_clash), though the game wears that: both sit at slotid_wardrobe_undergarments_lower, but the game
draws tights and underwear on two layers and its own outfits on Lucia's body wear them together. These tests check
TIGHTS and UNDIES against the catalogue, that one piece of each goes through check and apply (alone, under a skirt, and
as a record the save already holds), that everything else at one slot stays refused (the 1.53.1 and 1.50.0 cases too),
and that the page gets the sets and keeps the pair in its picker. The SixNG evidence (the game's layers and other
characters' outfits) stays on the development machine; the docstring has the outfits and the layers."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import equip
import garmentfamilies as F
import items
import outfiteditor as X
import test_outfits as T
from test_outfit_editor import TEES_J, code, slot_of
from test_outfit_layers import FISHNETS, SKIRT, SHORTS, THONG, state

ROOT = pathlib.Path(__file__).resolve().parent.parent
SPARE = 0x6d89bedc                                                # one of Lucia's outfit slots (empty in the fixture)
OTHER = 0x880274e1                                                # another one
BIKINI = 'e24dd101'                                               # bikini bottoms (undiesswimming_fr1_004), undergarments_lower
GSTRING = '69318308'                                              # a G-string (undiesgstring_fr1_004), undergarments_lower
SWIM_BRIEFS = 'e6756d72'                                          # the VCIA Takedown swim briefs, which Annabelle wears with stockings
LEGGINGS = '063f7dd9'                                             # Santo Capra Training Leggings (basebottomssports), undergarments_lower
UNDER = {'bikini bottoms': BIKINI, 'a thong': THONG, 'a G-string': GSTRING, 'swim briefs': SWIM_BRIEFS}


def model_type(h):
    """The garment model's type word (garmentfamilies, display data, read here only to check the engine's sets)."""
    key = F.VARIANTS.get(h, [None])[0]
    return F.FAMILIES[key][2] if key in F.FAMILIES else None


class Sets(unittest.TestCase):
    def test_tights_and_undies_are_lucias_pieces_at_one_slot(self):
        for h in X.TIGHTS | X.UNDIES:
            with self.subTest('%08x' % h):
                e = items.ITEMS[h]
                self.assertEqual((e['k'], e['l'], e['c']), ('clothing', 4, 'L'))
                self.assertEqual(equip._slot_of_kit(h), X.SLOT_UNDER_LOWER)
        self.assertFalse(X.TIGHTS & X.UNDIES)

    def test_the_sets_are_the_models_the_docstring_names(self):
        """TIGHTS is every Lucia piece of a tights model at undergarments_lower, UNDIES every Lucia underwear piece there
        (undies*); leggings (basebottomssports) and Jason's pieces are in neither."""
        at = {h for h, e in items.ITEMS.items() if e['k'] == 'clothing' and e['l'] == 4 and e['c'] == 'L'
              and int(e['s'], 16) == X.SLOT_UNDER_LOWER}
        self.assertEqual(X.TIGHTS, {h for h in at if model_type('%08x' % h) == 'basebottomstights'})
        self.assertEqual(X.UNDIES, {h for h in at if (model_type('%08x' % h) or '').startswith('undies')})
        self.assertEqual(X.TIGHTS, {int(FISHNETS, 16)})
        self.assertEqual(model_type(LEGGINGS), 'basebottomssports')
        self.assertNotIn(int(LEGGINGS, 16), X.TIGHTS | X.UNDIES)

    def test_slot_clash_itself(self):
        U, L = X.SLOT_UNDER_LOWER, X.SLOT_LOWER
        f, t, b, lg = (int(x, 16) for x in (FISHNETS, THONG, BIKINI, LEGGINGS))
        self.assertFalse(X.slot_clash([(f, U), (t, U)]))
        self.assertFalse(X.slot_clash([(b, U), (f, U), (int(SKIRT, 16), L)]))
        self.assertFalse(X.slot_clash([(f, None), (f, None)]))                 # no slot: not compared
        for name, at in {'two undies': [(t, U), (b, U)], 'tights and two undies': [(f, U), (t, U), (b, U)],
                         'leggings and tights': [(lg, U), (f, U)], 'leggings and a thong': [(lg, U), (t, U)],
                         'tights and a thong at another slot': [(f, L), (t, L)], 'two skirts': [(1, L), (2, L)]}.items():
            with self.subTest(name):
                self.assertTrue(X.slot_clash(at))


class Engine(unittest.TestCase):
    def setUp(self):
        self.b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN)

    def edit(self, kits):
        return {'lucia': {'slots': {'%08x' % SPARE: {'kits': [[g, state(g)] for g in kits], 'label': X._hex(X.GENERIC)}}}}

    def test_fishnets_with_underwear_or_bikini_bottoms(self):
        for name, under in UNDER.items():
            for kits in ((FISHNETS, under), (under, FISHNETS)):
                with self.subTest(name, order=kits):
                    e = self.edit(kits)
                    self.assertEqual(X.check(self.b, e), {'lucia': {'%08x' % SPARE: []}})
                    out, log = X.apply(self.b, e)
                    self.assertEqual([k['id'] for k in slot_of(out, 'lucia', SPARE)['kits']], list(kits))
                    # what apply wrote, read back as the page sends it, passes the same check and writes nothing again
                    back = slot_of(out, 'lucia', SPARE)
                    e2 = {'lucia': {'slots': {'%08x' % SPARE: {'kits': [[k['id'], k['state']] for k in back['kits']], 'label': back['label']}}}}
                    self.assertEqual(X.check(out, e2), {'lucia': {'%08x' % SPARE: []}})
                    self.assertEqual(X.apply(out, e2), (out, []))

    def test_a_skirt_over_fishnets_and_a_thong(self):
        """The 1.53.1 pair with underwear under it: three pieces in the bottoms area, three layers."""
        out, _ = X.apply(self.b, self.edit((SKIRT, FISHNETS, THONG)))
        self.assertEqual({k['id'] for k in slot_of(out, 'lucia', SPARE)['kits']}, {SKIRT, FISHNETS, THONG})

    def test_the_skirt_over_fishnets_still_passes(self):
        self.assertEqual(X.check(self.b, self.edit((SKIRT, FISHNETS))), {'lucia': {'%08x' % SPARE: []}})

    def test_a_record_the_save_holds_passes(self):
        """A save that already holds fishnets with bikini bottoms in an outfit slot, in the record shape the game writes
        (synthetic: no game-written save of the owner's has this pair yet): the page sends it back unchanged and the
        check passes and apply writes nothing; the same pieces copied into another slot pass too."""
        held = {**T.own_outfit(), SPARE: ([(int(FISHNETS, 16), int(state(FISHNETS), 16)), (int(BIKINI, 16), int(state(BIKINI), 16))], T.OUTFIT, 0)}
        b = T.save(lucia=held, lucia_owned=T.OWN + [FISHNETS, BIKINI])
        rec = slot_of(b, 'lucia', SPARE)
        self.assertEqual([k['id'] for k in rec['kits']], [FISHNETS, BIKINI])
        kits = [[k['id'], k['state']] for k in rec['kits']]
        same = {'lucia': {'slots': {'%08x' % SPARE: {'kits': kits, 'label': rec['label']}}}}
        self.assertEqual(X.check(b, same), {'lucia': {'%08x' % SPARE: []}})
        self.assertEqual(X.apply(b, same), (b, []))
        other = {'lucia': {'slots': {'%08x' % OTHER: {'kits': kits, 'label': X._hex(X.GENERIC)}}}}
        self.assertEqual(X.check(b, other), {'lucia': {'%08x' % OTHER: []}})
        self.assertEqual(X.check_pieces(b, same), {'lucia': {'%08x' % SPARE: {FISHNETS: [], BIKINI: []}}})

    def test_other_pieces_at_one_slot_stay_refused(self):
        for name, kits in {'a thong with bikini bottoms': (THONG, BIKINI), 'fishnets with two undies': (FISHNETS, THONG, BIKINI),
                           'leggings with fishnets': (LEGGINGS, FISHNETS), 'leggings with a thong': (LEGGINGS, THONG),
                           'skirt with shorts': (SKIRT, SHORTS)}.items():
            with self.subTest(name):
                self.assertEqual(code(lambda: X.apply(self.b, self.edit(kits))), 'slot_clash')
                self.assertEqual(code(lambda: X.check(self.b, self.edit(kits))), 'slot_clash')

    def test_jasons_two_tshirts_stay_refused(self):
        """The 1.50.0 case: two of Jason's T-shirts at one wardrobe slot."""
        b = T.save()
        e = {'jason': {'slots': {'563e915a': {'kits': [[TEES_J[0], 'cf0f312f'], [TEES_J[1], '7374b376']], 'label': 'cbe62f7c'}}}}
        self.assertEqual(code(lambda: X.check(b, e)), 'slot_clash')

    def test_the_page_gets_the_sets(self):
        r = X.read(self.b)
        self.assertEqual(r['pieceLayers'], [[FISHNETS], sorted('%08x' % h for h in X.UNDIES)])


class Page(unittest.TestCase):
    def test_picker_keeps_tights_with_underwear(self):
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        body = js[js.index('async function w3dDress('):js.index('// ---- The wardrobe editor (Outfit editor)')]
        self.assertIn('(a !== z ? oeLayerPair(a, z) : oePieceLayer(gid, xid))', body)   # one wardrobe slot: the piece sets
        self.assertIn('const oePieceLayer = (g, x) =>', js)
        self.assertIn("?.pieceLayers || [[], []]", js)


if __name__ == '__main__':
    unittest.main()
