"""Traditional Chinese (zh-TW, 繁體中文), the page's 14th language (1.59.1, branch zhtw-1591; GitHub #135, agpple's
Traditional Chinese of 1.53.1 to 1.55.0 plus the strings added since).

Checks that the language is registered the way zh-CN is (ui/i18n.js's picker, left to right, sentences joined without
a space, its own font stack), that ui/i18n/zh-TW.json has exactly the keys every other language file has (the parity
check: zh-CN alone keeps three Windows network strings of its own), each with the same {n} placeholders and markup as
the English, the names the page keeps (Save Garage, PS5, GarlicSaves, Xbox) kept, Traditional characters only (no
character outside Big5, which holds no Simplified-only form) and no em dash; that the wardrobe's garment names come
from the game's own Traditional Chinese text tables; and that the translator is credited."""
import collections
import json
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
I18N = ROOT / 'ui' / 'i18n'
JS = (ROOT / 'ui' / 'i18n.js').read_text('utf-8')
sys.path.insert(0, str(ROOT / 'engine'))
import garmentnames_i18n as N  # noqa: E402

LANGS_JS = JS.split('const LANGS = ', 1)[1].split(';', 1)[0]
PAGE_LANGS = re.findall(r"\['([a-zA-Z-]+)', '([^']+)'\]", LANGS_JS)
OTHERS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN']
ZH_CN_OWN = {'The PS5 connected, but the IPv6 data connection has not reached TCP port 1005.',
             'Windows could not list the network adapters. Extract the complete Windows package into a new folder and '
             'start the editor there.',
             'Press Win + R, open ncpa.cpl, open the adapter properties and check Internet Protocol Version 6 (TCP/IPv6).'}


def load(code):
    return json.loads((I18N / (code + '.json')).read_text('utf-8'))


def placeholders(s):
    return collections.Counter(re.findall(r'\{\d+\}', s))


TW = load('zh-TW')
ALL = {c: load(c) for c in OTHERS}


class Registered(unittest.TestCase):
    def test_in_the_picker_next_to_zh_cn(self):
        codes = [c for c, _ in PAGE_LANGS]
        self.assertIn(('zh-TW', '繁體中文'), PAGE_LANGS)
        self.assertEqual(codes.index('zh-TW'), codes.index('zh-CN') + 1)
        self.assertEqual(len(PAGE_LANGS), 16)                     # English and 15 translations
        self.assertEqual(sorted(p.stem for p in I18N.glob('*.json')), sorted(OTHERS + ['vi', 'zh-TW']))

    def test_left_to_right_without_spaces(self):
        rtl = JS.split('const RTL = new Set(', 1)[1].split(')', 1)[0]
        nospace = JS.split('const NO_SPACE = new Set(', 1)[1].split(')', 1)[0]
        self.assertNotIn("'zh-TW'", rtl)
        self.assertIn("'zh-TW'", nospace)

    def test_engine_accepts_the_code(self):
        app = (ROOT / 'engine' / 'app.py').read_text('utf-8')
        rx = re.search(r"re\.fullmatch\(r'(\[a-zA-Z\]\{2\}[^']*)', lang\)", app).group(1)
        self.assertTrue(re.fullmatch(rx, 'zh-TW'))

    def test_traditional_font_stack(self):
        css = (ROOT / 'ui' / 'tokens.css').read_text('utf-8')
        block = css.split(':root:lang(zh-TW) {', 1)[1].split('}', 1)[0]
        self.assertIn('"PingFang TC"', block)
        self.assertIn('"Microsoft JhengHei UI"', block)


class Parity(unittest.TestCase):
    def test_every_language_file_has_the_same_keys(self):
        base = set(ALL['de'])
        for code, d in list(ALL.items()) + [('zh-TW', TW)]:
            extra = set(d) - ZH_CN_OWN if code == 'zh-CN' else set(d)
            with self.subTest(code):
                self.assertEqual(sorted(extra - base), [])
                self.assertEqual(sorted(base - extra), [])

    def test_in_the_other_files_order(self):
        self.assertEqual(list(TW), list(ALL['de']))


class Translation(unittest.TestCase):
    def test_placeholders_match(self):
        self.assertEqual([k for k in TW if placeholders(k) != placeholders(TW[k])], [])

    def test_text_and_no_em_dash(self):
        for k, v in TW.items():
            self.assertIsInstance(v, str, k)
            self.assertTrue(v.strip(), k)
            self.assertNotIn('—', v, k)

    def test_kept_names(self):
        for name in ('Save Garage', 'GarlicSaves', 'PS5', 'Xbox'):
            missing = [k for k, v in TW.items() if name in k and name not in v]
            self.assertEqual(missing, [], name)

    def test_markup_only_where_the_english_has_it(self):
        tags = lambda s: collections.Counter(re.findall(r'<[^>]*>', s))
        self.assertEqual([k for k, v in TW.items() if tags(k) != tags(v)], [])

    def test_traditional_characters_only(self):
        def simplified(k, v):                                   # a name the English writes in kanji stays
            out = []
            for c in v:
                if '\u4e00' <= c <= '\u9fff' and c not in k:
                    try:
                        c.encode('cp950')
                    except UnicodeEncodeError:
                        out.append(c)
            return out
        self.assertEqual({k: simplified(k, v) for k, v in TW.items() if simplified(k, v)}, {})

    def test_taiwan_terms(self):
        # words left from a Simplified conversion that Taiwan writes otherwise
        for word in ('賬號', '賬戶', '網絡', '高階選項', '“', '”'):
            self.assertEqual([k for k, v in TW.items() if word in v], [], word)
        self.assertEqual(TW['Save'], '儲存')
        self.assertEqual(TW['Wardrobe and gear'], '衣櫥和裝備')

    def test_mostly_translated(self):
        same = sum(1 for k, v in TW.items() if v == k and re.search(r'[a-z]{3}', k))
        self.assertLess(same, 100)


class GarmentNames(unittest.TestCase):
    def test_the_games_traditional_chinese(self):
        self.assertEqual(N.LANGS['zh-TW'], 'chinesetrad')
        self.assertEqual(sorted(N.TEXT['zh-TW']), sorted(N.TEXT['zh-CN']))       # the same labels, the game's text
        self.assertEqual(N.TEXT['zh-TW']['00497b7e'], '橄欖色')
        self.assertEqual(sorted(N.DESC['zh-TW']), sorted(N.DESC['de']))
        for k, v in N.DESC['zh-TW'].items():
            self.assertTrue(v.strip(), k)
            self.assertNotIn('—', v, k)
        self.assertEqual(N.coverage()['zh-TW'], N.coverage()['zh-CN'])

    def test_generator_knows_it(self):
        gen = (ROOT / 'tools' / 'gen_garmentnames_i18n.py').read_text('utf-8')
        self.assertIn("'zh-TW': 'chinesetrad'", gen)


class Credit(unittest.TestCase):
    def test_translator_credited(self):
        credits = (ROOT / 'CREDITS.md').read_text('utf-8')
        self.assertIn('Traditional Chinese translation: [agpple](https://github.com/agpple) (GitHub)', credits)
        self.assertIn('https://github.com/NotHGM/save-garage/pull/135', credits)


if __name__ == '__main__':
    unittest.main()
