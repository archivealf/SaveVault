"""1.52.0: every garment, outfit and hair kit the wardrobe views show (the 3D Outfit editor, Saved outfits, the clothes
picker and "What you're wearing") has a readable name, the game's own wherever the game has one, and never a raw hash,
an internal id or "Unknown". What the game doesn't name is listed here with the reason."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import re
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import gamenames as GA
import gamewardrobeitems as GW
import items
import garmentnames as GN
import hairdata
import itemcatalog as IC
import itemnames
import outfitdata as D
import outfiteditor as X
import outfits as O
import storyhair as H

GEAR = ('weapon', 'weapon_kit', 'attachment', 'camo', 'finish')
WARDROBE = [e for e in IC.ITEMS if e['k'] not in GEAR]
PIECES = sorted({g for o in D.OUTFITS if not o.get('story') for g, _ in o['kits']})   # the story outfits' (1.53.0): StoryPieces
RAW = re.compile(r'(^|\s)(0x)?[0-9a-fA-F]{8}($|\s)|garment_|groom_|cosmetic_s01_|phone_mod_|\bunknown\b', re.I)

# Items the game names nowhere (in its item database with no link to a text label, no internal name, no award text):
# Save Garage's own plain description (src 'described', 1.52.0; they read as only their kind before).
DESCRIBED = {
    '1b3fcbdd': 'makeup from an edited save', '5549e0bc': 'makeup from an edited save',
    '8d8ecee5': 'makeup from an edited save', '9f50f269': 'makeup from an edited save',
    '176b1b7d': 'phone wallpaper an award gives', 'ac16f4d6': 'phone wallpaper an award gives',
    'e78d82f5': 'underwear from an edited save',
}
# Bundled saved outfits under the game's generic "Outfit" name (cbe62f7c), the name the game gives an outfit a player
# saves: the game's own name for them, which the page numbers ("Outfit 1").
GENERIC_OUTFITS = {'j-e251a9c6-m', 'j-fd375f91-m', 'l-e251a9c6-m'}


def game_name(h):
    e = next((x for x in WARDROBE if x['id'] == h), {})
    return e.get('t') or GA.text(h) or itemnames.ITEM_LABELS.get(int(h, 16))


class Garments(unittest.TestCase):
    def test_every_garment_and_outfit_piece_reads_as_a_name(self):
        for h in [e['id'] for e in WARDROBE] + PIECES:
            with self.subTest(h):
                p = GN.parts(h)
                self.assertIsNotNone(p)
                self.assertNotRegex(p[0], RAW)
                self.assertNotRegex(GN.label(h), RAW)
                self.assertNotIn('—', GN.label(h))

    def test_nothing_is_known_by_its_kind_alone(self):
        kind = {e['id'] for e in WARDROBE if GN.parts(e['id'])[4] == 'kind'} | {g for g in PIECES if GN.parts(g)[4] == 'kind'}
        self.assertEqual(kind, set())
        described = {e['id'] for e in WARDROBE if GN.parts(e['id'])[4] == 'described'}
        self.assertEqual(described, set(DESCRIBED))
        for h in DESCRIBED:
            self.assertIsNone(game_name(h), h)                      # the game has no name for it
            self.assertIn('no name in the game', GN.parts(h)[0])

    def test_the_games_name_wins_wherever_it_has_one(self):
        for h in [e['id'] for e in WARDROBE] + PIECES:
            with self.subTest(h):
                if game_name(h):
                    self.assertEqual(GN.parts(h)[4], 'game')
                    self.assertTrue(GN.parts(h)[0].startswith(game_name(h).split(' (')[0]))

    def test_a_name_that_isnt_the_games_is_for_an_item_the_game_doesnt_name(self):
        """What is not the game's name (a costume piece's description, an internal name in words) is only ever for an
        item whose name has no text in the game: not in its item database, or linked to a label no text table holds."""
        for h in [e['id'] for e in WARDROBE] + PIECES:
            if GN.parts(h)[4] not in ('game', 'model'):
                self.assertIsNone(game_name(h), h)

    def test_colourways_from_the_games_text(self):
        """An item whose name label has no text but whose colour has shows the game's colour."""
        shown = [h for h in GA.COLOURWAYS if GN.parts(h)]
        self.assertGreaterEqual(len(shown), 20)
        for h in shown:
            self.assertTrue(GN.parts(h)[0].endswith('(%s)' % GA.colourway(h)), h)
        self.assertEqual(GN.parts('0e4ce3c3')[0], 'Dress trousers (Black Satin)')

    def test_costume_pieces_named_by_their_garment_model(self):
        self.assertEqual(GN.parts('984fa1ba')[:1] + GN.parts('984fa1ba')[4:], ['Tactical Cargos', 'model'])   # Soldier
        self.assertEqual(GN.parts('e3c07ceb')[:1] + GN.parts('e3c07ceb')[4:], ['Bathrobe', 'game'])           # was "Garment"

    def test_counts(self):
        game = sum(1 for e in WARDROBE if GN.parts(e['id'])[4] == 'game')
        self.assertGreaterEqual(game, 5112)
        self.assertGreaterEqual(sum(1 for g in PIECES if GN.parts(g)[4] in ('game', 'model')), 72)


