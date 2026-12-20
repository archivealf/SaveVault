# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Car Editor Studio (1.57.0). The feature, from expcodes' fork (github.com/expcodes/save-garage), was ported in with
permission of the GPL-3.0 licence, like Merge Cars before it.

The studio is a full-screen editor over the Mod shop and Merge Cars: the cars on the left, the 3D view in the middle,
the sections of the car's mod slots on the right, Undo and Redo on top. It writes nothing new: a slot pick is the Mod
shop's own edit (geSelect, Experimental only) and a one-click look is Merge Cars' own (pmPreset). Checked here, in
Node.js on the page's own code (stEditor, stAct and their helpers, with the rest of the page stubbed):

- the rail and its sections: each slot lands under its Mod shop group's section; the changed count shows on the rail;
- Experimental gating: with Experimental off a parked car's options are disabled and the page says how to unlock them;
  with it on they are live;
- a pick goes through geSelect with the slot and part, is kept for Undo, and Undo then Redo restore the draft;
- the part list's search, Stock and the "In your save" line;
- every vehicle to try on (All vehicles) and its pick; the way in and out (st-enter / st-exit) keeps the tab you came from;
- the static wiring: every st-* action rendered has a branch in stAct, both editors open the studio, the wheel zooms its
  view, the page class, its stylesheet is linked, and the two Merge Cars fixes taken from the fork (Undo keeps what is
  already saved; a word the car already had is not recorded as put on by the studio);
- the credit to expcodes in the app, CREDITS.md and the stylesheet's header, and the new strings in all 14 languages."""
import json
import pathlib
import re
import shutil
import subprocess
import unittest
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = ROOT / 'ui' / 'app.js'
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr']

