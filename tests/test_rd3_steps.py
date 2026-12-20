"""1.53.0, the calm steps (rd3-steps): You are here with dots, Before you start, the PS5's menus as a picture, the one
trap a line, time hints, Teleport map first and Fix a problem with one labelled button each, in every language."""
import json, re, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
CSS = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
LANGS = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
def between(a, b):
    i = JS.index(a); return JS[i:JS.index(b, i)]
TEXTS = ['You are here:', 'Before you start, check that:', 'On your PS5', 'Pick this', 'Settings', 'System Software', 'Data Transfer',
         'Saved Data (PS5)', 'Upload or Delete from Console Storage', 'Start Transfer', 'View Connection Status',
         'The PS5 is on and shows its home screen.', 'The PS5 and this computer are on the same home network.',
         'Type the PS5’s IP address instead', 'Windows calls this network Private, not Public.', '{0} second',
         'Usually a few minutes. Keep this page open.', 'Usually a few minutes. Keep this page open until it says Done.',
         'Back up the original to PS Plus first (optional)', 'Tap the map where you want to be. The save loads in there.',
         'What can go wrong with Teleport', 'Which floor', 'Loads in now:', 'Read how to fix it', 'Open the fix', 'In the game',
         'Pairing, sending and PS Plus', 'Who tested this']

class Steps(unittest.TestCase):
    def test_where_and_dots(self):
        chip = between('function stepChip(', '// ---- the steps outside Edit')
        self.assertIn('You are here:', chip)
        self.assertIn('st3-dots', chip)

    def test_each_step_says_what_must_be_true(self):
        for view in ('function viewPSConnect()', 'function viewSignin()', 'function viewPair()', 'function viewDownload()'):
            body = between(view, '\n  }\n')
            self.assertIn('st3Ready(', body, view)
            self.assertIn('st3-go', body, view)

    def test_pair_pictures_and_traps(self):
        pair = between('function viewPair()', '\n  }\n')
        self.assertIn('st3Menu(PS5_MENU_TRANSFER)', pair)
        self.assertIn("st3Pick('Save Garage Pairing')", pair)
        self.assertIn('That’s expected: the pairing has already happened.', pair)
        self.assertIn("helpLink('connect', 'not-listed'", pair)
        self.assertIn('IS_WIN', pair)               # Private network, on Windows only

    def test_send_done_and_time(self):
        send = between('function viewSend()', 'const stallSlot')
        self.assertIn('st3-success', send)
        self.assertIn('data-keep="sendWontLoad"', send)
        self.assertIn('st3Menu([...PS5_MENU_DELETE', send)
        self.assertIn('JOB_TIME[job.kind]', JS)
        self.assertIn('.how .review > li::before', CSS)   # the save list in What to do next isn't numbered as a step

    def test_teleport_map_first_and_fix_buttons(self):
        tp = between('function panelTeleport(s)', 'function tpFromDraft(')
        self.assertLess(tp.index('data-tpm-host'), tp.index('id="tp-read"'))
        self.assertIn('data-keep="tpRisk"', tp)
        fix = between('function panelFix()', '// ---- Support Save Garage')
        self.assertIn('data-act="fix-go"', fix)
        self.assertIn('Open the fix', fix)

    def test_find_reaches_the_new_folds(self):
        for key in ("open: 'ipFold'", "open: 'sendCloudFirst'", "open: 'tpRisk'", "open: 'tpMore'"):
            self.assertIn(key, JS)

    def test_css_block_at_the_end(self):
        self.assertIn('/* ================================================================ st3: the steps outside Edit', CSS)
        self.assertIn('/* the end of the st3 block */', CSS)

    def test_every_text_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for text in TEXTS:
            self.assertNotIn('—', text)
            for f in LANGS:
                d = json.loads(f.read_text('utf-8'))
                self.assertTrue(d.get(text), f'{f.stem}: {text}')
                self.assertNotIn('—', d[text])
                self.assertEqual(sorted(re.findall(r'\{\d\}', text)), sorted(re.findall(r'\{\d\}', d[text])), f'{f.stem}: {text}')

if __name__ == '__main__':
    unittest.main()
