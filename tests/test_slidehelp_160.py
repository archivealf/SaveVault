# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.60.0 (slidehelp, Discord aevyre_: "body sliders preview / explain what each slider affects"). The Body sliders card
(clSliders in ui/app.js) says what each slider changes in the game and what its ends mean:
- every named slider in engine/bodysliders.json has a line in CL_SL_HELP, and the amounts that line names are the
  slider's own (its lowest and highest), so nothing is said about an end the slider doesn't have;
- the three sliders the game showed only as a hash ("Other: control <hex>") are named now (their control names,
  joaat-checked against the old hashes), so every slider has a CL_SL_HELP line; CL_SL_CONTROL stays as the fallback
  for a slider still shown as a control hash, with no guessed effect;
- each row's line is under it (class cl-sl-d, its id the slider's aria-describedby) and is the title of the slider and
  its label, in the chosen language (T); on a narrow screen it is only hidden from sight, so screen readers keep it;
- one line above the list explains the scale (CL_SL_SCALE), and the "Extreme values" note stays;
- every new text is in all 14 languages under its i18n.js key (numbers as {0}, {1}), with no em dash."""
import importlib.util
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

import nodescript  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
CSS = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
SLIDERS = json.loads((ROOT / 'engine' / 'bodysliders.json').read_text('utf-8'))['sliders']
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
_spec = importlib.util.spec_from_file_location('i18n_audit', ROOT / 'tools' / 'i18n_audit.py')
AUDIT = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(AUDIT)

CONTROL = 'A body control the game doesn’t name; try small steps and check in game.'
SCALE = ('0 leaves that part as the body already is; minus makes it smaller, thinner or lower, plus bigger, fuller or higher; '
         'Muscle goes from 0 to 1.0.')
EXTREME = ('Extreme values look extreme in the game, and clothes stretch with the body. To go back, take the sliders out '
           'of the save or put the own look back.')
UNNAMED = re.compile(r'^Other: control [0-9a-f]{8}$')


def table():
    a = APP.index('  const CL_SL_HELP = {')
    block = APP[a:APP.index('  };', a)]
    return dict(re.findall(r"^    '([^']+)': '([^']+)',$", block, re.M))


HELP = table()
NAMED = [s for s in SLIDERS if not UNNAMED.match(s['name'])]
CONTROLS = [s for s in SLIDERS if UNNAMED.match(s['name'])]


def amounts(text):
    """The amounts a line names: −1.0 (U+2212) as -1.0, +1.0, 0, 0.1 ..."""
    return [float(m.replace('−', '-')) for m in re.findall(r'[−+]?\d+(?:\.\d+)?', text)]


class Table(unittest.TestCase):
    def test_every_named_slider_is_explained(self):
        self.assertEqual(len(NAMED), 35)
        self.assertEqual(len(CONTROLS), 0)
        self.assertEqual(sorted(HELP), sorted(s['name'] for s in NAMED))     # no more, no less

    def test_the_ends_are_the_sliders_own(self):
        for s in NAMED:
            have = [o[0] for o in s['opts']]
            said = amounts(HELP[s['name']])
            self.assertTrue(said, s['name'])
            for a in said:
                self.assertIn(a, have, (s['name'], a))
            self.assertIn(min(have), said, s['name'])                       # both ends are named
            self.assertIn(max(have), said, s['name'])

    def test_the_words(self):
        for name, line in HELP.items():
            group = name.split(': ')[0]
            if group == 'Muscle':
                self.assertTrue(line.startswith('0 is the base look, 1.0 the most muscle '), name)
            elif group == 'Weight':
                self.assertRegex(line, r'^Makes the .+ \(−1\.0\) or .+ \(\+1\.0\)\.$', name)
            self.assertNotIn('—', line)
            self.assertNotIn('–', line)
            self.assertNotIn("'", line)
        self.assertEqual(HELP['Weight: belly'], 'Makes the stomach slimmer (−1.0) or rounder (+1.0).')
        self.assertEqual(HELP['Chest: volume'], 'Makes the chest smaller (−1.0) or bigger (+1.0).')
        self.assertIn("const CL_SL_CONTROL = '%s';" % CONTROL, APP)
        self.assertIn("const CL_SL_SCALE = '%s';" % SCALE, APP)
        for t in (CONTROL, SCALE):
            self.assertNotIn('—', t)
        # latereview-160: the scale line is all a phone shows (the row lines are hidden there), and the Height and
        # Lift sliders move a part lower or higher, not smaller or bigger, so the line says that too
        self.assertIn('lower', SCALE)
        self.assertIn('higher', SCALE)
        for name in ('Chest: height', 'Hip: height', 'Chest: lift'):
            self.assertIn(name, HELP)


PAGE_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const SL = JSON.parse(fs.readFileSync(process.argv[2], 'utf8')).sliders;
const src = js.slice(js.indexOf("  // ---- EXPCODES' FORK: CHARACTER GLITCHES"), js.indexOf('  // ---- salon safety'));
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const run = T => {
  const ctx = {S: {wd: {clSl: {lucia: true}}}, esc, T, ic: n => `<i:${n}>`, nf: new Intl.NumberFormat('en-US'), sign: k => `<sign:${k}>`,
    testedBadge: k => `<tested:${k}>`, riskTag: r => `<risk:${r}>`, expMark: () => '<exp>', loading: t => `<loading ${t}>`,
    localStorage: {getItem: () => null, setItem() {}}, document: {addEventListener() {}, activeElement: null, body: {}},
    main: {querySelector: () => null}, navigator: {}, $: () => null, $$: () => [], CSS: {escape: s => s}, setTimeout() {},
    JSON, Object, Array, Number, String, Math, Set, Map, Date, Promise, console};
  vm.runInNewContext(src + '\nthis.api = {clSliders, CL_SL_HELP, CL_SL_CONTROL, CL_SL_SCALE};', ctx);
  const A = ctx.api, s = {file: 'f'}, R = {sliders: SL};
  return {open: A.clSliders(s, 'lucia', R, {shape: {}}, null, true), closed: (ctx.S.wd.clSl = {}, A.clSliders(s, 'jason', R, {shape: {}}, null, true))};
};
const en = run(s => s), tr = run(s => '«' + s + '»');
console.log(JSON.stringify({en, tr}));
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Card(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'sliders.json'
            f.write_text(json.dumps({'sliders': SLIDERS}), 'utf-8')
            proc = nodescript.run(['node', '-e', PAGE_JS, str(ROOT / 'ui' / 'app.js'), str(f)], capture_output=True, text=True, timeout=120)
        assert proc.returncode == 0, proc.stderr
        r = json.loads(proc.stdout)
        cls.h, cls.t, cls.closed = r['en']['open'], r['tr']['open'], r['en']['closed']

    @staticmethod
    def esc(s):
        return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;').replace("'", '&#39;')

    def row(self, h, sid):
        a = h.index('<input type="range" id="cl-sl-lucia-%s"' % sid)
        start = h.rindex('<div class="cl-sl', 0, a)
        return h[start:h.index('</div>', a) + 6]

    def test_every_row_says_what_it_changes(self):
        for s in SLIDERS:
            want = HELP[s['name']] if s in NAMED else CONTROL
            row, hid = self.row(self.h, s['id']), 'cl-sl-d-lucia-%s' % s['id']
            self.assertIn('aria-describedby="%s"' % hid, row, s['name'])
            self.assertIn('<p class="cl-sl-d" id="%s" data-no-i18n>%s</p>' % (hid, self.esc(want)), row, s['name'])
            self.assertEqual(self.h.count('id="%s"' % hid), 1, s['name'])
            self.assertIn('title="%s"' % self.esc(want), row.split('<input')[1].split('>')[0], s['name'])     # the slider
            self.assertIn('title="%s"' % self.esc(want), row.split('<label')[1].split('>')[0], s['name'])     # its label
        for s in CONTROLS:
            self.assertNotIn('muscle', self.row(self.h, s['id']).split('<p class="cl-sl-d"')[1].lower())

    def test_in_the_chosen_language(self):
        for s in SLIDERS:
            want = '«%s»' % (HELP[s['name']] if s in NAMED else CONTROL)
            row = self.row(self.t, s['id'])
            self.assertIn('>%s</p>' % self.esc(want), row, s['name'])
            self.assertIn('title="%s"' % self.esc(want), row, s['name'])

    def test_scale_line_and_the_extreme_note(self):
        h = self.h
        self.assertIn('<p class="note cl-sl-scale">%s</p><div class="cl-sl-list">' % self.esc(SCALE), h)
        self.assertLess(h.index('cl-sl-scale'), h.index('class="cl-sl-list"'))
        self.assertIn(self.esc(EXTREME), h)
        self.assertNotIn('cl-sl-scale', self.closed)                          # sliders not shown: no list, no line
        self.assertNotIn('cl-sl-d', self.closed)

    def test_narrow_screens_keep_it_for_screen_readers(self):
        self.assertRegex(CSS, r'\.cl-sl-d \{ grid-column: 1 / -1;')
        m = re.search(r'@media \(max-width: 600px\) \{\s*\.cl-sl-d \{([^}]*)\}', CSS)
        self.assertTrue(m)
        self.assertIn('clip-path: inset(50%)', m.group(1))
        self.assertNotIn('display: none', m.group(1))                        # aria-describedby still reads it


class Languages(unittest.TestCase):
    def keys(self):
        return [AUDIT.template_of(t) for t in list(HELP.values()) + [CONTROL, SCALE]]

    def test_every_language(self):
        self.assertEqual(len(LANGS), 15)
        keys = self.keys()
        self.assertEqual(len(set(keys)), 37)
        self.assertIn('Makes the stomach slimmer (−{0}) or rounder ({1}).', keys)
        self.assertIn('{0} leaves that part as the body already is; minus makes it smaller, thinner or lower, plus bigger, fuller or higher; Muscle goes from {1} to {2}.', keys)
        for code, d in LANGS.items():
            for k in keys:
                v = d.get(k)
                self.assertTrue(v, (code, k))
                self.assertNotEqual(v, k, (code, k))
                self.assertEqual(sorted(re.findall(r'\{\d+\}', k)), sorted(re.findall(r'\{\d+\}', v)), (code, k))
                self.assertEqual('−{0}' in k, '−{0}' in v, (code, k))         # the minus sign stays with the number
                self.assertNotIn('—', v, (code, k))
                self.assertNotRegex(v.lower(), r'my ?mods', (code, k))

    def test_the_slider_names_still_split(self):
        for code, d in LANGS.items():
            for s in NAMED:
                self.assertEqual(len(d[s['name']].split(': ')), 2, (code, s['name']))


if __name__ == '__main__':
    unittest.main()
