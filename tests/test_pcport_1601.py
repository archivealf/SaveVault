"""1.60.1 (pcport-160, GitHub #394, svennn. on Discord): on Windows, Connect opens on Choose your console (PS5 or Xbox),
and the way to open a save on this computer (a PC port of the game, a save from elsewhere) showed only after choosing
PS5. The choice screen now carries a third way in, under the two consoles, that opens the same picker."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
CHOICE = (ROOT / 'ui' / 'platform-choice.js').read_text(encoding='utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
KEYS = ('Open a save file from this computer',
        'For a PC port of the game, or a save from somewhere else: a decrypted PS5 save, an Xbox, VIctory or Whiplash save, or an earlier download.')


def local_choice():
    m = re.search(r"const pcLocalChoice = \(\) => (.*?)` : '';", APP, re.S)
    assert m, 'pcLocalChoice not found'
    return m.group(1)


class PcPortChoice(unittest.TestCase):
    def test_choice_screen_gets_the_local_choice(self):
        conn = re.search(r'function viewConnect\(\) \{(.*?)\n  \}', APP, re.S).group(1)
        self.assertIn('needsChoice()) return window.SGPlatformChoice.platformChoiceHTML(pcLocalChoice())', conn)
        self.assertIn('viewPSConnect()', conn)                       # the PS5 flow as before

    def test_local_choice_is_a_button_to_the_existing_picker(self):
        html = local_choice()
        self.assertTrue(html.startswith('onThisComputer() ?'))      # only where the picker exists (not the website)
        self.assertIn('<button class="sgpm-choice sgpm-local" type="button" data-act="open-local-pick">', html)
        self.assertIn('${localFold()}', html)
        for k in KEYS:
            self.assertIn(k, html)
        self.assertIn("if (a === 'open-local-pick') { findGo({open: 'localPick'}); return; }", APP)

    def test_platform_screen_places_it_outside_the_console_group(self):
        self.assertIn("function platformChoiceHTML(other = '') {", CHOICE)
        body = re.search(r'function platformChoiceHTML.*?return `(.*?)`;', CHOICE, re.S).group(1)
        self.assertEqual(body.count('data-sgpm-choice='), 2)        # PS5 and Xbox, unchanged
        self.assertRegex(body, r'</button>\s*</div>\$\{other\}\s*</div>$')

    def test_all_languages_translate_both_strings(self):
        self.assertEqual(len(LANGS), 15)
        for code, d in LANGS.items():
            for k in KEYS:
                self.assertIn(k, d, f'{code}: {k[:40]}')
                v = d[k]
                self.assertTrue(v and v != k, f'{code}: {k[:40]}')
                self.assertNotIn('—', v)
                self.assertNotIn('–', v)
        for k in KEYS:
            self.assertNotIn('—', k)


if __name__ == '__main__':
    unittest.main()
