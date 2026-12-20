# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.57.1 (studiofix): the first hour of 1.57.0 feedback on the Car Editor Studio (Discord, 11 Dec 2026).

- "the trunk editor doesn't appear in the new car editor": a Trunk section in the studio's tabs, for every car, with the
  car's trunk at a glance and the way to the Trunks tab on that car (S.ga.trunkGuid);
- raphhh_: plate frames, wheels and liveries "don't spawn when clicked", the plates "never seen" have no preview: an
  option the 3D view can't draw on the car says "No 3D preview for this one" as the Mod shop's list did (G3D hasModel on
  the car's own 3D model), a list most of whose options lack one says it once and marks those shown in 3D, and the plate
  designs (never drawn in 3D) say the picture shows them; the plate group filter the Mod shop had (E.plg) is back;
- the part on the car when no list has it is listed, ticked, as the Mod shop's "A part not in the list" was;
- the plate text gap: why a short plate has one, under the plate boxes (the layout is the game's, PS5-tested);
- .pedro22.: "idk how to use in new ui": a first-open card on how the studio works, kept dismissed, and back from the
  (i) button; with Experimental off, each other section says where the switch is;
- .pedro22.: "where is the box": the Send back step's "I understand" tick box was folded away under a one-line summary
  whenever another warning was on the page (foldWarnings): a callout with a tick box, and the save-ready card, never fold;
- the new strings in all 14 languages, with no em dash."""
import json
import pathlib
import re
import shutil
import unittest

import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = ROOT / 'ui' / 'app.js'
LANGS = ['ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'zh-CN', 'zh-TW', 'tr']

STUDIO = r"""
const assert = require('node:assert/strict');
const js = require('node:fs').readFileSync(process.argv[1], 'utf8');
const take = (a, b) => { const i = js.indexOf(a), j = js.indexOf(b, i); assert.ok(i >= 0 && j > i, a); return js.slice(i, j); };
const esc = x => String(x ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const T = x => x, ic = n => `<i data-ic="${n}"></i>`, nf = new Intl.NumberFormat('en'), riskTag = () => '<span class="risk"></span>';
const PM_BADGE = '';
const document = {addEventListener() {}, body: {classList: {remove() {}, toggle() {}}}};
const $ = () => null, CSS = {escape: x => x}, motionOK = () => false, gpAuto = () => false, geMount = () => {};
const main = {querySelector: () => null};
const fetch = undefined;
const STORE = {};
const localStorage = {getItem: k => STORE[k] ?? null, setItem: (k, v) => { STORE[k] = String(v); }};
let EXP = true;
const S = {slot: 'f', garage: {f: {mods: {newNote: ''}, vehicles: []}}, ga: {sub: 'mine', ge: {sel: 'v:00000001', want: false, look: {}, paint: {}, tint: {}, pm: {}, cfg: {}}}};
const draft = {mods: {}, swaps: {}, mm: {}, add: {}, plates: {}, modsForce: {}, condition: {}, trunks: {}};
const gaDraft = () => draft, slotOf = () => ({file: 'f'}), gaExpOn = () => EXP, gaTidy = () => {};
const gaRender = () => {}, geRefresh = () => {};
const gaIndex = () => ({byId: new Map([['aabbccdd', {label: 'Banshee', class: 'Sports', trunk: 4}]])});
const RIMS = Array.from({length: 10}, (_, i) => '000000r' + i);
const SLOTS = [{slot: 'bumper_f', label: 'Front bumper', options: ['0000000a', '0000000b'], stock: ['0000000a'], nullable: true},
  {slot: 'rims', label: 'Rims', options: RIMS, stock: [], nullable: true},
  {slot: 'livery', label: 'Livery', options: ['0000000d', '0000000e'], stock: [], nullable: true},
  {slot: 'plate_front_rear', label: 'Plate design', options: ['000000p1', '000000p2', '000000p3'], stock: ['000000p1'], nullable: true},
  {slot: 'engine', label: 'Engine', options: ['000000e1', '000000e2'], stock: [], nullable: true, model3d: false}];
// the 3D model of the car has the bumpers, two of the ten rims and one livery; no plate design is ever drawn
const DRAWN = new Set(['0000000a', '0000000b', '000000r0', '000000r1', '0000000d']);
const G3D_MOD_SYNC = {swatches: () => [], hasModel: (gv, p) => DRAWN.has(p)};
const PLATES = {'000000p1': {name: 'Leonida Bass', group: 'leonida', img: 'art/plates/p1.webp', seen: true},
  '000000p2': {name: 'Protect Our Parks', group: 'spec', img: 'art/plates/p2.webp', seen: true},
  '000000p3': {name: 'Never Yield', group: 'spec', img: 'art/plates/p3.webp', seen: false}};
const gePlate = (f, p) => PLATES[p] || null, gePlateGroups = () => [{key: 'leonida', label: 'Leonida'}, {key: 'spec', label: 'Leonida specialty'}];
const car = {id: 'v:00000001', kind: 'car', model: 'aabbccdd', label: 'Banshee', where: 'Garage · Spot 1',
  v: {key: '00000001', guid: 'g-banshee', modEdit: true, plateEdit: true, plate: 'ABC  123', record: true, trunk: {size: 4, slots: [{slotIndex: 0, item: 'bag', qty: 1}]},
    mods: {slots: {bumper_f: {part: '0000000a'}, engine: {part: '000000e9'}}}}};
const bare = {id: 'v:00000002', kind: 'car', model: 'aabbccdd', label: 'Banshee', where: 'Garage · Spot 2',
  v: {key: '00000002', guid: 'g-bare', modEdit: true, plateEdit: false, record: true, trunk: {size: 0, slots: []}, mods: {slots: {}}}};
const add = {id: 'a:k1', kind: 'add', key: 'k1', model: 'aabbccdd', label: 'Banshee', where: 'Will be added', a: {model: 'aabbccdd', record: 'donor', uid: 'u7'}};
const model = {id: 'm:aabbccdd', kind: 'model', model: 'aabbccdd', label: 'Banshee', where: 'Try it on'};
draft.add.k1 = add.a;
const geCars = () => [car, bare, add, model];
const geCar = () => geCars().find(c => c.id === S.ga.ge.sel);
const geSlots = () => SLOTS;
const gePicks = (f, c) => c.kind === 'add' ? c.a.mods || {} : c.kind === 'model' ? S.ga.ge.look[c.id] || {} : draft.mods[c.v.key] || {};
const geSwapWrites = (f, c) => c.kind === 'car' && !!c.v.modEdit && EXP;
const geSwaps = (f, c) => geSwapWrites(f, c) ? draft.swaps[c.v.key] || {} : (S.ga.ge.psLook ||= {})[c.id] || {};
const GE_PS = {names: {}};
const geOptions = (file, sl) => sl.options.map((p, i) => ({p, i, name: PLATES[p]?.name || 'Part ' + p.slice(-2), type: ''}));
const geName = (f, p) => PLATES[p]?.name || null;
const geSource = () => ({gv: {configs: {0: {}}}, cfg: '0'});
const GE = {viewer: null, key: '', busy: false, msg: '', err: false, solo: false};
const gaPicImg = () => '<img>', gaPickModel = m => m, m3dQualitySel = () => '', m3dBackdropSel = () => '';
const GE_TINTS = ['Stock'];
const geSlotLabel = sl => sl.label, GE_SLOT = {};
const joaat = t => t;
const gaPlateCtl = (file, v, sid) => `<input data-ga-plate="${v.key}" aria-describedby="${sid}-n">`;
const pmGarage = () => ({aabbccdd: {name: 'Banshee'}});
const MM_CATS = [], PM_PRESETS = [], MM_CAT_OF = {}, pmPresetOn = () => false, MMT = {tab: 'quick'};
const mmGlPresets = () => [], pmGlPresets = () => [], pmPresetById = () => null, mmX = () => EXP, MM_X_OFF = 'Turn on Experimental.', mmSaved = () => [], pmOwnWords = () => new Set();
const mmKeep = () => {}, pmDropEmpty = () => {}, pmWrites = (f, c) => c.kind === 'car' && !!c.v.modEdit, pmPreset = () => {}, pmList = () => [], pmStore = () => ({});
const GE_GROUPS = [['wheels', 'Wheels', ['rims']], ['front', 'Front and back', ['bumper_f']], ['plate', 'Plate parts', ['plate_front_rear']]];
const GE_WHEEL_TYPES = [];
const ga3Problem = (w, f = '') => `<div class="ga3-problem"><p>${w}</p></div>`, sign = k => `<svg data-sign="${k}"></svg>`;
const gpSirenOpts = () => '', m3dWhyNote = () => '', gaSirenCtl = () => '';
const GE_EXP = 'Writing mods and liveries into a save is experimental and not tested on a PS5 yet. Keep a backup of the save.';
const gaPlatePic = p => p, GA_PLATE_WHY = {layout: 'Read only.'}, gaNoPlate = () => 'No plate.', GA_NO_PLATE_HELP = {}, gaNoPlateKind = () => '';
const geDonorOf = () => '', geFinishUi = () => '', geForceCtl = () => '', gePsSection = () => '';
let picked = null;
const geSelect = el => { if (el.dataset.geSel === 'plg') S.ga.ge.plg = el.value; else picked = [el.dataset.geSlot, el.value]; };
eval(take('  function gaTrunkNew(file) {', '  function gaTrunkEnsure(file, v) {'));
eval(take("  // ---- EXPCODES' FORK: CAR EDITOR STUDIO", '  function geEditor(s, plan) {') + `
  const s = {file: 'f'};
  SD.state = 'ok'; SD.d = {format: 'save-garage-studio-cars/1', slots: {}, names: {}, fit: {}, cars: {aabbccdd: {o: {}, n: []}}};
  stOpen('mine', 'v:00000001');

  // FIRST OPEN: the card on how the studio works, until Got it; kept; back from the (i) button
  let h = stEditor(s, {});
  assert.match(h, /<section class="st-tips"/); assert.match(h, /data-act="st-tips-ok"/);
  assert.match(h, /data-act="st-tips" aria-pressed="true"/);
  for (const w of ['Paint (paint, livery, finishes)', 'Plate (plate text, design and frame)', 'Trunk', 'Experimental switch', 'Save edits']) assert.ok(h.includes(w), w);
  stAct({dataset: {act: 'st-tips-ok'}});
  assert.equal(STORE['save-garage-studio-tips'], '1'); h = stEditor(s, {});
  assert.doesNotMatch(h, /<section class="st-tips"/); assert.match(h, /data-act="st-tips" aria-pressed="false"/);
  ST.tips = null; assert.equal(stTipsOn(), false);                 // the next start: still dismissed
  stAct({dataset: {act: 'st-tips'}}); assert.match(stEditor(s, {}), /<section class="st-tips"/);
  stAct({dataset: {act: 'st-tips'}}); assert.doesNotMatch(stEditor(s, {}), /<section class="st-tips"/);

  // TRUNK: a section of its own, between Plate and Merge, for every car
  h = stEditor(s, {});
  assert.ok(h.indexOf('data-cat="plate"') < h.indexOf('data-cat="trunk"') && h.indexOf('data-cat="trunk"') < h.indexOf('data-cat="merge"'));
  assert.match(h, /data-cat="trunk" aria-pressed="false">[\\s\\S]*?<span class="st-rail-t">Trunk<\\/span>/);
  stAct({dataset: {act: 'st-cat', cat: 'trunk'}}); h = stEditor(s, {});
  assert.match(h, /Trunk slots used/); assert.match(h, /data-no-i18n>1 \\/ 4</);
  assert.match(h, /data-act="st-exit" data-to="trunks" data-guid="g-banshee"><span class="st-row-n"><i data-ic="trunk"><\\/i>Edit this car’s trunk/);
  draft.trunks['g-banshee'] = {size: 6, slots: []}; h = stEditor(s, {});
  assert.match(h, /data-no-i18n>0 \\/ 6</); assert.match(h, /Trunk changes wait for Save edits\\./);
  delete draft.trunks['g-banshee'];
  // a car whose record has no trunk: the Trunks tab gives it one
  stAct({dataset: {act: 'st-car', car: 'v:00000002'}}); ST.cat = 'trunk'; h = stEditor(s, {});
  assert.match(h, /No trunk yet/); assert.match(h, /data-guid="g-bare">[\\s\\S]*?Give this car a trunk/);
  // a car being added: its trunk in the Trunks tab (gaTrunkNew's 'new' + uid)
  stAct({dataset: {act: 'st-car', car: 'a:k1'}}); ST.cat = 'trunk'; h = stEditor(s, {});
  assert.match(h, /data-guid="newu7"/); assert.match(h, /data-no-i18n>0 \\/ 4</);
  // a car only tried on: add it first
  stAct({dataset: {act: 'st-car', car: 'm:aabbccdd'}}); ST.cat = 'trunk'; h = stEditor(s, {});
  assert.match(h, /Add this car to give it a trunk\\./); assert.doesNotMatch(h, /data-to="trunks"/);
  // the button: the Trunks tab, on that car
  stAct({dataset: {act: 'st-car', car: 'v:00000001'}}); ST.cat = 'trunk';
  stAct({dataset: {act: 'st-exit', to: 'trunks', guid: 'g-banshee'}});
  assert.equal(ST.on, false); assert.equal(S.ga.sub, 'trunks'); assert.equal(S.ga.trunkGuid, 'g-banshee');
  // the Car section's row (a car whose trunk the save holds) opens it on the car too
  stOpen('trunks', 'v:00000001'); ST.cat = 'car'; h = stEditor(s, {});
  assert.match(h, /data-act="st-exit" data-to="trunks" data-guid="g-banshee"/);

  // 3D PREVIEW: an option the car's 3D model can't draw says so under its name (the Mod shop's hasModel), the rest not
  ST.cat = 'paint'; ST.slot = 'livery'; h = stEditor(s, {});
  assert.match(h, /data-p="0000000e" >\\s*<span class="st-opt-t"><span class="st-opt-n" data-no-i18n>Part 0e<\\/span><span class="st-opt-sub">No 3D preview for this one<\\/span><\\/span>/);
  assert.match(h, /data-p="0000000d" >\\s*<span class="st-opt-n" data-no-i18n>Part 0d<\\/span>/);
  assert.doesNotMatch(h, /Most of these have no 3D model yet/);
  // a list most of whose options have none (the shop's shared rims): said once, and the ones shown in 3D are marked
  ST.slot = 'rims'; h = stEditor(s, {});
  assert.match(h, /Most of these have no 3D model yet, so the car is shown without them\\. They are still fitted when you save\\./);
  assert.doesNotMatch(h, /No 3D preview for this one/);
  assert.match(h, /data-p="000000r1" >\\s*<span class="st-opt-t"><span class="st-opt-n" data-no-i18n>Part r1<\\/span><span class="st-opt-sub">Shown in 3D<\\/span>/);
  assert.match(h, /data-p="000000r5" >\\s*<span class="st-opt-n" data-no-i18n>Part r5<\\/span>/);
  // a list with no 3D part of its own (an engine stage): the list says it, no option does
  ST.slot = 'engine'; h = stEditor(s, {});
  assert.match(h, /The 3D view can’t draw this list/); assert.doesNotMatch(h, /No 3D preview for this one|Shown in 3D/);
  // A PART NOT IN THE LIST: the engine the car has, ticked, as the Mod shop listed it (picked again: no change, geSelect's own path)
  assert.match(h, /class="st-opt is-on" role="option" aria-selected="true" data-act="st-pick" data-slot="engine" data-p="000000e9" >\\s*<span class="st-opt-n" data-no-i18n>A part not in the list<\\/span>/);
  ST.q = 'stage'; h = stEditor(s, {}); assert.match(h, /data-p="000000e9"/); ST.q = '';    // kept in view by a search

  // PLATE DESIGNS: never drawn in 3D, so the list says the picture shows each one; one column; never-seen under the name
  ST.cat = 'plate'; ST.slot = 'plate_front_rear'; h = stEditor(s, {});
  assert.match(h, /Plate designs aren’t drawn in 3D: the picture next to each one shows it\\./);
  assert.match(h, /class="st-list st-list-1" role="listbox"/);
  assert.doesNotMatch(h, /No 3D preview for this one/);
  assert.match(h, /<img class="st-opt-pl" src="art\\/plates\\/p3.webp"[^>]*><span class="st-opt-t"><span class="st-opt-n" data-no-i18n>Never Yield<\\/span><span class="st-opt-sub">Never seen in a save<\\/span>/);
  // the plate group filter (the Mod shop's, E.plg through geSelect 'plg'): the factory plate and the one fitted stay
  assert.match(h, /<select data-ge-sel="plg"><option value="">All plates \\(3\\)<\\/option><option value="leonida">Leonida<\\/option><option value="spec">Leonida specialty<\\/option><\\/select>/);
  geSelect({dataset: {geSel: 'plg'}, value: 'spec'}); h = stEditor(s, {});
  assert.match(h, /<option value="spec" selected>/);
  assert.match(h, /data-p="000000p2"/); assert.match(h, /data-p="000000p3"/); assert.match(h, /data-p="000000p1"/);   // p1: the factory plate
  SLOTS[3].stock = []; h = stEditor(s, {}); assert.doesNotMatch(h, /data-p="000000p1"/); SLOTS[3].stock = ['000000p1'];
  // a pick from it is the Mod shop's own edit
  stAct({dataset: {act: 'st-pick', slot: 'plate_front_rear', p: '000000p3'}, querySelector: () => ({textContent: 'Never Yield'})});
  assert.deepEqual(picked, ['plate_front_rear', '000000p3']);
  ST.slot = '';

  // PLATE TEXT: why a short plate keeps a gap, under the boxes
  h = stEditor(s, {});
  assert.match(h, /data-ga-plate="00000001"[^>]*><p class="st-note">A GTA VI plate has 8 places with the state emblem in the middle\\./);

  // EXPERIMENTAL OFF: every section but Car says where the switch is; Car has the switch itself
  EXP = false; ST.cat = 'body'; h = stEditor(s, {});
  assert.match(h, /<div class="st-nudge" role="note">[\\s\\S]*?Experimental is off[\\s\\S]*?data-act="st-cat" data-cat="car">Turn it on under Car/);
  ST.cat = 'car'; assert.doesNotMatch(stEditor(s, {}), /st-nudge/);
  stAct({dataset: {act: 'st-car', car: 'm:aabbccdd'}}); ST.cat = 'body'; assert.doesNotMatch(stEditor(s, {}), /st-nudge/);   // only tried on
  EXP = true; stAct({dataset: {act: 'st-car', car: 'v:00000001'}}); ST.cat = 'body'; assert.doesNotMatch(stEditor(s, {}), /st-nudge/);
  console.log('ok');
`);
"""

FOLD = r"""
const assert = require('node:assert/strict');
const js = require('node:fs').readFileSync(process.argv[1], 'utf8');
const take = (a, b) => { const i = js.indexOf(a), j = js.indexOf(b, i); assert.ok(i >= 0 && j > i, a); return js.slice(i, j); };
const esc = x => String(x ?? ''), sign = k => `<svg data-sign="${k}"></svg>`, foldOpen = new Set();
// a callout as the page draws it: its classes, role and data- attributes, and whether a tick box is in it
class El {
  constructor(cls, {role = '', data = [], box = false, text = ''} = {}) { Object.assign(this, {cls: cls.split(' '), role, data, box, text, folded: false}); }
  matches(sel) {
    return sel.split(',').map(x => x.trim()).some(t => t.startsWith('.') ? t.slice(1).split('.').every(c => this.cls.includes(c))
      : t.startsWith('[role=') ? t === `[role="${this.role}"]` : t.startsWith('[data-') ? this.data.includes(t.slice(1, -1)) : false);
  }
  querySelector(sel) { return this.box && /input\[type="checkbox"\]/.test(sel) ? {} : null; }
  closest() { return null; }
  getClientRects() { return [1]; }
  get innerText() { return this.text; }
  before() { this.folded = true; }
}
const document = {createElement: () => ({addEventListener() {}, append() {}})};
let LIST = [];
const $$ = () => LIST, main = {};
eval(take('  function foldWarnings() {', '  let declutterQueued') + `
  // the Send back step as .pedro22. had it: another warning (an Autosave one) above, the save-ready card, the notice
  // with its I understand tick box, and a plain warning
  const auto = new El('callout danger', {text: 'You edited the Autosave. Load nothing else.'});
  const ready = new El('callout send-prep ready', {role: 'status', data: ['data-send-prep'], text: 'Your save is ready to send'});
  const safe = new El('callout danger send-safe', {role: 'note', data: ['data-send-safe'], box: true, text: 'Don’t delete the save on your PS5 until the step below.'});
  const plain = new El('callout', {text: 'Something else to know. More words.'});
  LIST = [auto, ready, safe, plain];
  foldWarnings();
  assert.equal(safe.folded, false, 'the I understand box stays in view');
  assert.equal(ready.folded, false, 'the save-ready card stays in view');
  assert.equal(auto.folded, false);
  assert.equal(plain.folded, true, 'other warnings still fold, one at a time');
  // any callout with a tick box stays whole, whatever its class
  const other = new El('callout', {box: true, text: 'Tick this.'}), w2 = new El('callout danger', {text: 'First.'}), w3 = new El('callout', {text: 'Third.'});
  LIST = [w2, other, w3]; foldWarnings();
  assert.equal(other.folded, false); assert.equal(w3.folded, true);
  console.log('ok');
`);
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class StudioFixBehaviour(unittest.TestCase):
    def test_studio(self):
        r = nodescript.run(['node', '-e', STUDIO, str(UI)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-3000:] + r.stdout[-2000:])
        self.assertIn('ok', r.stdout)

    def test_send_back_tick_box_never_folds(self):
        r = nodescript.run(['node', '-e', FOLD, str(UI)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-3000:] + r.stdout[-2000:])
        self.assertIn('ok', r.stdout)


class StudioFixWiring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = UI.read_text('utf-8')
        cls.css = (ROOT / 'ui' / 'mm-studio.css').read_text('utf-8')

    def test_every_rendered_action_is_handled(self):
        i = self.app.index('  function stAct(b) {')
        st = self.app[i:self.app.index('\n  }\n', i)]
        for act in ('st-tips', 'st-tips-ok'):
            self.assertIn("a === '%s'" % act, st)
        self.assertIn("if (b.dataset.to === 'trunks' && b.dataset.guid) S.ga.trunkGuid = b.dataset.guid;", st)

    def test_css(self):
        for sel in ('.st-tips {', '.st-nudge {', '.st-opt-sub {', '.st-list.st-list-1 {', '.st-list > .st-trunk-go {'):
            self.assertIn(sel, self.css)
        self.assertIn('grid-template-columns: repeat(6, minmax(0, 1fr))', self.css)   # 11 sections in two rows
        # Save Garage's tokens only, no colour of the studio's own
        tail = self.css[self.css.index('/* 1.57.1'):]
        self.assertEqual(re.findall(r'#[0-9a-fA-F]{3,8}\b', tail), [])

    def _new_strings(self):
        consts = dict(re.findall(r"const (ST_NO3D|ST_PLATE_GAP) = '((?:[^'\\]|\\.)*)'", self.app))
        i = self.app.index('const stTips = ')
        tips = re.findall(r"'([A-Z][^'$<>]{20,})'", self.app[self.app.index('<ul>${[', i):self.app.index('</ul></section>`;', i)])
        return [consts['ST_NO3D'], consts['ST_PLATE_GAP'], 'How the Car Editor Studio works', 'Got it', 'Trunk', 'Shown in 3D',
                'Plate designs aren’t drawn in 3D: the picture next to each one shows it.',
                'Experimental is off, so this car’s own parts can only be tried on in 3D.', 'Turn it on under Car',
                'Add this car to give it a trunk. The Trunks tab edits the trunks of the cars in your save and of the ones being added.',
                'This car has no trunk Save Garage can edit.', 'Trunk slots used', 'No trunk yet', 'Trunk changes wait for Save edits.',
                'Edit this car’s trunk', 'Give this car a trunk', 'Opens the Trunks tab',
                'The trunk’s size, its bags and what is in them are changed in the Trunks tab. Car Editor Studio, next to it, brings you back here.',
                ] + tips

    def test_strings_in_all_thirteen_languages(self):
        new = self._new_strings()
        self.assertEqual(len([s for s in new if s.startswith(('Pick a car', 'The tabs above', 'Car has', 'Click a row', 'Nothing is written'))]), 5)
        for s in new:
            self.assertIn(s, self.app)
            self.assertNotIn('—', s)
        for lang in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / ('%s.json' % lang)).read_text('utf-8'))
            for s in new:
                self.assertTrue(d.get(s), (lang, s[:50]))
                self.assertNotIn('—', d[s], (lang, s[:40]))
                self.assertNotIn('–', d[s], (lang, s[:40]))

    def test_credit_kept(self):
        self.assertIn("['save-garage (fork)', 'https://github.com/expcodes/save-garage', 'expcodes',", self.app)   # 11 Dec: the in-app Credits entry is the one place


if __name__ == '__main__':
    unittest.main()
