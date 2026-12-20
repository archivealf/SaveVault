# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.61.0 sendsum:

- Discord (idomhim, 13 Dec): What's being sent (the Send back step's list of edits) didn't list the body sliders. A
  look picked together with body sliders is one engine change line (charlooks.py: look = the look's id, sliders = how
  many sliders were set), and the page's clSent turned it into the look's line only. The sliders now get a line of
  their own there too ("Lucia: 2 body sliders"), as on the Review list. Sliders alone kept their line already.
- GitHub #215 (Lozz1e): a player on an Xbox confirmed in the game that "Undo a sweep of Kenton's treasures" makes the
  Island Dreams treasure scan work again. The field's note says so, and that it is still not tested on a PS5, in all
  14 languages; the experimental tag stays."""
import json
import pathlib
import shutil
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import nodescript  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
KENTON_NOTE = ('Tested by a player on an Xbox: after this undo, the Island Dreams treasure scan worked again in the game. '
               'Not tested on a PS5 yet. Keep a copy of your save.')
KENTON_OLD = ('Experimental and not tested on a PS5: whether the treasures appear at their wrecks again and Kenton takes '
              'them hasn’t been seen yet. Keep a copy of your save.')

# What's being sent, rendered: the change helpers and the summary expression of viewSend, run on an edited save whose
# changes are what the engine logs (test_bodysliders_1591.test_with_a_look: one line, look 'andrea', sliders N)
SUMMARY_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const cut = (a, b) => { const i = js.indexOf(a); const j = js.indexOf(b, i); if (i < 0 || j < 0) throw new Error('missing ' + a); return js.slice(i, j); };
const helpers = cut('  const clSentSl = ', '\n\n') + '\n' + cut('  const changeLabel = ', '  const fmtChange') + cut('  const fmtChange', '\n');
const expr = cut('    const summary = edited.length', '    const all = sortedSlots(st)');
const ctx = {
  esc: v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c])),
  T: s => s, nf: new Intl.NumberFormat('en-US'), nf2: new Intl.NumberFormat('en-US', {maximumFractionDigits: 2}),
  whoName: w => (w === 'jason' ? 'Jason' : 'Lucia'), CL_SL_STATUS: 'Experimental, tested on PS5 by players',
  missionName: x => x.mission, clSkipNote: () => '', JSON, Object, Array, Number, String, Set, Map, Math,
};
const run = changes => vm.runInNewContext('(() => {' + helpers + '\nconst edited = ' + JSON.stringify([{file: 'f', mission: 'Island Dreams', modified: true, changes}])
  + ';\n' + expr + '\nreturn summary; })()', ctx);
const look = {what: 'charlooks', feature: 'charlooks', character: 'lucia', label: 'Andrea look (Lucia)', look: 'andrea', parts: ['face', 'hair', 'body'], tested: false, players: false};
console.log(JSON.stringify({
  both: run([{...look, sliders: 2}]),
  one: run([{...look, character: 'jason', label: 'Cal look (Jason)', look: 'cal', sliders: 1}]),
  lookOnly: run([{...look, sliders: 0}]),
  slidersOnly: run([{feature: 'charlooks', character: 'lucia', label: 'Body sliders (Lucia)', look: 'sliders', sliders: 3}]),
  restore: run([{feature: 'charlooks', character: 'lucia', label: 'Own look put back (Lucia)', look: 'restore', parts: [], sliders: 0}]),
  bank: run([{kind: 'bank', label: 'Bank account', from: 10, to: 20}]),
}));
"""

KENTON_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const a = js.indexOf('    const kb = C.repairs?.kentonBack'), b = js.indexOf('    return `<div class="group"><div class="fields">', a);
const src = js.slice(a, b);
const ctx = {nf: new Intl.NumberFormat('en-US'), riskTag: r => `<risk:${r}>`, off: '<off>', exp: true, rep: []};
const run = (C, rep) => { ctx.C = C; ctx.rep = rep || []; return vm.runInNewContext('(() => {' + src + '\nreturn kentonField; })()', ctx); };
console.log(JSON.stringify({swept: run({repairs: {kentonBack: {treasures: 30, swept: ['x']}}}), none: run({repairs: {}})}));
"""


def node(script):
    proc = nodescript.run(['node', '-e', script, str(ROOT / 'ui' / 'app.js')], capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class WhatsBeingSent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = node(SUMMARY_JS)

    def test_a_look_with_sliders_lists_both(self):
        h = self.r['both']
        self.assertIn('What’s being sent', h)
        self.assertIn('<li class="is-look"><span>Island Dreams: Lucia will look like Andrea</span><span>Experimental, not tested yet</span></li>', h)
        self.assertIn('<li class="is-look"><span>Island Dreams: Lucia: 2 body sliders</span><span>Experimental, tested on PS5 by players</span></li>', h)
        self.assertLess(h.index('will look like Andrea'), h.index('2 body sliders'))
        self.assertIn('<span>Island Dreams: Jason: 1 body slider</span>', self.r['one'])

    def test_no_slider_line_without_sliders(self):
        self.assertIn('Lucia will look like Andrea', self.r['lookOnly'])
        self.assertNotIn('body slider', self.r['lookOnly'])
        self.assertIn('Lucia’s own look goes back', self.r['restore'])
        self.assertNotIn('body slider', self.r['restore'])

    def test_sliders_alone_once(self):
        h = self.r['slidersOnly']
        self.assertEqual(h.count('body slider'), 1)
        self.assertIn('<span>Island Dreams: Lucia: 3 body sliders</span><span>Experimental, tested on PS5 by players</span>', h)

    def test_other_changes_as_before(self):
        self.assertIn('<li><span>Island Dreams: Bank account</span><span>10 to 20</span></li>', self.r['bank'])

    def test_the_status_is_still_said_in_two_places(self):
        self.assertEqual(APP.count('T(CL_SL_STATUS)'), 4)            # the Review list and What's being sent, for a slider pick and for a Reset to default (resetsliders-164)
        self.assertIn('[cl, clSentSliders(c)].filter(Boolean)', APP)


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class KentonNote(unittest.TestCase):
    def test_the_field_says_xbox_tested_not_ps5(self):
        r = node(KENTON_JS)
        for k in ('swept', 'none'):
            h = r[k]
            self.assertIn(KENTON_NOTE, h, k)
            self.assertIn('<risk:experimental>', h, k)
            self.assertNotIn('hasn’t been seen yet', h, k)
        self.assertIn('data-value="kenton_back"', r['swept'])
        self.assertNotIn(KENTON_OLD, APP)

    def test_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for code, d in LANGS.items():
            self.assertNotIn(KENTON_OLD, d, code)
            v = d.get(KENTON_NOTE)
            self.assertTrue(v, code)
            self.assertNotEqual(v, KENTON_NOTE, code)
            for word in ('Xbox', 'PS5', 'Island Dreams'):
                self.assertIn(word, v, (code, word))
            self.assertNotRegex(v, '[–—]', code)

    def test_no_dash_in_the_new_words(self):
        for s in (KENTON_NOTE,):
            self.assertNotRegex(s, '[–—]')


if __name__ == '__main__':
    unittest.main()
