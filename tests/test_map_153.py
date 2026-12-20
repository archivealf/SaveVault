"""1.53.0, the Teleport tab's places (map data: GTAVIMap by jeanropke): ui/map/places.json and places-vehicles.json are
sg-places/1 as tools/gen_places.py documents, every place the save can tick carries a key the engine knows, the engine
lists what is done (savedit.stunts doneKeys, collectibles2 goldDoubloons foundNumbers), the new CSS is one marked mp3
block at the end of styles.css, the new texts are in all 14 languages, and the credit is shown."""
import json
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth                                                   # noqa: E402,F401  (puts engine/ on the path)
import completiondata as cd                                    # noqa: E402
import featurelib as fl                                        # noqa: E402
import savedit                                                 # noqa: E402
from test_stunt_counties import stats                          # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
MAP = ROOT / 'ui' / 'map'
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
CSS = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
MARK = '/* ==== mp3:'


class Places(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.D = json.loads((MAP / 'places.json').read_text('utf-8'))
        cls.V = json.loads((MAP / 'places-vehicles.json').read_text('utf-8'))

    def test_format_and_credit(self):
        for d in (self.D, self.V):
            self.assertEqual(d['format'], 'sg-places/1')
            self.assertEqual(d['source']['url'], 'https://jeanropke.github.io/GTAVIMap/')
            self.assertEqual(d['source']['author'], 'jeanropke')

    def test_every_category_and_place(self):
        cats = {c['id']: c for c in self.D['cats']}
        self.assertEqual(len(cats), len(self.D['cats']))
        grouped = [c for g in self.D['groups'] for c in g['cats']]
        self.assertEqual(sorted(grouped), sorted(cats))
        ids = set()
        for c in cats.values():
            P = (self.V if c['group'] == 'spawns' else self.D)['pts'][c['id']]
            self.assertEqual(len(P['p']), 3 * len(P['id']), c['id'])
            self.assertEqual(len(P['id']), c['n'], c['id'])
            self.assertTrue(c['n'] > 0, c['id'])
            self.assertTrue(re.fullmatch(r'#[0-9a-f]{6}', c['color']), c['id'])
            for x, y in zip(P['p'][0::3], P['p'][1::3]):
                self.assertTrue(-12000 < x < 5000 and -11000 < y < 12000, (c['id'], x, y))
            for i in P.get('t', {}):
                self.assertLess(int(i), len(P['id']))
            self.assertFalse(ids & set(P['id']), c['id'])           # place ids are unique (links use them)
            ids |= set(P['id'])
        self.assertGreater(sum(c['n'] for c in cats.values() if c['group'] != 'spawns'), 5000)

    def test_tracked_keys_are_the_engines(self):
        P, tracked = self.D['pts'], {c['id']: c.get('track') for c in self.D['cats']}
        self.assertEqual({k: v for k, v in tracked.items() if v},
                         {'doubloons': 'doubloons', 'stunt-jumps': 'stunts', 'under-bridges': 'stunts', 'knife-flights': 'stunts', 'hoops': 'hoops'})
        self.assertTrue(all(0 <= k <= 99 for k in P['hoops']['k'].values()))
        self.assertEqual(sorted(P['doubloons']['k'].values()), list(range(1, 100)))
        stunts = {'%08x' % h for h in cd.BRIDGES_AND_KNIFE_FLIGHTS}
        keys = list(P['under-bridges']['k'].values()) + list(P['knife-flights']['k'].values())
        self.assertEqual(len(keys), 242)
        self.assertEqual(set(keys), stunts)
        # 1.58.0 (#308): a stunt jump by its challenge's key, 130 of 130 (tools/gen_places.py track_of)
        self.assertEqual(sorted(P['stunt-jumps']['k'].values()), sorted('%08x' % h for h in cd.STUNT_JUMPS))
        # each key is the hash in the place's own GTAVIMap-derived name: hoops are joaat('basketballhoop<n>')
        self.assertTrue(all(fl.joaat('basketballhoop%d' % n) for n in P['hoops']['k'].values()))
        for c in self.D['cats']:
            if not c.get('track') and c['group'] != 'spawns':
                self.assertNotIn('k', P[c['id']], c['id'])

    def test_no_em_dashes_in_shown_text(self):
        for d in (self.D, self.V):
            self.assertNotIn('—', json.dumps(d, ensure_ascii=False))


class EngineLists(unittest.TestCase):
    def test_stunts_list_the_done_ones(self):
        first = len(cd.STUNT_JUMPS) + len(cd.BASE_JUMPS)
        g = {x['id']: x for x in savedit.stunts(stats(jumps_done=first + 2))['groups']}
        self.assertEqual(g['bridges']['doneKeys'], ['%08x' % h for h in cd.BRIDGES_AND_KNIFE_FLIGHTS[:2]])
        self.assertEqual(len(g['jumps']['doneKeys']), len(cd.STUNT_JUMPS))
        self.assertEqual(g['bridges']['done'], 2)

    def test_doubloons_list_the_found_numbers(self):
        src = (ROOT / 'engine' / 'collectibles2.py').read_text('utf-8')
        self.assertIn("'foundNumbers': [n for n, e in enumerate(gd, 1) if e[1] == DONE]", src)


class Page(unittest.TestCase):
    def test_css_is_one_mp3_block_at_the_end(self):
        self.assertEqual(CSS.count(MARK), 1)
        head, block = CSS.split(MARK, 1)
        self.assertIn('/* ==== end mp3 ==== */', block)
        block = block.split('/* ==== end mp3 ==== */', 1)[0]      # other 1.53.0 blocks (bd3) may follow it
        known = set(re.findall(r'\.([a-zA-Z][\w-]*)', head)) | {'is-dark'}   # the dark view's state class (teleport-gamemap.js)
        for cls in set(re.findall(r'\.([a-zA-Z][\w-]*)', re.sub(r'/\*.*?\*/', '', block, flags=re.S))):
            self.assertTrue(cls.startswith('mp3') or cls in known, cls)

    def test_every_new_text_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        texts = ['Dark map', 'Places on the map', 'Collectibles, stunts, shops and more. Pick one, then Teleport here.', 'Search places',
                 'Search results', 'Show on the map', '{0} shown', 'Show all', 'Hide all', 'Loading the places…', 'The places couldn’t be loaded.',
                 'Map data:', 'No place matches.', 'Done in this save', 'Not done yet in this save', 'Teleport here', 'Door code:',
                 'No walkable ground right there, so the marker is on the nearest walkable ground, {0} m away.',
                 'No walkable ground near this place, so the marker can’t go there.', '{0} of {1} done',
                 'Collectibles', 'Collectible cards', 'Stunts', 'WAiNK spots', 'Activities and sports', 'Missions and crime', 'Shops and food',
                 'Getting around', 'Random encounters', 'Easter eggs and mysteries', 'Vehicle spawns',
                 'This browser can’t show 3D maps, so only the flat maps are offered.',
                 'Map data: the places on the Teleport map, with their categories, names and notes, come from its data, which its author lets anyone reuse.']
        groups = [g['name'] for g in json.loads((MAP / 'places.json').read_text('utf-8'))['groups']]
        self.assertTrue(set(groups) <= set(texts), set(groups) - set(texts))
        for code, d in LANGS.items():
            for t in texts:
                self.assertTrue(d.get(t), (code, t))
                self.assertNotIn('—', d[t], (code, t))
        # 1.57.0: the Leonida 3D map (ui/map3d/, test_map3d_157.py) draws the places, their filters, search and card; these
        # texts of the 1.53.0 places panel are still the page's own
        for t in ['Teleport here', 'No walkable ground right there, so the marker is on the nearest walkable ground, {0} m away.',
                  'No walkable ground near this place, so the marker can’t go there.', 'Map data:']:
            self.assertIn(t.split('{')[0].rstrip(), JS, t)

    def test_credit_on_the_map(self):
        self.assertIn("const MP_SOURCE = 'https://jeanropke.github.io/GTAVIMap/';", JS)
        self.assertGreaterEqual(JS.count('GTAVIMap by jeanropke'), 2)          # the layer list and the place card
        self.assertIn("['GTAVIMap', 'https://jeanropke.github.io/GTAVIMap/', 'jeanropke',", JS)   # the Credits view
        self.assertIn('Map data: GTAVIMap by jeanropke', (ROOT / 'CREDITS.md').read_text('utf-8'))


if __name__ == '__main__':
    unittest.main()
