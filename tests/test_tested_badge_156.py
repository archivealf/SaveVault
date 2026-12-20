"""1.56.0 (testedbadge-156): the in-app "tested on a console" status badge. One curated status map in
ui/tested-status.js (not scattered through ui/app.js) drives a small .risk badge in the top-level edit-section
headers. The map is derived from dev_scratch/research/tested-matrix.md and the README's tested/untested wording.
These checks: the badge renders the right status for a confirmed, an untested and a crashing feature; the map matches
the matrix for a sample; the six headers read the map through testedBadge(); and every new label is in all 14
languages. The render check runs the real module in node; it is skipped if node is not installed."""
import json
import shutil
import subprocess
from pathlib import Path
import unittest
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
MODULE = (ROOT / 'ui' / 'tested-status.js').read_text('utf-8')
INDEX = (ROOT / 'ui' / 'index.html').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}

NEW_LABELS = ['Tested on Xbox', 'Tested on PS5 and Xbox', 'Known to crash', 'May crash, see the warning']
# labels that were already translated before this branch and are reused by the badge
KEPT_LABELS = ['Tested on PS5', 'Not tested yet']


def render(script):
    """Run the module in node and return what a snippet prints (one value per line)."""
    node = shutil.which('node')
    out = nodescript.run([node, '-e', "require(%r);\n%s" % (str(ROOT / 'ui' / 'tested-status.js'), script)],
                         capture_output=True, text=True, check=True)
    return out.stdout


@unittest.skipUnless(shutil.which('node'), 'node not installed')
class Render(unittest.TestCase):
    def test_a_confirmed_feature_shows_a_green_tested_badge(self):
        out = render("const T = globalThis.SGTested;"
                     "console.log(T.status('money'));"
                     "console.log(T.badge('money'));"
                     "console.log(T.status('guns'));"
                     "console.log(T.badge('guns'));")
        status_money, badge_money, status_guns, badge_guns = out.splitlines()
        self.assertEqual(status_money, 'both')
        self.assertIn('class="risk tested tested-badge"', badge_money)
        self.assertIn('#i-sign-tested', badge_money)
        self.assertIn('Tested on PS5 and Xbox', badge_money)
        self.assertEqual(status_guns, 'ps5')
        self.assertIn('class="risk tested tested-badge"', badge_guns)
        self.assertIn('Tested on PS5', badge_guns)

    def test_completion_is_tested_on_both_after_the_xbox_series_s_run(self):
        # Xbox Series S end-to-end (perrytheplatypus7610, 1.55.0): collectible cards, drone challenges and achievements
        # on load, plus the 1010 x Grotti collab Xbox confirmations, lift completion from PS5-only to both
        out = render("const T = globalThis.SGTested;"
                     "console.log(T.status('completion'));"
                     "console.log(T.badge('completion'));")
        status_completion, badge_completion = out.splitlines()
        self.assertEqual(status_completion, 'both')
        self.assertIn('class="risk tested tested-badge"', badge_completion)
        self.assertIn('Tested on PS5 and Xbox', badge_completion)

    def test_an_untested_feature_shows_a_yellow_not_tested_badge(self):
        out = render("const T = globalThis.SGTested;"
                     "console.log(T.status('wardrobe'));"
                     "console.log(T.badge('wardrobe'));"
                     # a key that is not in the map: status defaults to untested, badge adds nothing
                     "console.log(T.status('something-brand-new'));"
                     "console.log('['+T.badge('something-brand-new')+']');")
        status_wd, badge_wd, status_unknown, badge_unknown = out.splitlines()
        self.assertEqual(status_wd, 'untested')
        self.assertIn('class="risk caution tested-badge"', badge_wd)
        self.assertIn('#i-sign-caution', badge_wd)
        self.assertIn('Not tested yet', badge_wd)
        self.assertEqual(status_unknown, 'untested')
        self.assertEqual(badge_unknown, '[]')

    def test_a_crashing_feature_shows_a_crash_status(self):
        out = render("const T = globalThis.SGTested;"
                     "console.log(T.status('policeLambo'));"
                     "console.log(T.badge('policeLambo'));"
                     # the README calls '20 Marshall tested, the matrix now has crash reports: a neutral note, not red
                     "console.log(T.status('marshall'));"
                     "console.log(T.badge('marshall'));")
        status_lambo, badge_lambo, status_marshall, badge_marshall = out.splitlines()
        self.assertEqual(status_lambo, 'crashes')
        self.assertIn('class="risk danger tested-badge"', badge_lambo)
        self.assertIn('#i-sign-danger', badge_lambo)
        self.assertIn('Known to crash', badge_lambo)
        self.assertEqual(status_marshall, 'maycrash')
        self.assertIn('class="risk caution tested-badge"', badge_marshall)   # neutral, does not override the README to red
        self.assertIn('May crash, see the warning', badge_marshall)


class MapMatchesMatrix(unittest.TestCase):
    """A sample of the map, checked against dev_scratch/research/tested-matrix.md."""
    SAMPLE = {'money': 'both', 'guns': 'ps5', 'completion': 'both', 'world': 'ps5',
              'wardrobe': 'untested', 'garage': 'untested', 'sendback': 'ps5', 'xboxcloud': 'xbox',
              'marshall': 'maycrash', 'calledCar': 'maycrash', 'policeLambo': 'crashes',
              'scooterAircraft': 'crashes', 'pulsebike': 'crashes'}

    def test_every_sample_key_has_its_matrix_status(self):
        for key, status in self.SAMPLE.items():
            self.assertRegex(MODULE, r"\b%s:\s*'%s'" % (key, status), '%s should be %s' % (key, status))


class Wiring(unittest.TestCase):
    def test_the_badge_helper_reads_the_curated_map(self):
        self.assertIn('const testedBadge = key => window.SGTested ? window.SGTested.badge(key) : \'\';', JS)
        self.assertIn('<script defer src="tested-status.js"></script>', INDEX)
        # the module is loaded before app.js, so window.SGTested is ready when app.js renders
        self.assertLess(INDEX.index('tested-status.js'), INDEX.index('app.js'))

    def test_the_top_level_section_headers_show_the_badge(self):
        for head, key in (('Money', 'money'), ('Guns and ammo', 'guns'), ('Wardrobe and gear', 'wardrobe'),
                          ('Garage', 'garage'), ('Completion', 'completion'), ('Lucia and Jason', 'world')):
            self.assertIn('<h2>%s</h2>${testedBadge(\'%s\')}' % (head, key), JS, head)


class Languages(unittest.TestCase):
    def test_every_new_label_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for label in NEW_LABELS:
            self.assertIn(label, MODULE)                 # the English label lives in the module
            self.assertNotIn('—', label)
            for code, d in LANGS.items():
                self.assertTrue(d.get(label), '%s: %s' % (code, label))
                self.assertNotIn('—', d[label])

    def test_the_reused_labels_are_still_translated(self):
        for label in KEPT_LABELS:
            self.assertIn(label, MODULE)
            for code, d in LANGS.items():
                self.assertTrue(d.get(label), '%s: %s' % (code, label))


if __name__ == '__main__':
    unittest.main()
