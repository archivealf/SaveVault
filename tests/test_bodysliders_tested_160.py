# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.60.0 (slidertested): Body sliders (PR #332, charlooks.py BODY SLIDERS) are confirmed working on a PS5 by two
players, Hasta187 (GitHub #312) and MartinXJason (GitHub #202, Jason's back and arms much bigger, no problems). The
card in Character looks and NPC swap now says "Tested on PS5" from the one curated status map (ui/tested-status.js
'bodySliders': 'ps5'), stays Experimental, keeps the backup advice and says Xbox is not tested yet; the Review list
and What's being sent say "Experimental, tested on PS5 by players". The rendered card is checked in
test_bodysliders_1591 (Page); this file checks the map, the wiring and the words in every language."""
import json
import shutil
import unittest
from pathlib import Path

import nodescript  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
MODULE = (ROOT / 'ui' / 'tested-status.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
STATUS = 'Experimental, tested on PS5 by players'
NOTE = ('Tested on a PS5 by players: the body changed in the game with no problems. Not tested on an Xbox yet. '
        'Keep a backup of your save.')


def sliders_block():
    a = APP.index('  function clSliders(')
    return APP[a:APP.index('  function onCharLooksSlider(', a)]


class Map(unittest.TestCase):
    def test_body_sliders_are_ps5_in_the_map(self):
        self.assertRegex(MODULE, r"\bbodySliders:\s*'ps5'")
        self.assertIn('Hasta187', MODULE)
        self.assertIn('MartinXJason', MODULE)

    @unittest.skipUnless(shutil.which('node'), 'node not installed')
    def test_the_badge_is_green_tested_on_ps5(self):
        out = nodescript.run([shutil.which('node'), '-e', "require(%r);\nconst T = globalThis.SGTested;"
                              "console.log(T.status('bodySliders'));console.log(T.badge('bodySliders'));"
                              % str(ROOT / 'ui' / 'tested-status.js')], capture_output=True, text=True, check=True)
        st, badge = out.stdout.splitlines()
        self.assertEqual(st, 'ps5')
        self.assertIn('class="risk tested tested-badge"', badge)
        self.assertIn('#i-sign-tested', badge)
        self.assertIn('</svg>Tested on PS5</span>', badge)
        self.assertNotIn('Xbox', badge)


class Wiring(unittest.TestCase):
    def test_the_card_reads_the_map_and_stays_experimental(self):
        b = sliders_block()
        self.assertIn("${testedBadge('bodySliders')}", b)
        self.assertIn("${esc('Experimental')}", b)
        self.assertIn('${esc(CL_SL_TESTED)}', b)
        self.assertNotIn('CL_TAG.untested()', b)                 # no more "Not tested yet"
        self.assertNotIn("riskTag('experimental')", b)          # "Experimental, not tested on a PS5 yet"
        self.assertNotIn("riskTag('caution')", b)

    def test_the_words(self):
        self.assertIn("const CL_SL_STATUS = '%s';" % STATUS, APP)
        self.assertIn("const CL_SL_TESTED = '%s';" % NOTE, APP)
        self.assertIn('Not tested on an Xbox yet', NOTE)
        self.assertIn('Keep a backup of your save', NOTE)
        self.assertEqual(APP.count('T(CL_SL_STATUS)'), 4)         # the Review list and What's being sent, for a slider pick and for a Reset to default (resetsliders-164)
        for s in (STATUS, NOTE):
            self.assertNotIn('—', s)

    def test_looks_keep_their_own_status(self):
        """Only the sliders changed: an untested look still says "Experimental, not tested yet"."""
        self.assertIn("'Experimental, confirmed by players' : 'Experimental, not tested yet'", APP)


class Languages(unittest.TestCase):
    def test_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for code, d in LANGS.items():
            for k in (STATUS, NOTE, 'Experimental', 'Tested on PS5'):
                self.assertTrue(d.get(k), (code, k))
                if k != 'Experimental':                           # the same word in Spanish
                    self.assertNotEqual(d[k], k, (code, k))
                self.assertNotIn('—', d[k], (code, k))
            self.assertIn('PS5', d[STATUS], code)
            self.assertIn('PS5', d[NOTE], code)
            self.assertIn('Xbox', d[NOTE], code)


if __name__ == '__main__':
    unittest.main()
