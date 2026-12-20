"""The wardrobe editor's clothes search (ui/garmentsearch.js, 1.52.0): forgiving, so "fishnets" finds "Fishnet Tights
(Black)" (pxapxo's and others' reports), with case, accents, plurals, word starts, any word order, colours, categories
and the English name in another language all counting. Runs the matcher under Node when Node is installed."""
import json
import pathlib
import shutil
import subprocess
import unittest
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
JS = ROOT / 'ui' / 'garmentsearch.js'

# [query, texts of a garment, matches?]
CASES = [
    ['fishnets', ['Fishnet Tights (Black)'], True],
    ['fishnets', ['Fishnet leggings'], True],
    ['FISHNET', ['Fishnet Tights (Black)'], True],
    ['fishnet tights', ['Fishnet Tights (Black)'], True],
    ['tights fishnet', ['Fishnet Tights (Black)'], True],               # any order
    ['black fishnets', ['Fishnet Tights (Black)'], True],               # the colour
    ['red fishnets', ['Fishnet Tights (Black)'], False],                # every word must match
    ['trousers', ['Dress trousers'], True],
    ['trouser', ['Tactical Trousers'], True],
    ['trousers', ['Drawstring Pants (Light Pink)'], True],              # the same thing in American English
    ['jeans', ['Adorn Baggy Jeans (Light Gray Wash Paisley)'], True],
    ['jean', ['Ripped black jeans'], True],
    ['dresses', ['Mini dress'], True],
    ['watches', ['Crowex watch'], True],
    ['grey', ['Scoop Neck Tank (Dark Gray Heather Melange)'], True],
    ['sneak', ['Classic Running Sneakers (White & Red)'], True],        # the start of a word
    ['tshirt', ['Ringer T-Shirt (Navy)'], True],                        # punctuation doesn't count
    ['t-shirt', ['Ringer T-Shirt (Navy)'], True],
    ['berets', ['Béret (Noir)'], True],                                 # accents don't count
    ['béret', ['Beret'], True],
    ['strasse', ['Straße'], True],
    ['boots', ['Wanderstiefel', 'Hiking Boots (Brown)'], True],         # the English name of a translated one
    ['stiefel', ['Wanderstiefel'], True],                               # a part of a word, from 3 letters
    ['靴', ['ランニング靴'], True],                                       # no spaces in Japanese: any part
    ['underwear', ['Thong (Black)', 'Underwear & swim'], True],          # the category
    ['shoes', ['Denim Shorts'], False],                                 # "shoes" isn't "sho..." of shorts
    ['zzqx', ['Fishnet Tights (Black)'], False],
    ['0x5d61ba5b', ['Fishnet Tights', '5d61ba5b'], True],               # a code, with or without 0x
    ['', ['anything'], True],
]


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Search(unittest.TestCase):
    def run_js(self, body):
        script = f"const S = require({json.dumps(str(JS))});\n{body}"
        r = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_cases(self):
        js = f"console.log(JSON.stringify({json.dumps(CASES)}.map(([q, t]) => S.compile(q).test(t) > 0)));"
        got = self.run_js(js)
        for (q, t, want), g in zip(CASES, got):
            with self.subTest(q=q, texts=t):
                self.assertEqual(g, want)

    def test_better_matches_score_higher(self):
        s = self.run_js("""const m = S.compile('boots');
          console.log(JSON.stringify([m.test(['Combat Boots (Black)']), m.test(['Bootcut Jeans']), m.test(['Wanderstiefelboots'])]));""")
        self.assertGreater(s[0], s[1])          # a whole word before the start of one
        self.assertGreater(s[1], s[2])          # the start of a word before a part of one

    def test_prepared_texts_match_the_same(self):
        s = self.run_js("""const m = S.compile('fishnets black'), t = ['Fishnet Tights (Black)', 'Underwear'];
          console.log(JSON.stringify([m.test(t), m.test(S.prep(t))]));""")
        self.assertEqual(s[0], s[1])

    def test_fold(self):
        s = self.run_js("console.log(JSON.stringify([S.fold('  Crème-Brûlée  T-Shirt '), S.fold('Straße'), S.words('a  B')]));")
        self.assertEqual(s, ['creme brulee t shirt', 'strasse', ['a', 'b']])

    def test_the_page_loads_it_before_app_js(self):
        html = (ROOT / 'ui' / 'index.html').read_text('utf-8')
        self.assertLess(html.index('src="garmentsearch.js"'), html.index('src="app.js"'))
        self.assertTrue('SGSearch?.compile(' in (ROOT / 'ui' / 'app.js').read_text('utf-8'))


if __name__ == '__main__':
    unittest.main()
