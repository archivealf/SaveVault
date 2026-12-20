"""Turkish (tr, Türkçe), the page's 13th language (1.57.0, branch turkish-157; GitHub #293, ultrasliver259-ux's
Turkish of 1.56.0 plus the strings added since).

Checks that the language is registered the way the other twelve are (ui/i18n.js's picker, left to right, words joined
with a space), that ui/i18n/tr.json has every key the other language files share and nothing else, each with the same
{n} placeholders as the English, the names the page keeps (Save Garage, PS5, GarlicSaves) kept, and no em dash; that
the wardrobe's garment names know Turkish (the game ships no Turkish text, so its own names stay English and Save
Garage's descriptive ones are translated), and that the translator is credited."""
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
OTHERS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW']


def load(code):
    return json.loads((I18N / (code + '.json')).read_text('utf-8'))


def placeholders(s):
    return collections.Counter(re.findall(r'\{\d+\}', s))


TR = load('tr')
# the English keys: the ones every other language file has (zh-CN carries three more of its own)
KEYS = set.intersection(*(set(load(c)) for c in OTHERS))


class Registered(unittest.TestCase):
    def test_in_the_picker(self):
        self.assertIn(('tr', 'Türkçe'), PAGE_LANGS)
        self.assertEqual(len(PAGE_LANGS), 16)                     # English and 15 translations
        self.assertEqual(sorted(p.stem for p in I18N.glob('*.json')), sorted(OTHERS + ['tr', 'vi']))

    def test_left_to_right_with_spaces(self):
        rtl = JS.split('const RTL = new Set(', 1)[1].split(')', 1)[0]
        nospace = JS.split('const NO_SPACE = new Set(', 1)[1].split(')', 1)[0]
        self.assertNotIn("'tr'", rtl)
        self.assertNotIn("'tr'", nospace)

    def test_engine_accepts_the_code(self):
        app = (ROOT / 'engine' / 'app.py').read_text('utf-8')
        rx = re.search(r"re\.fullmatch\(r'(\[a-zA-Z\]\{2\}[^']*)', lang\)", app).group(1)
        self.assertTrue(re.fullmatch(rx, 'tr'))


class Translation(unittest.TestCase):
    def test_every_key_of_the_english_and_no_other(self):
        self.assertEqual(sorted(set(TR) - KEYS), [])
        self.assertEqual(sorted(KEYS - set(TR)), [])

    def test_placeholders_match(self):
        bad = [k for k in TR if placeholders(k) != placeholders(TR[k])]
        self.assertEqual(bad, [])

    def test_text_and_no_em_dash(self):
        for k, v in TR.items():
            self.assertIsInstance(v, str, k)
            self.assertTrue(v.strip(), k)
            self.assertNotIn('—', v, k)

    def test_kept_names(self):
        for name in ('Save Garage', 'GarlicSaves', 'PS5', 'Xbox'):
            missing = [k for k, v in TR.items() if name in k and name not in v]
            self.assertEqual(missing, [], name)

    def test_markup_only_where_the_english_has_it(self):
        bad = [k for k, v in TR.items() if re.search(r'<[a-zA-Z/]', v) and not re.search(r'<[a-zA-Z/]', k)]
        self.assertEqual(bad, [])

    def test_mostly_translated(self):
        same = sum(1 for k, v in TR.items() if v == k and re.search(r'[a-z]{3}', k))
        self.assertLess(same, 100)


class GarmentNames(unittest.TestCase):
    def test_no_game_text_but_own_names_translated(self):
        self.assertIn('tr', N.LANGS)
        self.assertIsNone(N.LANGS['tr'])                          # the game ships no Turkish
        self.assertNotIn('tr', N.TEXT)
        self.assertEqual(sorted(N.DESC['tr']), sorted(N.DESC['de']))
        for k, v in N.DESC['tr'].items():
            self.assertTrue(v.strip(), k)
            self.assertNotIn('—', v, k)
        self.assertEqual(N.coverage()['tr'], N.coverage()['ar'])


class Credit(unittest.TestCase):
    def test_translator_credited(self):
        self.assertIn('Turkish translation: ultrasliver259-ux (GitHub)', (ROOT / 'CREDITS.md').read_text('utf-8'))


if __name__ == '__main__':
    unittest.main()
