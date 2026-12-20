# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""GitHub #195 (bruhmometum, Xbox, 1.56.0): the first player confirmation that the Armed vehicle weapons (Armed
Valkyrie, Armed Buzzard) and a called P-996 LAZER's weapons work on an Xbox, the weapon swap picked on the weapon
wheel but only holding while on the ground. This pins the reworded in-app notes (ui/app.js GA_ARMED_NOTE and
GA_CALL_PS5_ONLY) and their translations, and checks the honest on-the-ground caveat is kept and the old
crash-only / PS5-only phrasing is gone. The PS5 note (GA_CALL_TESTED) is left as it was."""
import json
import re
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

ARMED_NOTE = ('Armed: the game’s version with its weapons fitted (gun and rocket pods on the Buzzard). On an Xbox '
              'a player confirmed the Armed Valkyrie and Armed Buzzard fired their weapons, picked on the weapon '
              'wheel, but only briefly while on the ground. Not tested on a PS5 yet.')
CALL_NOTE = ('On an Xbox a player confirmed this works: a P-996 LAZER called this way arrived, and its weapons worked '
             'when picked on the weapon wheel, but only briefly while on the ground. An earlier Xbox report had one '
             'crash while being delivered, so keep a copy of your save before you try it.')
CALL_KEY = CALL_NOTE.replace('P-996', 'P-{0}')          # numbers tokenise (P-996 -> P-{0}); PS5's 5 does not


class App(unittest.TestCase):
    def setUp(self):
        self.app = (ROOT / 'ui' / 'app.js').read_text('utf-8')

    def test_armed_note(self):
        self.assertIn("const GA_ARMED_NOTE = '%s';" % ARMED_NOTE, self.app)
        # the honest caveat and the still-untested-on-PS5 line are both kept
        self.assertIn('only briefly while on the ground', ARMED_NOTE)
        self.assertIn('Not tested on a PS5 yet.', ARMED_NOTE)
        self.assertNotIn('—', ARMED_NOTE)

    def test_call_note(self):
        self.assertIn("const GA_CALL_PS5_ONLY = '%s';" % CALL_NOTE, self.app)
        self.assertIn('only briefly while on the ground', CALL_NOTE)
        self.assertIn('P-996 LAZER', CALL_NOTE)
        self.assertNotIn('—', CALL_NOTE)
        # the old wording is gone, and the PS5 note is untouched
        self.assertNotIn('Tested on a PS5 only.', self.app)
        self.assertIn('Tested on a PS5: a P-996 LAZER called this way arrived and flew.', self.app)
        self.assertIn('Its weapons don’t work yet.', self.app)       # the PS5 result stays as it was

    def test_translated(self):
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text(encoding='utf-8'))
            for key, toks in ((ARMED_NOTE, []), (CALL_KEY, ['{0}'])):
                v = d.get(key)
                self.assertTrue(v, (f.name, key[:40]))
                self.assertNotIn('—', v, f.name)
                self.assertEqual(re.findall(r'\{\d\}', v), toks, (f.name, key[:40]))
            # the old crash-only / PS5-only call note is replaced, not left behind
            self.assertIsNone(d.get('Tested on a PS5 only. On an Xbox, a P-{0} LAZER called this way crashed the game '
                                    'while it was being delivered, so keep a copy of your save before you try it.'),
                              f.name)


if __name__ == '__main__':
    unittest.main()
