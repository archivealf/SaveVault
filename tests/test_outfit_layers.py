"""1.53.1 LAYERS (engine/outfiteditor.py, the module docstring's LAYERS): the bottoms the game wears together. pxrpxo
(PS5) couldn't put a skirt over fishnets with the picker, which filed both under one body part; the game wears one
garment a wardrobe slot, and a lower_layer_02 piece over an undergarments_lower one (or sports socks). These tests check
LAYERS against the game's own outfits, that each allowed pair goes through the engine's check and apply and that what
apply wrote passes the same check again, that two pieces at one slot stay refused, and that the page has the pairs, the
picker's line and its translations."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import equip
import outfitdata as D
import outfiteditor as X
import test_outfits as T
from test_outfit_editor import chars, code, slot_of

ROOT = pathlib.Path(__file__).resolve().parent.parent
SPARE = 0x6d89bedc                                                # one of Lucia's outfit slots (empty in the fixture)
FISHNETS = '5d61ba5b'                                             # Fishnet Tights, undergarments_lower (Cooties)
SKIRT = '3421f55b'                                                # Cargo Mini Skirt, lower_layer_02 (a story look)
ROMPER = '3c1b1f99'                                               # the Cooties romper, lower_layer_02
SHORTS = 'f5f852dd'                                               # cargo shorts, lower_layer_02
THONG = '5dda37fc'                                                # a thong, undergarments_lower
SOCKS = '12510f45'                                                # Lucia's sports socks, footwear_01
PAIRS = {'skirt over fishnets': (SKIRT, FISHNETS), 'romper over fishnets (Cooties)': (ROMPER, FISHNETS),
         'cargo shorts over a thong': (SHORTS, THONG), 'skirt with sports socks': (SKIRT, SOCKS)}


def state(h):
    """The state a game outfit wears the garment in (the evidence the check reads)."""
    st = next((st for o in D.OUTFITS for g, st in o['kits'] if g == h), None)
    if st is None:                                                # the game's outfit definitions (wearstates), else BASE
        st = '%08x' % X.wearstates.GAME['lucia'].get(int(h, 16), (None, (0x44e21c90,)))[1][0]
    return st


def slot(h):
    return equip._slot_of_kit(int(h, 16))


class GameData(unittest.TestCase):
    def test_each_pair_is_one_the_game_wears(self):
        """Every LAYERS pair is worn together in one of the game's own outfits (bundled or story), and no game outfit
        has two pieces at one of those slots."""
        worn = set()
        for o in D.OUTFITS:
            sl = [slot(g) for g, _ in o['kits']]
            sl = [x for x in sl if x in (X.SLOT_LOWER, X.SLOT_UNDER_LOWER, X.SLOT_SOCKS)]
            self.assertEqual(len(sl), len(set(sl)), o['id'])
            worn |= {frozenset((a, z)) for a in sl for z in sl if a != z}
        for p in X.LAYERS:
            self.assertIn(p, worn)
        self.assertEqual(set(X.LAYERS), {frozenset((X.SLOT_LOWER, X.SLOT_UNDER_LOWER)), frozenset((X.SLOT_LOWER, X.SLOT_SOCKS))})

    def test_the_test_pieces_sit_where_the_docstring_says(self):
        for g, want in ((FISHNETS, X.SLOT_UNDER_LOWER), (THONG, X.SLOT_UNDER_LOWER), (SKIRT, X.SLOT_LOWER), (ROMPER, X.SLOT_LOWER),
                        (SHORTS, X.SLOT_LOWER), (SOCKS, X.SLOT_SOCKS)):
            self.assertEqual(slot(g), want, g)


class Engine(unittest.TestCase):
    def setUp(self):
        self.b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN)

    def edit(self, kits):
        return {'lucia': {'slots': {'%08x' % SPARE: {'kits': [[g, state(g)] for g in kits], 'label': X._hex(X.GENERIC)}}}}

    def test_allowed_pairs_are_written_and_pass_their_own_check(self):
        for name, kits in PAIRS.items():
            with self.subTest(name):
                e = self.edit(kits)
                self.assertEqual(X.check(self.b, e), {'lucia': {'%08x' % SPARE: []}})
                out, log = X.apply(self.b, e)
                self.assertEqual([k['id'] for k in slot_of(out, 'lucia', SPARE)['kits']], list(kits))
                self.assertEqual(log[-1]['unverified'], [])
                # what apply wrote, read back as the page would send it, passes the same check, and writes nothing again
                back = slot_of(out, 'lucia', SPARE)
                e2 = {'lucia': {'slots': {'%08x' % SPARE: {'kits': [[k['id'], k['state']] for k in back['kits']], 'label': back['label']}}}}
                self.assertEqual(X.check(out, e2), {'lucia': {'%08x' % SPARE: []}})
                self.assertEqual(X.check_pieces(out, e2), {'lucia': {'%08x' % SPARE: {g: [] for g in kits}}})
                self.assertEqual(X.apply(out, e2), (out, []))

    def test_skirt_and_fishnets_with_a_top_and_shoes(self):
        """The whole look pxrpxo wore: her own outfit's two pieces plus a skirt over the fishnets."""
        own = slot_of(self.b, 'lucia', 0xe251a9c6)
        kits = [k['id'] for k in own['kits'] if slot(k['id']) not in (X.SLOT_LOWER, X.SLOT_UNDER_LOWER)] + [SKIRT, FISHNETS]
        out, _ = X.apply(self.b, self.edit(kits))
        self.assertEqual({k['id'] for k in slot_of(out, 'lucia', SPARE)['kits']}, set(kits))

    def test_two_pieces_at_one_slot_stay_refused(self):
        # 1.57.0: fishnets with a thong are two layers (TIGHTS UNDER UNDERWEAR, test_outfit_tights.py); leggings aren't
        for name, kits in {'fishnets with leggings': (FISHNETS, '063f7dd9'), 'skirt with shorts': (SKIRT, SHORTS)}.items():
            with self.subTest(name):
                self.assertEqual(code(lambda: X.apply(self.b, self.edit(kits))), 'slot_clash')

    def test_the_page_gets_the_pairs(self):
        r = X.read(self.b)
        self.assertEqual(sorted(map(sorted, r['layers'])), [['74b680fb', '7b3af719'], ['75eb6957', '7b3af719']])
        self.assertIn('lucia', chars(self.b))


