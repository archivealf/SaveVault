# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""GitHub #380 (1.61.0): the game's police standouts, its "Law & Order" set (the Alpha Bison, Enforcer Coquette and
Valiant Tempesta), are offered only under Police & emergency (garage.py POLICE VARIANTS, garagepolicevariants.py) and
standout.py leaves them out of the Standout vehicles list, so players counted that list and thought they were missing.
The list now says where they are, that its vehicle count leaves them out, and how many, with a button that opens Police
& emergency. Nothing written to a save changes."""
import json
import os
import pathlib
import shutil
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import garage
import garagepolicevariants as gpv
import nodescript
import standout

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
GAME = '/home/helm/projects/gta-6-save/research_scratch/features/saves/A6a'     # game-written, end of story
LAW = ['Alpha Bison', 'Enforcer Coquette', 'Valiant Tempesta']
NOTE = 'The police standouts (Law & Order) are under Police & emergency.'
COUNT = 'The vehicle count below leaves out these {0}:'
COUNT_1 = 'The vehicle count below leaves out this one:'


class TheEngine(unittest.TestCase):
    def test_the_law_set_is_police_only(self):
        law = [v for v in gpv.VARIANTS if v['preset'] is not None]
        self.assertEqual(sorted(v['label'] for v in law), LAW)
        for v in law:                                           # not in the Standout vehicles list
            self.assertNotIn(v['preset'], standout.BY_PRESET, v['label'])

    @unittest.skipUnless(os.path.exists(GAME), 'the game-written save A6a is not on this machine')
    def test_the_catalogue_marks_them(self):
        cat = garage.read(pathlib.Path(GAME).read_bytes())['catalogue']
        got = sorted(v['label'] for m in cat for v in m.get('policeVariants') or [] if v['standout'])
        self.assertEqual(got, LAW)


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class ThePage(unittest.TestCase):
    def note(self, catalogue):
        start = APP.index('  function gaPoliceStandoutNote(G) {')
        code = APP[start:APP.index('\n  }\n', start) + 4]
        head = APP[APP.index('  const esc = '):APP.index('\n', APP.index('  const esc = ')) + 1] \
            + "  const nf = new Intl.NumberFormat('en-US');\n" \
            + APP[APP.index('  const ic = '):APP.index('\n', APP.index('  const ic = ')) + 1]
        script = head + code + 'console.log(JSON.stringify(gaPoliceStandoutNote({catalogue: %s})));' % json.dumps(catalogue)
        r = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_the_note_and_count(self):
        v = lambda label, so: {'id': '00000000', 'label': label, 'standout': so}
        html = self.note([
            {'model': '98f65a5e', 'policeVariants': [v('Enforcer Coquette', True), v('Coquette D10 12', False)]},
            {'model': '1044926f', 'policeVariants': [v('Valiant Tempesta', True), v('Tempesta 22', False)]},
            {'model': '17b17bf8', 'policeVariants': [v('Alpha Bison', True)]},
            {'model': '12345678'}])
        self.assertIn('<span>%s</span>' % NOTE, html)
        self.assertIn('<span>The vehicle count below leaves out these 3:</span>', html)
        self.assertIn('<span data-no-i18n>Alpha Bison, Enforcer Coquette, Valiant Tempesta.</span>', html)
        self.assertIn('data-act="ga-sub" data-sub="police"', html)
        self.assertNotIn('Tempesta 22', html)
        one = self.note([{'model': '17b17bf8', 'policeVariants': [v('Alpha Bison', True)]}])
        self.assertIn(COUNT_1, one)
        self.assertEqual(self.note([{'model': '17b17bf8', 'policeVariants': [v('Tempesta 22', False)]}]), '')

    def test_it_is_on_the_standout_list(self):
        start = APP.index('  function gaStandouts(s, plan) {')
        body = APP[start:APP.index('\n  }\n', start)]
        self.assertIn('${gaPoliceStandoutNote(G)}', body)
        self.assertNotIn('Police standouts are under Police & emergency.', body)


class TheWords(unittest.TestCase):
    def test_every_language(self):
        for s in (NOTE, COUNT_1):
            self.assertIn(s, APP)
        self.assertIn('`The vehicle count below leaves out these ${nf.format(names.length)}:`', APP)
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 15)
        for f in files:
            d = json.loads(f.read_text('utf-8'))
            for s in (NOTE, COUNT, COUNT_1):
                self.assertTrue(d.get(s), (f.name, s))
                self.assertNotIn('—', d[s])
            self.assertIn('Law & Order', d[NOTE], f.name)
            self.assertEqual(d[COUNT].count('{0}'), 1, f.name)


if __name__ == '__main__':
    unittest.main()
