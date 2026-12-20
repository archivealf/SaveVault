# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.60.0, three small text fixes:
- "How do I redeem my Priority key?": the Sign in step says the key isn't entered in Save Garage, as Priority is on the
  GarlicSaves account. One line, no link, no code field, nothing that offers or recommends Priority;
- the parts searches find the game's part names, which are English, so their example words stay English in every
  language (Turkish had translated them, so "kafatası" was offered and found nothing);
- the Completion tab says its items don't move the story ahead or skip missions (a 100% edit leaves the story where it is);
- the new texts in all 14 languages, with no em or en dash."""
import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
I18N = ROOT / 'ui' / 'i18n'
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW']
D = {code: json.loads((I18N / f'{code}.json').read_text('utf-8')) for code in LANGS}
PRIO = ('Have a Priority key? You don’t enter it in Save Garage. Priority is on your GarlicSaves account, so '
        'signing in with that account is all it takes.')
STORY = 'Completion items don’t move the story ahead or skip missions. Your story progress stays where it is.'
# the parts searches' examples: words the game's (English) part names have
EXAMPLES = {
    'Search every part of every vehicle: skull, tow hook, roof rack…': ('skull', 'tow hook', 'roof rack'),
    'Search cars and parts: tow hook, light bar, wheels, Buffalo…': ('tow hook', 'light bar', 'wheels', 'Buffalo'),
    'Nothing found. Try another word, like tow hook, light bar, wheels, bull bar or a car’s name.':
        ('tow hook', 'light bar', 'wheels', 'bull bar'),
}


def between(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


class Priority(unittest.TestCase):
    def test_on_the_sign_in_step_under_its_steps(self):
        steps = between(JS, '<div class="st3-steps"><ol class="how">', "${st3Trap('Keep this page open while you sign in.')}")
        self.assertIn('<p class="note">%s</p>' % PRIO, steps)

    def test_it_offers_nothing(self):
        for word in ('buy', 'purchase', 'get Priority', 'upgrade', 'http', 'href'):
            self.assertNotIn(word, PRIO)


class PartsSearchExamples(unittest.TestCase):
    def test_the_placeholders_are_the_ones_used(self):
        for key in EXAMPLES:
            self.assertIn("T('%s')" % key, JS)

    def test_examples_stay_english_in_every_language(self):
        for code in LANGS:
            for key, words in EXAMPLES.items():
                with self.subTest(lang=code, key=key[:30]):
                    v = D[code][key]
                    for w in words:
                        self.assertIn(w, v)

    def test_turkish_says_english_words(self):
        for key in list(EXAMPLES)[:2]:
            self.assertIn('(İngilizce kelimelerle)', D['tr'][key])
        self.assertNotIn('kafatası', D['tr']['Search every part of every vehicle: skull, tow hook, roof rack…'])


class Completion(unittest.TestCase):
    def test_in_the_completion_tabs_head(self):
        head = between(JS, '<div class="section-head"><h2>Completion</h2>', '${compExpBar(s.file)}')
        self.assertIn('<p>%s</p>' % STORY, head)


class Languages(unittest.TestCase):
    def test_all_languages(self):
        for code in LANGS:
            for k in (PRIO, STORY, *EXAMPLES):
                with self.subTest(lang=code, key=k[:40]):
                    v = D[code].get(k)
                    self.assertTrue(v and v != k)
                    self.assertNotIn('—', v)
                    self.assertNotIn('–', v)
            for k in (PRIO,):
                self.assertIn('GarlicSaves', D[code][k])
                self.assertIn('Save Garage', D[code][k])
        for k in (PRIO, STORY):
            self.assertNotIn('—', k)
            self.assertNotIn('–', k)

    def test_files_keep_one_entry_per_line(self):
        for code in LANGS:
            text = (I18N / f'{code}.json').read_text('utf-8')
            self.assertTrue(text.startswith('{\n') and text.endswith('\n}'))
            self.assertEqual(len(re.findall(r'\n"', text)), len(D[code]), code)


if __name__ == '__main__':
    unittest.main()
