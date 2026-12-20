"""Other characters' pieces offered to try on in the Outfit editor (1.53.1, engine items.TRY_ON, experimental): the
Costume Bondage suit c98f25b5, Jason only. Display data (name, family, category, search words) for the page; never a
catalogue item, so never added to a wardrobe; an outfit holding it is written only through the outfit's
allowUnwritten (the Outfit editor's "Allow pieces..." under Advanced options), refused plainly without, and refused on
Lucia (made for Jason's body). Synthetic saves only."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import shutil
import subprocess
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import garmentfamilies as F
import garmentnames as GN
import garments
import items
import outfiteditor as X
import savedit
import test_outfits as T
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
SUIT = 'c98f25b5'
EMPTY = '563e915a'                                                # an outfit slot, empty in the fixture
LINE = 'Not part of Jason’s own wardrobe in the game: it may not stay on. Untested, keep a copy of your save.'
HOW = ('To save it, turn on Experimental options at the top of Wardrobe and gear, then allow such pieces under Advanced '
       'options in the Outfit editor. Or take it off.')


def edit(who, allow=None):
    target = {'kits': [[SUIT, '44e21c90']], 'label': 'cbe62f7c'}
    if allow is not None:
        target['allowUnwritten'] = allow
    return {'outfitEditor': {who: {'slots': {EMPTY: target}}}}


def refusal(fn):
    try:
        fn()
    except savedit.SaveError as e:
        return str(e), getattr(e, 'detail', None)
    return None


class Catalogue(unittest.TestCase):
    def test_the_entry(self):
        t = items.TRY_ON[SUIT]
        self.assertEqual((t['who'], t['cat']), ('jason', 'full'))
        self.assertEqual(items.catalog()['tryOn'][SUIT], t)
        self.assertNotIn(int(SUIT, 16), items.ITEMS)               # never a wardrobe item: nothing adds it to a wardrobe
        self.assertNotIn(SUIT, items.clothing_ids('jason'))
        self.assertEqual(fl.joaat('costumebondage_mr1_000_compression_ws00_full'), 0xa47dda01)   # its drawable, mr1

    def test_name_family_and_notes(self):
        self.assertEqual(GN.label(SUIT), 'Bondage suit (costume)')
        self.assertEqual(items.catalog()['labels'][SUIT][4], 'costume')
        f = F.family(SUIT)
        self.assertEqual((f['who'], f['model'], f['items']), ('jason', 'costumebondage_mr1_000', [SUIT]))
        self.assertEqual(F.VARIANTS[SUIT][1:4], ['black', 'derived', '#0b0b0b'])
        g = garments.info(SUIT)
        self.assertEqual((g['label'], g['who'], g['cat'], g['inCatalogue']), ('Bondage suit (costume)', ['jason'], 'costume', False))
        self.assertIn('may not stay on', g['note'])
        for s in (g['note'], GN.label(SUIT)):
            self.assertNotIn('—', s)


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Search(unittest.TestCase):
    """The pickers search the name, 'costume' and TRY_ON's words with ui/garmentsearch.js."""
    def test_found_by_its_words(self):
        texts = [GN.label(SUIT), 'costume', 'Full outfits', SUIT] + items.TRY_ON[SUIT]['words']
        queries = ['bondage', 'gimp', 'latex', 'bodysuit', 'body suit', 'full body', 'mask suit', 'bondage suit', 'c98f25b5']
        script = (f"const S = require({json.dumps(str(ROOT / 'ui' / 'garmentsearch.js'))});\n"
                  f"const h = S.prep({json.dumps(texts)});\n"
                  f"console.log(JSON.stringify({json.dumps(queries + ['wedding dress'])}.map(q => S.compile(q, {{partial: true}}).full(S.compile(q, {{partial: true}}).test(h)))));")
        r = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        got = json.loads(r.stdout)
        self.assertEqual(got, [True] * len(queries) + [False])

    def test_both_searches_read_the_words(self):
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn("...gg3Hay(x.id), ...(tryOnOf(x.id)?.words || [])", js)          # the Outfit editor's picker
        self.assertIn("...(tryOnOf(id)?.words || [])]);", js)                         # Clothing & style's search
        self.assertIn('S.catalog?.tryOn', js)


class Edit(unittest.TestCase):
    def setUp(self):
        self.b = T.save()

    def test_refused_plainly_without_experimental(self):
        for allow in (None, False):
            with self.subTest(allow=allow):
                self.assertEqual(refusal(lambda: savedit.apply(self.b, edit('jason', allow))), ('unverified_garment', SUIT))

    def test_applies_with_the_outfits_allow(self):
        out, log = savedit.apply(self.b, edit('jason', True))
        c = next(c for c in X.read(out)['characters'] if c['key'] == 'jason')
        kits = next(s for s in c['slots'] if s['slot'] == EMPTY)['kits']
        self.assertEqual([(k['id'], k['state'], k['label']) for k in kits], [(SUIT, '44e21c90', 'Bondage suit (costume)')])
        oe = [x for x in log if x.get('what') == 'outfits']
        self.assertEqual(oe[-1]['unverified'], ['unwritten_garment'])
        self.assertFalse([x for x in log if x.get('what') == 'items'])             # nothing added to his wardrobe
        self.assertEqual(savedit.apply(out, edit('jason', True))[0], out)           # the same edit again: nothing

    def test_never_on_lucia(self):
        for allow in (None, True):
            with self.subTest(allow=allow):
                self.assertEqual(refusal(lambda: savedit.apply(self.b, edit('lucia', allow))), ('not_compatible', SUIT))

    def test_piece_status_for_the_page(self):
        pieces = lambda allow: X.check_pieces(self.b, edit('jason', allow)['outfitEditor'])['jason'][EMPTY][SUIT]
        self.assertEqual(pieces(None), ['unverified_garment'])
        self.assertEqual(pieces(True), ['unwritten_garment'])


class Words(unittest.TestCase):
    def test_new_text_in_every_language(self):
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        for k in (LINE, HOW):
            self.assertIn(k, js)
            self.assertNotIn('—', k)
            for f in files:
                with self.subTest(lang=f.stem, key=k[:20]):
                    v = json.loads(f.read_text(encoding='utf-8')).get(k)
                    self.assertTrue(v)
                    self.assertNotIn('—', v)


if __name__ == '__main__':
    unittest.main()
