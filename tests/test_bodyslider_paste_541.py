# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Body sliders paste regression (bodyslider-165, GitHub #541, "Body Sliders Not Being Applied", reporter on 1.63.1,
PS5): after editing body sliders and using a body code, the edited sliders did not reach the game and Save Garage
reported "0 Body Sliders" being sent.

Root cause: shapesync-164 (GitHub #506, commit ecdab3eb, line 11330 of ui/app.js) changed the "Use this code" diff
baseline from the download's own shape (c.shape) to the last-written effective shape (eff, from slot_looks_now). But
the engine always patches the ORIGINAL download (engine/app.py patch_prepare reads slot['dir']/slot['inner'], never
the edited copy). Once a session had a saved slider or look edit, eff differed from the original, so every control in
the pasted code whose value matched the last-written state was skipped and never staged. Those sliders were then not
written onto the original the engine patches, and when the whole code matched the last-written state the staged pick
was empty, so the body change serialized to zero.

The fix diffs the pasted code against c.shape (the download the engine overlays the pick onto), so the code's controls
are written onto the original whatever the last-written copy holds. The slider rows, Copy code and Reset still read the
effective state (that is display, not the write).

These tests drive the real onCharLooks('cl-sl-paste') through clNowOf, with a modified slot whose last-written shape
(the engine 'now' read) differs from the download, which is the condition that triggered the bug."""
import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nodescript  # noqa: E402  (puts node on PATH / finds the runner, as the other node tests do)

ROOT = pathlib.Path(__file__).resolve().parents[1]
BS = json.loads((ROOT / 'engine' / 'bodysliders.json').read_text('utf-8'))
BY = {s['name']: s for s in BS['sliders']}


def kit(name, amount):
    return next(k for a, k in BY[name]['opts'] if abs(a - amount) < 1e-6)


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class PasteOnAModifiedSave(unittest.TestCase):
    """onCharLooks('cl-sl-paste') must build its write against the download (c.shape), not the last-written copy, so a
    body code applied after a saved slider edit still writes the code's sliders onto the original the engine patches."""

    def run_js(self, body):
        js = r"""
const fs = require('node:fs'), vm = require('node:vm');
const app = fs.readFileSync(process.argv[1], 'utf8');
const BS = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const src = app.slice(app.indexOf("  // ---- EXPCODES' FORK: CHARACTER GLITCHES"), app.indexOf('  // ---- salon safety'));
const SLID = BS.sliders, by = {}; for (const s of SLID) by[s.name] = s;
const kit = (n, a) => by[n].opts.find(o => Math.abs(o[0] - a) < 1e-6)[1];
const layer = n => by[n].id;
// R: a synthetic charlooks.read. The download ('shape') is what the engine patches onto.
function baseR(shape) {
  return {sliders: SLID,
    presets: {lucia: [{id: 'vicki', name: 'Vicki', confirmed: true, parts: ['face', 'hair', 'body', 'outfit'], kits: {face: 1, hair: 1, body: 1}}], jason: []},
    characters: {lucia: {problem: null, now: 'own', own: {records: {r: []}, size: 1234}, shape: shape || {}, shapeAny: Object.keys(shape || {}).length > 0},
                 jason: {problem: null, now: 'own', own: {records: {}}, shape: {}}}};
}
// drive the handler with: R (the download), D (the persisted draft), the slot (modified, so clNowOf reads a 'now'),
// and nowShape (what the engine 'now' read reports as the last-written effective shape).
function makeCtx(R, D, slot, nowShape, boxVal) {
  const box = {value: boxVal || '', select() {}}, toasts = [], timers = [];
  const ctx = {
    S: {items: {f: {charLooks: R}}, wd: {who: 'lucia', exp: true, clParts: {}, clOwnSkin: {}, clAddPieces: {}}, slot: 'f', tab: 'body'},
    esc: v => String(v ?? ''), ic: () => '', T: s => s, nf: new Intl.NumberFormat('en-US'),
    testedBadge: () => '', sign: () => '', whoName: w => (w === 'jason' ? 'Jason' : 'Lucia'),
    draftOf: () => D, slotOf: () => slot, clKeep() {}, clKept: () => ({size: 1234, records: {}}),
    wdRender() {}, renderPending() {}, renderCounts() {},
    $: sel => (String(sel || '').includes('cl-sl-code') ? box : null), $$: () => [], CSS: {escape: s => s},
    toast(m) { toasts.push(m); }, setTimeout: f => { timers.push(f); }, wdExp: () => true, main: {querySelector: () => null},
    document: {addEventListener() {}, activeElement: null, body: {}}, navigator: {},
    localStorage: {getItem: () => null, setItem() {}}, loading: () => '', mmJoaat: t => t, findGo() {},
    // the engine 'now' read (GET /api/charlooks/now): the last-written effective shape, which differs from the download
    api: async () => ({characters: {lucia: {now: 'own', cacheMissing: false, problem: null, shape: nowShape || {}, shapeAny: Object.keys(nowShape || {}).length > 0},
                                    jason: {now: 'own', cacheMissing: false, problem: null, shape: {}, shapeAny: false}}}),
    JSON, Object, Array, Number, String, console, Promise, Set, Map, Math, Date, Intl,
  };
  vm.runInNewContext(src + '\nthis.H = {onCharLooks, clNowOf, clShapeCode};', ctx);
  return {ctx, D, box, toasts, timers};
}
// run every queued setTimeout callback and let its promise settle, so clNowLoad fills CLN before the paste
async function flush(h) {
  for (let i = 0; i < 20 && h.timers.length; i++) { const t = h.timers.shift(); await t(); await Promise.resolve(); }
}
%s
""" % body
        with tempfile.TemporaryDirectory() as dtmp:
            proc = nodescript.run(['node', '-e', js, str(ROOT / 'ui' / 'app.js'), str(ROOT / 'engine' / 'bodysliders.json')],
                                  capture_output=True, text=True, timeout=180, cwd=dtmp)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_paste_after_a_saved_edit_still_writes_the_code(self):
        """The reporter's case: the save already holds a slider edit (last-written Chest: volume +1.0), and the user
        pastes the same body code again. Against the last-written copy the diff was empty (0 sliders); against the
        download it stages the control, so the body change is written onto the original the engine patches."""
        out = self.run_js(r"""
const written = {[layer('Chest: volume')]: kit('Chest: volume', 1.0)};
const R = baseR({});                                   // the download the engine patches has no sliders
const D = {charLooks: {lucia: {shape: {...written}}}}; // the persisted draft of the already-saved slider edit
const slot = {file: 'f', modified: true, revision: 'r1', editedAt: 't1', applied: {charLooks: {lucia: {shape: {...written}}}}};
const code = makeCtx(baseR({}), {charLooks: {}}, {file: 'f', applied: null}, {}).ctx.H.clShapeCode(R, written);
const h = makeCtx(R, D, slot, written, code);          // the 'now' read reports the written shape (differs from the download)
(async () => {
  h.ctx.H.clNowOf(slot, R, 'lucia');                 // kick the now-load, then let it settle
  await flush(h);
  await h.ctx.H.onCharLooks('cl-sl-paste', {dataset: {who: 'lucia'}});
  const sh = (h.D.charLooks && h.D.charLooks.lucia) ? h.D.charLooks.lucia.shape : null;
  console.log(JSON.stringify({sh, chest: layer('Chest: volume')}));
})().catch(e => { console.error(e && e.stack || e); process.exit(1); });
""")
        sh, chest = out['sh'], out['chest']
        self.assertIsNotNone(sh, 'the body code was dropped: nothing staged (the #541 regression)')
        self.assertEqual(sh.get(chest), kit('Chest: volume', 1.0),
                         'the pasted control must be written onto the download the engine patches')

    def test_paste_adds_a_new_control_without_dropping_a_saved_one(self):
        """Pasting a code that keeps the already-saved control and adds another writes BOTH onto the original: the
        kept control is not skipped just because it matches the last-written copy."""
        out = self.run_js(r"""
const written = {[layer('Chest: volume')]: kit('Chest: volume', 1.0)};
const full = {...written, [layer('Weight: butt')]: kit('Weight: butt', -0.4)};
const R = baseR({});
const D = {charLooks: {lucia: {shape: {...written}}}};
const slot = {file: 'f', modified: true, revision: 'r1', editedAt: 't1', applied: {charLooks: {lucia: {shape: {...written}}}}};
const code = makeCtx(baseR({}), {charLooks: {}}, {file: 'f', applied: null}, {}).ctx.H.clShapeCode(R, full);
const h = makeCtx(R, D, slot, written, code);
(async () => {
  h.ctx.H.clNowOf(slot, R, 'lucia');
  await flush(h);
  await h.ctx.H.onCharLooks('cl-sl-paste', {dataset: {who: 'lucia'}});
  const sh = (h.D.charLooks && h.D.charLooks.lucia) ? h.D.charLooks.lucia.shape : null;
  console.log(JSON.stringify({sh, chest: layer('Chest: volume'), butt: layer('Weight: butt')}));
})().catch(e => { console.error(e && e.stack || e); process.exit(1); });
""")
        sh, chest, butt = out['sh'], out['chest'], out['butt']
        self.assertIsNotNone(sh)
        self.assertEqual(sh.get(chest), kit('Chest: volume', 1.0), 'the already-saved control must still be written')
        self.assertEqual(sh.get(butt), kit('Weight: butt', -0.4), 'the new control must be written')

    def test_fresh_download_paste_is_unchanged(self):
        """On a fresh download (no saved edits) the download IS the effective shape, so the lean diff is unchanged: a
        code the save already holds stages nothing (shapesync-164's behaviour is kept for the common case)."""
        out = self.run_js(r"""
const have = {[layer('Chest: volume')]: kit('Chest: volume', 0.6)};
const R = baseR(have);                                 // the download already holds the code's value
const D = {charLooks: {}};
const slot = {file: 'f', applied: null};               // not modified: clNowOf returns the download
const code = makeCtx(baseR({}), {charLooks: {}}, {file: 'f', applied: null}, {}).ctx.H.clShapeCode(R, have);
const h = makeCtx(R, D, slot, {}, code);
(async () => {
  await h.ctx.H.onCharLooks('cl-sl-paste', {dataset: {who: 'lucia'}});
  console.log(JSON.stringify({pick: (h.D.charLooks && h.D.charLooks.lucia) || null}));
})().catch(e => { console.error(e && e.stack || e); process.exit(1); });
""")
        self.assertIsNone(out['pick'], 'a code the fresh download already holds stages nothing (no change to write)')


if __name__ == '__main__':
    unittest.main()
