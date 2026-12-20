"""Player-style clothes searches end to end (1.53.0): the queries players typed on Discord, run with the page's matcher
(ui/garmentsearch.js, partial mode, as Clothing & style's search across every garment runs it) over every garment of
both characters, each with the texts the page searches (ui/app.js gg3SearchAll: its name, the game's colour name, the
colour word it looks, its family's name and mesh words, its type words, whose it is), one result per garment family
ranked as the page ranks them: every word matched first, then the rest by score. Needs Node."""
import json
import pathlib
import re
import shutil
import subprocess
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (puts engine/ on the path)
import garmentfamilies as F
import garmentnames as GN
import garments
import itemcatalog as IC
import items
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
JS = ROOT / 'ui' / 'garmentsearch.js'
TYPES = garments._types()
CAT = {e['id']: e['cat'] for e in IC.ITEMS}
# the page's search words for a catalogue category (ui/app.js GG3_CAT_WORD) and the category's name it searches too
# (GG3_CAT_LABEL, else WD_CATS' name). The catalogue's "bags" holds only gloves: "glove" and "Gloves" (after 1.54.0; "bag"
# and "Bags and gloves" listed the gloves for a bag search)
CAT_WORD = {'tops': 'top', 'bottoms': 'bottom', 'shoes': 'shoe', 'hats': 'hat', 'glasses': 'glasses', 'jewellery': 'jewellery',
            'underwear': 'underwear', 'bags': 'glove', 'piercings': 'piercing'}
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
CAT_LABEL = dict(re.findall(r"\['(\w+)', '([^']+)', 1\]", APP[APP.index('const WD_CATS = '):APP.index('const WD_CAT_ICON')]))
CAT_LABEL.update(bags='Gloves')


def corpus():
    """[[item, family key, family who, texts]] for every garment the families table holds (every wardrobe item too)."""
    out = []
    for h, v in sorted(F.VARIANTS.items()):
        f = F.FAMILIES[v[0]]
        t = (re.match(r'^[LJ]:([a-z]+)_', v[0]) or [None, ''])[1]
        lab = GN.LABELS.get(h)
        cap = lambda w: w[:1].upper() + w[1:] if w else ''  # noqa: E731
        texts = [lab[0] if lab else '', cap(v[1] or ''), v[5] or '', *f[5], f[4] or '', f[0].capitalize(), t, TYPES.get(t, ''), h,
                 'costume' if lab and lab[4] == 'costume' else '', CAT_WORD.get(CAT.get(h), ''),
                 CAT_LABEL.get(CAT.get(h), '') if CAT.get(h) in CAT_WORD else '',
                 *items.TRY_ON.get(h, {}).get('words', [])]                 # the try-on pieces' words (gg3SearchAll)
        out.append([h, v[0], f[0], [x for x in texts if x]])
    return out


