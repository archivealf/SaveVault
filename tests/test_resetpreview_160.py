# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Reset to default shows the plain build in the sliders and the 3D preview (resetpreview-160): staging a shape reset
(resetShape) must render every body slider at its neutral base, not at the body the save holds now, so the sliders move
to the plain build and b3dRegions (which reads the live slider DOM values and feeds the 3D preview) reads amount 0 for
every slider. The engine reset is unchanged and is pinned by test_resetsliders_164; this pins the client-side preview
only. Normal editing with no reset staged is unchanged: the sliders still reflect the body the save holds."""
import json
import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path

import nodescript  # noqa: E402
import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import test_charlooks_157 as CL

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
BY = {s['name']: s for s in L.SLIDERS}


def kit(name, amount):
    return next(k for a, k in BY[name]['opts'] if abs(a - amount) < 1e-6)


def pick(**amounts):
    out = {}
    for n, a in amounts.items():
        name = n.replace('__', ' ').replace('_', ': ', 1)
        out[BY[name]['id']] = kit(name, a)
    return out


def default_amt(s):
    """The amount a slider shows for a clean build (no shape layer): the opt whose amount is 0, else opt index 0.
    This mirrors clSliders' `zero = Math.max(0, opts.findIndex(o[0] === 0))` exactly; it is the plain-build default,
    derived from the slider spec rather than guessed. Most sliders have an amount-0 opt; a few (e.g. 'Butt: shape')
    do not and fall back to their first opt."""
    opts = s['opts']
    i = next((i for i, (a, _) in enumerate(opts) if abs(a) < 1e-9), 0)
    return opts[i][0]


# panelBodySliders is rendered with the harness of test_resetsliders_164; b3dRegions (which lives above the slice) is
# pulled in on its own and fed the slider inputs parsed out of each rendered panel, so the test runs the real path that
# feeds the 3D preview: clSliders writes the input value attributes, b3dRegions reads them back.
PAGE_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const app = fs.readFileSync(process.argv[1], 'utf8');
const R = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const src = app.slice(app.indexOf("  // ---- EXPCODES' FORK: CHARACTER GLITCHES"), app.indexOf('  // ---- salon safety'));
const b3 = app.slice(app.indexOf('  function b3dRegions(who) {'), app.indexOf('  // the model the Wardrobe 3D view loads'));
const D = {};
let rows = [];
const ctx = {
  S: {items: {f: {charLooks: R}}, wd: {who: 'lucia', exp: true}, slot: 'f', tab: 'body'},
  esc: v => String(v ?? ''), ic: n => `<i:${n}>`, T: s => s, nf: new Intl.NumberFormat('en-US'),
  testedBadge: k => '', sign: k => '', whoName: w => (w === 'jason' ? 'Jason' : 'Lucia'),
  draftOf: () => D, slotOf: () => ({file: 'f', applied: null}), clKeep() {}, clKept: () => null,
  wdRender() {}, renderPending() {}, renderCounts() {}, $: () => null, $$: () => rows, CSS: {escape: s => s},
  toast() {}, setTimeout() {}, wdExp: () => true, main: {querySelector: () => null},
  document: {addEventListener() {}, activeElement: null, body: {}}, navigator: {},
  localStorage: {getItem: () => null, setItem() {}}, loading: t => '', mmJoaat: t => t, findGo() {}, api: async () => { throw new Error('no request'); },
  JSON, Object, Array, Number, String, console, Promise, Set, Map, Math, Date,
};
vm.runInNewContext(src + '\n' + b3 + '\nthis.api = {panelBodySliders, onCharLooks, b3dRegions};', ctx);
const A = ctx.api, out = {}, s = {file: 'f', applied: null};
// the <input type="range"> rows clSliders put in the panel, as the fake DOM elements b3dRegions reads
function inputs(html, who) {
  const list = [];
  for (const m of html.matchAll(/<input type="range"[^>]*?>/g)) {
    const tag = m[0], id = (tag.match(/data-cl-slider="([^"]+)"/) || [])[1];
    const w = (tag.match(/data-who="([^"]+)"/) || [])[1], v = (tag.match(/\svalue="([^"]+)"/) || [])[1];
    if (id && w === who) list.push({dataset: {clSlider: id, who: w}, value: +v});
  }
  return list;
}
function regions(html, who) { rows = inputs(html, who); return A.b3dRegions(who); }
(async () => {
  out.before = A.panelBodySliders(s);                      // no draft: the sliders read the body the save holds (buffed)
  out.beforeRegions = regions(out.before, 'lucia');
  out.beforeInputs = inputs(out.before, 'lucia').length;
  await A.onCharLooks('cl-sl-reset', {dataset: {who: 'lucia'}});
  out.staged = D.charLooks;
  out.after = A.panelBodySliders(s);                       // reset staged: the sliders read the neutral base
  out.afterRegions = regions(out.after, 'lucia');
  out.afterInputs = inputs(out.after, 'lucia').length;
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Preview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        b = CL.save()
        cls.p = pick(Chest_volume=1.0, Weight_butt=-0.5, Muscle_biceps=0.6, Hip_height=0.4)
        buffed, _ = CL.go(b, 'lucia', shape=cls.p)
        cls.buffed = buffed
        R = L.read(buffed)
        cls.R = R
        assert R['characters']['lucia']['shapeAny'], 'the buffed body must have slider layers'
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'read.json')
            with open(f, 'w') as fh:
                json.dump(R, fh)
            proc = nodescript.run(['node', '-e', PAGE_JS, str(ROOT / 'ui' / 'app.js'), f], capture_output=True, text=True, timeout=180)
        assert proc.returncode == 0, proc.stderr
        cls.r = json.loads(proc.stdout)

    def _names(self):
        # the slider names of the four kits the save was buffed with, to read them out of b3dRegions
        return {next(s['name'] for s in L.SLIDERS if s['id'] == sid): amt
                for sid, amt in {
                    BY['Chest: volume']['id']: 1.0, BY['Weight: butt']['id']: -0.5,
                    BY['Muscle: biceps']['id']: 0.6, BY['Hip: height']['id']: 0.4,
                }.items()}

    def test_the_reset_is_staged(self):
        self.assertEqual(self.r['staged'], {'lucia': {'resetShape': True}})

    def test_before_the_sliders_and_preview_show_the_buffed_body(self):
        """With no reset staged the sliders render at the body the save holds: the four buffed sliders read their
        buffed amounts, and the preview (b3dRegions) reads the same. Normal editing is unchanged."""
        self.assertGreater(self.r['beforeInputs'], 0)
        reg = self.r['beforeRegions']
        for name, amt in self._names().items():
            self.assertAlmostEqual(reg.get(name), amt, msg=name)       # the save's shape is reflected
        self.assertIn('in the save', self.r['before'])                 # the rows say so
        self.assertTrue(any(abs(v) > 1e-9 for v in reg.values()))      # the preview is not plain

    def test_after_reset_the_sliders_and_preview_show_the_plain_build(self):
        """Staging resetShape renders every slider at its neutral base (not has[x.id]), so b3dRegions reads amount 0
        for every slider: the 3D preview shows the plain build the reset will produce."""
        self.assertEqual(self.r['afterInputs'], self.r['beforeInputs'])   # the same rows, moved
        reg = self.r['afterRegions']
        self.assertTrue(reg)                                              # every slider still reported
        want = {s['name']: default_amt(s) for s in L.SLIDERS}
        for name, amt in reg.items():
            self.assertAlmostEqual(amt, want[name], msg=(name, amt))      # the clean-build default, not has[x.id]
        for name in self._names():
            self.assertAlmostEqual(reg.get(name), want[name], msg=name)   # the buffed four are back to base
        self.assertNotIn('in the save', self.r['after'])                  # no row still claims the save's value
        # and it diverges from the buffed body, so the fix actually moved the preview
        self.assertNotEqual(self.r['afterRegions'], self.r['beforeRegions'])

    def test_the_default_is_the_clean_build_value_not_a_guess(self):
        """The plain-build default each slider snaps to is the clean-build value the UI already knows (amount-0 opt,
        else opt index 0) and is what b3dRegions reports after a reset, for every slider."""
        want = {s['name']: default_amt(s) for s in L.SLIDERS}
        for name, amt in self.r['afterRegions'].items():
            self.assertAlmostEqual(amt, want[name], msg=name)


class Source(unittest.TestCase):
    def test_clsliders_drops_has_when_reset_is_staged(self):
        block = APP[APP.index('  function clSliders('):APP.index('  function onCharLooksSlider(')]
        self.assertIn('resetting = pick?.resetShape === true', block)
        self.assertIn('staged ? sh[x.id] : resetting ? \'\' : has[x.id]', block)
        self.assertNotIn('—', block)
        self.assertNotIn('My Mods', block)


if __name__ == '__main__':
    unittest.main()