class Page(unittest.TestCase):
    LINE = 'To wear two bottoms together (like a skirt over fishnets), copy the piece’s code, then use Add piece by code.'
    NEW = (LINE, 'Copy its code and open Add piece by code', 'Code copied. Press Add to wear both.')

    def test_picker_keeps_layered_pairs_and_offers_the_line(self):
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        body = js[js.index('async function w3dDress('):js.index('// ---- The wardrobe editor (Outfit editor)')]
        self.assertIn('oeLayerPair(a, z)', body)                    # same 3D slot, a LAYERS pair of wardrobe slots: kept
        self.assertIn('!layered(gid, xid)', body)
        self.assertIn('W3E.layer = {', body)
        self.assertIn("data-act=\"oe-layer-code\"", js)
        self.assertIn("a === 'oe-layer-code'", js)
        for s in self.NEW:
            self.assertIn(s, js)

    def test_the_copied_code_stays_in_add_piece_by_code(self):
        # the check runs again after the button puts the replaced piece back and draws the editor again: the code field
        # is drawn with the copied code (W3E.code), so it isn't emptied before Add is pressed
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn('W3E.adv = true; W3E.code = code; wdRender(true);', js)
        self.assertIn('data-no-i18n${W3E.code ? ` value="${esc(W3E.code)}"` : \'\'}>', js)
        self.assertIn("if (k === 'hash') { W3E.code = el.value; oeAnyInfo(); return; }", js)
        self.assertIn("?.value.trim(); W3E.code = ''; if (v) await oeAddHash(", js)

    def test_new_text_in_every_language(self):
        for p in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(p.read_text(encoding='utf-8'))
            for s in self.NEW:
                with self.subTest(lang=p.stem, key=s):
                    self.assertIn(s, d)
                    self.assertTrue(d[s].strip())
                    self.assertNotIn('—', d[s])
            lines = p.read_text(encoding='utf-8').split('\n')                                         # one key per line
            self.assertEqual((lines[0], lines[-1], len(lines) - 2), ('{', '}', len(d)), p.stem)


if __name__ == '__main__':
    unittest.main()