SCRIPT = r"""
const assert = require('node:assert/strict');
const js = require('node:fs').readFileSync(process.argv[1], 'utf8');
const take = (a, b) => js.slice(js.indexOf(a), js.indexOf(b));
const esc = x => String(x ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const T = x => x, ic = n => `<i data-ic="${n}"></i>`, nf = new Intl.NumberFormat('en'), riskTag = () => '<span class="risk"></span>';
const PM_BADGE = '';
// 1.57.0 (studiomerge): the Mod shop's parts the studio shows now (the page's own, stubbed here)
const ga3Problem = (w, f = '', act = '') => `<div class="ga3-problem"><p>${w}</p>${f ? `<p>How to fix it: ${f}</p>` : ''}${act}</div>`, sign = k => `<svg data-sign="${k}"></svg>`;
const geForceCtl = (file, c, live) => c.kind === 'car' ? `<section class="ge-force"><input type="checkbox" data-act="ge-force"${live ? '' : ' disabled'}></section>` : '';
const gpSirenOpts = () => '', m3dWhyNote = () => '', gaSirenCtl = () => '<div class="siren"></div>';
const GE_EXP = 'Writing mods and liveries into a save is experimental and not tested on a PS5 yet. Keep a backup of the save.';
const GE_WHEEL_TYPES = [['street', 'Street'], ['race', 'Race']];
const gePsSection = (s, c) => `<section class="ge-sec ge-ps"><h4>Parts from other cars</h4>${c.kind === 'car' ? '<button type="button" class="btn small" data-act="ge-ps-open">Show parts from other cars</button>' : ''}</section>`;
const gaPlatePic = p => p, GA_PLATE_WHY = {layout: 'Read only.'}, gaNoPlate = () => 'No plate.', GA_NO_PLATE_HELP = {}, gaNoPlateKind = () => '';
const document = {addEventListener() {}, body: {classList: {remove() {}, toggle() {}}}};
const $ = () => null;
const main = {querySelector: () => null};
let EXP = false, renders = 0, refreshes = 0;
const selects = [];
const S = {slot: 'f', garage: {f: {}}, ga: {sub: 'studio', ge: {sel: 'v:00000001', want: false, look: {}, paint: {}, tint: {}, pm: {}}}};
const draft = {mods: {}, swaps: {}, mm: {}, add: {}};
const gaDraft = () => draft;
const slotOf = () => ({file: 'f'});
const gaExpOn = () => EXP;
const gaTidy = () => {};
const gaRender = () => { renders++; };
const geRefresh = () => { refreshes++; };
const gaIndex = () => ({byId: new Map([['aabbccdd', {label: 'Banshee', class: 'Sports'}], ['11223344', {label: 'Tank', class: 'Military'}]])});
const SLOTS = [{slot: 'bumper_f', label: 'Front bumper', options: ['0000000a', '0000000b'], stock: ['0000000a'], nullable: true},
  {slot: 'rims', label: 'Rims', options: ['0000000c'], stock: [], nullable: true},
  {slot: 'livery', label: 'Livery', options: ['0000000d'], stock: [], nullable: true},
  {slot: 'respray_int_stitching', label: 'Stitching', options: ['0000000e'], stock: [], nullable: true},
  {slot: 'engine', label: 'Engine', options: ['0000000f'], stock: [], nullable: false}];
const car = {id: 'v:00000001', kind: 'car', model: 'aabbccdd', label: 'Banshee', where: 'Garage · Spot 1',
  v: {key: '00000001', modEdit: true, mods: {slots: {bumper_f: {part: '0000000a'}}}}};
const geCars = () => S.ga.ge.sel.startsWith('m:') ? [car, {id: S.ga.ge.sel, kind: 'model', model: S.ga.ge.sel.slice(2), label: 'Tank', where: 'Try it on'}] : [car];
const geCar = () => geCars().find(c => c.id === S.ga.ge.sel);
const geSlots = () => SLOTS;
const gePicks = () => draft.mods['00000001'] || {};
const geSwaps = () => ({});
const pmStore = () => ({});
const GE_PS = {names: {}};
const geOptions = (file, sl) => sl.options.map((p, i) => ({p, i, name: 'Part ' + p.slice(-1)}));
const geSource = () => ({gv: null});
const GE = {viewer: null, key: '', busy: false, msg: '', err: false, solo: false};
const gaPicImg = () => '<img>', gaPickModel = m => m, m3dQualitySel = () => '<select></select>', m3dBackdropSel = () => '<select data-m3bd></select>';
const GE_TINTS = ['Stock'];
const geFinishUi = () => '';   // 1.57.0 PAINT FINISH (tests/test_holopaint_157.py)
const geSlotLabel = sl => sl.label;
const geName = () => null, GE_SLOT = {};
const joaat = t => { let h = 0; for (const ch of String(t).toLowerCase()) { h = (h + ch.charCodeAt(0)) >>> 0; h = (h + (h << 10)) >>> 0; h = (h ^ (h >>> 6)) >>> 0; }
  h = (h + (h << 3)) >>> 0; h = (h ^ (h >>> 11)) >>> 0; h = (h + (h << 15)) >>> 0; return h.toString(16).padStart(8, '0'); };
const gaPlateCtl = () => '';
const G3D_MOD_SYNC = null;
const pmGarage = () => ({aabbccdd: {name: 'Banshee'}, '11223344': {name: 'Tank'}});
const MM_CATS = [], PM_PRESETS = [], MM_CAT_OF = {}, pmPresetOn = () => false, MMT = {tab: 'quick'};
const mmKeep = () => {}, pmDropEmpty = () => {}, pmWrites = () => true, pmPreset = () => {};
const GE_GROUPS = [['wheels', 'Wheels', ['rims']], ['front', 'Front and back', ['bumper_f']]];
// geSelect, the Mod shop's own: here it records the call and writes the pick the way it does (Experimental only)
const geSelect = el => { selects.push([el.dataset.geSlot, el.value]); if (!EXP) return; const set = {...(draft.mods['00000001'] || {})}; set[el.dataset.geSlot] = el.value || null; draft.mods['00000001'] = set; gaRender(); };
eval(take("  // ---- EXPCODES' FORK: CAR EDITOR STUDIO", '  function geEditor(s, plan) {') + `
  const s = {file: 'f'};
  // sections: each slot under its group's section
  assert.equal(stSlotGroup(SLOTS[0]), 'front'); assert.equal(stCatOf('front'), 'body');
  assert.equal(stSlotGroup(SLOTS[1]), 'wheels'); assert.equal(stCatOf('wheels'), 'wheels');
  assert.equal(stSlotGroup(SLOTS[2]), 'livery'); assert.equal(stCatOf('livery'), 'paint');
  assert.equal(stSlotGroup(SLOTS[3]), 'interior'); assert.equal(stCatOf('interior'), 'interior');
  assert.equal(stSlotGroup(SLOTS[4]), 'perf'); assert.equal(stCatOf('perf'), 'performance');
  // the way in: onto Merge Cars' tab (its looks draw in 3D). 1.57.0 (studiomerge): the Mod shop ('studio') is the studio
  // now, so a way in from it goes back to Your garages
  stAct({dataset: {act: 'st-enter'}});
  assert.equal(ST.on, true); assert.equal(ST.from, 'mine'); assert.equal(S.ga.sub, 'merge'); assert.equal(S.ga.ge.want, true);
  // Body: the bumper row, its value the save's own part; Experimental off: its list is disabled and says how to unlock
  ST.cat = 'body';
  let h = stEditor(s, {});
  assert.match(h, /class="group ge st" data-st/);
  assert.match(h, /data-act="st-open" data-slot="bumper_f"/);
  assert.match(h, /Part a/);
  assert.doesNotMatch(h, /data-slot="rims"/);
  stAct({dataset: {act: 'st-open', slot: 'bumper_f'}, querySelector: () => null});
  h = stEditor(s, {});
  assert.match(h, /data-act="st-pick" data-slot="bumper_f" data-p="0000000b" disabled/);
  assert.match(h, /Turn on Experimental at the top of the Garage tab/);
  assert.ok(h.includes('In your save: <b'));
  // a pick with Experimental off reaches geSelect but changes nothing, so nothing goes on the Undo list
  stAct({dataset: {act: 'st-pick', slot: 'bumper_f', p: '0000000b'}, querySelector: () => ({textContent: 'Part b'})});
  assert.deepEqual(selects.at(-1), ['bumper_f', '0000000b']);
  assert.equal(ST.hist.length, 0);
  // Experimental on: live, a pick is the Mod shop's edit, kept for Undo, with a line that says what it was
  EXP = true;
  h = stEditor(s, {});
  assert.match(h, /data-act="st-pick" data-slot="bumper_f" data-p="0000000b" >/);
  assert.doesNotMatch(h, /Turn on Experimental at the top of the Garage tab/);
  stAct({dataset: {act: 'st-pick', slot: 'bumper_f', p: '0000000b'}, querySelector: () => ({textContent: 'Part b'})});
  assert.deepEqual(draft.mods['00000001'], {bumper_f: '0000000b'});
  assert.equal(ST.hist.length, 1);
  assert.equal(ST.toast.text, 'Front bumper: Part b');
  // the rail counts the changed slot, the list marks it, Reset goes back to the save's part
  ST.slot = ''; h = stEditor(s, {});
  assert.ok(h.slice(h.indexOf('data-cat="body"')).split('</button>')[0].includes('<span class="st-dot">1</span>'));
  assert.match(h, /st-row is-changed" data-act="st-open" data-slot="bumper_f"/);
  assert.ok(h.includes('Changes <b>1</b>'));
  ST.slot = 'bumper_f'; h = stEditor(s, {});
  assert.ok(h.includes('data-act="st-pick" data-slot="bumper_f" data-p="0000000a" >') && h.includes('Reset'));
  // search: only what matches, and Stock tagged
  ST.q = 'zzz'; h = stEditor(s, {}); assert.ok(h.includes('No part matches.')); ST.q = '';
  h = stEditor(s, {}); assert.ok(h.includes('Part a</span><span class="st-tag">Factory</span>'));   // 1.57.0: the fork's word
  // Undo, then Redo
  stAct({dataset: {act: 'st-undo'}});
  assert.equal(draft.mods['00000001'], undefined);
  assert.equal(ST.fut.length, 1); assert.equal(ST.hist.length, 0);
  stAct({dataset: {act: 'st-redo'}});
  assert.deepEqual(draft.mods['00000001'], {bumper_f: '0000000b'});
  // a slot that can't be empty has no Stock row; the More section has the way to the Workbench and the perf slot
  ST.slot = 'engine'; h = stEditor(s, {}); assert.doesNotMatch(h, /data-slot="engine" data-p=""/);
  ST.slot = ''; ST.cat = 'more'; h = stEditor(s, {});
  assert.match(h, /data-act="st-exit" data-to="merge"/); ST.cat = 'performance'; h = stEditor(s, {}); assert.match(h, /Performance/); assert.match(h, /Engine/i);
  // the Car section's note (the fork is named in Credits only, 11 Dec)
  ST.cat = 'car'; h = stEditor(s, {}); assert.doesNotMatch(h, /expcodes|My Mods/); assert.match(h, /Keep a backup of your save/);
  // All vehicles: every model of the 3D data, by class; a pick opens it to try on
  stAct({dataset: {act: 'st-all'}});
  h = stEditor(s, {});
  assert.match(h, /data-act="st-pickcar" data-m="11223344"/); assert.match(h, /Military/);
  stAct({dataset: {act: 'st-pickcar', m: '11223344'}});
  assert.equal(S.ga.ge.sel, 'm:11223344'); assert.equal(ST.all, false);
  h = stEditor(s, {});
  assert.match(h, /Try it on/);
  ST.slot = 'bumper_f'; h = stEditor(s, {});
  assert.doesNotMatch(h, /data-p="0000000b" disabled/);     // a car only tried on is never written, its list is live
  // the way out goes back to the tab it came from, or to Merge Cars' Workbench, or the Trunks tab
  stAct({dataset: {act: 'st-exit'}});
  assert.equal(ST.on, false); assert.equal(S.ga.sub, 'mine');
  S.ga.sub = 'trunks'; stAct({dataset: {act: 'st-enter'}}); assert.equal(ST.from, 'trunks');
  stAct({dataset: {act: 'st-exit'}}); assert.equal(S.ga.sub, 'trunks');
  S.ga.sub = 'mine'; stAct({dataset: {act: 'st-enter'}}); stAct({dataset: {act: 'st-exit', to: 'trunks'}}); assert.equal(S.ga.sub, 'trunks');
  S.ga.sub = 'merge'; stAct({dataset: {act: 'st-enter'}}); assert.equal(ST.from, 'merge');
  stAct({dataset: {act: 'st-exit', to: 'merge'}}); assert.equal(S.ga.sub, 'merge'); assert.equal(MMT.tab, 'donor');
  console.log('ok');
`);
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class StudioBehaviour(unittest.TestCase):
    def test_studio_in_node(self):
        r = nodescript.run(['node', '-e', SCRIPT, str(UI)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn('ok', r.stdout)

    def test_syntax(self):
        r = subprocess.run(['node', '--check', str(UI)], capture_output=True, text=True, encoding='utf-8', errors='replace')
        self.assertEqual(r.returncode, 0, r.stderr)


class StudioWiring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = UI.read_text('utf-8')

    def _fn_body(self, name):
        i = self.app.index('function %s(' % name)
        return self.app[i:self.app.index('\n  function ', i + 1)]

    def test_every_studio_button_has_a_handler(self):
        handled = set(re.findall(r"'(st-[a-z0-9-]+)'", self._fn_body('stAct')))
        rendered = set(re.findall(r'data-act="(st-[a-z0-9-]+)"', self.app))
        self.assertIn('st-pick', rendered)
        self.assertEqual(sorted(rendered - handled), [])
        self.assertIn("if (a.startsWith('st-')) { stAct(b); return; }", self.app)

    def test_both_editors_open_it(self):
        for fn in ('geEditor', 'mmEditor'):
            body = self._fn_body(fn)
            self.assertIn('if (ST.on) return stEditor(s, plan);', body)
            self.assertIn('data-act="st-enter"', body)

    def test_page_hooks(self):
        self.assertIn("if (v.closest('.st-stage, .st-rz-host')) return;", self.app)        # the wheel zooms the studio's view
        mount = self._fn_body('geMount')
        self.assertIn("document.body.classList.toggle('st-open', stOn);", mount)
        self.assertIn("document.body.classList.remove('st-open');", self._fn_body('geClose'))
        self.assertIn("main.querySelector('.ge-cams, .st-cams')", self._fn_body('mmPickShow'))
        self.assertIn('<link rel="stylesheet" href="mm-studio.css">', (ROOT / 'ui' / 'index.html').read_text('utf-8'))
        css = (ROOT / 'ui' / 'mm-studio.css').read_text('utf-8')
        self.assertIn('expcodes', css.split('*/')[0])
        self.assertIn('.st {', css)
        self.assertNotIn('mm-refresh', css)            # the fork's developer refresh button stays out
        self.assertIn('.st-imp', css)                  # Import 3D models (expcodes' fork) is styled in the Save Garage look too
        self.assertIn('<link rel="stylesheet" href="mm-studio-mymods.css" disabled>', (ROOT / 'ui' / 'index.html').read_text('utf-8'))
        self.assertIn('expcodes', (ROOT / 'ui' / 'mm-studio-mymods.css').read_text('utf-8').split('*/')[0])

    def test_merge_cars_fixes_from_the_fork(self):
        reset = self._fn_body('geAct')
        self.assertIn('if (!m[k]?.saved) delete m[k]', reset)          # Undo keeps the merges already in the save
        self.assertIn("!(car.v.mods?.words || []).some(h => h.toLowerCase() === String(w).toLowerCase())", self._fn_body('mmKeep'))
        self.assertIn("GA3_LEAD[sub] || ['', []]", self.app)

    def test_nothing_new_is_written(self):
        # a pick is geSelect's (Mod shop, Experimental only), a look is pmPreset's (Merge Cars): no new request key
        block = self.app[self.app.index("  // ---- EXPCODES' FORK: CAR EDITOR STUDIO"):self.app.index('  function geEditor(s, plan) {')]
        self.assertIn("geSelect({dataset: {geSlot: b.dataset.slot}, value: b.dataset.p || ''})", block)
        self.assertIn('pmPreset(s, car, b.dataset.id, true)', block)
        self.assertFalse('api(' in block, 'the studio makes no request of its own')
        self.assertFalse(re.search(r"'SGT\d", block), 'the fork\'s preset share codes are not ported')

    def test_credit(self):
        self.assertIn("['save-garage (fork)', 'https://github.com/expcodes/save-garage', 'expcodes',", self.app)   # 11 Dec: the in-app Credits entry is the one place
        credits = (ROOT / 'CREDITS.md').read_text('utf-8')
        self.assertEqual(credits.count('Car Editor Studio'), 2)
        self.assertIn('`ui/mm-studio.css`', credits)

    def test_strings_in_all_thirteen_languages(self):
        block = self.app[self.app.index("  // ---- EXPCODES' FORK: CAR EDITOR STUDIO"):self.app.index('  function geEditor(s, plan) {')]
        consts = dict(re.findall(r"const (ST_MINE|ST_NO_WRITE) = '((?:[^'\\]|\\.)*)'", block))
        new = [consts['ST_MINE'], consts['ST_NO_WRITE'], 'Open Car Editor Studio', 'Car Editor Studio', 'Close the studio',
               'Changes', 'Redo', 'Presets', 'Body', 'Lights', 'Interior', 'Performance', 'Search parts…', 'In your save',
               'No part matches.', 'Changes on this car', 'Plate text', 'Nothing to change here on this car.',
               'Looking up this car’s parts…', 'One-click looks', 'Parts only', 'Show car', 'Workbench: parts from other cars',
               'Hide this car and show only the parts from other cars. Click one to hide or remove it.',
               'A click puts a look on, another click takes it off. They add up. Parts from other cars are written even '
               'with Experimental off, the same as in Merge Cars.',
               'Every vehicle of the game, to try on in 3D. Picks on these are shown only, never written.',
               'Trucks and work', 'Police and lights', 'Air and water', 'Off-road and engine', 'Fun']
        for s in new:
            self.assertIn(s, self.app)
            self.assertNotIn('—', s)
        for lang in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % lang)).read_text('utf-8'))
            for s in new:
                self.assertTrue(d.get(s), (lang, s[:40]))
                self.assertNotIn('—', d[s], (lang, s[:40]))
                self.assertNotIn('–', d[s], (lang, s[:40]))


if __name__ == '__main__':
    unittest.main()
