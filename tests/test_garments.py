"""The clothing catalogue (engine/garments.py, engine/garmentdata.py, GET /api/garments): every bundled name hashes to its
garment, the StateName words hash to their states, the priority garments read as the research found them, candidates are
never shown as a garment's own model, nothing in it reaches the tables that decide what an edit writes, and the route
answers without a save."""
import email.message
import io
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import synth  # noqa: F401  (puts engine/ on the path)
import app
import equip
import featurelib as fl
import garmentdata as G
import garments as GM
import items
import outfitdata as D

PATTERN = re.compile(r'^garment_s01_([a-z]+)_((?:m|f)[a-z]?[0-9])_([0-9]{3})_([0-9]{3})$')


class Names(unittest.TestCase):
    def test_every_found_name_hashes_to_its_garment(self):
        self.assertGreater(len(G.FOUND), 400)
        for h, (name, grade) in G.FOUND.items():
            self.assertEqual('%08x' % fl.joaat(name), h, name)
            self.assertRegex(name, PATTERN)
            self.assertIn(grade, ('family', 'single'))

    def test_found_names_are_new(self):
        # the search only names what nothing else named: no clash with the catalogue or the bundled outfits' names
        cat = {e['id'] for e in items.itemcatalog.ITEMS if e.get('n')}
        self.assertFalse(set(G.FOUND) & cat)
        self.assertFalse(set(G.FOUND) & set(D.NAMES))

    def test_state_words(self):
        for h, w in GM.STATES.items():
            self.assertEqual('%08x' % fl.joaat(w), h)
        self.assertEqual(GM.STATES['44e21c90'], 'base')
        self.assertEqual(GM.STATES['9ed83011'], 'hooddown')

    def test_type_words_cover_every_name(self):
        types = GM._types()
        for name, _ in G.FOUND.values():
            self.assertIn(PATTERN.match(name).group(1), types)

    def test_no_links_to_other_sites(self):
        # 1.51.0: 3D comes from Save Garage's own models only; no GTA VI Explorer page addresses are bundled
        self.assertFalse(hasattr(G, 'LINKS') or hasattr(G, 'OUTFIT_LINKS'))