GAME = pathlib.Path('/home/helm/sandbox/gamefiles')
CATALOG = GAME / 'work' / 'itemdb' / 'catalog_sp.zmt'
TEXT = GAME / 'out' / 'text' / 'data.rpf' / 'data' / 'lang' / 'american_final.rpf'
ROOT = pathlib.Path(__file__).resolve().parents[1]


class Complete(unittest.TestCase):
    """1.52.0: every garment and cosmetic in the game's item database is in the catalogue or named as not offered."""
    def test_every_game_wardrobe_item_is_in_the_catalogue_or_not_offered(self):
        cat = {e['id'] for e in IC.ITEMS}
        missing = sorted(h for h in GW.GAME_ITEMS if h not in cat and h not in GW.NOT_OFFERED)
        self.assertEqual(missing, [])
        self.assertEqual(set(GW.NOT_OFFERED) & cat, set())
        self.assertGreater(len(GW.GAME_ITEMS), 6000)

    def test_not_offered_items_have_a_reason_and_a_name_where_the_game_has_one(self):
        for h, (name, kind, who, why) in GW.NOT_OFFERED.items():
            self.assertIn(kind, ('garment', 'cosmetic'))
            self.assertTrue(why and '\u2014' not in why, h)
            if name:
                self.assertNotRegex(name, RAW)
            else:
                self.assertEqual(why, "no name in the game's text", h)

    def test_item_database_rows_are_offered_one_at_a_time(self):
        rows = [e for e in IC.ITEMS if 'itemdb' in e['tg']]
        self.assertGreater(len(rows), 500)
        for e in rows:
            self.assertEqual(e['tg'], ['itemdb'])
            self.assertIn(e['c'], ('L', 'J'))
            self.assertEqual(GN.parts(e['id'])[4], 'game', e['id'])           # every one has the game's name
        for who in ('lucia', 'jason'):
            self.assertFalse({e['id'] for e in rows} & set(items.clothing_ids(who)))    # not in the bulk unlocks
        self.assertIn('itemdb', IC.TAGS)

    @unittest.skipUnless(CATALOG.exists() and TEXT.exists(), "the owner's game files are not on this machine")
    def test_the_generator_finds_nothing_new(self):
        import subprocess
        r = subprocess.run([sys.executable, '-I', str(ROOT / 'tools' / 'gen_itemdbwardrobe.py'), '--catalog', str(CATALOG),
                            '--text', str(TEXT), '--check'], capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class Outfits(unittest.TestCase):
    def test_every_bundled_outfit_has_its_name(self):
        for o in D.OUTFITS:
            with self.subTest(o['id']):
                if o['id'] in GENERIC_OUTFITS or (o.get('story') and o['label'] == 'cbe62f7c'):   # a story look's "Outfit"
                    self.assertEqual(o['label'], 'cbe62f7c')
                    self.assertEqual(O.label_name(int(o['label'], 16)), 'Outfit')
                else:
                    self.assertTrue(o['name'])
                    self.assertEqual(O.label_name(int(o['label'], 16)), O.LABEL_NAMES[int(o['label'], 16)])

    def test_the_outfit_editor_names_a_mission_title_label(self):
        import gamelabels
        h, title = next((h, t) for h, t in gamelabels.OWNER_LABELS.items() if h not in X.BUNDLED_LABELS)   # 1.53.0: the story outfits use many
        self.assertEqual(O.label_name(h), title)
        self.assertNotIn(h, X.BUNDLED_LABELS)       # so the editor names it through outfits.label_name, not its bundle


class Hair(unittest.TestCase):
    def test_every_hair_kit_has_a_name_and_the_games_wins(self):
        story = {int(i, 16) for i, _, _, _ in H.STYLES}
        named = 0
        for h in hairdata.STYLES | hairdata.COLOURS:
            n = H.name(h)
            self.assertTrue(n and not RAW.search(n), '%08x' % h)
            if h not in story and GA.text(h):
                self.assertEqual(n, GA.text(h))
                named += 1
        self.assertGreaterEqual(named, 280)


if __name__ == '__main__':
    unittest.main()