# [query, what the first result must be: an item hash, or a family key, or a regex on the first result's name; None:
#  no garment matches every word (the data has none: the closest come as close matches)]
QUERIES = [
    ['1 hole pink ski mask with a smile', {'first_item': '9f80b78e'}],          # the only smile ski mask: Yellow Smile
    ['one hole ski mask smile', {'first_item': '9f80b78e', 'full': True}],
    ['single hole balaclava', {'first_name': r'^1 Hole Ski Mask', 'full': True}],
    ['smiley mask', {'first_item': '9f80b78e', 'full': True}],
    ['pink balaclava', {'first_item': '0876bfe0', 'full': True}],
    ['white fingerless gloves', {'first_family': 'L:glovestactical_fr1_000', 'full': True}],
    ['fingerless gloves', {'first_name': r'gloves', 'full': True, 'fingerless': True}],
    ['white gloves', {'first_name': r'(?i)gloves', 'full': True}],
    ['leopard pants', {'first_name': r'(?i)leopard', 'full': True}],
    ['mascot outfit', {'first_name': r'(?i)mascot|animal', 'full': True}],      # 1.54.0: the animal try-on pieces too
    ['furry outfit', {'first_name': r'(?i)mascot|animal', 'full': True}],
    ['lucia orange prison outfit', {'full': False}],                            # no prison clothes in the game data
    ['cartel heist outfit', {'first_name': r'(?i)cartel heist', 'full': True}],
    ['gas mask', {'first_name': r'(?i)gas mask|respirator', 'full': True}],    # 1.54.0: the game's gas mask (try-on)
    ['covid mask', {'first_name': r'(?i)surgical mask', 'full': True}],
    ['goggles', {'first_name': r'(?i)goggles', 'full': True}],
    ['ratman mask', {'full': False}],                                           # no rat mask in the game data
    ['nudist', {'first_name': r'(?i)nudist', 'full': True}],
    ['balaclva', {'first_name': r'(?i)ski mask|balaclava', 'full': True}],      # a typo
    ['sneekers white', {'first_type': 'shoessneakers', 'full': True}],                # a typo, and the type's words
    ['hooded sweatshirt', {'first_name': r'(?i)hood', 'full': True}],
    ['sleeveless top', {'first_words': 'sleeveless', 'full': True}],
    ['fishnets', {'first_name': r'(?i)fishnet', 'full': True}],
    ['trousers black jeans', {'first_name': r'(?i)jean|trouser|pant', 'full': True}],
    # 1.54.0: the try-on costume pieces (tryonpieces.py)
    ['furry', {'first_name': r'(?i)mascot|animal|tail|onesie|head|mask', 'full': True}],
    ['fursuit', {'first_name': r'(?i)mascot|animal', 'full': True}],
    ['animal costume', {'first_name': r'(?i)animal|mascot', 'full': True}],
    ['onesie', {'first_name': r'(?i)onesie|animal', 'full': True}],
    ['mermaid tail', {'first_item': '8a8f4553', 'full': True}],
    ['werewolf mask', {'first_name': r'(?i)^werewolf mask', 'full': True}],   # 1.55.0: its family holds the shop colours too
    ['neck gaiter', {'first_name': r'(?i)neck gaiter', 'full': True}],         # 1.55.0: the masks (tryonpieces MASKS)
    ['diving mask', {'first_name': r'(?i)diving mask', 'full': True}],
    ['hockey mask', {'first_name': r'(?i)hockey mask', 'full': True}],
    ['ski mask', {'first_name': r'(?i)ski mask', 'full': True}],
    ['bunny mask', {'first_name': r'(?i)rabbit|bunny', 'full': True}],
    ['firefighter', {'first_name': r'(?i)firefighter', 'full': True}],
    ['maid outfit', {'first_item': '38a6b07a', 'full': True}],
    ['devil horns', {'first_name': r'(?i)demon horns', 'full': True}],
    # after 1.54.0: the game's own air tanks (the try-on waist bags were removed after the owner's PS5 test); a bag
    # search lists no gloves. "fanny pack"/"bum bag" no longer resolve (they were the removed waist bags' search words);
    # "waist bag" still finds the game's own Yellow waist bag costume piece (bb95c020, a named garment, not addable)
    ['backpack', {'first_name': r'(?i)air tank', 'full': True, 'no_type': 'gloves'}],
    ['scuba tank', {'first_name': r'(?i)air tank', 'full': True}],
    ['fanny pack', {'full': False}],
    ['bum bag', {'full': False}],
    ['waist bag', {'first_name': r'(?i)waist bag', 'full': True}],
    ['bag', {'first_name': r'(?i)bag|backpack', 'full': True, 'no_type': 'gloves'}],
    ['bags', {'first_name': r'(?i)bag|backpack', 'full': True, 'no_type': 'gloves'}],
    ['gloves', {'first_name': r'(?i)glove', 'full': True}],
]


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Queries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        docs = pathlib.Path('/tmp') / 'sg_garment_queries.json'
        docs.write_text(json.dumps({'docs': corpus(), 'queries': [q for q, _ in QUERIES]}), 'utf-8')
        script = f"""const S = require({json.dumps(str(JS))}), fs = require('fs');
const {{docs, queries}} = JSON.parse(fs.readFileSync({json.dumps(str(docs))}, 'utf8'));
const prepped = docs.map(d => [d[0], d[1], d[2], S.prep(d[3]), d[3][0] || '']);
const out = {{}};
for (const q of queries) {{
  const m = S.compile(q, {{partial: true}}), fam = new Map();
  for (const [h, k, who, hay, name] of prepped) {{
    const sc = m.test(hay);
    if (sc && (!fam.has(k) || fam.get(k).sc < sc)) fam.set(k, {{h, k, who, sc, name, full: m.full(sc)}});
  }}
  out[q] = [...fam.values()].sort((a, b) => (b.full - a.full) || b.sc - a.sc || a.name.localeCompare(b.name)).slice(0, 8);
}}
console.log(JSON.stringify(out));"""
        r = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=120)
        if r.returncode:
            raise AssertionError(r.stderr)
        cls.got = json.loads(r.stdout)

    def test_queries(self):
        for q, want in QUERIES:
            with self.subTest(q):
                res = self.got[q]
                self.assertTrue(res, 'no result at all')
                top = res[0]
                if 'full' in want:
                    self.assertEqual(top['full'], want['full'], top)
                if 'first_item' in want:
                    self.assertEqual(top['h'], want['first_item'], res[:3])
                if 'first_family' in want:
                    self.assertEqual(top['k'], want['first_family'], res[:3])
                if 'first_name' in want:
                    self.assertRegex(top['name'], want['first_name'])
                if 'first_type' in want:
                    self.assertEqual(F.FAMILIES[top['k']][2], want['first_type'], top)
                if want.get('fingerless'):
                    self.assertIn('fingerless', F.FAMILIES[top['k']][5])
                if 'first_words' in want:
                    self.assertIn(want['first_words'], F.FAMILIES[top['k']][5])
                if 'no_type' in want:
                    self.assertFalse([r for r in res if (F.FAMILIES[r['k']][2] or '').startswith(want['no_type'])], res)

    def test_category_words_are_the_pages(self):
        src = APP[APP.index('const GG3_CAT_WORD = '):]
        self.assertEqual(dict(re.findall(r"(\w+): '([^']+)'", src[:src.index('};')])), CAT_WORD)
        self.assertIn("const GG3_CAT_LABEL = {bags: 'Gloves'};", APP)
        self.assertEqual(CAT_LABEL['bags'], 'Gloves')
        self.assertEqual(CAT_LABEL['tops'], 'Tops')

    def test_the_partial_mode_ranks_every_word_first(self):
        for q, res in self.got.items():
            fulls = [r['full'] for r in res]
            self.assertEqual(fulls, sorted(fulls, reverse=True), q)


if __name__ == '__main__':
    unittest.main()