class Priority(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = GM.build()
        cls.g = {g['id']: g for g in cls.b['garments']}

    def test_ids_unique(self):
        self.assertEqual(len(self.g), len(self.b['garments']))

    def test_fishnets(self):
        g = self.g['5d61ba5b']
        self.assertEqual(g['name'], 'garment_s01_basebottomstights_fr1_002_001')
        self.assertEqual((g['label'], g['grade'], g['who'], g['cat']), ('Fishnet stockings', 'confirmed', ['lucia'], 'underwear'))

    def test_mission_pieces_named(self):
        self.assertEqual(self.g['4df03376']['name'], 'garment_s01_shoessneakers_fr1_050_012')
        self.assertEqual(self.g['ba4d4518']['name'], 'garment_s01_wrapbandana_fr1_000_001')
        self.assertEqual(self.g['d63d6549']['name'], 'garment_s01_glovessports_mr1_001_002')
        self.assertFalse(self.g['ba4d4518']['inCatalogue'])

    def test_pieces_that_hide_an_outfit_are_marked(self):
        by = {g['id']: g for g in GM.build()['garments']}
        for who, x in equip.HIDES.items():
            for g in x:
                self.assertIn(who, by['%08x' % g]['hidesOutfit'])
        self.assertEqual(by['d63d6549']['hidesOutfit'], ['jason'])
        self.assertNotIn('hidesOutfit', by['51a1206f'])                          # Lucia's gloves: nothing seen

    def test_costume_pieces(self):
        bag = self.g['bb95c020']
        self.assertEqual((bag['label'], bag['grade'], bag['cat']), ('Yellow waist bag', 'ps5', 'costume'))
        self.assertEqual(bag['outfits'], ['j-fefd631d', 'l-b8a05664'])
        self.assertEqual(bag['who'], ['lucia', 'jason'])
        for h in ('fc317d49', 'bdfb6b05', 'e91b96f1', '5fbc5b9f', '8175868d', '5981b546', 'fe941ccf', '11a1bdcf'):
            g = self.g[h]
            self.assertEqual(g['cat'], 'costume', h)
            if h == 'fe941ccf':                             # named in 1.49.0 (outfitdata.NAMES, from gta6-hash-database)
                self.assertEqual((g['name'], g['nameFrom']), ('garment_tapepasties_fr1_002_002_001', 'outfits'))
            else:
                self.assertNotIn('name', g, h)              # unnamed: nothing pretends otherwise
            if h in ('fc317d49', 'bdfb6b05', 'e91b96f1', '5fbc5b9f', '5981b546', '11a1bdcf'):   # seen on a PS5
                self.assertEqual(g['grade'], 'ps5', h)
            else:                                           # no reading at all: no grade, the generic label
                self.assertNotIn('grade', g, h)
                self.assertEqual(g['label'], 'Costume piece', h)
        self.assertEqual(self.g['8175868d']['states'], ['9a169951'])
        self.assertEqual([self.g[h]['label'] for h in ('bdfb6b05', 'fc317d49', 'e91b96f1')], ['Cape', 'Black gloves', 'Black gloves'])
        self.assertEqual([self.g[h]['grade'] for h in ('03b49e0f', 'ccffceef', 'd047460f')], ['ps5'] * 3)   # the second PS5 test
        for h in ('4efa7dce', '5599fb5b', 'fffc9516'):      # a guessed label is marked as a guess
            self.assertEqual(self.g[h]['grade'], 'candidate', h)
            self.assertIn('(likely)', self.g[h]['label'], h)

    def test_every_bundled_outfit_garment_listed(self):
        for o in self.b['outfits']:
            for k, s in o['kits']:
                self.assertIn(k, self.g)
                self.assertIn(o['id'], self.g[k]['outfits'])

    def test_categories(self):
        self.assertTrue({g['cat'] for g in self.b['garments']} <= set(self.b['categories']))

    def test_no_pictures_in_the_garments(self):
        # no 3D file, no picture and no link to another site anywhere
        self.assertNotRegex(json.dumps(self.b), r'\.glb\b')
        self.assertNotRegex(json.dumps(self.b['garments']), r'\.(?:webp|png|jpe?g|glb)\b')
        self.assertNotIn('explorer', self.b)
        self.assertNotIn('six.mics.dev', json.dumps(self.b))


class EngineUntouched(unittest.TestCase):
    def test_new_names_stay_out_of_the_write_side(self):
        self.assertEqual(set(equip.EXTRA_NAMES), {fl.joaat('garment_s01_glovessports_fr1_001_001'), fl.joaat('garment_s01_glovessports_mr1_001_002')})
        for h in ('bb95c020', 'fc317d49', 'bdfb6b05', 'e91b96f1', 'ba4d4518', '4df03376'):
            self.assertNotIn(int(h, 16), items.ITEMS)
            self.assertNotIn(h, D.NAMES)


class Route(unittest.TestCase):
    def test_get_garments(self):
        h = app.H.__new__(app.H)
        h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), '/api/garments', 'GET', 'HTTP/1.1'
        h.requestline = 'GET /api/garments HTTP/1.1'
        h.headers = email.message.Message()
        h.headers['Host'] = 'localhost'
        h.rfile, h.wfile = io.BytesIO(b''), io.BytesIO()
        h.do_GET()
        head, _, body = h.wfile.getvalue().partition(b'\r\n\r\n')
        self.assertEqual(int(head.split()[1]), 200)
        out = json.loads(body)
        self.assertEqual(out['feature'], 'garments')
        self.assertIn('5d61ba5b', {g['id'] for g in out['garments']})


if __name__ == '__main__':
    unittest.main()
