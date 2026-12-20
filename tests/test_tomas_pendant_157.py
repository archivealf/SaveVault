"""Lucia's "Tomás Pendant" (1.57.0; Discord, adamd5712: "Lucia's Tomas necklace", a necklace you only get back in the
story's motel days, and a search for "Tomas" found nothing). The game's scripts call Lucia's Boxing Glove Pendant
(c3a087dc) the Tomás Pendant (engine garmentnames.ALSO says how that was found); Save Garage already offers it, so the fix
is its search words: garmentnames.ALSO through the catalogue ('also') into ui/app.js gnAlso, which every wardrobe search
reads (gg3Hay), in English and in the page's language (ui/i18n, all 14)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import re
import shutil
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import garmentfamilies as F
import garmentnames as GN
import itemcatalog as IC
import items
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
PENDANT = 'c3a087dc'
NAMES = ['Tomás Pendant', 'Tomás necklace']
ROW = {e['id']: e for e in IC.ITEMS}


class Item(unittest.TestCase):
    def test_the_tomas_pendant_is_lucias_boxing_glove_pendant(self):
        self.assertEqual(GN.ALSO[PENDANT], NAMES)
        self.assertEqual(GN.LABELS[PENDANT][0], 'Boxing Glove Pendant (Gold)')
        self.assertEqual(GN.LABELS[PENDANT][4], 'game')
        self.assertEqual(F.FAMILIES[F.VARIANTS[PENDANT][0]][0], 'lucia')

    def test_a_wardrobe_item_for_lucia_only(self):
        e = ROW[PENDANT]
        self.assertEqual((e['c'], e['l'], e['s'], e['cat'], e['k']), ('L', 4, 'a94cdcc3', 'jewellery', 'clothing'))
        self.assertEqual(e['tg'], ['game'])                     # seen in game-written saves: not story, not untested
        self.assertIn(PENDANT, items.clothing_ids('lucia'))
        self.assertIn(PENDANT, items.clothing_ids('lucia', story=False))   # the bulk adds give it with story items off
        self.assertNotIn(PENDANT, items.clothing_ids('jason'))

    def test_every_also_name_is_a_catalogue_items(self):
        for h, words in GN.ALSO.items():
            with self.subTest(h):
                self.assertIn(h, ROW)
                self.assertIn(h, GN.LABELS)
                self.assertTrue(words and all(isinstance(w, str) and w.strip() for w in words))
                for w in words:
                    self.assertNotIn('—', w)

    def test_the_catalogue_sends_them(self):
        self.assertIs(items.catalog()['also'], GN.ALSO)


class Page(unittest.TestCase):
    JS = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')

    def test_every_wardrobe_search_reads_them(self):
        self.assertIn('const gnAlso = id => (S.catalog?.also?.[id] || []).flatMap(w => [w, T(w)]);', self.JS)
        hay = re.search(r'const gg3Hay = id => \{(.*?)\};\n', self.JS).group(1)
        self.assertIn('also = gnAlso(id); if (!v) return also;', hay)
        self.assertIn('whoName(v.fam.who), ...also]', hay)
        # gg3Hay is in the three searches: Clothing & style's list (wdIndex e.text), its whole-family search
        # (gg3SearchAll) and the Outfit editor's picker (w3eHay)
        self.assertIn("${gg3Hay(e.id).join(' ')}", self.JS)
        self.assertIn('...gg3Hay(id), t, S.catalog?.types?.[t]', self.JS)
        self.assertIn('x.id, ...gg3Hay(x.id)', self.JS)

    def test_translated_in_every_language(self):
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text(encoding='utf-8'))
            for k in NAMES:
                with self.subTest(lang=f.stem, key=k):
                    self.assertTrue(d.get(k))
                    self.assertNotIn('—', d[k])
        zh = json.loads((ROOT / 'ui' / 'i18n' / 'zh-CN.json').read_text(encoding='utf-8'))
        self.assertEqual(zh['Tomás Pendant'], '托马斯吊坠')     # the game's own Chinese text (label af9a85cb)


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Search(unittest.TestCase):
    """ui/garmentsearch.js over the texts a wardrobe search reads for the pendant: its name, its family's name and
    gnAlso (taken from ui/app.js and run with the catalogue's 'also' and a language's translations). A query matches
    when every word of it does (compile without partial, as Clothing & style's list filters)."""
    JS = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')

    def run_search(self, lang, queries, item=PENDANT):
        also = re.search(r'^\s*(const gnAlso = .*;)$', self.JS, re.M).group(1)
        tr = {} if lang == 'en' else json.loads((ROOT / 'ui' / 'i18n' / f'{lang}.json').read_text(encoding='utf-8'))
        fam = F.FAMILIES[F.VARIANTS[item][0]] if item in F.VARIANTS else None
        texts = [GN.LABELS[item][0], fam[4] if fam else '', item]
        script = (f"const SG = require({json.dumps(str(ROOT / 'ui' / 'garmentsearch.js'))});\n"
                  f"const S = {{catalog: {{also: {json.dumps(items.catalog()['also'], ensure_ascii=False)}}}}};\n"
                  f"const TR = {json.dumps(tr, ensure_ascii=False)}; const T = s => TR[s] ?? s;\n"
                  f"{also}\n"
                  f"const h = SG.prep([...{json.dumps(texts, ensure_ascii=False)}, ...gnAlso({json.dumps(item)})]);\n"
                  f"console.log(JSON.stringify({json.dumps(queries, ensure_ascii=False)}.map(q => SG.compile(q).test(h) > 0)));")
        r = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_found_by_tomas_in_english(self):
        q = ['Tomas', 'tomás', 'Tomas pendant', 'Tomás Pendant', 'tomas necklace', 'boxing glove pendant', 'c3a087dc']
        self.assertEqual(self.run_search('en', q + ['tomas bracelet', 'baby tomas']), [True] * len(q) + [False, False])

    def test_found_in_the_pages_languages(self):
        cases = {'de': ['Tomas', 'Tomás-Anhänger', 'tomas halskette'], 'fr': ['pendentif tomas', 'collier de tomas'],
                 'es': ['colgante tomas', 'collar tomas'], 'pt-BR': ['pingente tomas'], 'it': ['ciondolo tomas'],
                 'pl': ['wisiorek tomasa', 'naszyjnik tomas'], 'ru': ['кулон томаса', 'Tomas'], 'ja': ['トマス', 'トマスのペンダント'],
                 'ko': ['토마스 펜던트'], 'zh-CN': ['托马斯吊坠', '托马斯'],
                 'zh-TW': ['托馬斯吊墜', '托馬斯'], 'nl': ['tomas hanger'], 'ar': ['توماس', 'Tomas']}
        for lang, q in cases.items():
            with self.subTest(lang):
                self.assertEqual(self.run_search(lang, q), [True] * len(q))

    def test_other_items_are_not_found_by_it(self):
        other = '94bc036d'                                     # Lucia's Small Double Pendant
        self.assertEqual(self.run_search('en', ['Tomas', 'tomas necklace'], item=other), [False, False])


if __name__ == '__main__':
    unittest.main()
