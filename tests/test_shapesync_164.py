# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Body-slider shape sync (shapesync-164, GitHub #506, pedrolara-boop, macOS/PS5): the Body sliders panel, Copy code
and the per-row remove / clear-all / apply actions must work on the EFFECTIVE shape state (what the save holds now,
after a saved body/look swap, plus any staged slider edit), not on the downloaded save's shape, so the shown, copied
and edited state matches what Save actually writes.

Covers the drift sub-cases that are reproducible offline:
  2. a manual slider edit survives toggling a look's part (onCharLooksPart no longer drops the staged shape);
  4. applying (pasting) a body code with a look staged writes the CODE's values and keeps no preset control the code
     did not set (every slider layer is pinned so the look's body cannot leak through);
  - Copy code and per-row remove / clear-all build their pick from the effective shape (download + staged edits);
  - the last-written reader (engine/app.py slot_looks_now) now reports 'shape' and 'shapeAny' per character.

The write format is unchanged: this is about making the shown / copied / edited state match the written state. The
engine round-trip, idempotency and reset behaviour are covered by test_bodysliders_* and test_resetsliders_164."""
import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'engine'))
import synth  # noqa: F401,E402  (puts engine on sys.path)
import app  # noqa: E402           the editor service: slot_looks_now (the last-written reader)
import charlooks as L  # noqa: E402
import test_charlooks_157 as CL  # noqa: E402
import nodescript  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'vi', 'zh-CN', 'zh-TW')
BY = {s['name']: s for s in L.SLIDERS}


def kit(name, amount):
    return next(k for a, k in BY[name]['opts'] if abs(a - amount) < 1e-6)


class LastWrittenReader(unittest.TestCase):
    """engine/app.py slot_looks_now reports the body-slider shape the save holds, so the page's 'now' state is
    accurate after a body-slider or look swap (before this it omitted shape, so a shape edit was not reflected)."""

    def _now(self, b):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        with open(os.path.join(d, 'save.bin'), 'wb') as fh:
            fh.write(b)
        slot = {'file': os.path.join(d, 'save.bin'), 'dir': d, 'inner': 'save.bin', 'modified': False}
        return app.slot_looks_now(slot)

    def test_reader_includes_shape_fields(self):
        r = self._now(CL.save())
        for who in ('lucia', 'jason'):
            c = r['characters'][who]
            self.assertIn('shape', c, who)
            self.assertIn('shapeAny', c, who)
            self.assertEqual(c['shape'], {}, who)        # the plain synthetic save has no slider kits
            self.assertFalse(c['shapeAny'], who)

    def test_reader_reports_a_written_shape(self):
        buffed, _ = CL.go(CL.save(), 'lucia', shape={BY['Chest: volume']['id']: kit('Chest: volume', 1.0),
                                                     BY['Weight: butt']['id']: kit('Weight: butt', -0.5)})
        c = self._now(buffed)['characters']['lucia']
        self.assertEqual(c['shape'], {BY['Chest: volume']['id']: kit('Chest: volume', 1.0),
                                      BY['Weight: butt']['id']: kit('Weight: butt', -0.5)})
        self.assertTrue(c['shapeAny'])
        # and the shape the reader reports is exactly what read() reports for the written save
        self.assertEqual(c['shape'], L.read(buffed)['characters']['lucia']['shape'])


class Source(unittest.TestCase):
    """The page carries the last-written shape through clNowOf and acts on the effective state, not the download."""

    def test_reader_builds_shape_into_the_now_dict(self):
        src = (ROOT / 'engine' / 'app.py').read_text('utf-8')
        a = src.index('def slot_looks_now(')
        block = src[a:src.index('\n\n\n', a)]
        self.assertIn("'shape': c.get('shape')", block)
        self.assertIn("'shapeAny': bool(c.get('shapeAny'))", block)
        self.assertNotIn('—', block)                 # no em dash in the engine

    def test_clnowof_carries_shape(self):
        a = APP.index('function clNowOf(')
        block = APP[a:APP.index('\n  function ', a + 1)]
        self.assertIn("shape: 'shape' in w", block)
        self.assertIn("shapeAny: 'shapeAny' in w", block)

    def test_no_em_dash_in_the_changed_block(self):
        a = APP.index('function clSliders(')
        block = APP[a:APP.index('\n  function onCharLooksSlider(', a)]
        self.assertNotIn('—', block)
        self.assertNotRegex(block.lower(), r'my ?mods')


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    """Drive the real onCharLooks / onCharLooksPart against a synthetic charlooks.read, as test_resetsliders_164 and
    test_bodysliders_1591 do, and check what each action stages into the draft (d.charLooks)."""

    def run_js(self, body):
        js = r"""
const fs = require('node:fs'), vm = require('node:vm');
const app = fs.readFileSync(process.argv[1], 'utf8');
const BS = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const src = app.slice(app.indexOf("  // ---- EXPCODES' FORK: CHARACTER GLITCHES"), app.indexOf('  // ---- salon safety'));
const SLID = BS.sliders, by = {}; for (const s of SLID) by[s.name] = s;
const kit = (n, a) => by[n].opts.find(o => Math.abs(o[0] - a) < 1e-6)[1];
const layer = n => by[n].id;
function makeCtx(R, D, boxVal) {
  const box = {value: boxVal || '', select() {}}, toasts = [];
  const ctx = {
    S: {items: {f: {charLooks: R}}, wd: {who: 'lucia', exp: true, clParts: {}, clOwnSkin: {}, clAddPieces: {}}, slot: 'f', tab: 'body'},
    esc: v => String(v ?? ''), ic: () => '', T: s => s, nf: new Intl.NumberFormat('en-US'),
    testedBadge: () => '', sign: () => '', whoName: w => (w === 'jason' ? 'Jason' : 'Lucia'),
    draftOf: () => D, slotOf: () => ({file: 'f', applied: null}), clKeep() {}, clKept: () => ({size: 1234, records: {}}),
    wdRender() {}, renderPending() {}, renderCounts() {},
    $: sel => (String(sel || '').includes('cl-sl-code') ? box : null), $$: () => [], CSS: {escape: s => s},
    toast(m) { toasts.push(m); }, setTimeout() {}, wdExp: () => true, main: {querySelector: () => null},
    document: {addEventListener() {}, activeElement: null, body: {}}, navigator: {},
    localStorage: {getItem: () => null, setItem() {}}, loading: () => '', mmJoaat: t => t, findGo() {},
    api: async () => { throw new Error('no request'); },
    JSON, Object, Array, Number, String, console, Promise, Set, Map, Math, Date, Intl,
  };
  vm.runInNewContext(src + '\nthis.api = {onCharLooks, onCharLooksPart, clEdit, clShapeCode, clShapeRead};', ctx);
  return {ctx, D, box, toasts, kit, layer, SLID};
}
%s
""" % body
        with tempfile.TemporaryDirectory() as dtmp:
            proc = nodescript.run(['node', '-e', js, str(ROOT / 'ui' / 'app.js'), str(ROOT / 'engine' / 'bodysliders.json')],
                                  capture_output=True, text=True, timeout=180, cwd=dtmp)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    # helper R: a synthetic charlooks.read with a download shape and one look (Vicki)
    R_JS = r"""
function baseR(shape) {
  return {sliders: SLID,
    presets: {lucia: [{id: 'vicki', name: 'Vicki', confirmed: true, parts: ['face', 'hair', 'body', 'outfit'], kits: {face: 1, hair: 1, body: 1}}], jason: []},
    characters: {lucia: {problem: null, now: 'own', own: {records: {r: []}, size: 1234}, shape: shape || {}, shapeAny: Object.keys(shape || {}).length > 0},
                 jason: {problem: null, now: 'own', own: {records: {}}, shape: {}}}};
}
"""

    def test_slider_edit_survives_a_part_toggle(self):
        """Sub-case 2: toggling a look's part keeps the staged body-slider edit (it was silently dropped)."""
        out = self.run_js(self.R_JS + r"""
const R = baseR({});
const D = {charLooks: {lucia: {preset: 'vicki', parts: ['face', 'hair', 'body', 'outfit'], shape: {[layer('Chest: volume')]: kit('Chest: volume', 1.0)}}}};
const h = makeCtx(R, D);
h.ctx.api.onCharLooksPart({checked: false, dataset: {who: 'lucia', clPart: 'hair'}});
console.log(JSON.stringify({pick: D.charLooks.lucia}));
""")
        pick = out['pick']
        self.assertEqual(pick['preset'], 'vicki')
        self.assertNotIn('hair', pick['parts'])              # the part really came off
        self.assertEqual(pick['shape'], {BY['Chest: volume']['id']: kit('Chest: volume', 1.0)})   # and the slider edit stayed

    def test_paste_over_a_look_writes_the_codes_values(self):
        """Sub-case 4: pasting a code with a look staged pins every slider layer to the code (the code's kit, or '' to
        take it out), so the write is the code's body, never the look's values for controls the code did not set."""
        out = self.run_js(self.R_JS + r"""
// the download already holds Chest: volume at +0.6, the same as the code: the old build skipped it, so the look's
// Chest value would have won. A second control (Weight: butt) is in the code too.
const code = (function(){ const probe = makeCtx(baseR({}), {charLooks: {}}); return probe.ctx.api.clShapeCode(baseR({}),
  {[layer('Chest: volume')]: kit('Chest: volume', 0.6), [layer('Weight: butt')]: kit('Weight: butt', -0.4)}); })();
const R = baseR({[layer('Chest: volume')]: kit('Chest: volume', 0.6)});
const D = {charLooks: {lucia: {preset: 'vicki', parts: ['face', 'hair', 'body', 'outfit']}}};
const h = makeCtx(R, D, code);
(async () => {
  await h.ctx.api.onCharLooks('cl-sl-paste', {dataset: {who: 'lucia'}});
  const sh = D.charLooks.lucia.shape || {};
  console.log(JSON.stringify({preset: D.charLooks.lucia.preset, chest: sh[layer('Chest: volume')], butt: sh[layer('Weight: butt')],
    pinnedAll: SLID.every(x => x.id in sh), code}));
})().catch(e => { console.error(e); process.exit(1); });
""")
        self.assertEqual(out['preset'], 'vicki')             # the look stays
        self.assertEqual(out['chest'], kit('Chest: volume', 0.6))   # the CODE's value, pinned (not skipped, not the look's)
        self.assertEqual(out['butt'], kit('Weight: butt', -0.4))
        self.assertTrue(out['pinnedAll'])                    # every slider layer named, so no look control the code did not set survives

    def test_paste_without_a_look_is_a_lean_diff(self):
        """With no look staged, paste stages only the controls that differ from what the save holds now (eff)."""
        out = self.run_js(self.R_JS + r"""
const code = (function(){ const probe = makeCtx(baseR({}), {charLooks: {}}); return probe.ctx.api.clShapeCode(baseR({}),
  {[layer('Chest: volume')]: kit('Chest: volume', 0.6)}); })();
const R = baseR({[layer('Chest: volume')]: kit('Chest: volume', 0.6)});   // save already holds the code's value
const D = {charLooks: {}};
const h = makeCtx(R, D, code);
(async () => {
  await h.ctx.api.onCharLooks('cl-sl-paste', {dataset: {who: 'lucia'}});
  console.log(JSON.stringify({pick: D.charLooks && D.charLooks.lucia || null}));
})().catch(e => { console.error(e); process.exit(1); });
""")
        # the save already holds exactly the code, with no look: nothing to stage
        self.assertIsNone(out['pick'])

    def test_copy_reflects_the_effective_state(self):
        """Copy code builds the code from the effective shape: what the save holds now, with the staged edits applied."""
        out = self.run_js(self.R_JS + r"""
const R = baseR({[layer('Weight: back')]: kit('Weight: back', 0.5)});   // the save holds Weight: back at +0.5
const D = {charLooks: {lucia: {shape: {[layer('Chest: volume')]: kit('Chest: volume', 1.0)}}}};   // staged: Chest: volume
const h = makeCtx(R, D);
(async () => {
  await h.ctx.api.onCharLooks('cl-sl-copy', {dataset: {who: 'lucia'}});
  console.log(JSON.stringify({code: h.box.value, parsed: h.ctx.api.clShapeRead(R, h.box.value)}));
})().catch(e => { console.error(e); process.exit(1); });
""")
        parsed = out['parsed']
        # both the save's control and the staged one are in the copied code
        self.assertEqual(parsed[BY['Weight: back']['id']], kit('Weight: back', 0.5))
        self.assertEqual(parsed[BY['Chest: volume']['id']], kit('Chest: volume', 1.0))

    def test_clear_all_and_per_row_act_on_the_effective_state(self):
        """Clear-all 'take every slider out of the save' and per-row remove build {layer: ''} from the effective
        shape the save holds (not an empty download), so they remove what is actually there."""
        out = self.run_js(self.R_JS + r"""
const dl = {[layer('Chest: volume')]: kit('Chest: volume', 1.0), [layer('Weight: butt')]: kit('Weight: butt', -0.5)};
async function once(act, extra) {
  const R = baseR(dl); const D = {charLooks: {}}; const h = makeCtx(R, D);
  await h.ctx.api.onCharLooks(act, {dataset: {who: 'lucia', ...(extra || {})}});
  return D.charLooks && D.charLooks.lucia ? D.charLooks.lucia.shape : null;
}
(async () => {
  const clear = await once('cl-sl-clear', {all: 'save'});
  const row = await once('cl-sl-x', {layer: layer('Chest: volume')});
  console.log(JSON.stringify({clear, row, chest: layer('Chest: volume'), butt: layer('Weight: butt')}));
})().catch(e => { console.error(e); process.exit(1); });
""")
        chest, butt = out['chest'], out['butt']
        self.assertEqual(out['clear'], {chest: '', butt: ''})   # both of the save's controls taken out
        self.assertEqual(out['row'], {chest: ''})               # just the one row taken out of the save


if __name__ == '__main__':
    unittest.main()
